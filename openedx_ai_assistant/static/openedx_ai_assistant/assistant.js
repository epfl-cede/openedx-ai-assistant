(function () {
  "use strict";

  function csrfToken() {
    var prefix = "csrftoken=";
    var cookies = document.cookie ? document.cookie.split(";") : [];
    for (var index = 0; index < cookies.length; index += 1) {
      var cookie = cookies[index].trim();
      if (cookie.indexOf(prefix) === 0) {
        return decodeURIComponent(cookie.slice(prefix.length));
      }
    }
    return "";
  }

  function initialize(root) {
    if (root.dataset.aiAssistantInitialized === "true") { return; }
    root.dataset.aiAssistantInitialized = "true";

    var conversation = root.querySelector(".ai-assistant-conversation");
    var form = root.querySelector(".ai-assistant-form");
    var question = root.querySelector("textarea");
    var send = root.querySelector(".ai-assistant-send");
    var reset = root.querySelector(".ai-assistant-new");
    var status = root.querySelector(".ai-assistant-status");
    var error = root.querySelector(".ai-assistant-error");
    var historyWarning = root.querySelector(".ai-assistant-history-warning");
    var pending = false;
    var messageCount = 0;
    var QUESTION_LIMIT = 4000;
    var HISTORY_LIMIT = 50;

    function emptyState() {
      var empty = document.createElement("p");
      empty.className = "ai-assistant-empty";
      empty.textContent = "No messages yet. Ask a question to start the conversation.";
      conversation.appendChild(empty);
    }

    function message(role, content) {
      var article = document.createElement("article");
      article.className = "ai-assistant-message " + role;
      article.setAttribute("aria-label", role === "user" ? "You" : "AI Assistant");
      var author = document.createElement("p");
      author.className = "ai-assistant-author";
      author.textContent = role === "user" ? "You" : "AI Assistant";
      var body = document.createElement("div");
      body.className = "ai-assistant-message-body";
      if (role === "user") {
        body.textContent = content;
      } else {
        window.AIAssistantMarkdown.render(body, content);
      }
      article.appendChild(author);
      article.appendChild(body);
      conversation.appendChild(article);
      messageCount += 1;
      return article;
    }

    function pruneHistory() {
      while (messageCount > HISTORY_LIMIT) {
        conversation.querySelector(".ai-assistant-message").remove();
        messageCount -= 1;
      }
    }

    function updateHistoryWarning() {
      historyWarning.hidden = messageCount < HISTORY_LIMIT - 2;
      if (historyWarning.hidden) {
        historyWarning.textContent = "";
      } else if (messageCount < HISTORY_LIMIT) {
        historyWarning.textContent = "Almost at the history limit. Once 50 messages are stored, each new exchange permanently removes the oldest exchange.";
      } else {
        historyWarning.textContent = "History limit reached. Sending another exchange will permanently remove the oldest exchange.";
      }
    }

    function replaceHistory(messages) {
      conversation.replaceChildren();
      messageCount = 0;
      messages.forEach(function (item) {
        if ((item.role === "user" || item.role === "assistant") && typeof item.content === "string") {
          message(item.role, item.content);
        }
      });
      if (!conversation.children.length) { emptyState(); }
      pruneHistory();
      updateHistoryWarning();
      conversation.scrollTop = conversation.scrollHeight;
    }

    function busy(value, text) {
      pending = value;
      send.disabled = value;
      reset.disabled = value;
      question.disabled = value;
      form.setAttribute("aria-busy", String(value));
      conversation.setAttribute("aria-busy", String(value));
      status.textContent = text || "";
    }

    function request(url, options) {
      var settings = options || {};
      settings.credentials = "same-origin";
      settings.headers = Object.assign({ "Accept": "application/json" }, settings.headers || {});
      if (settings.method === "POST") {
        settings.headers["X-CSRFToken"] = csrfToken();
      }
      return fetch(url, settings).then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          if (!response.ok) {
            throw new Error(payload.message || "The assistant is temporarily unavailable. Please try again.");
          }
          return payload;
        });
      }, function () {
        throw new Error("Unable to reach AI Assistant. Please try again.");
      });
    }

    function submit() {
      var value = question.value.trim();
      if (pending) { return; }
      if (!value) { error.textContent = "Enter a question before sending."; return; }
      if (value.length > QUESTION_LIMIT) {
        error.textContent = "Question must contain 1 to " + QUESTION_LIMIT + " characters.";
        return;
      }
      error.textContent = "";
      var empty = conversation.querySelector(".ai-assistant-empty");
      if (empty) { empty.remove(); }
      var pendingQuestion = message("user", value);
      question.value = "";
      busy(true, "AI Assistant is answering…");
      conversation.scrollTop = conversation.scrollHeight;
      request(root.dataset.askUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: value })
      }).then(function (payload) {
        message("assistant", payload.answer);
        pruneHistory();
        updateHistoryWarning();
        status.textContent = "Answer received.";
        conversation.scrollTop = conversation.scrollHeight;
      }).catch(function (failure) {
        pendingQuestion.remove();
        messageCount -= 1;
        if (!conversation.children.length) { emptyState(); }
        question.value = value;
        error.textContent = failure.message;
      }).finally(function () {
        busy(false, question.value ? "" : status.textContent);
        question.focus();
      });
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      submit();
    });
    question.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        submit();
      }
    });
    reset.addEventListener("click", function () {
      if (pending || !window.confirm("Start a new conversation? This will permanently clear your current conversation.")) {
        return;
      }
      error.textContent = "";
      busy(true, "Starting a new conversation…");
      request(root.dataset.resetUrl, { method: "POST" }).then(function () {
        replaceHistory([]);
        question.value = "";
        status.textContent = "New conversation started.";
      }).catch(function (failure) {
        error.textContent = failure.message;
      }).finally(function () {
        busy(false, status.textContent);
        question.focus();
      });
    });

    busy(true, "Loading conversation…");
    request(root.dataset.historyUrl).then(function (payload) {
      replaceHistory(Array.isArray(payload.messages) ? payload.messages : []);
    }).catch(function (failure) {
      replaceHistory([]);
      error.textContent = failure.message;
    }).finally(function () {
      busy(false, "");
    });
  }

  function initializeAll() {
    var roots = document.querySelectorAll(".ai-assistant[data-history-url][data-ask-url][data-reset-url]");
    Array.prototype.forEach.call(roots, initialize);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeAll, { once: true });
  } else {
    initializeAll();
  }
}());
