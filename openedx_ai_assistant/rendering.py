"""Assistant Markdown -> sanitized HTML (server side; the browser inserts only this HTML).

``markdown`` renders the model's text (raw HTML in it passes through), then
``nh3`` keeps only an explicit allowlist: text formatting, lists, code,
quotes, headings, tables and links. Links keep only ``http``/``https``/
``mailto`` URLs (and relative ones) and get ``rel="noopener noreferrer
nofollow"``. Images are not allowed: a model-chosen image URL is fetched
without a click and could carry conversation data to a third party.
No Django or edx-platform import (usable from non-Django code and tests).
"""

import markdown
import nh3

MARKDOWN_EXTENSIONS = ["fenced_code", "tables"]

ALLOWED_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "del",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
}
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    "ol": {"start"},
    "td": {"align"},
    "th": {"align"},
}
ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}
LINK_REL = "noopener noreferrer nofollow"


def render_markdown(text):
    """The sanitized HTML for the assistant Markdown ``text``."""
    rendered = markdown.markdown(text, extensions=MARKDOWN_EXTENSIONS)
    return nh3.clean(
        rendered,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel=LINK_REL,
    )
