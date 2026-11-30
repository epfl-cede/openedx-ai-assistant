/**
 * AI Assistant course-tab browser client.
 *
 * This is a plain browser script (no RequireJS module, no module loader, no
 * global initialization beyond reading the page's `#ai-assistant-root`). It
 * renders the initial server-side history and the empty state against the
 * package-owned `history/` JSON endpoint. Slice 21 adds ask/loading/keyboard
 * interaction; slice 22 adds the New-conversation reset.
 *
 * Security (SPEC sections 2 and 10):
 * - user messages are rendered as plain text via `textContent` (never HTML);
 * - assistant messages are rendered through `marked` and then sanitized with
 *   DOMPurify before being inserted, so Markdown is kept but scripts,
 *   `javascript:` URLs, and event-handler attributes are neutralized.
 */
(function (window, document) {
    "use strict";

    var ROOT_ID = "ai-assistant-root";
    var MESSAGES_ID = "ai-assistant-messages";
    var STATUS_ID = "ai-assistant-status";
    var MESSAGE_CLASS = "ai-assistant-message";
    var MESSAGE_USER_CLASS = "ai-assistant-message--user";
    var MESSAGE_ASSISTANT_CLASS = "ai-assistant-message--assistant";
    var BUBBLE_CLASS = "ai-assistant-message-bubble";
    var EMPTY_CLASS = "ai-assistant-empty";
    var EMPTY_TEXT = "No messages yet. Ask a question to get started.";
    var LOADING_TEXT = "Loading conversation\u2026";

    function textNode(value) {
        return document.createTextNode(value == null ? "" : String(value));
    }

    function renderEmptyState(messagesEl) {
        var empty = document.createElement("p");
        empty.className = EMPTY_CLASS;
        empty.setAttribute("role", "status");
        empty.appendChild(textNode(EMPTY_TEXT));
        messagesEl.appendChild(empty);
    }

    function renderUserBubble(bubble, content) {
        // Plain text only: `textContent` escapes any HTML in the student text.
        bubble.textContent = content == null ? "" : String(content);
    }

    function renderAssistantBubble(bubble, content) {
        var markdown = content == null ? "" : String(content);
        var rendered;

        if (window.marked && typeof window.marked.parse === "function") {
            rendered = window.marked.parse(markdown);
        } else if (window.marked && typeof window.marked === "function") {
            rendered = window.marked(markdown);
        } else {
            rendered = "";
        }

        if (window.DOMPurify && typeof window.DOMPurify.sanitize === "function") {
            bubble.innerHTML = window.DOMPurify.sanitize(rendered);
        } else {
            // Safe fallback: never inject unsanitized HTML.
            bubble.textContent = markdown;
        }
    }

    function renderMessage(messagesEl, message) {
        var role = message && message.role;
        if (role !== "user" && role !== "assistant") {
            return;
        }

        var article = document.createElement("article");
        article.className =
            MESSAGE_CLASS +
            " " +
            (role === "user" ? MESSAGE_USER_CLASS : MESSAGE_ASSISTANT_CLASS);
        article.setAttribute("data-role", role);

        var label = document.createElement("span");
        label.className = "ai-assistant-message-label";
        label.appendChild(textNode(role === "user" ? "You" : "AI Assistant"));

        var bubble = document.createElement("div");
        bubble.className = BUBBLE_CLASS;
        if (role === "user") {
            renderUserBubble(bubble, message.content);
        } else {
            renderAssistantBubble(bubble, message.content);
        }

        article.appendChild(label);
        article.appendChild(bubble);
        messagesEl.appendChild(article);
    }

    function renderHistory(messagesEl, messages) {
        messagesEl.textContent = "";
        if (!messages || messages.length === 0) {
            renderEmptyState(messagesEl);
            return;
        }
        messages.forEach(function (message) {
            renderMessage(messagesEl, message);
        });
    }

    function mount() {
        var root = document.getElementById(ROOT_ID);
        if (!root) {
            return;
        }
        if (root.getAttribute("data-state") !== "ready") {
            return;
        }

        var messagesEl = document.getElementById(MESSAGES_ID);
        var statusEl = document.getElementById(STATUS_ID);
        if (!messagesEl) {
            return;
        }

        var courseKey = root.getAttribute("data-course-key");
        var historyUrl =
            "/courses/" +
            encodeURIComponent(courseKey) +
            "/ai_assistant/history/";

        if (statusEl) {
            statusEl.textContent = LOADING_TEXT;
        }

        window
            .fetch(historyUrl, {
                credentials: "same-origin",
                headers: { Accept: "application/json" }
            })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("history request failed");
                }
                return response.json();
            })
            .then(function (data) {
                if (statusEl) {
                    statusEl.textContent = "";
                }
                renderHistory(messagesEl, data && data.messages);
            })
            .catch(function () {
                // If the initial history cannot be loaded, still show the
                // empty state so the page stays usable (slice 21 adds the
                // ask controls and error status handling).
                if (statusEl) {
                    statusEl.textContent = "";
                }
                renderHistory(messagesEl, []);
            });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", mount);
    } else {
        mount();
    }
})(window, document);
