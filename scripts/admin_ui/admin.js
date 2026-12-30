// Admin panel. All names are inserted as text, never as HTML.
(function () {
  "use strict";
  const $ = selector => document.querySelector(selector);
  let state = { origins: [], token: "" };

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children);
    return node;
  }

  function say(message, error = false) {
    $("#status").textContent = message;
    $("#status").className = error ? "error" : "";
  }

  // Sends one action, then redraws from the server's answer.
  async function send(path, body, done) {
    say("Working…");
    document.body.inert = true;
    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Atlas-Token": state.token },
        body: JSON.stringify(body || {})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      state = result.state;
      if (result.log) { $("#log").textContent = result.log; $("#log").hidden = false; }
      render();
      say(done);
      return true;
    } catch (error) {
      say(error.message, true);
      return false;
    } finally {
      document.body.inert = false;
    }
  }

  function row(origin) {
    const names = origin.tags.map(t => t.name);
    const save = tags => send("/api/tags", { resource_id: origin.resource_id, tags }, `Tags saved for ${origin.name}`);

    const tags = el("div", { className: "tags" });
    for (const tag of origin.tags) {
      const chip = el("button", { type: "button", textContent: `${tag.name} ×`, title: `Remove tag ${tag.name}` });
      chip.style.setProperty("--tag", tag.color);
      chip.onclick = () => save(names.filter(n => n !== tag.name));
      tags.append(chip);
    }
    const input = el("input", { placeholder: "Add tag", ariaLabel: `Add a tag to ${origin.name}` });
    input.setAttribute("list", "known-tags");
    input.onkeydown = async event => {
      if (event.key !== "Enter" || !input.value.trim()) return;
      event.preventDefault();
      if (await save([...names, input.value])) {
        document.querySelector(`[data-id="${CSS.escape(origin.resource_id)}"] input`)?.focus();
      }
    };
    tags.append(input);

    const action = el("button", { type: "button", textContent: origin.removed ? "Restore" : "Remove" });
    action.onclick = () => {
      if (origin.removed) return send("/api/restore", { resource_id: origin.resource_id }, `${origin.name} restored`);
      const warning = origin.custom
        ? `Delete ${origin.name}? It was added by hand, so this cannot be undone.`
        : `Remove ${origin.name} from the site? You can restore it later.`;
      if (confirm(warning)) send("/api/remove", { resource_id: origin.resource_id }, `${origin.name} removed`);
    };

    const note = `${origin.powers} powers${origin.custom ? " · added by hand" : ""}${origin.removed ? " · removed" : ""}`;
    const item = el("li", { className: origin.removed ? "removed" : "" },
      el("div", { className: "name" }, origin.name, el("small", { textContent: note })), tags, action);
    item.dataset.id = origin.resource_id;
    return item;
  }

  function filter() {
    const query = $("#find").value.trim().toLowerCase();
    [...$("#list").children].forEach((item, i) => {
      const origin = state.origins[i];
      const text = [origin.name, ...origin.tags.map(t => t.name)].join(" ").toLowerCase();
      item.hidden = !text.includes(query);
    });
  }

  function render() {
    $("#list").replaceChildren(...state.origins.map(row));
    const tags = new Set(state.origins.flatMap(o => o.tags.map(t => t.name)));
    $("#known-tags").replaceChildren(...[...tags].sort().map(value => el("option", { value })));
    $("#run").disabled = !state.has_source;
    if (state.has_source && $("#source").textContent === "No folder chosen") {
      $("#source").textContent = "Using the last chosen folder";
    }
    filter();
    renderGithub();
  }

  function renderGithub() {
    const config = state.github;
    for (const key of ["repository", "branch", "name", "email"]) {
      $("#github").elements[key].value = config[key];
    }
    $("#github").elements.token.value = "";
    $("#github").elements.token.placeholder = config.has_token ? "Saved. Leave empty to keep it." : "Paste your token";
    $("#token-state").textContent = config.has_token ? "(token saved)" : "(no token saved)";
    $("#forget").disabled = !config.has_token;
  }

  const settings = () => Object.fromEntries(new FormData($("#github")));
  $("#github").addEventListener("submit", event => {
    event.preventDefault();
    send("/api/github", settings(), "GitHub settings saved");
  });
  $("#forget").onclick = () => send("/api/github", { ...settings(), token: "", forget_token: true }, "Token removed");
  $("#publish").onclick = () => send("/api/publish", { message: $("#message").value }, "Published to GitHub");

  $("#folder").addEventListener("change", async event => {
    const picked = [...event.target.files].filter(f => /\.(json|mcmeta)$/i.test(f.name));
    if (!picked.length) return say("That folder has no datapack JSON files.", true);
    say("Reading files…");
    const files = await Promise.all(picked.map(async f => ({ path: f.webkitRelativePath, content: await f.text() })));
    const folder = picked[0].webkitRelativePath.split("/")[0];
    if (await send("/api/upload", { files }, `Folder ready. Press "Run crawler and generator".`)) {
      $("#source").textContent = `${folder} (${picked.length} files)`;
    }
    event.target.value = "";
  });
  $("#run").onclick = () => send("/api/run", {}, "Crawler and generator finished.");
  $("#find").addEventListener("input", filter);

  $("#add-power").onclick = () => {
    const block = $("#power").content.firstElementChild.cloneNode(true);
    block.querySelector("[data-remove]").onclick = () => block.remove();
    $("#powers").append(block);
  };
  $("#add").addEventListener("submit", async event => {
    event.preventDefault();
    const form = event.target;
    const value = input => input.type === "checkbox" ? input.checked : input.value;
    const body = {
      name: form.elements.name.value,
      description: form.elements.description.value,
      tags: form.elements.tags.value.split(","),
      powers: [...$("#powers").children].map(block =>
        Object.fromEntries([...block.querySelectorAll("[data-field]")].map(i => [i.dataset.field, value(i)])))
    };
    if (await send("/api/add", body, `${body.name} added`)) {
      form.reset();
      $("#powers").replaceChildren();
      $("#adding").open = false;
    }
  });

  fetch("/api/state").then(async response => {
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    state = result;
    render();
  }).catch(error => say(error.message, true));
})();
