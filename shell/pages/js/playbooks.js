// Playbooks: the list, its search and customer filter, and the delete dialog.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.playbooks) || {};
  let entries = [];
  let customers = [];
  let query = "";
  let customer = "all";
  let starter = null;
  let pendingDelete = null;
  let uses = {};

  function fill(text, values) {
    return String(text || "").replace(/\[([a-z_]+)\]/g, (whole, key) =>
      Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : whole
    );
  }

  function customerName(id) {
    if (id == null) return "None";
    const found = customers.find(one => one.id === id);
    return found ? found.name : "None";
  }

  // The count of reviews that use a playbook. One review is left out until the owner names its words.
  function usageText(count) {
    if (count === 0) return TEXT.not_used;
    if (count === 1) return "";
    return fill(TEXT.used_by, { n: count });
  }

  function deleteText(count) {
    if (count === 0) return TEXT.delete_unused;
    if (count === 1) return TEXT.delete_one;
    return fill(TEXT.delete_used, { n: count });
  }

  function shape(entry) {
    const positions = Number(entry.positions) || 0;
    return Object.assign({}, entry, {
      can_delete: !entry.starter,
      usage_text: usageText(uses[entry.id] || 0),
      customer_text: customerName(entry.customer_id),
      positions_text: positions + (positions === 1 ? " position" : " positions"),
      edit_href: entry.starter
        ? "starter-preview.html"
        : "playbook-editor.html?id=" + encodeURIComponent(String(entry.id)),
    });
  }

  function visible() {
    const wanted = query.trim().toLowerCase();
    return entries.filter(entry => {
      const nameOk = !wanted || String(entry.name).toLowerCase().includes(wanted);
      const customerOk =
        customer === "all" ||
        (customer === "none" ? entry.customer_id == null : entry.customer_id === customer);
      return nameOk && customerOk;
    });
  }

  function show() {
    const list = visible();
    CT_LIVE.render(document.body, {
      playbooks: list,
      customers: customers,
      has_starter: starter !== null,
    });
    const note = document.getElementById("no-match");
    const nothing = list.length === 0;
    note.hidden = !(nothing && query.trim() !== "");
    note.textContent = fill(TEXT.no_match, { search: query.trim() });
    document.querySelectorAll(".playbook-grid article").forEach(card => {
      if (starter && card.getAttribute("data-id") === starter.id) {
        const button = card.querySelector(".playbook-delete");
        if (button) button.remove();
      }
    });
  }

  async function load() {
    const answer = await CT_BRIDGE.call("list_playbooks");
    const reviews = await CT_BRIDGE.call("list_reviews");
    uses = {};
    for (const review of (reviews && reviews.reviews) || []) {
      uses[review.playbook_id] = (uses[review.playbook_id] || 0) + 1;
    }
    entries = ((answer && answer.playbooks) || []).map(shape);
    starter = entries.find(entry => entry.starter) || null;
    show();
  }

  async function loadCustomers() {
    const answer = await CT_BRIDGE.call("list_customers");
    customers = (answer && answer.customers) || [];
    show();
  }

  // The button toggles the menu through app.js (data-menu); this keeps its aria-expanded in step.
  new MutationObserver(function () {
    const menu = document.getElementById("customer-menu");
    document.getElementById("customer-btn").setAttribute("aria-expanded", String(!menu.hidden));
  }).observe(document.getElementById("customer-menu"), { attributes: true, attributeFilter: ["hidden"] });

  CT_LIVE.on("filter", function (element) {
    customer = element.getAttribute("data-filter") || element.getAttribute("data-id") || "all";
    const label =
      customer === "all"
        ? fill(TEXT.customer, { name: "All" })
        : customer === "none"
          ? fill(TEXT.customer, { name: "None" })
          : fill(TEXT.customer, { name: customerName(customer) });
    document.getElementById("customer-label").textContent = label;
    document
      .querySelectorAll("#customer-menu [data-filter], #customer-menu [data-id]")
      .forEach(button => button.setAttribute("aria-checked", String(button === element)));
    document.getElementById("customer-menu").hidden = true;
    document.getElementById("customer-btn").setAttribute("aria-expanded", "false");
    show();
  });

  function cleanName(name) {
    const clean = String(name)
      .replace(/[^A-Za-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    return clean || "playbook";
  }

  CT_LIVE.on("import", async function () {
    const path = await CT_BRIDGE.pickFile();
    if (!path) return;
    let entry;
    try {
      entry = await CT_BRIDGE.call("import_playbook", { path: path });
    } catch (error) {
      if (error.code !== "playbook_format") throw error;
      const reason = String((error.context && error.context.reason) || "");
      const words = (TEXT.import_words || {})[reason] || TEXT.import_failed;
      CT_LIVE.render(document.body, { import_text: words });
      CT_LIVE.setStates(["import-failed"]);
      return;
    }
    window.location.href = "import-preview.html?id=" + encodeURIComponent(String(entry.id));
  });

  CT_LIVE.on("export", async function (element, id) {
    const entry = entries.find(one => one.id === id);
    if (!entry) return;
    const path = await CT_BRIDGE.saveFile(cleanName(entry.name) + ".ctplaybook");
    if (!path) return;
    try {
      await CT_BRIDGE.call("export_playbook", { playbook_id: id, path: path });
    } catch (error) {
      if (error.code !== "report_exists") throw error;
      const file = String(path).split(/[\\/]/).pop();
      CT_LIVE.render(document.body, { export_text: fill(TEXT.file_exists, { file: file }) });
      CT_LIVE.setStates(["export-failed"]);
    }
  });

  // A copy keeps the file's name and its customer. A failed save shows no toast.
  CT_LIVE.on("duplicate", async function (element, id) {
    const entry = entries.find(one => one.id === id);
    if (!entry) return;
    const answer = await CT_BRIDGE.call("get_playbook", { playbook_id: id });
    const copyId = CT_LIVE.newId();
    await CT_BRIDGE.call("save_playbook", { playbook_id: copyId, file: answer.file });
    if (entry.customer_id) {
      await CT_BRIDGE.call("link_playbook", { playbook_id: copyId, customer_id: entry.customer_id });
    }
    CT_LIVE.toast(TEXT.copy_made);
    await load();
  });

  CT_LIVE.on("delete", function (element, id) {
    const entry = entries.find(one => one.id === id);
    if (!entry || entry.starter) return;
    pendingDelete = id;
    document.getElementById("delete-playbook-title").textContent = fill(TEXT.delete_title, {
      name: entry.name,
    });
    document.getElementById("delete-playbook-text").textContent = deleteText(uses[id] || 0);
    document.getElementById("delete-playbook").showModal();
  });

  CT_LIVE.on("confirm-delete", async function () {
    const id = pendingDelete;
    pendingDelete = null;
    if (!id) return;
    try {
      await CT_BRIDGE.call("delete_playbook", { playbook_id: id });
    } catch (error) {
      if (error.code !== "starter_playbook") throw error;
      CT_LIVE.render(document.body, { delete_text: TEXT.starter_error });
      CT_LIVE.setStates(["delete-failed"]);
      return;
    }
    await load();
  });

  document.getElementById("playbook-search").addEventListener("input", function (event) {
    query = event.target.value;
    show();
  });

  function importedId() {
    return new URLSearchParams(window.location.search).get("imported") || "";
  }

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await Promise.all([load(), loadCustomers()]);
    const id = importedId();
    const entry = id ? entries.find(one => one.id === id) : null;
    if (!entry) return;
    CT_LIVE.render(document.body, { imported_text: "Imported " + String(entry.name) });
    CT_LIVE.setStates(["imported"]);
  });
})();
