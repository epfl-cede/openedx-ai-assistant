/**
 * AI Assistant course-tab browser client.
 *
 * This is a plain browser script (no RequireJS module, no module loader, no
 * global initialization beyond reading the page's `#ai-assistant-root`). It
 * renders the initial server-side history and the empty state against the
 * package-owned `history/` JSON endpoint, and it submits new questions to the
 * package-owned `ask/` JSON endpoint (slice 21). Slice 22 adds the
 * New-conversation reset.
 *
 * Security (SPEC sections 2 and 10):
 * - user messages are rendered as plain text via `textContent` (never HTML);
 * - assistant messages are rendered through `marked` and then sanitized with
 *   DOMPurify before being inserted, so Markdown is kept but scripts,
 *   `javascript:` URLs, and event-handler attributes are neutralized;
 * - the POST carries the page's ``csrftoken`` cookie as the ``X-CSRFToken``
 *   header, matching Django's ``CsrfViewMiddleware``.
 */
(function (window, document) {
    "use strict";

    var ROOT_ID = "ai-assistant-root";
    var MESSAGES_ID = "ai-assistant-messages";
    var STATUS_ID = "ai-assistant-status";
    var COMPOSER_ID = "ai-assistant-composer";
    var INPUT_ID = "ai-assistant-input";
    var SEND_ID = "ai-assistant-send";
    var NEW_ID = "ai-assistant-new";
    var RESET_DIALOG_ID = "ai-assistant-reset-dialog";
    var RESET_CONFIRM_ID = "ai-assistant-reset-confirm";
    var RESET_CANCEL_ID = "ai-assistant-reset-cancel";
    var MESSAGE_CLASS = "ai-assistant-message";
    var MESSAGE_USER_CLASS = "ai-assistant-message--user";
    var MESSAGE_ASSISTANT_CLASS = "ai-assistant-message--assistant";
    var BUBBLE_CLASS = "ai-assistant-message-bubble";
    var EMPTY_CLASS = "ai-assistant-empty";
    var EMPTY_TEXT = "No messages yet. Ask a question to get started.";
    var LOADING_TEXT = "Loading conversation\u2026";
    var SENDING_TEXT = "Sending\u2026";
    var SEND_ERROR_TEXT =
        "The AI assistant is temporarily unavailable. Please try again later.";
    var RESETTING_TEXT = "Starting a new conversation\u2026";

    function textNode(value) {
        return document.createTextNode(value == null ? "" : String(value));
    }

    function getCookie(name) {
        var prefix = name + "=";
        var cookies = document.cookie ? document.cookie.split(";") : [];
        for (var i = 0; i < cookies.length; i += 1) {
            var cookie = cookies[i].replace(/^\s+/, "");
            if (cookie.indexOf(prefix) === 0) {
                return cookie.substring(prefix.length);
            }
        }
        return "";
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

    function removeEmptyState(messagesEl) {
        var empty = messagesEl.querySelector("." + EMPTY_CLASS);
        if (empty) {
            empty.remove();
        }
    }

    function appendMessage(messagesEl, role, content) {
        removeEmptyState(messagesEl);
        renderMessage(messagesEl, { role: role, content: content });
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
        var composerEl = document.getElementById(COMPOSER_ID);
        var inputEl = document.getElementById(INPUT_ID);
        var sendEl = document.getElementById(SEND_ID);
        var newEl = document.getElementById(NEW_ID);
        var resetDialogEl = document.getElementById(RESET_DIALOG_ID);
        var resetConfirmEl = document.getElementById(RESET_CONFIRM_ID);
        var resetCancelEl = document.getElementById(RESET_CANCEL_ID);
        if (!messagesEl) {
            return;
        }

        var courseKey = root.getAttribute("data-course-key");
        var askUrl =
            "/courses/" +
            encodeURIComponent(courseKey) +
            "/ai_assistant/ask/";
        var historyUrl =
            "/courses/" +
            encodeURIComponent(courseKey) +
            "/ai_assistant/history/";
        var resetUrl =
            "/courses/" +
            encodeURIComponent(courseKey) +
            "/ai_assistant/reset/";

        var inFlight = false;

        function setControlsDisabled(disabled) {
            if (inputEl) {
                inputEl.disabled = disabled;
            }
            if (sendEl) {
                sendEl.disabled = disabled;
            }
            if (newEl) {
                newEl.disabled = disabled;
            }
            if (root) {
                if (disabled) {
                    root.setAttribute("aria-busy", "true");
                } else {
                    root.removeAttribute("aria-busy");
                }
            }
        }

        function showResetConfirm() {
            if (resetDialogEl) {
                resetDialogEl.hidden = false;
            }
        }

        function hideResetConfirm() {
            if (resetDialogEl) {
                resetDialogEl.hidden = true;
            }
        }

        function submitReset() {
            if (inFlight) {
                return;
            }

            inFlight = true;
            setControlsDisabled(true);
            hideResetConfirm();
            if (statusEl) {
                statusEl.textContent = RESETTING_TEXT;
            }

            var csrfToken = getCookie("csrftoken");
            window
                .fetch(resetUrl, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        Accept: "application/json",
                        "Content-Type": "application/json",
                        "X-CSRFToken": csrfToken
                    },
                    body: JSON.stringify({})
                })
                .then(function (response) {
                    return response
                        .json()
                        .catch(function () {
                            return {};
                        })
                        .then(function (data) {
                            if (!response.ok) {
                                var error = data && data.error;
                                throw new Error(error || SEND_ERROR_TEXT);
                            }
                            return data;
                        });
                })
                .then(function () {
                    renderHistory(messagesEl, []);
                    if (inputEl) {
                        inputEl.value = "";
                    }
                    if (statusEl) {
                        statusEl.textContent = "";
                    }
                })
                .catch(function (error) {
                    var message =
                        error && error.message ? error.message : SEND_ERROR_TEXT;
                    if (statusEl) {
                        statusEl.textContent = message;
                    }
                })
                .then(function () {
                    inFlight = false;
                    setControlsDisabled(false);
                });
        }

        function submitQuestion() {
            if (inFlight || !inputEl) {
                return;
            }
            var question = inputEl.value;
            if (!question || question.trim() === "") {
                return;
            }

            inFlight = true;
            setControlsDisabled(true);
            if (statusEl) {
                statusEl.textContent = SENDING_TEXT;
            }

            var csrfToken = getCookie("csrftoken");
            window
                .fetch(askUrl, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        Accept: "application/json",
                        "Content-Type": "application/json",
                        "X-CSRFToken": csrfToken
                    },
                    body: JSON.stringify({ question: question })
                })
                .then(function (response) {
                    return response
                        .json()
                        .catch(function () {
                            return {};
                        })
                        .then(function (data) {
                            if (!response.ok) {
                                var error = data && data.error;
                                throw new Error(error || SEND_ERROR_TEXT);
                            }
                            return data;
                        });
                })
                .then(function (data) {
                    appendMessage(messagesEl, "user", question);
                    appendMessage(
                        messagesEl,
                        "assistant",
                        data && data.answer
                    );
                    inputEl.value = "";
                    if (statusEl) {
                        statusEl.textContent = "";
                    }
                })
                .catch(function (error) {
                    var message =
                        error && error.message ? error.message : SEND_ERROR_TEXT;
                    if (statusEl) {
                        statusEl.textContent = message;
                    }
                    inputEl.value = question;
                })
                .then(function () {
                    inFlight = false;
                    setControlsDisabled(false);
                });
        }

        if (newEl) {
            newEl.addEventListener("click", showResetConfirm);
        }

        if (resetCancelEl) {
            resetCancelEl.addEventListener("click", hideResetConfirm);
        }

        if (resetConfirmEl) {
            resetConfirmEl.addEventListener("click", submitReset);
        }

        if (composerEl) {
            composerEl.addEventListener("submit", function (event) {
                event.preventDefault();
                submitQuestion();
            });
        }

        if (inputEl) {
            inputEl.addEventListener("keydown", function (event) {
                if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.isComposing
                ) {
                    event.preventDefault();
                    submitQuestion();
                }
            });
        }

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
                // empty state so the page stays usable.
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
