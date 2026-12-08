/* Small package-owned Markdown renderer: DOM nodes only, no HTML parsing. */
(function () {
  "use strict";

  function allowedUrl(value) {
    try {
      var parsed = new URL(value, window.location.origin + "/");
      return parsed.protocol === "http:" || parsed.protocol === "https:" || parsed.protocol === "mailto:";
    } catch (error) {
      return false;
    }
  }

  function math(parent, source, displayMode) {
    var element = document.createElement("span");
    try {
      if (!window.katex || typeof window.katex.render !== "function") {
        throw new Error("Math renderer unavailable");
      }
      window.katex.render(source, element, {
        displayMode: displayMode,
        throwOnError: false,
        trust: false,
        maxExpand: 100
      });
    } catch (error) {
      var delimiter = displayMode ? "$$" : "$";
      element.replaceChildren();
      element.textContent = delimiter + source + delimiter;
    }
    parent.appendChild(element);
  }

  function inline(parent, text) {
    var token = /(\$\$([^$\n]+)\$\$|\$([^\s$](?:[^$\n]*[^\s$])?)\$(?!\d)|\\\(([^\n]+?)\\\))|\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*|`([^`]+)`|\*([^*\n]+)\*/g;
    var cursor = 0;
    var match;
    while ((match = token.exec(text)) !== null) {
      if (match.index > cursor) {
        parent.appendChild(document.createTextNode(text.slice(cursor, match.index)));
      }
      if (match[1] !== undefined) {
        math(
          parent,
          match[2] !== undefined ? match[2] : match[3] !== undefined ? match[3] : match[4],
          match[2] !== undefined
        );
      } else if (match[5] !== undefined) {
        if (allowedUrl(match[6])) {
          var link = document.createElement("a");
          link.href = match[6];
          link.textContent = match[5];
          if (/^https?:/i.test(link.protocol)) {
            link.target = "_blank";
            link.rel = "noopener noreferrer";
          }
          parent.appendChild(link);
        } else {
          parent.appendChild(document.createTextNode(match[5] + " (" + match[6] + ")"));
        }
      } else if (match[7] !== undefined) {
        var strong = document.createElement("strong");
        strong.textContent = match[7];
        parent.appendChild(strong);
      } else if (match[8] !== undefined) {
        var code = document.createElement("code");
        code.textContent = match[8];
        parent.appendChild(code);
      } else {
        var emphasis = document.createElement("em");
        emphasis.textContent = match[9];
        parent.appendChild(emphasis);
      }
      cursor = token.lastIndex;
    }
    parent.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function render(container, markdown) {
    container.replaceChildren();
    var lines = String(markdown).replace(/\r\n?/g, "\n").split("\n");
    var paragraph = [];
    var list = null;
    var code = null;
    var displayMath = null;
    var displayMathEnd = null;
    var containers = [container];

    function currentContainer() {
      return containers[containers.length - 1];
    }

    function flushParagraph() {
      if (!paragraph.length) { return; }
      var element = document.createElement("p");
      paragraph.forEach(function (line, index) {
        if (index) { element.appendChild(document.createElement("br")); }
        inline(element, line);
      });
      currentContainer().appendChild(element);
      paragraph = [];
    }

    function closeList() {
      list = null;
    }

    lines.forEach(function (line) {
      if (code) {
        if (/^```/.test(line)) {
          var pre = document.createElement("pre");
          var codeElement = document.createElement("code");
          codeElement.textContent = code.join("\n");
          pre.appendChild(codeElement);
          currentContainer().appendChild(pre);
          code = null;
        } else {
          code.push(line);
        }
        return;
      }
      if (/^```/.test(line)) {
        flushParagraph();
        closeList();
        code = [];
        return;
      }
      if (displayMath) {
        var displayEnd = displayMathEnd === "\\]"
          ? /^(.*?)\\\]\s*$/.exec(line)
          : /^(.*?)\$\$\s*$/.exec(line);
        if (displayEnd) {
          displayMath.push(displayEnd[1]);
          math(currentContainer(), displayMath.join("\n").trim(), true);
          displayMath = null;
        } else {
          displayMath.push(line);
        }
        return;
      }
      var singleLineDisplay = /^\s*(?:\$\$(.+?)\$\$|\\\[(.+?)\\\])\s*$/.exec(line);
      if (singleLineDisplay) {
        flushParagraph();
        closeList();
        math(
          currentContainer(),
          singleLineDisplay[1] !== undefined ? singleLineDisplay[1] : singleLineDisplay[2],
          true
        );
        return;
      }
      var displayStart = /^\s*\$\$(.*)$/.exec(line);
      var bracketDisplayStart = /^\s*\\\[(.*)$/.exec(line);
      if (displayStart || bracketDisplayStart) {
        flushParagraph();
        closeList();
        displayMathEnd = displayStart ? "$$" : "\\]";
        displayMath = [(displayStart || bracketDisplayStart)[1]];
        return;
      }
      if (/^\s*$/.test(line)) {
        flushParagraph();
        closeList();
        return;
      }
      if (/^\s*<details>\s*$/i.test(line)) {
        flushParagraph();
        closeList();
        var detailsElement = document.createElement("details");
        currentContainer().appendChild(detailsElement);
        containers.push(detailsElement);
        return;
      }
      var summary = /^\s*<summary>(.*)<\/summary>\s*$/i.exec(line);
      if (summary && containers.length > 1) {
        flushParagraph();
        closeList();
        var summaryElement = document.createElement("summary");
        inline(summaryElement, summary[1]);
        currentContainer().appendChild(summaryElement);
        return;
      }
      if (/^\s*<\/details>\s*$/i.test(line) && containers.length > 1) {
        flushParagraph();
        closeList();
        containers.pop();
        return;
      }
      var heading = /^(#{1,3})\s+(.+)$/.exec(line);
      if (heading) {
        flushParagraph();
        closeList();
        var headingElement = document.createElement("h" + (heading[1].length + 2));
        inline(headingElement, heading[2]);
        currentContainer().appendChild(headingElement);
        return;
      }
      var item = /^\s*[-*]\s+(.+)$/.exec(line);
      if (item) {
        flushParagraph();
        if (!list || list.tagName !== "UL") {
          list = document.createElement("ul");
          currentContainer().appendChild(list);
        }
        var listItem = document.createElement("li");
        inline(listItem, item[1]);
        list.appendChild(listItem);
        return;
      }
      list = null;
      paragraph.push(line);
    });
    flushParagraph();
    if (displayMath) {
      var unfinishedMath = document.createElement("pre");
      unfinishedMath.textContent = (displayMathEnd === "\\]" ? "\\[\n" : "$$\n") + displayMath.join("\n");
      currentContainer().appendChild(unfinishedMath);
    }
    if (code) {
      var unfinished = document.createElement("pre");
      unfinished.textContent = code.join("\n");
      currentContainer().appendChild(unfinished);
    }
  }

  window.AIAssistantMarkdown = Object.freeze({ render: render });
}());
