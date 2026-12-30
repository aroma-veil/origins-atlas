// Replaces the plain-text fallback with formatted components.
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("power-data").textContent);

  function fill(element, component) {
    const fragment = window.renderTextComponent(component);
    if (fragment.textContent) element.replaceChildren(fragment);
  }

  for (const [id, power] of Object.entries(data)) {
    const article = document.getElementById(id);
    if (!article) continue;
    fill(article.querySelector(".power-name"), power.name);
    fill(article.querySelector(".power-desc"), power.description);
    article.querySelectorAll(".badge-text").forEach((el, i) => fill(el, power.badges[i]));
  }

  // Return to the catalogue with the filters the visitor had.
  try {
    const query = sessionStorage.getItem("catalogue-query");
    if (query) document.getElementById("back").href = "../index.html" + query;
  } catch (e) { /* storage unavailable */ }
})();
