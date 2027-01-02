"""Render Minecraft text components as safely escaped HTML."""
import re
from html import escape, unescape

MC_COLORS = {
    "black": "#000000", "dark_blue": "#0000aa", "dark_green": "#00aa00", "dark_aqua": "#00aaaa",
    "dark_red": "#aa0000", "dark_purple": "#aa00aa", "gold": "#ffaa00", "gray": "#aaaaaa",
    "dark_gray": "#555555", "blue": "#5555ff", "green": "#55ff55", "aqua": "#55ffff",
    "red": "#ff5555", "light_purple": "#ff55ff", "yellow": "#ffff55", "white": "#ffffff",
}
KEYS = {
    "key.jump": "Space", "key.sneak": "Shift", "key.sprint": "Ctrl", "key.attack": "Left Click",
    "key.use": "Right Click", "key.inventory": "E", "key.drop": "Q", "key.swapOffhand": "F",
    "key.origins.primary_active": "G", "key.origins.secondary_active": "V",
}
# Legacy section-sign codes: 0-f are colours, k-o are styles, r resets.
CODES = dict(zip("0123456789abcdef", MC_COLORS.values()))
STYLES = {"k": "obfuscated", "l": "bold", "m": "strikethrough", "n": "underlined", "o": "italic"}
MAX_DEPTH = 32


def _string(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value)


def _merge(style, component):
    merged = dict(style)
    color = component.get("color")
    if isinstance(color, str):
        color = color.lower()
        if color in MC_COLORS:
            merged["color"] = MC_COLORS[color]
        elif re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color):
            merged["color"] = color
    for flag in STYLES.values():
        if flag in component:
            merged[flag] = component[flag] is True or component[flag] == "true"
    return merged


def _span(text, style):
    css = []
    if style.get("color"):
        css.append(f"color:{style['color']}")
    if style.get("bold"):
        css.append("font-weight:bold")
    if style.get("italic"):
        css.append("font-style:italic")
    lines = [line for flag, line in (("underlined", "underline"), ("strikethrough", "line-through"))
             if style.get(flag)]
    if lines:
        css.append("text-decoration:" + " ".join(lines))
    attrs = f' style="{";".join(css)}"' if css else ""
    if style.get("obfuscated"):
        attrs += ' class="mc-obfuscated" tabindex="0"'
    return f"<span{attrs}>{escape(text)}</span>"


def _write(out, text, style):
    current = style
    for i, part in enumerate(_string(text).split("\u00a7")):
        if i:
            code = part[:1].lower()
            if code in CODES:
                current = {**style, "color": CODES[code]}
            elif code in STYLES:
                current = {**current, STYLES[code]: True}
            elif code == "r":
                current = style
            part = part[1:]
        if part:
            out.append(_span(part, current))


def _translate(out, component, style, depth):
    template = _string(component.get("fallback") or component["translate"])
    args = component.get("with")
    args = args if isinstance(args, list) else []
    position, last, used = 0, 0, False
    for match in re.finditer(r"%(?:([0-9]+)\$)?s|%%", template):
        _write(out, template[last:match.start()], style)
        last = match.end()
        if match[0] == "%%":
            _write(out, "%", style)
            continue
        if match[1]:
            i = int(match[1]) - 1
        else:
            i, position = position, position + 1
        if 0 <= i < len(args):
            _walk(out, args[i], style, depth + 1)
            used = True
    _write(out, template[last:], style)
    if not used:
        for arg in args:
            _write(out, " ", style)
            _walk(out, arg, style, depth + 1)


def _plain(markup):
    return unescape(re.sub(r"<[^>]*>", "", markup))


def _wrapper(component):
    """Return (tag, attributes) for click and hover metadata, or None.

    Links are limited to http(s); commands are never run.
    """
    click = component.get("clickEvent") or component.get("click_event")
    hover = component.get("hoverEvent") or component.get("hover_event")
    tag, attrs = None, ""
    if isinstance(click, dict) and click.get("action") == "open_url":
        url = _string(click.get("url") or click.get("value"))
        if re.match(r"https?://", url, re.I):
            tag = "a"
            attrs = f' href="{escape(url)}" rel="noopener noreferrer" target="_blank"'
    if isinstance(hover, dict) and hover.get("action") == "show_text":
        box = []
        contents = hover.get("contents")
        _walk(box, hover.get("value") if contents is None else contents, {}, 0)
        title = _plain("".join(box))
        if title:
            tag = tag or "span"
            attrs += f' title="{escape(title)}" class="mc-hover" tabindex="0"'
    return (tag, attrs) if tag else None


def _walk(out, component, style, depth):
    if component is None or depth > MAX_DEPTH:
        return
    if isinstance(component, list):
        # As in game, later entries inherit the first entry's style.
        head = _merge(style, component[0]) if component and isinstance(component[0], dict) else style
        for i, item in enumerate(component):
            _walk(out, item, head if i else style, depth + 1)
        return
    if not isinstance(component, dict):
        _write(out, component, style)
        return

    own = _merge(style, component)
    wrapper = _wrapper(component)
    if wrapper:
        out.append(f"<{wrapper[0]}{wrapper[1]}>")
    if "text" in component:
        _write(out, component["text"], own)
    elif "translate" in component:
        _translate(out, component, own, depth)
    elif "keybind" in component:
        key = _string(component["keybind"])
        _write(out, KEYS.get(key, key), own)
    elif "selector" in component:
        _write(out, component["selector"], own)
    elif isinstance(component.get("score"), dict):
        score = component["score"]
        value = score.get("value")
        _write(out, f"{score.get('name')}:{score.get('objective')}" if value is None else value, own)
    extra = component.get("extra")
    if isinstance(extra, list):
        for item in extra:
            _walk(out, item, own, depth + 1)
    if wrapper:
        out.append(f"</{wrapper[0]}>")


def render(component, fallback=""):
    """HTML for a component, or the escaped fallback if it has no visible text."""
    out = []
    _walk(out, component, {}, 0)
    markup = "".join(out)
    return markup if _plain(markup) else escape(fallback)
