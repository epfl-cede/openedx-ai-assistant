"""Layout of the assistant page in Chromium: bounded, scrolling transcript,
no horizontal page overflow on small screens, and the committed screenshot
``artifacts/ai-assistant.png``.

The chat endpoints are mocked by ``LmsHttp`` (``tests/dom/conftest.py``).
"""

from pathlib import Path

from playwright.sync_api import expect

from tests.dom.conftest import answer_reply, assistant_message, user_message

SCREENSHOT = Path(__file__).resolve().parents[2] / "artifacts" / "ai-assistant.png"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def long_conversation(exchanges):
    messages = []
    for number in range(1, exchanges + 1):
        messages.append(user_message(f"Question {number}\nwith a second line"))
        messages.append(
            assistant_message(f"Answer {number}.\n\n- first point\n- second point\n- third point")
        )
    return messages


def page_height(page):
    return page.evaluate("document.documentElement.scrollHeight")


def test_long_transcript_scrolls_inside_a_bounded_box(assistant):
    page = assistant.page
    page.set_viewport_size({"width": 1280, "height": 800})
    assistant.open()
    expect(assistant.transcript).to_have_text("No messages yet. Ask your first question below.")
    empty_height = page_height(page)

    assistant.lms.history_reply = (200, {"messages": long_conversation(30)})
    page.reload()
    expect(assistant.bubbles).to_have_count(60)

    box = assistant.transcript.bounding_box()
    assert box["height"] <= 0.6 * 800 + 1
    metrics = assistant.transcript.evaluate(
        "el => ({scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight})"
    )
    assert metrics["scrollHeight"] > 2 * metrics["clientHeight"]
    # Opened at the newest message.
    assert metrics["scrollTop"] + metrics["clientHeight"] >= metrics["scrollHeight"] - 1
    expect(assistant.bubbles.last).to_be_in_viewport()
    # The page grows by at most the transcript's bound, whatever the history length.
    assert page_height(page) <= empty_height + 0.6 * 800


def test_new_answer_is_scrolled_into_view(assistant):
    page = assistant.page
    page.set_viewport_size({"width": 1280, "height": 800})
    assistant.lms.history_reply = (200, {"messages": long_conversation(30)})
    assistant.lms.ask_replies.append(answer_reply("Latest question", "Latest answer"))
    assistant.open()
    expect(assistant.bubbles).to_have_count(60)
    assistant.transcript.evaluate("el => { el.scrollTop = 0; }")

    assistant.question.fill("Latest question")
    assistant.send.click()

    expect(assistant.bubbles.last).to_have_text("Latest answer")
    metrics = assistant.transcript.evaluate(
        "el => ({scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight})"
    )
    assert metrics["scrollTop"] + metrics["clientHeight"] >= metrics["scrollHeight"] - 1


def test_small_screen_has_no_horizontal_page_overflow(assistant):
    page = assistant.page
    page.set_viewport_size({"width": 360, "height": 740})
    wide_table = "| " + " | ".join(f"column {n}" for n in range(12)) + " |\n" + "|---" * 12 + "|\n"
    wide_table += "| " + " | ".join(f"value{n}" for n in range(12)) + " |"
    assistant.lms.history_reply = (
        200,
        {
            "messages": [
                user_message("x" * 300),
                assistant_message("```\n" + "y" * 300 + "\n```"),
                user_message("https://example.com/" + "z" * 200),
                assistant_message(wide_table),
            ]
        },
    )

    assistant.open()

    expect(assistant.bubbles).to_have_count(4)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    transcript_box = assistant.transcript.bounding_box()
    for index in (0, 2):
        bubble = assistant.bubbles.nth(index)
        bubble_box = bubble.bounding_box()
        assert bubble_box["x"] + bubble_box["width"] <= transcript_box["x"] + transcript_box["width"]
        # Long words wrap inside the bubble instead of overflowing it.
        assert bubble.evaluate("el => el.scrollWidth <= el.clientWidth")
    expect(assistant.question).to_be_in_viewport()
    expect(assistant.send).to_be_visible()


def test_screenshot_of_a_conversation_is_saved(assistant):
    page = assistant.page
    page.set_viewport_size({"width": 1024, "height": 900})
    assistant.lms.history_reply = (
        200,
        {
            "messages": [
                user_message("What is the difference between a list and a tuple in Python?"),
                assistant_message(
                    "Both are **sequences**, but:\n\n"
                    "- a *list* is mutable: `items.append(4)` changes it;\n"
                    "- a *tuple* is immutable, so it can be a dictionary key.\n\n"
                    "```python\npoint = (3, 4)\nitems = [1, 2, 3]\n```"
                ),
                user_message("When should I use a tuple?"),
                assistant_message(
                    "Use a tuple for a fixed group of values, such as coordinates. "
                    "See the [Python tutorial](https://docs.python.org/3/tutorial/datastructures.html)."
                ),
            ]
        },
    )
    assistant.open()
    expect(assistant.bubbles).to_have_count(4)
    assistant.question.fill("Can a tuple contain a list?")

    SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(SCREENSHOT), full_page=True)

    assert SCREENSHOT.read_bytes()[:8] == PNG_SIGNATURE
    assert assistant.console_errors == []
