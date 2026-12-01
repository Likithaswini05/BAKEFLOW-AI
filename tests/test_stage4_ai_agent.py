"""Stage 4 automated tests for the Groq-powered Website AI Customer Agent."""

import logging
import os
import re
from types import SimpleNamespace

import httpx
import pytest
from groq import APITimeoutError, NotFoundError

from app import create_app
from app.extensions import db
from app.models import BusinessSettings, Conversation, Message, Product, User
from app.seed import seed_demo_data
from app.services.ai_agent import build_system_prompt, retrieve_bakery_knowledge
from app.services.nutrition import verify_product_nutrition
from app.services.rate_limit import chat_rate_limiter


@pytest.fixture()
def app():
    """Create an isolated in-memory seeded app with a mockable Groq config."""
    chat_rate_limiter.reset()
    application = create_app("testing")
    application.config["GROQ_API_KEY"] = "test-groq-key-placeholder"
    application.config["GROQ_MODEL"] = "openai/gpt-oss-120b"
    with application.app_context():
        db.create_all()
        seed_demo_data()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    """Extract CSRF token from meta tag in rendered page HTML."""
    match = re.search(
        r'<meta[^>]*name="csrf-token"[^>]*content="([^"]+)"', html
    )
    assert match is not None, "Expected csrf-token meta tag in page HTML."
    return match.group(1)


def _mock_groq_factory(captured: dict, reply_text: str = "Here are our available cakes!"):
    """Build a fake Groq client class that records sent messages and returns a reply."""

    class FakeCompletions:
        def create(self, **kwargs):
            captured["kwargs"] = kwargs
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=reply_text)
                    )
                ]
            )

    class FakeChat:
        def __init__(self):
            self.completions = FakeCompletions()

    class FakeGroqClient:
        def __init__(self, api_key=None, timeout=None):
            captured["api_key"] = api_key
            captured["timeout"] = timeout
            self.chat = FakeChat()

    return FakeGroqClient


def test_chat_widget_appears_on_all_customer_pages(client, app):
    """Floating chat widget and CSRF meta tag appear across customer pages."""
    with app.app_context():
        product = Product.query.first()
        pid = product.id

    for path in ["/", "/menu", f"/product/{pid}", "/custom-order", "/track-order"]:
        resp = client.get(path)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "bakeflowChatPanel" in html
        assert "bakeflowChatToggle" in html
        assert 'name="csrf-token"' in html


def test_csrf_protection_enforced_on_chat_endpoints(client):
    """POST /api/chat and POST /api/chat/new reject requests missing CSRF tokens."""
    resp_chat = client.post("/api/chat", json={"message": "Hello"})
    assert resp_chat.status_code == 400

    resp_new = client.post("/api/chat/new")
    assert resp_new.status_code == 400


def test_empty_and_overlong_messages_are_rejected(client):
    """Whitespace-only and overly long messages return HTTP 400."""
    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    headers = {"X-CSRFToken": csrf}

    empty_resp = client.post("/api/chat", json={"message": "   \n\t  "}, headers=headers)
    assert empty_resp.status_code == 400
    assert "enter a message" in empty_resp.get_json()["error"].lower()

    long_resp = client.post(
        "/api/chat", json={"message": "a" * 1001}, headers=headers
    )
    assert long_resp.status_code == 400
    assert "too long" in long_resp.get_json()["error"].lower()


def test_database_knowledge_retrieval_and_unavailable_product_handling(app):
    """AI knowledge context separates available vs unavailable items and marks missing settings."""
    with app.app_context():
        knowledge = retrieve_bakery_knowledge()
        prompt = build_system_prompt(knowledge)

        assert "Velvet Cocoa Truffle Cake (Demo)" in prompt
        assert "₹1,250.00" in prompt
        assert "Currency: INR (₹)" in prompt
        assert "Currently Unavailable Products (DO NOT recommend as available):" in prompt
        assert "Seasonal Spiced Pear Reserve (Demo) | Category: Custom Cakes (Demo)" in prompt
        assert "CURRENTLY UNAVAILABLE" in prompt

        # Remove BusinessSettings to verify missing info is NOT invented
        BusinessSettings.query.delete()
        db.session.commit()

        missing_knowledge = retrieve_bakery_knowledge()
        missing_prompt = build_system_prompt(missing_knowledge)
        assert "Phone: Not configured (ask owner to confirm)" in missing_prompt
        assert "Opening Hours: Not configured (ask owner to confirm)" in missing_prompt


def test_valid_chat_request_calls_mocked_groq_and_persists_messages(
    client, app, monkeypatch
):
    """Valid chat request retrieves DB context, calls Groq SDK, and saves Conversation & Messages."""
    captured = {}
    monkeypatch.setattr(
        "app.services.ai_agent.Groq",
        _mock_groq_factory(
            captured,
            reply_text="Our Velvet Cocoa Truffle Cake (Demo) is ₹1,250.00 and available to request!",
        ),
    )

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    resp = client.post(
        "/api/chat",
        json={"message": "How much is the chocolate truffle cake?"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["configured"] is True
    assert "₹1,250.00" in data["reply"]
    assert "$" not in data["reply"]
    assert data["conversation_id"] is not None

    # Verify Groq received grounded DB system prompt and user message
    sent_messages = captured["kwargs"]["messages"]
    assert sent_messages[0]["role"] == "system"
    assert "Velvet Cocoa Truffle Cake (Demo)" in sent_messages[0]["content"]
    assert sent_messages[-1] == {
        "role": "user",
        "content": "How much is the chocolate truffle cake?",
    }

    # Verify DB persistence
    with app.app_context():
        assert Conversation.query.count() == 1
        assert Message.query.count() == 2
        saved_msgs = Message.query.order_by(Message.id.asc()).all()
        assert saved_msgs[0].sender == "customer"
        assert saved_msgs[1].sender == "assistant"


def test_conversation_history_isolation_and_invalid_access_rejected(
    client, app, monkeypatch
):
    """Sessions cannot read or append to another session's conversation ID."""
    captured = {}
    monkeypatch.setattr(
        "app.services.ai_agent.Groq",
        _mock_groq_factory(captured, reply_text="Session A reply"),
    )

    # Client A creates a conversation
    csrf_a = extract_csrf_token(client.get("/").get_data(as_text=True))
    resp_a = client.post(
        "/api/chat",
        json={"message": "Hello from customer A"},
        headers={"X-CSRFToken": csrf_a},
    )
    assert resp_a.status_code == 200
    conv_a_id = resp_a.get_json()["conversation_id"]

    # Client A can load its own history
    hist_a = client.get("/api/chat/history")
    assert hist_a.status_code == 200
    assert len(hist_a.get_json()["messages"]) == 2

    # Client B (separate test client / cookie jar) cannot access Client A's conversation
    client_b = app.test_client()
    csrf_b = extract_csrf_token(client_b.get("/").get_data(as_text=True))

    hist_b_default = client_b.get("/api/chat/history")
    assert hist_b_default.status_code == 200
    assert hist_b_default.get_json()["messages"] == []

    forged_hist = client_b.get(f"/api/chat/history?conversation_id={conv_a_id}")
    assert forged_hist.status_code == 403

    forged_post = client_b.post(
        "/api/chat",
        json={"message": "Trying to hijack", "conversation_id": conv_a_id},
        headers={"X-CSRFToken": csrf_b},
    )
    assert forged_post.status_code == 403

    # Starting a new conversation isolates from Client A's previous messages
    new_resp = client.post("/api/chat/new", headers={"X-CSRFToken": csrf_a})
    assert new_resp.status_code == 200
    assert client.get("/api/chat/history").get_json()["messages"] == []


def test_missing_groq_api_key_handled_gracefully(client, app):
    """Missing GROQ_API_KEY returns honest 503 configuration message without crashing."""
    app.config["GROQ_API_KEY"] = ""
    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))

    hist = client.get("/api/chat/history")
    assert hist.status_code == 200
    assert hist.get_json()["configured"] is False

    resp = client.post(
        "/api/chat",
        json={"message": "What cakes are available?"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["configured"] is False
    assert "GROQ_API_KEY" in data["error"]


def test_groq_api_errors_do_not_crash_app(client, monkeypatch):
    """Groq API exceptions return a safe 502 JSON error without leaking internals."""

    class FailingCompletions:
        def create(self, **kwargs):
            raise RuntimeError("Simulated upstream failure with sensitive-token-check")

    class FailingGroq:
        def __init__(self, api_key=None, timeout=None):
            self.chat = SimpleNamespace(completions=FailingCompletions())

    monkeypatch.setattr("app.services.ai_agent.Groq", FailingGroq)

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    resp = client.post(
        "/api/chat",
        json={"message": "Do you have strawberry cakes?"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 502
    body = resp.get_json()
    assert "Unable to generate a response" in body["error"]
    assert "sensitive-token-check" not in body["error"]


def test_ai_context_includes_verified_estimated_not_available_and_eggless_info(app):
    """System prompt distinguishes VERIFIED, ESTIMATED, NOT_AVAILABLE, and recipe eggless/ingredients."""
    with app.app_context():
        owner = User(
            username="audit_owner",
            email="auditowner@example.com",
            role="owner",
            is_active=True,
        )
        owner.set_password("StrongPass!123")
        db.session.add(owner)
        db.session.flush()

        # Verify one product (Velvet Cocoa Truffle Cake has seeded recipe with whole_eggs)
        velvet = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        verify_product_nutrition(product=velvet, owner_user=owner)

        knowledge = retrieve_bakery_knowledge()
        prompt = build_system_prompt(knowledge)

        # VERIFIED status + verification date + ingredients + eggless info
        assert "Verified by Bakery | Verified on:" in prompt
        assert "Dark Chocolate (70% Cocoa)" in prompt
        assert "Contains Whole Eggs (per saved recipe)" in prompt

        # ESTIMATED status (Strawberry Vanilla Cloud)
        assert "Estimated Nutrition" in prompt

        # NOT_AVAILABLE status (Belgian Fudge Celebration Cake) + unconfigured eggless info
        assert "Nutrition Information Not Available (do NOT fabricate calories, sugar, protein, or fat)" in prompt
        assert "ask bakery owner to confirm if eggless option is available" in prompt

        # Custom cake nutrition rule
        assert "Custom Cake Nutrition Status: Nutrition Information Not Available" in prompt


def test_multiturn_conversation_persistence_and_rate_limit(client, app, monkeypatch):
    """Conversation history persists across turns and rate limit returns 429 cleanly."""
    captured_calls = []

    class MultiTurnCompletions:
        def create(self, **kwargs):
            captured_calls.append(kwargs["messages"])
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content=f"Reply #{len(captured_calls)}")
                    )
                ]
            )

    class MultiTurnGroq:
        def __init__(self, api_key=None, timeout=None):
            self.chat = SimpleNamespace(completions=MultiTurnCompletions())

    monkeypatch.setattr("app.services.ai_agent.Groq", MultiTurnGroq)
    app.config["CHAT_RATE_LIMIT_MAX_REQUESTS"] = 2

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))

    r1 = client.post(
        "/api/chat",
        json={"message": "What flavours do you have?"},
        headers={"X-CSRFToken": csrf},
    )
    assert r1.status_code == 200
    conv_id = r1.get_json()["conversation_id"]

    r2 = client.post(
        "/api/chat",
        json={"message": "Is it eggless?", "conversation_id": conv_id},
        headers={"X-CSRFToken": csrf},
    )
    assert r2.status_code == 200
    assert r2.get_json()["reply"] == "Reply #2"

    # Second call to Groq includes Turn 1 user + assistant messages before Turn 2
    second_call_msgs = captured_calls[1]
    assert {"role": "user", "content": "What flavours do you have?"} in second_call_msgs
    assert {"role": "assistant", "content": "Reply #1"} in second_call_msgs

    # History endpoint returns all 4 turns in order
    hist = client.get("/api/chat/history").get_json()
    assert len(hist["messages"]) == 4

    # 3rd request within window hits rate limit (429)
    r3 = client.post(
        "/api/chat",
        json={"message": "One more question", "conversation_id": conv_id},
        headers={"X-CSRFToken": csrf},
    )
    assert r3.status_code == 429
    assert "too quickly" in r3.get_json()["error"].lower()


def test_groq_timeout_returns_friendly_502_and_widget_controls_present(client, monkeypatch):
    """APITimeoutError returns friendly 502; widget has loading & alert elements."""

    class TimeoutCompletions:
        def create(self, **kwargs):
            raise APITimeoutError(request=None)

    class TimeoutGroq:
        def __init__(self, api_key=None, timeout=None):
            self.chat = SimpleNamespace(completions=TimeoutCompletions())

    monkeypatch.setattr("app.services.ai_agent.Groq", TimeoutGroq)

    home_html = client.get("/").get_data(as_text=True)
    assert "bakeflowChatLoading" in home_html
    assert "bakeflowChatAlert" in home_html
    assert "bakeflowChatNewBtn" in home_html

    csrf = extract_csrf_token(home_html)
    resp = client.post(
        "/api/chat",
        json={"message": "Tell me about calories"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 502
    assert "took too long" in resp.get_json()["error"].lower()


def test_runtime_groq_env_refresh_and_testing_isolation(monkeypatch):
    """Non-testing apps refresh GROQ settings from os.environ while TestingConfig stays isolated."""
    from app import create_app
    from app.services.ai_agent import _get_groq_api_key, get_configured_model, is_groq_configured

    monkeypatch.setenv("GROQ_API_KEY", "gsk_runtime_test_key_123456")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")

    prod_app = create_app("production")
    assert prod_app.config["GROQ_API_KEY"] == "gsk_runtime_test_key_123456"
    assert prod_app.config["GROQ_MODEL"] == "openai/gpt-oss-20b"
    with prod_app.app_context():
        assert is_groq_configured() is True
        assert _get_groq_api_key() == "gsk_runtime_test_key_123456"
        assert get_configured_model() == "openai/gpt-oss-20b"

        prod_app.config["GROQ_API_KEY"] = ""
        prod_app.config["GROQ_MODEL"] = ""
        assert _get_groq_api_key() == "gsk_runtime_test_key_123456"
        assert is_groq_configured() is True
        assert get_configured_model() == "openai/gpt-oss-20b"

    test_app = create_app("testing")
    assert test_app.config["TESTING"] is True
    assert test_app.config["GROQ_API_KEY"] == ""
    with test_app.app_context():
        assert _get_groq_api_key() == ""
        assert is_groq_configured() is False


def test_default_model_and_successful_gpt_oss_completion(client, app, monkeypatch):
    """Default configuration selects openai/gpt-oss-120b and sends supported chat parameters."""
    from config import Config

    assert Config.GROQ_MODEL in {"openai/gpt-oss-120b", os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")}

    captured = {}
    monkeypatch.setattr(
        "app.services.ai_agent.Groq",
        _mock_groq_factory(captured, reply_text="Our Velvet Cocoa Truffle Cake (Demo) is ₹1,250.00."),
    )

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    resp = client.post(
        "/api/chat",
        json={"message": "What is the base price of Velvet Cocoa Truffle Cake?"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 200
    assert "₹1,250.00" in resp.get_json()["reply"]
    assert captured["kwargs"]["model"] == "openai/gpt-oss-120b"
    assert captured["kwargs"]["max_completion_tokens"] == 1500
    assert captured["kwargs"]["extra_body"] == {"reasoning_effort": "low"}


def test_invalid_model_404_logs_safely_without_exposing_secrets_and_returns_502(
    client, app, monkeypatch, caplog
):
    """HTTP 404 model_not_found returns 502 and logs sanitized error metadata without API keys."""
    app.config["GROQ_API_KEY"] = "gsk_live_secret_should_never_leak"
    app.config["GROQ_MODEL"] = "invalid-nonexistent-model"

    class NotFoundCompletions:
        def create(self, **kwargs):
            req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            resp = httpx.Response(404, request=req)
            raise NotFoundError(
                "Error code: 404 - model_not_found",
                response=resp,
                body={
                    "error": {
                        "message": "The model invalid-nonexistent-model does not exist (gsk_live_secret_should_never_leak).",
                        "type": "invalid_request_error",
                        "code": "model_not_found",
                    }
                },
            )

    class NotFoundGroq:
        def __init__(self, api_key=None, timeout=None):
            self.chat = SimpleNamespace(completions=NotFoundCompletions())

    monkeypatch.setattr("app.services.ai_agent.Groq", NotFoundGroq)

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    with caplog.at_level(logging.WARNING):
        resp = client.post(
            "/api/chat",
            json={"message": "SecretCustomerNote: chocolate cake?"},
            headers={"X-CSRFToken": csrf},
        )

    assert resp.status_code == 502
    body = resp.get_json()
    assert "unavailable or unsupported" in body["error"].lower()
    assert "GROQ_MODEL" in body["error"]
    assert "gsk_live_secret_should_never_leak" not in body["error"]

    combined_logs = "\n".join(record.getMessage() for record in caplog.records)
    assert "status=404" in combined_logs
    assert "code=model_not_found" in combined_logs
    assert "gsk_live_secret_should_never_leak" not in combined_logs
    assert "SecretCustomerNote" not in combined_logs


def test_retired_model_404_falls_back_to_supported_default_model(client, app, monkeypatch):
    """Retired legacy GROQ_MODEL automatically retries once with openai/gpt-oss-120b on 404."""
    app.config["GROQ_MODEL"] = "llama-3.3-70b-versatile"
    attempted_models = []

    class FallbackCompletions:
        def create(self, **kwargs):
            attempted_models.append(kwargs["model"])
            if kwargs["model"] == "llama-3.3-70b-versatile":
                req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
                resp = httpx.Response(404, request=req)
                raise NotFoundError(
                    "Error code: 404 - model_not_found",
                    response=resp,
                    body={
                        "error": {
                            "message": "The model llama-3.3-70b-versatile does not exist or you do not have access to it.",
                            "type": "invalid_request_error",
                            "code": "model_not_found",
                        }
                    },
                )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="We bake Fresh Strawberry cakes starting at ₹950.00.")
                    )
                ]
            )

    class FallbackGroq:
        def __init__(self, api_key=None, timeout=None):
            self.chat = SimpleNamespace(completions=FallbackCompletions())

    monkeypatch.setattr("app.services.ai_agent.Groq", FallbackGroq)

    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))
    resp = client.post(
        "/api/chat",
        json={"message": "Do you have strawberry cake?"},
        headers={"X-CSRFToken": csrf},
    )
    assert resp.status_code == 200
    assert "₹950.00" in resp.get_json()["reply"]
    assert attempted_models == ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]
