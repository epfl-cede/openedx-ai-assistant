# Streamdown fit for `openedx-ai-assistant`

## Short answer

Streamdown can render a real or simulated incremental AI response, but **not as a drop-in replacement for this repo's current JavaScript renderer**. Its main API is a React component; it supplies no model/network streaming transport. Using it here would mean adding React, ReactDOM, Node/build tooling, and Tailwind-oriented styling, then mounting a React island and feeding it a growing string. For the current non-streaming, completed-JSON-response UI, that cost is not justified.

Upstream checked at Vercel commit [`167e32f`](https://github.com/vercel/streamdown/tree/167e32f5a4fd9b23853b6834fb371e8d0e0aa826) (`streamdown` 2.8.1, `@streamdown/math` 1.0.4, `remend` 1.5.1).

## Current implementation

- `openedx_ai_assistant/static/openedx_ai_assistant/assistant.js:110-152` makes one `fetch` POST, parses JSON, and calls `message("assistant", payload.answer)` only after the full response arrives. `openedx_ai_assistant/views.py:66-85` returns one `JsonResponse`, and `providers.py:102-119` makes a non-streaming OpenAI chat-completion call. There is no incremental transport to connect to a renderer today.
- `vendor/markdown.js` is a small browser-global, DOM-node-only renderer: assistant input is not parsed as general HTML; learner text uses `textContent`; only HTTP(S) and `mailto:` links are accepted. It covers a limited Markdown subset plus special-cased `<details>`/`<summary>`.
- Math is vendored KaTeX **0.16.22**, with `trust: false`, `throwOnError: false`, and `maxExpand: 100`. Supported delimiters are inline `$...$` and `\(...\)`, and display `$$...$$` and `\[...\]`. Browser tests also require MathML, literal math in code, safe HTML/URL handling, and collapsible details (`tests/browser/test_assistant.py:355-479`).
- Assets are loaded directly as ordinary JS/CSS by `openedx_ai_assistant/fragments.py:31-47`; the repo has no npm manifest or frontend bundler.

## Framework and API requirements

- Official requirements are Node.js >=18, React (docs say >=19.1.1, compatible with React 18+), and Tailwind CSS for styling. The package declares `react` and `react-dom` peers `^18.0.0 || ^19.0.0`. Sources: [Getting Started](https://streamdown.ai/docs/getting-started), [package.json](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/packages/streamdown/package.json).
- Usage is `<Streamdown>{markdownString}</Streamdown>`; JSX is optional in principle, but React is not. The published entry point is ESM (`dist/index.js`) with `streamdown/styles.css`, not a standalone browser-global/UMD renderer. Sources: [Usage](https://streamdown.ai/docs/usage), [package exports](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/packages/streamdown/package.json).
- Tailwind must scan Streamdown's distributed JS (v4 `@source` or v3 `content`), design-token CSS variables may be needed, and animation requires `streamdown/styles.css`. Sources: [Getting Started](https://streamdown.ai/docs/getting-started), [official README](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/README.md).

## Streaming: renderer, not transport

Streamdown has **no AI response networking API**. The application (or something such as Vercel AI SDK's `useChat`) receives chunks and repeatedly supplies the accumulated Markdown as `children`. Streamdown then parses/renders that string. Its AI example obtains messages from `useChat`; it does not fetch a model response itself ([Usage — With AI Streaming](https://streamdown.ai/docs/usage#with-ai-streaming)).

Consequently, this repo could:

1. implement real server/provider streaming and pass each accumulated prefix to Streamdown; or
2. keep the current JSON endpoint and reveal the already-complete answer in timer-driven slices.

Option 2 is only cosmetic simulated streaming and does not improve time to first token. Neither option requires Streamdown specifically; the existing renderer could also be called with growing prefixes, although its full DOM replacement/KaTeX rerendering would need performance and accessibility testing.

Relevant controls:

- `mode="streaming"` is the default; `mode="static"` bypasses block parsing and incomplete-Markdown handling ([Usage — Static Mode](https://streamdown.ai/docs/usage#static-mode)).
- `parseIncompleteMarkdown` enables the integrated `remend` preprocessor by default; `remend={{...}}` selectively controls links, images, bold/italic, inline code, strikethrough, block KaTeX, HTML tags, and custom handlers. Remend completes unterminated syntax for rendering and updates it when the real closing syntax arrives ([Configuration](https://streamdown.ai/docs/configuration), [Unterminated Block Parsing](https://streamdown.ai/docs/termination)).
- `animated` (boolean or options) animates newly mounted words or characters; `isAnimating` marks the active stream. Options cover `fadeIn`/`blurIn`/`slideUp`, custom keyframes, duration, easing, and `sep: "word" | "char"`; import `streamdown/styles.css`. `caret="block" | "circle"` is a separate streaming indicator ([Animation](https://streamdown.ai/docs/animation), [Configuration](https://streamdown.ai/docs/configuration)).
- Block-level memoization targets efficient repeated updates, but does not remove the React requirement ([Memoization](https://streamdown.ai/docs/memoization)).

## Math support and migration impact

Math is optional, not part of core parsing/rendering: install `@streamdown/math`, pass `plugins={{ math }}`, and include KaTeX CSS and its fonts. It uses KaTeX and emits MathML for accessibility ([Math plugin](https://streamdown.ai/docs/plugins/math)).

It is **not syntax- or asset-compatible without migration**:

- Default inline math is `$$...$$`, not this repo's `$...$`; `createMathPlugin({ singleDollarTextMath: true })` opts into single-dollar inline math. Display math uses `$$` delimiters on separate lines. The documented syntax does not cover the repo's `\(...\)` and `\[...\]` forms, so preserving them needs conversion/custom handling and regression tests ([Math — Syntax/Configuration](https://streamdown.ai/docs/plugins/math#syntax)).
- Current docs require KaTeX >=0.19 for the plugin and a stylesheet from KaTeX >=0.18. The repo's 0.16.22 JS/CSS/fonts therefore cannot simply be reused; packaging and licenses/assets would need updating ([Math — KaTeX version](https://streamdown.ai/docs/plugins/math#katex-version)).
- Incomplete **block** `$$` math can be closed by remend. Standalone remend additionally documents opt-in `inlineKatex` for `$...$`, defaulting off to avoid currency ambiguity ([remend README](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/packages/remend/README.md)).

## Security implications for this repo

Streamdown is safer than naïve `innerHTML`, but its defaults are broader than this package's deliberately narrow renderer:

- Defaults include `rehype-raw`, `rehype-sanitize`, and `rehype-harden`. Sanitization strips dangerous HTML; hardening controls URLs. However, official defaults allow all image and link prefixes, all hardening protocols, and data images. The docs specifically warn that AI/prompt-injected remote images can make immediate browser requests and leak data in URLs ([Security](https://streamdown.ai/docs/security), [Configuration — default plugins](https://streamdown.ai/docs/configuration#plugin-props)).
- An adoption here should explicitly preserve the current HTTP(S)/`mailto:` policy, disallow or tightly allowlist images, set `allowDataImages: false`, and retain sanitization. Overriding `rehypePlugins` replaces rather than merges the defaults, so `defaultRehypePlugins.sanitize` must be retained; custom `allowedTags` also require manual sanitization configuration when replacing those plugins ([Security — Restricting Protocols/Custom HTML Tags](https://streamdown.ai/docs/security)).
- Omitting `rehype-raw` escapes raw HTML, which aligns more closely with the current renderer but would also stop sanitized raw `<details>`/`<summary>` from working. Keeping those existing affordances while excluding unsafe HTML needs explicit sanitized-HTML tests ([Security — HTML Content](https://streamdown.ai/docs/security#html-content)).
- Link confirmation is enabled by default and is complementary UX, not a replacement for render-time URL/image hardening ([Link Safety](https://streamdown.ai/docs/link-safety)).
- Existing browser security/math/details tests and CSP/asset behavior in the Open edX fragment should be treated as migration acceptance tests, not assumed equivalent.

## Without React: the useful narrower option

The core `<Streamdown>` component is **not a sensible adoption without React**. `createElement` alone would not change that; a mounted React root/runtime and a practical ESM bundling/static-asset strategy are still required.

The official `remend` package is different: it is a standalone, zero-runtime-dependency string preprocessor, has no React peer dependency, and can be used before any Markdown renderer. It could help the existing renderer handle incomplete bold/italic/code/links and block math during future real streaming. It supplies **no Markdown rendering, KaTeX, sanitization, transport, or reveal animation**, and adding it still introduces an ESM dependency/build/vendoring decision ([remend package](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/packages/remend/package.json), [remend README](https://github.com/vercel/streamdown/blob/167e32f5a4fd9b23853b6834fb371e8d0e0aa826/packages/remend/README.md), [standalone usage](https://streamdown.ai/docs/termination#using-remend-standalone)).

## Recommendation

**Do not adopt Streamdown in this repo now.** The current endpoint returns complete answers, and introducing React plus Tailwind/build assets solely to simulate streaming or replace a small, tested, security-conscious renderer is disproportionate. Keep the current renderer for completed responses. If only a visual demo is needed, incrementally reveal the completed string with existing JavaScript rather than adding Streamdown. If real streaming becomes a product requirement, first design the server/provider transport and accessibility behavior, then evaluate standalone `remend` as a small aid to the existing renderer; choose full Streamdown only if a broader move to React is independently justified. Any future full migration must budget for hardened URL/image configuration, KaTeX and delimiter migration, static packaging/CSP, and the existing browser regression suite.
