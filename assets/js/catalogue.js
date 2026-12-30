// Catalogue initialisation: controls <-> state <-> card list.
(function () {
  "use strict";
  const PAGE_SIZE = 12; // origins per page
  const records = JSON.parse(document.getElementById("catalogue-data").textContent);
  const $ = selector => document.querySelector(selector);
  const cards = new Map([...$("#cards").children].map(li => [li.dataset.id, li]));
  const buttons = [...document.querySelectorAll("#tags button")];
  const modes = [...document.querySelectorAll("#match button")];
  let state = window.Filters.fromURL(location.search);
  state.tag = state.tag.filter(t => buttons.some(b => b.dataset.tag === t));

  function pageButton(label, page, props = {}) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.disabled = page < 1;
    Object.assign(button, props);
    button.addEventListener("click", () => goTo(page));
    return button;
  }

  // Previous, first, neighbours of the current page, last, Next.
  function drawPager(pages) {
    const pager = $("#pager");
    pager.hidden = pages < 2;
    const items = [pageButton("‹ Previous", state.page - 1)];
    let last = 0;
    for (let n = 1; n <= pages; n++) {
      if (n !== 1 && n !== pages && Math.abs(n - state.page) > 1) continue;
      if (n - last > 1) items.push("…");
      const button = pageButton(n, n);
      if (n === state.page) button.setAttribute("aria-current", "page");
      items.push(button);
      last = n;
    }
    items.push(pageButton("Next ›", state.page < pages ? state.page + 1 : 0));
    pager.replaceChildren(...items);
  }

  function goTo(page) {
    state.page = page;
    apply();
    $(".status").scrollIntoView({ block: "nearest" });
    $("#pager [aria-current]").focus({ preventScroll: true });
  }

  const menu = $("#tag-menu");
  const summary = menu.querySelector("summary");
  const panel = $("#tags");

  // Open towards the side with more room and never grow past the screen edge.
  function fitMenu() {
    if (!menu.open) return;
    const box = summary.getBoundingClientRect();
    const height = document.documentElement.clientHeight;
    const below = height - box.bottom - 12;
    const above = box.top - 12;
    const up = below < 200 && above > below;
    const bar = menu.parentElement;
    panel.style.top = up ? "auto" : `${menu.offsetTop + summary.offsetHeight + 4}px`;
    panel.style.bottom = up ? `${bar.offsetHeight - menu.offsetTop + 4}px` : "auto";
    panel.style.maxHeight = `${Math.max(0, Math.min(360, up ? above : below))}px`;
  }

  menu.addEventListener("toggle", fitMenu);
  window.addEventListener("resize", fitMenu);
  window.addEventListener("scroll", fitMenu, { passive: true });
  document.addEventListener("click", e => { if (!menu.contains(e.target)) menu.open = false; });
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !menu.open) return;
    menu.open = false;
    summary.focus();
  });

  function apply() {
    const matching = records.filter(record => window.Filters.matches(record, state));
    const pages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const start = (state.page - 1) * PAGE_SIZE;
    const visible = new Set(matching.slice(start, start + PAGE_SIZE).map(r => r.id));
    for (const [id, card] of cards) card.hidden = !visible.has(id);
    const shown = matching.length;
    drawPager(pages);
    buttons.forEach(b => b.setAttribute("aria-pressed", state.tag.includes(b.dataset.tag)));
    $("#tag-count").textContent = state.tag.length ? `(${state.tag.length} selected)` : "";
    modes.forEach(b => b.setAttribute("aria-pressed", (b.dataset.match === "all") === state.all));
    const range = shown ? `${start + 1}–${start + visible.size}` : "0";
    $("#count").textContent = `Showing ${range} of ${shown} Origins`
      + (shown < records.length ? ` (${records.length} in total)` : "");
    $("#empty").hidden = shown > 0;
    $(".status .clear").hidden = !(state.q || state.tag.length);

    const query = window.Filters.toURL(state);
    try {
      history.replaceState(null, "", location.pathname + query);
      sessionStorage.setItem("catalogue-query", query);
    } catch (e) { /* sandboxed or storage unavailable */ }
  }

  function update() {
    const q = $("#q").value.trim();
    if (q !== state.q) state.page = 1;
    state.q = q;
    apply();
  }

  let timer;
  $("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(update, 120); });
  $("#controls").addEventListener("submit", e => { e.preventDefault(); update(); });
  buttons.forEach(button => button.addEventListener("click", () => {
    const tag = button.dataset.tag;
    state.page = 1;
    state.tag = state.tag.includes(tag) ? state.tag.filter(t => t !== tag) : [...state.tag, tag];
    apply();
  }));
  modes.forEach(button => button.addEventListener("click", () => {
    state.all = button.dataset.match === "all";
    state.page = 1;
    apply();
  }));
  $("#match").hidden = menu.hidden = !buttons.length;
  document.querySelectorAll(".clear").forEach(button => button.addEventListener("click", () => {
    state = { ...window.Filters.fromURL(""), all: state.all };
    $("#q").value = "";
    apply();
  }));

  $("#controls").hidden = false;
  $("#q").value = state.q;
  apply();
})();
