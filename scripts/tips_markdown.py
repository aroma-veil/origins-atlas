"""Small, safe Markdown subset for origin tips. All input text is HTML-escaped."""
import re
from html import escape

FENCE = re.compile(r"^\s*```")
QUOTE = re.compile(r"^\s*> ?")
ITEM = re.compile(r"^( *)([-*+]|\d{1,9}[.)])\s+(.*)$")
# Code spans and backslash escapes come first so nothing inside them is formatted.
TOKEN = re.compile(
    r"`(?P<code>[^`\n]+)`"
    r"|\\(?P<literal>[\\`*_{}>.+-])"
    r"|\{(?P<color>[a-z_]+|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\}(?P<colored>.+?)\{/\}"
    r"|\*\*(?P<bold>(?=\S).+?(?<=\S))\*\*(?!\*)"
    r"|(?<!\w)__(?P<under>(?=\S).+?(?<=\S))__(?!\w)"
    r"|\*(?P<star>(?=[^\s*]).*?(?<=[^\s*]))\*"
    r"|(?<!\w)_(?P<score>(?=[^\s_]).*?(?<=[^\s_]))_(?!\w)",
    re.S,
)


def inline(text, colors):
    out, end = [], 0
    for m in TOKEN.finditer(text):
        out.append(escape(text[end:m.start()]))
        end = m.end()
        kind = m.lastgroup
        if kind == "code":
            out.append(f"<code>{escape(m['code'])}</code>")
        elif kind == "literal":
            out.append(escape(m["literal"]))
        elif kind == "colored":
            name = m["color"]
            color = name if name.startswith("#") else colors.get(name)
            if color:
                out.append(f'<span style="color:{color}">{inline(m["colored"], colors)}</span>')
            else:  # unknown colour name: show what was typed
                out.append(escape("{%s}" % name) + inline(m["colored"], colors) + "{/}")
        else:
            tag = {"bold": "strong", "under": "u"}.get(kind, "em")
            out.append(f"<{tag}>{inline(m[kind], colors)}</{tag}>")
    out.append(escape(text[end:]))
    return "".join(out).replace("\n", "<br>")


def list_html(lines, colors):
    """Build (possibly nested) lists from item lines, using their indentation."""
    out, stack = [], []  # stack of (indent, tag)
    for line in lines:
        m = ITEM.match(line)
        if not m:  # indented continuation of the previous item
            out.append("<br>" + inline(line.strip(), colors))
            continue
        indent, marker, text = len(m[1]), m[2], m[3]
        tag = "ol" if marker[0].isdigit() else "ul"
        while stack and indent < stack[-1][0]:
            out.append(f"</li></{stack.pop()[1]}>")
        if stack and indent == stack[-1][0] and tag != stack[-1][1]:
            out.append(f"</li></{stack.pop()[1]}>")
        if stack and indent <= stack[-1][0]:
            out.append("</li>")
        else:
            start = f' start="{int(marker[:-1])}"' if tag == "ol" and int(marker[:-1]) != 1 else ""
            out.append(f"<{tag}{start}>")
            stack.append((indent, tag))
        out.append("<li>" + inline(text, colors))
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out)


def render(text, colors, depth=0):
    lines = text.replace("\r\n", "\n").expandtabs(4).split("\n")
    out, i = [], 0

    def starts_block(line):
        return FENCE.match(line) or ITEM.match(line) or (depth < 5 and QUOTE.match(line))

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif FENCE.match(line):
            i += 1
            code = []
            while i < len(lines) and not FENCE.match(lines[i]):
                code.append(lines[i])
                i += 1
            i += 1  # closing fence
            out.append("<pre><code>%s</code></pre>" % escape("\n".join(code)))
        elif depth < 5 and QUOTE.match(line):
            quoted = []
            while i < len(lines) and QUOTE.match(lines[i]):
                quoted.append(QUOTE.sub("", lines[i], count=1))
                i += 1
            out.append(f"<blockquote>{render(chr(10).join(quoted), colors, depth + 1)}</blockquote>")
        elif ITEM.match(line):
            items = []
            while i < len(lines) and lines[i].strip() and (
                    ITEM.match(lines[i]) or lines[i].startswith("  ") and not FENCE.match(lines[i])):
                items.append(lines[i])
                i += 1
            out.append(list_html(items, colors))
        else:
            paragraph = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not starts_block(lines[i]):
                paragraph.append(lines[i])
                i += 1
            out.append(f"<p>{inline(chr(10).join(paragraph), colors)}</p>")
    return "".join(out)
