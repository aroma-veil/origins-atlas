// Filter state (search text and tags), URL synchronisation and matching.
(function () {
  "use strict";

  window.Filters = {
    fromURL(search) {
      const p = new URLSearchParams(search);
      return { q: p.get("q") || "", tag: p.getAll("tag"), all: p.get("match") === "all",
        page: Math.max(1, parseInt(p.get("page"), 10) || 1) };
    },

    toURL(state) {
      const p = new URLSearchParams();
      if (state.q) p.set("q", state.q);
      state.tag.forEach(t => p.append("tag", t));
      if (state.all) p.set("match", "all");
      if (state.page > 1) p.set("page", state.page);
      const text = p.toString();
      return text ? "?" + text : "";
    },

    // With "all" an origin needs every selected tag, otherwise at least one.
    matches(record, state) {
      const has = t => record.tags.includes(t);
      return window.matchesSearch(record, state.q)
        && (!state.tag.length || (state.all ? state.tag.every(has) : state.tag.some(has)));
    }
  };
})();
