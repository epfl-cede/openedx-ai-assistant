/* Behaviour of the AI Assistant course tab page (templates/openedx_ai_assistant/assistant.html).
 *
 * Plain ES5 + fetch in an IIFE: no globals, no AMD `define`, no jQuery or
 * RequireJS dependency (legacy LMS pages load RequireJS before this file).
 * The server is the source of truth for the conversation: assistant messages
 * are inserted only as the server's sanitized `html`; learner text is always
 * inserted as text.
 */
(function () {
    'use strict';

    // Server-side moderation (30 s) + completion (30 s) + margin, so the server's
    // own timeout error is what the learner normally sees.
    var REQUEST_TIMEOUT_MS = 75000;

    var TEXT = {
        empty: 'No messages yet. Ask your first question below.',
        thinking: 'Thinking\u2026',
        blankQuestion: 'Please enter a question.',
        askFailed: 'Error sending question to server. Please try again.',
        timedOut: 'The request timed out and was cancelled. Please try again.',
        historyFailed: 'Could not load the conversation history. Please reload the page.',
        resetting: 'Starting a new conversation\u2026',
        resetFailed: 'Could not start a new conversation. Please try again.'
    };

    var MESSAGE_CLASS = 'openedx-ai-assistant__message';

    // A failed request; `message` is a learner-safe server message or null.
    function RequestFailed(message) {
        this.message = message;
    }

    function serverErrorMessage(data) {
        if (data && data.error && typeof data.error.message === 'string') {
            return data.error.message;
        }
        return null;
    }

    // Resolves with the JSON body of a 2xx response; rejects with RequestFailed.
    function requestJson(url, method, headers, body) {
        var controller = typeof AbortController === 'function' ? new AbortController() : null;
        var timedOut = false;
        var timer = setTimeout(function () {
            timedOut = true;
            if (controller) {
                controller.abort();
            }
        }, REQUEST_TIMEOUT_MS);
        var init = {method: method, credentials: 'same-origin', headers: headers, body: body};
        if (controller) {
            init.signal = controller.signal;
        }
        return fetch(url, init).then(function (response) {
            return response.json().then(null, function () {
                return null;
            }).then(function (data) {
                if (response.ok && data) {
                    return data;
                }
                throw new RequestFailed(serverErrorMessage(data));
            });
        }).then(function (data) {
            clearTimeout(timer);
            return data;
        }, function (error) {
            clearTimeout(timer);
            if (timedOut) {
                throw new RequestFailed(TEXT.timedOut);
            }
            throw error instanceof RequestFailed ? error : new RequestFailed(null);
        });
    }

    function removeNode(node) {
        if (node && node.parentNode) {
            node.parentNode.removeChild(node);
        }
    }

    function initAssistant(root) {
        var historyUrl = root.getAttribute('data-history-url');
        var askUrl = root.getAttribute('data-ask-url');
        var resetUrl = root.getAttribute('data-reset-url');
        var csrfToken = root.getAttribute('data-csrf-token');
        var newConversation = root.querySelector('.openedx-ai-assistant__new');
        var confirmBar = root.querySelector('.openedx-ai-assistant__confirm');
        var confirmReset = root.querySelector('.openedx-ai-assistant__confirm-reset');
        var cancelReset = root.querySelector('.openedx-ai-assistant__cancel-reset');
        var transcript = root.querySelector('.openedx-ai-assistant__messages');
        var form = root.querySelector('.openedx-ai-assistant__form');
        var question = root.querySelector('.openedx-ai-assistant__question');
        var send = root.querySelector('.openedx-ai-assistant__send');
        var status = root.querySelector('.openedx-ai-assistant__status');
        var error = root.querySelector('.openedx-ai-assistant__error');
        // True while a history, ask or reset request is in flight: one request at a time.
        var busy = false;

        function setBusy(value) {
            busy = value;
            transcript.setAttribute('aria-busy', value ? 'true' : 'false');
            updateControls();
        }

        function updateControls() {
            send.disabled = busy || !question.value.trim();
            // 'New conversation' is only offered once a conversation exists.
            newConversation.disabled = busy || !hasMessages();
            confirmReset.disabled = busy;
        }

        // The confirmation replaces the 'New conversation' button while it is shown.
        function showConfirm(show) {
            confirmBar.hidden = !show;
            newConversation.hidden = show;
        }

        function showError(message) {
            error.textContent = message;
        }

        function scrollToEnd() {
            transcript.scrollTop = transcript.scrollHeight;
        }

        function appendBubble(modifier) {
            var bubble = document.createElement('div');
            bubble.className = MESSAGE_CLASS + ' ' + MESSAGE_CLASS + '--' + modifier;
            transcript.appendChild(bubble);
            scrollToEnd();
            return bubble;
        }

        function appendMessage(message) {
            var role = message.role === 'assistant' ? 'assistant' : 'user';
            var bubble = appendBubble(role);
            if (role === 'assistant' && typeof message.html === 'string') {
                bubble.innerHTML = message.html; // sanitized by the server
            } else {
                bubble.textContent = message.content;
            }
            scrollToEnd();
            return bubble;
        }

        function showEmptyState() {
            appendBubble('empty').textContent = TEXT.empty;
        }

        function removeEmptyState() {
            removeNode(transcript.querySelector('.' + MESSAGE_CLASS + '--empty'));
        }

        function hasMessages() {
            return transcript.querySelector(
                '.' + MESSAGE_CLASS + '--user, .' + MESSAGE_CLASS + '--assistant'
            ) !== null;
        }

        function loadHistory() {
            setBusy(true);
            requestJson(historyUrl, 'GET', {Accept: 'application/json'}).then(function (data) {
                var messages = data.messages || [];
                transcript.textContent = '';
                for (var i = 0; i < messages.length; i++) {
                    appendMessage(messages[i]);
                }
                if (!messages.length) {
                    showEmptyState();
                }
            }, function (failure) {
                showError(failure.message || TEXT.historyFailed);
            }).then(function () {
                setBusy(false);
            });
        }

        function ask() {
            if (busy) {
                return;
            }
            var text = question.value;
            if (!text.trim()) {
                showError(TEXT.blankQuestion);
                return;
            }
            setBusy(true);
            // The question belongs to the current conversation: a pending
            // 'Start new conversation' would delete it.
            showConfirm(false);
            showError('');
            status.textContent = TEXT.thinking;
            removeEmptyState();
            var questionBubble = appendMessage({role: 'user', content: text});
            var loading = appendBubble('loading');
            loading.setAttribute('aria-hidden', 'true');
            loading.textContent = TEXT.thinking;
            question.value = '';

            requestJson(askUrl, 'POST', {
                'Accept': 'application/json',
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            }, JSON.stringify({question: text})).then(function (data) {
                if (!data.answer || typeof data.answer.html !== 'string') {
                    throw new RequestFailed(null);
                }
                removeNode(loading);
                appendMessage(data.answer);
            }).then(null, function (failure) {
                // Nothing was stored: drop the unsent question and give it back.
                removeNode(loading);
                removeNode(questionBubble);
                if (!hasMessages()) {
                    showEmptyState();
                }
                showError((failure instanceof RequestFailed && failure.message) || TEXT.askFailed);
                question.value = text;
            }).then(function () {
                status.textContent = '';
                setBusy(false);
                question.focus();
            });
        }

        function resetConversation() {
            if (busy) {
                return;
            }
            setBusy(true);
            showError('');
            status.textContent = TEXT.resetting;
            var reset = false;
            requestJson(resetUrl, 'POST', {
                'Accept': 'application/json',
                'X-CSRFToken': csrfToken
            }).then(function () {
                reset = true;
                showConfirm(false);
                transcript.textContent = '';
                showEmptyState();
            }, function (failure) {
                // The server kept the conversation: so does the transcript.
                showError(failure.message || TEXT.resetFailed);
            }).then(function () {
                status.textContent = '';
                setBusy(false);
                (reset ? question : confirmReset).focus();
            });
        }

        newConversation.addEventListener('click', function () {
            showConfirm(true);
            cancelReset.focus();
        });
        cancelReset.addEventListener('click', function () {
            showConfirm(false);
            newConversation.focus();
        });
        confirmReset.addEventListener('click', resetConversation);
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            ask();
        });
        question.addEventListener('keydown', function (event) {
            // Enter sends; Shift+Enter (and Enter while composing text) inserts a newline.
            if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
                event.preventDefault();
                ask();
            }
        });
        question.addEventListener('input', updateControls);

        loadHistory();
    }

    function initAll() {
        var roots = document.querySelectorAll('.openedx-ai-assistant[data-history-url]');
        for (var i = 0; i < roots.length; i++) {
            initAssistant(roots[i]);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initAll);
    } else {
        initAll();
    }
}());
