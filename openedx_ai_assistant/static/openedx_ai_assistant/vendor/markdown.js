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

  function inline(parent, text) {
    var token = /(\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*|`([^`]+)`|\*([^*\n]+)\*)/g;
    var cursor = 0;
    var match;
    while ((match = token.exec(text)) !== null) {
      if (match.index > cursor) {
        parent.appendChild(document.createTextNode(text.slice(cursor, match.index)));
      }
      if (match[2] !== undefined) {
        if (allowedUrl(match[3])) {
          var link = document.createElement("a");
          link.href = match[3];
          link.textContent = match[2];
          if (/^https?:/i.test(link.protocol)) {
            link.target = "_blank";
            link.rel = "noopener noreferrer";
          }
          parent.appendChild(link);
        } else {
          parent.appendChild(document.createTextNode(match[2] + " (" + match[3] + ")"));
        }
      } else if (match[4] !== undefined) {
        var strong = document.createElement("strong");
        strong.textContent = match[4];
        parent.appendChild(strong);
      } else if (match[5] !== undefined) {
        var code = document.createElement("code");
        code.textContent = match[5];
        parent.appendChild(code);
      } else {
        var emphasis = document.createElement("em");
        emphasis.textContent = match[6];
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
    if (code) {
      var unfinished = document.createElement("pre");
      unfinished.textContent = code.join("\n");
      currentContainer().appendChild(unfinished);
    }
  }

  window.AIAssistantMarkdown = Object.freeze({ render: render });
}());
