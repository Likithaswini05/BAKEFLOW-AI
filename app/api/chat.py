"""Secure Website AI chat API endpoints backed by Groq and SQLAlchemy."""

import re
import secrets
from datetime import datetime, timezone

from flask import current_app, jsonify, request, session
from flask.blueprints import Blueprint
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import Conversation, Message
from app.services.ai_agent import (
    AIConfigurationError,
    AIServiceError,
    generate_ai_reply,
    is_groq_configured,
)
from app.services.rate_limit import chat_rate_limiter

chat_api_bp = Blueprint("chat_api", __name__, url_prefix="/api/chat")

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize_message(raw_text: object) -> str:
    """Strip unsafe control characters and surrounding whitespace."""
    if not isinstance(raw_text, str):
        return ""
    return CONTROL_CHARS_RE.sub("", raw_text).strip()


def _get_or_init_session_identifier() -> str:
    """Return the signed session's chat identifier, creating one if absent."""
    chat_sid = session.get("chat_session_id")
    if not chat_sid or not isinstance(chat_sid, str) or not chat_sid.startswith("web_"):
        chat_sid = f"web_{secrets.token_urlsafe(24)}"
        session["chat_session_id"] = chat_sid
    return chat_sid


def _serialize_message(msg: Message) -> dict[str, object]:
    """Serialize a Message row safely for frontend JSON."""
    return {
        "id": msg.id,
        "sender": msg.sender,
        "text": msg.message_text,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


def _authorize_requested_conversation(
    requested_conv_id: int | None, chat_sid: str | None
) -> tuple[Conversation | None, bool]:
    """Verify optional conversation_id belongs to the current Flask session.

    Returns (conversation_if_found, is_authorized).
    """
    current_conv = (
        Conversation.query.filter_by(
            session_identifier=chat_sid, channel="website"
        ).first()
        if chat_sid
        else None
    )

    if requested_conv_id is None:
        return current_conv, True

    if current_conv is None or current_conv.id != requested_conv_id:
        return None, False

    return current_conv, True


@chat_api_bp.route("/history", methods=["GET"])
def get_chat_history():
    """Return saved messages for the current authorized website chat session."""
    requested_conv_id = request.args.get("conversation_id", type=int)
    raw_conv_param = request.args.get("conversation_id")
    if raw_conv_param is not None and requested_conv_id is None:
        return jsonify({"error": "Invalid conversation identifier."}), 400

    chat_sid = session.get("chat_session_id")
    conversation, authorized = _authorize_requested_conversation(
        requested_conv_id, chat_sid
    )
    if not authorized:
        return (
            jsonify({"error": "You are not authorized to access that conversation."}),
            403,
        )

    messages = (
        [
            _serialize_message(m)
            for m in conversation.messages.order_by(Message.id.asc()).all()
        ]
        if conversation is not None
        else []
    )
    return (
        jsonify(
            {
                "conversation_id": conversation.id if conversation else None,
                "messages": messages,
                "configured": is_groq_configured(),
            }
        ),
        200,
    )


@chat_api_bp.route("", methods=["POST"])
def post_chat_message():
    """Validate user input, call Groq AI with DB context, and persist both turns."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON request body."}), 400

    message_text = _sanitize_message(payload.get("message"))
    if not message_text:
        return jsonify({"error": "Please enter a message before sending."}), 400

    max_len = int(current_app.config.get("CHAT_MAX_MESSAGE_LENGTH", 1000))
    if len(message_text) > max_len:
        return (
            jsonify(
                {
                    "error": f"Message is too long. Please keep messages under {max_len} characters."
                }
            ),
            400,
        )

    requested_conv_id = payload.get("conversation_id")
    if requested_conv_id is not None:
        if isinstance(requested_conv_id, bool) or not isinstance(requested_conv_id, int):
            return jsonify({"error": "Invalid conversation identifier."}), 400

    chat_sid = _get_or_init_session_identifier()
    conversation, authorized = _authorize_requested_conversation(
        requested_conv_id, chat_sid
    )
    if not authorized:
        return (
            jsonify({"error": "You are not authorized to access that conversation."}),
            403,
        )

    # Apply rate limiting per session/IP
    rate_key = f"{chat_sid}:{request.remote_addr or 'local'}"
    max_req = int(current_app.config.get("CHAT_RATE_LIMIT_MAX_REQUESTS", 15))
    win_sec = int(current_app.config.get("CHAT_RATE_LIMIT_WINDOW_SECONDS", 60))
    if not chat_rate_limiter.allow(rate_key, max_req, win_sec):
        return (
            jsonify(
                {
                    "error": "You are sending messages too quickly. Please wait a moment before trying again."
                }
            ),
            429,
        )

    if not is_groq_configured():
        return (
            jsonify(
                {
                    "error": (
                        "The Website AI Assistant is not configured yet (missing GROQ_API_KEY). "
                        "You can still explore our Menu or submit a Custom Cake Request."
                    ),
                    "configured": False,
                }
            ),
            503,
        )

    history_rows: list[dict[str, str]] = []
    if conversation is not None:
        existing_msgs = conversation.messages.order_by(Message.id.asc()).all()
        history_rows = [
            {"sender": m.sender, "message_text": m.message_text}
            for m in existing_msgs
        ]

    try:
        reply_text, _knowledge = generate_ai_reply(
            user_message=message_text,
            history_messages=history_rows,
        )
    except AIConfigurationError as exc:
        return jsonify({"error": str(exc), "configured": False}), 503
    except AIServiceError as exc:
        return jsonify({"error": str(exc), "configured": True}), 502

    try:
        if conversation is None:
            conversation = Conversation(
                channel="website",
                session_identifier=chat_sid,
            )
            db.session.add(conversation)
            db.session.flush()

        user_msg = Message(
            conversation_id=conversation.id,
            sender="customer",
            message_text=message_text,
        )
        assistant_msg = Message(
            conversation_id=conversation.id,
            sender="assistant",
            message_text=reply_text,
        )
        conversation.updated_at = datetime.now(timezone.utc)
        db.session.add_all([user_msg, assistant_msg])
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database failure while saving chat messages.")
        return (
            jsonify(
                {"error": "Could not save your chat message right now. Please try again."}
            ),
            500,
        )

    return (
        jsonify(
            {
                "conversation_id": conversation.id,
                "reply": reply_text,
                "user_message": _serialize_message(user_msg),
                "assistant_message": _serialize_message(assistant_msg),
                "configured": True,
            }
        ),
        200,
    )


@chat_api_bp.route("/new", methods=["POST"])
def start_new_conversation():
    """Start a fresh conversation for the current session without exposing prior threads."""
    session["chat_session_id"] = f"web_{secrets.token_urlsafe(24)}"
    return (
        jsonify(
            {
                "conversation_id": None,
                "messages": [],
                "configured": is_groq_configured(),
            }
        ),
        200,
    )
