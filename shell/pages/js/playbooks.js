// Playbooks: the list, its search and customer filter, and the delete dialog.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.playbooks) || {};
  let entries = [];
  let customers = [];
  let query = "";
  let customer = "all";
  let starter = null;
  let pendingDelete = null;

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

  function shape(entry) {
    const positions = Number(entry.positions) || 0;
    return Object.assign({}, entry, {
      can_delete: !entry.starter,
      customer_text: customerName(entry.customer_id),
      positions_text: positions + (positions === 1 ? " position" : " positions"),
      edit_href: "playbook-editor.html?id=" + encodeURIComponent(String(entry.id)),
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
    entries = ((answer && answer.playbooks) || []).map(shape);
    starter = entries.find(entry => entry.starter) || null;
    show();
  }

  async function loadCustomers() {
    const answer = await CT_BRIDGE.call("list_customers");
    customers = (answer && answer.customers) || [];
    show();
  }

  CT_LIVE.on("customer-menu", function () {
    const menu = document.getElementById("customer-menu");
    menu.hidden = !menu.hidden;
    document.getElementById("customer-btn").setAttribute("aria-expanded", String(!menu.hidden));
  });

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
      .querySelectorAll("#customer-menu [data-filter]")
      .forEach(button => button.setAttribute("aria-checked", String(button === element)));
    document.getElementById("customer-menu").hidden = true;
    document.getElementById("customer-btn").setAttribute("aria-expanded", "false");
    show();
  });

  CT_LIVE.on("delete", function (element, id) {
    const entry = entries.find(one => one.id === id);
    if (!entry || entry.starter) return;
    pendingDelete = id;
    document.getElementById("delete-playbook-title").textContent = fill(TEXT.delete_title, {
      name: entry.name,
    });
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

  void (async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await Promise.all([load(), loadCustomers()]);
  })();
})();
