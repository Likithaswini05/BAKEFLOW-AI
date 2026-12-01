document.addEventListener("DOMContentLoaded", () => {
  // Collapse mobile navbar automatically after clicking a navigation link
  const navbarCollapse = document.getElementById("mainNavbar");
  if (navbarCollapse && window.bootstrap) {
    const navLinks = navbarCollapse.querySelectorAll(".nav-link, .btn");
    navLinks.forEach((link) => {
      link.addEventListener("click", () => {
        if (navbarCollapse.classList.contains("show")) {
          const collapseInstance = bootstrap.Collapse.getOrCreateInstance(navbarCollapse);
          collapseInstance.hide();
        }
      });
    });
  }

  // Live /health check button on Homepage
  const checkHealthBtn = document.getElementById("checkHealthBtn");
  const healthStatusText = document.getElementById("healthStatusText");

  if (checkHealthBtn && healthStatusText) {
    checkHealthBtn.addEventListener("click", async () => {
      checkHealthBtn.disabled = true;
      healthStatusText.textContent = "Checking /health endpoint...";
      try {
        const response = await fetch("/health", {
          headers: { Accept: "application/json" },
        });
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        const data = await response.json();
        healthStatusText.textContent = `Healthy (${data.status}) • Service: ${data.service} • Stage ${data.stage} • Env: ${data.environment}`;
      } catch (err) {
        healthStatusText.textContent = `Health check failed: ${err.message}`;
      } finally {
        checkHealthBtn.disabled = false;
      }
    });
  }

  // Toggle delivery address visibility based on pickup/delivery selection
  const orderTypeSelect = document.querySelector(".js-order-type-select");
  const deliveryAddressGroup = document.querySelector(".js-delivery-address-group");
  if (orderTypeSelect && deliveryAddressGroup) {
    const syncDeliveryVisibility = () => {
      const isDelivery = orderTypeSelect.value === "delivery";
      deliveryAddressGroup.style.display = isDelivery ? "" : "none";
    };
    syncDeliveryVisibility();
    orderTypeSelect.addEventListener("change", syncDeliveryVisibility);
  }

  // Loading state on form submission to prevent double-clicks
  document.querySelectorAll(".js-loading-form").forEach((form) => {
    form.addEventListener("submit", () => {
      const submitBtn = form.querySelector(".js-submit-btn");
      if (submitBtn && !submitBtn.disabled) {
        submitBtn.disabled = true;
        submitBtn.dataset.originalText = submitBtn.textContent;
        submitBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Submitting...';
      }
    });
  });

  // Floating OVENIQ AI Chat Widget
  const chatToggleBtn = document.getElementById("bakeflowChatToggle");
  const chatCloseBtn = document.getElementById("bakeflowChatCloseBtn");
  const chatNewBtn = document.getElementById("bakeflowChatNewBtn");
  const chatPanel = document.getElementById("bakeflowChatPanel");
  const chatMessages = document.getElementById("bakeflowChatMessages");
  const chatForm = document.getElementById("bakeflowChatForm");
  const chatInput = document.getElementById("bakeflowChatInput");
  const chatSendBtn = document.getElementById("bakeflowChatSendBtn");
  const chatLoading = document.getElementById("bakeflowChatLoading");
  const chatAlert = document.getElementById("bakeflowChatAlert");
  const openChatFromSectionBtn = document.getElementById("openChatFromSectionBtn");

  if (chatPanel && chatToggleBtn && chatMessages && chatForm && chatInput) {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";
    let currentConversationId = null;
    let historyLoaded = false;
    let isSending = false;

    const welcomeHtml = chatMessages.innerHTML;

    const showChatAlert = (message) => {
      if (!chatAlert) return;
      if (!message) {
        chatAlert.textContent = "";
        chatAlert.hidden = true;
        return;
      }
      chatAlert.textContent = message;
      chatAlert.hidden = false;
    };

    const appendChatBubble = (sender, text) => {
      const wrapper = document.createElement("div");
      const isCustomer = sender === "customer";
      wrapper.className = isCustomer
        ? "chat-bubble chat-bubble-customer ms-auto"
        : "chat-bubble chat-bubble-assistant me-auto";

      const meta = document.createElement("div");
      meta.className = "chat-meta mb-1";
      meta.textContent = isCustomer ? "You" : "OVENIQ AI";

      const body = document.createElement("p");
      body.className = "mb-0 small";
      body.textContent = text;

      wrapper.appendChild(meta);
      wrapper.appendChild(body);
      chatMessages.appendChild(wrapper);
      chatMessages.scrollTop = chatMessages.scrollHeight;
    };

    const loadHistory = async () => {
      try {
        const resp = await fetch("/api/chat/history", {
          headers: { Accept: "application/json" },
        });
        if (!resp.ok) {
          showChatAlert("Unable to load previous chat history right now.");
          return;
        }
        const data = await resp.json();
        currentConversationId = data.conversation_id || null;

        if (data.configured === false) {
          showChatAlert(
            "AI assistant is not configured yet (missing GROQ_API_KEY). Browse our Menu or Custom Cake page anytime."
          );
        } else {
          showChatAlert("");
        }

        if (Array.isArray(data.messages) && data.messages.length > 0) {
          chatMessages.innerHTML = welcomeHtml;
          data.messages.forEach((msg) => {
            appendChatBubble(msg.sender, msg.text);
          });
        }
        historyLoaded = true;
      } catch (_err) {
        showChatAlert("Could not reach the chat service. Please check your connection.");
      }
    };

    const openChatPanel = () => {
      chatPanel.hidden = false;
      chatToggleBtn.setAttribute("aria-expanded", "true");
      if (!historyLoaded) {
        loadHistory();
      }
      chatInput.focus();
    };

    const closeChatPanel = () => {
      chatPanel.hidden = true;
      chatToggleBtn.setAttribute("aria-expanded", "false");
    };

    chatToggleBtn.addEventListener("click", () => {
      if (chatPanel.hidden) {
        openChatPanel();
      } else {
        closeChatPanel();
      }
    });

    if (openChatFromSectionBtn) {
      openChatFromSectionBtn.addEventListener("click", openChatPanel);
    }

    if (chatCloseBtn) {
      chatCloseBtn.addEventListener("click", closeChatPanel);
    }

    if (chatNewBtn) {
      chatNewBtn.addEventListener("click", async () => {
        if (isSending) return;
        try {
          const resp = await fetch("/api/chat/new", {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": csrfToken,
            },
          });
          if (resp.ok) {
            const data = await resp.json();
            currentConversationId = null;
            chatMessages.innerHTML = welcomeHtml;
            if (data.configured === false) {
              showChatAlert(
                "AI assistant is not configured yet (missing GROQ_API_KEY)."
              );
            } else {
              showChatAlert("");
            }
            chatInput.focus();
          }
        } catch (_err) {
          showChatAlert("Could not start a new conversation right now.");
        }
      });
    }

    const sendMessage = async () => {
      if (isSending) return;
      const text = chatInput.value.trim();
      if (!text) {
        showChatAlert("Please enter a question before sending.");
        return;
      }

      isSending = true;
      showChatAlert("");
      if (chatSendBtn) chatSendBtn.disabled = true;
      if (chatLoading) chatLoading.hidden = false;

      appendChatBubble("customer", text);
      chatInput.value = "";

      try {
        const resp = await fetch("/api/chat", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({
            message: text,
            conversation_id: currentConversationId,
          }),
        });

        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          showChatAlert(
            data.error || "Unable to get a response right now. Please try again."
          );
          return;
        }

        currentConversationId = data.conversation_id || currentConversationId;
        appendChatBubble("assistant", data.reply || "");
      } catch (_err) {
        showChatAlert("Network error while contacting the assistant. Please try again.");
      } finally {
        isSending = false;
        if (chatSendBtn) chatSendBtn.disabled = false;
        if (chatLoading) chatLoading.hidden = true;
        chatInput.focus();
      }
    };

    chatForm.addEventListener("submit", (event) => {
      event.preventDefault();
      sendMessage();
    });

    chatInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
      }
    });
  }
});
