// Catalogue initialisation: controls <-> state <-> card list.
(function () {
  "use strict";
  const PAGE_SIZE = 12; // origins per page
  const $ = selector => document.querySelector(selector);
  const list = $("#cards");
  const elements = new Map(); // cards already built, by id
  let records = null;         // every origin, once cards.json has arrived
  let searchReady = false;
  let loadingCards, loadingSearch;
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

  function getJSON(url) {
    return fetch(url).then(response => {
      if (!response.ok) throw new Error(`${url}: ${response.status}`);
      return response.json();
    });
  }

  // Each file is requested once; a failed request can be retried.
  function loadCards() {
    loadingCards = loadingCards || getJSON(list.dataset.src).then(data => {
      records = data;
    }).catch(error => { loadingCards = null; throw error; });
    return loadingCards;
  }

  function loadSearch() {
    loadingSearch = loadingSearch || Promise.all([getJSON(list.dataset.search), loadCards()]).then(([text]) => {
      records.forEach(record => { record.text = text[record.id] || ""; });
      searchReady = true;
    }).catch(error => { loadingSearch = null; throw error; });
    return loadingSearch;
  }

  function card(record) {
    if (!elements.has(record.id)) {
      const holder = document.createElement("template");
      holder.innerHTML = record.html; // built and escaped by generate.py
      elements.set(record.id, holder.content.firstElementChild);
    }
    return elements.get(record.id);
  }

  // Updates the controls and address at once; draws when the data is there.
  function apply() {
    buttons.forEach(b => b.setAttribute("aria-pressed", state.tag.includes(b.dataset.tag)));
    $("#tag-count").textContent = state.tag.length ? `(${state.tag.length} selected)` : "";
    modes.forEach(b => b.setAttribute("aria-pressed", (b.dataset.match === "all") === state.all));
    $(".status .clear").hidden = !(state.q || state.tag.length);
    remember();
    if (records && (!state.q || searchReady)) { draw(); return; }
    $("#count").textContent = "Loading…";
    (state.q ? loadSearch() : loadCards()).then(() => {
      apply(); // re-check: the query may have changed while loading
    }).catch(() => {
      list.hidden = false;
      $("#count").textContent = "Couldn't load the catalogue data. Reload the page to try again.";
    });
  }

  function remember() {
    const query = window.Filters.toURL(state);
    try {
      history.replaceState(null, "", location.pathname + query);
      sessionStorage.setItem("catalogue-query", query);
    } catch (e) { /* sandboxed or storage unavailable */ }
  }

  function draw() {
    const matching = records.filter(record => window.Filters.matches(record, state));
    const pages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const start = (state.page - 1) * PAGE_SIZE;
    const visible = new Set(matching.slice(start, start + PAGE_SIZE).map(r => r.id));
    list.replaceChildren(...records.filter(r => visible.has(r.id)).map(card));
    list.hidden = false;
    const shown = matching.length;
    drawPager(pages);
    const range = shown ? `${start + 1}–${start + visible.size}` : "0";
    $("#count").textContent = `Showing ${range} of ${shown} Origins`
      + (shown < records.length ? ` (${records.length} in total)` : "");
    $("#empty").hidden = shown > 0;
    remember(); // the page number may have been clamped
  }

  function update() {
    const q = $("#q").value.trim();
    if (q !== state.q) state.page = 1;
    state.q = q;
    apply();
  }

  let timer;
  $("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(update, 120); });
  // Fetch the search text as soon as someone heads for the search box.
  $("#q").addEventListener("focus", () => { loadSearch().catch(() => {}); });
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
  // A shared link with filters shouldn't flash the unfiltered first page.
  list.hidden = !!window.Filters.toURL(state).replace(/[?&]match=all/, "");
  apply();
})();
