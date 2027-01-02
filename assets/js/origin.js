// Return to the catalogue with the filters the visitor had.
(function () {
  "use strict";
  try {
    const query = sessionStorage.getItem("catalogue-query");
    if (query) document.getElementById("back").href = "../index.html" + query;
  } catch (e) { /* storage unavailable */ }
})();
