// Minecraft text component renderer. All strings become DOM text nodes.
(function () {
  "use strict";

  const COLORS = {
    black: "#000000", dark_blue: "#0000aa", dark_green: "#00aa00", dark_aqua: "#00aaaa",
    dark_red: "#aa0000", dark_purple: "#aa00aa", gold: "#ffaa00", gray: "#aaaaaa",
    dark_gray: "#555555", blue: "#5555ff", green: "#55ff55", aqua: "#55ffff",
    red: "#ff5555", light_purple: "#ff55ff", yellow: "#ffff55", white: "#ffffff"
  };
  const KEYS = {
    "key.jump": "Space", "key.sneak": "Shift", "key.sprint": "Ctrl", "key.attack": "Left Click",
    "key.use": "Right Click", "key.inventory": "E", "key.drop": "Q", "key.swapOffhand": "F",
    "key.origins.primary_active": "G", "key.origins.secondary_active": "V"
  };
  // Legacy section-sign codes: 0-f are colours, k-o are styles, r resets.
  const CODES = Object.fromEntries(Object.keys(COLORS).map((name, i) => [i.toString(16), name]));
  const STYLES = { k: "obfuscated", l: "bold", m: "strikethrough", n: "underlined", o: "italic" };
  const FLAGS = Object.values(STYLES);
  const MAX_DEPTH = 32;

  function safeColor(value) {
    if (typeof value !== "string") return null;
    const v = value.toLowerCase();
    if (Object.prototype.hasOwnProperty.call(COLORS, v)) return COLORS[v];
    return /^#([0-9a-f]{3}|[0-9a-f]{6})$/.test(v) ? v : null;
  }

  function span(text, style) {
    const el = document.createElement("span");
    el.textContent = text;
    if (style.color) el.style.color = style.color;
    if (style.bold) el.style.fontWeight = "bold";
    if (style.italic) el.style.fontStyle = "italic";
    const lines = [style.underlined && "underline", style.strikethrough && "line-through"].filter(Boolean);
    if (lines.length) el.style.textDecoration = lines.join(" ");
    if (style.obfuscated) { el.className = "mc-obfuscated"; el.tabIndex = 0; }
    return el;
  }

  function writeText(parent, text, style) {
    const parts = String(text).split("\u00a7");
    let current = style;
    parts.forEach((part, i) => {
      if (i > 0) {
        const code = part.charAt(0).toLowerCase();
        if (code in CODES) current = { ...style, color: COLORS[CODES[code]] };
        else if (code in STYLES) current = { ...current, [STYLES[code]]: true };
        else if (code === "r") current = style;
        part = part.slice(1);
      }
      if (part) parent.appendChild(span(part, current));
    });
  }

  function translate(parent, c, style, depth) {
    const template = String(c.fallback || c.translate);
    const args = Array.isArray(c.with) ? c.with : [];
    let next = 0, last = 0, used = false;
    for (const match of template.matchAll(/%(?:(\d+)\$)?s|%%/g)) {
      writeText(parent, template.slice(last, match.index), style);
      last = match.index + match[0].length;
      if (match[0] === "%%") { writeText(parent, "%", style); continue; }
      const i = match[1] ? Number(match[1]) - 1 : next++;
      if (i >= 0 && i < args.length) { walk(parent, args[i], style, depth + 1); used = true; }
    }
    writeText(parent, template.slice(last), style);
    if (!used) args.forEach(arg => { writeText(parent, " ", style); walk(parent, arg, style, depth + 1); });
  }

  // Click and hover metadata: links are limited to http(s); commands are never run.
  function interactive(c) {
    const click = c.clickEvent || c.click_event;
    const hover = c.hoverEvent || c.hover_event;
    let el = null;
    if (click && click.action === "open_url") {
      const url = String(click.url || click.value || "");
      if (/^https?:\/\//i.test(url)) {
        el = document.createElement("a");
        el.href = url;
        el.rel = "noopener noreferrer";
        el.target = "_blank";
      }
    }
    if (hover && hover.action === "show_text") {
      const box = document.createElement("span");
      walk(box, hover.contents ?? hover.value, {}, 0);
      if (box.textContent) {
        el = el || document.createElement("span");
        el.title = box.textContent;
        el.classList.add("mc-hover");
        el.tabIndex = 0;
      }
    }
    return el;
  }

  function walk(parent, c, style, depth) {
    if (c === null || c === undefined || depth > MAX_DEPTH) return;
    if (typeof c !== "object") { writeText(parent, c, style); return; }
    if (Array.isArray(c)) {
      // As in game, later entries inherit the first entry's style.
      const head = c[0] && typeof c[0] === "object" && !Array.isArray(c[0]) ? merge(style, c[0]) : style;
      c.forEach((item, i) => walk(parent, item, i ? head : style, depth + 1));
      return;
    }
    const own = merge(style, c);
    const wrapper = interactive(c);
    const target = wrapper || parent;
    if ("text" in c) writeText(target, c.text, own);
    else if ("translate" in c) translate(target, c, own, depth);
    else if ("keybind" in c) writeText(target, KEYS[c.keybind] || c.keybind, own);
    else if ("selector" in c) writeText(target, c.selector, own);
    else if (c.score) writeText(target, c.score.value ?? `${c.score.name}:${c.score.objective}`, own);
    if (Array.isArray(c.extra)) c.extra.forEach(item => walk(target, item, own, depth + 1));
    if (wrapper) parent.appendChild(wrapper);
  }

  function merge(style, c) {
    const next = { ...style };
    const color = safeColor(c.color);
    if (color) next.color = color;
    FLAGS.forEach(flag => {
      if (flag in c) next[flag] = c[flag] === true || c[flag] === "true";
    });
    return next;
  }

  window.renderTextComponent = function (component) {
    const fragment = document.createDocumentFragment();
    walk(fragment, component, {}, 0);
    return fragment;
  };
})();
