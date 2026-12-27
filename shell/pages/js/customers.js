// Customers: the list, add and rename, and delete with its unlinked count.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.customers) || {};
  let customers = [];
  let editing = null;
  let pendingDelete = null;

  function countText(count) {
    return count + (count === 1 ? " playbook" : " playbooks");
  }

  function staysVerb(count) {
    return count === 1 ? " stays" : " stay";
  }

  function show() {
    CT_LIVE.render(document.body, {
      customers: customers.map(customer =>
        Object.assign({}, customer, { count_text: countText(Number(customer.playbooks) || 0) })
      ),
    });
    CT_LIVE.setStates(customers.length === 0 ? ["empty"] : []);
  }

  async function load() {
    const answer = await CT_BRIDGE.call("list_customers");
    customers = (answer && answer.customers) || [];
    show();
  }

  function openDialog(title, name) {
    document.getElementById("customer-dialog-title").textContent = title;
    document.getElementById("customer-name").value = name;
    document.getElementById("customer-error").textContent = "";
    document.getElementById("customer-dialog").showModal();
  }

  CT_LIVE.on("add-customer", function () {
    editing = null;
    openDialog("Add customer", "");
  });

  CT_LIVE.on("rename", function (element, id) {
    const entry = customers.find(customer => customer.id === id);
    if (!entry) return;
    editing = id;
    openDialog("Rename \u201c" + entry.name + "\u201d", entry.name);
  });

  CT_LIVE.on("save-customer", async function () {
    const name = document.getElementById("customer-name").value;
    const error = document.getElementById("customer-error");
    if (name.trim() === "") {
      error.textContent = TEXT.name_empty;
      return;
    }
    if (/[\u0000-\u001f\u007f]/.test(name)) {
      error.textContent = TEXT.name_unreadable;
      return;
    }
    const params = editing ? { customer_id: editing, name: name } : { name: name };
    try {
      await CT_BRIDGE.call("save_customer", params);
    } catch (refusal) {
      if (refusal.code === "bad_params" && refusal.context && refusal.context.field === "name") {
        error.textContent = TEXT.name_too_long;
        return;
      }
      throw refusal;
    }
    document.getElementById("customer-dialog").close();
    await load();
  });

  CT_LIVE.on("delete", function (element, id) {
    const entry = customers.find(customer => customer.id === id);
    if (!entry) return;
    pendingDelete = id;
    const count = Number(entry.playbooks) || 0;
    document.getElementById("delete-customer-title").textContent =
      "Delete \u201c" + entry.name + "\u201d?";
    document.getElementById("delete-customer-body").textContent =
      count === 0
        ? "No playbooks use this customer. This can't be undone."
        : "Its " + countText(count) + staysVerb(count) + ", unlinked from this customer. This can't be undone.";
    document.getElementById("delete-customer").showModal();
  });

  CT_LIVE.on("confirm-delete-customer", async function () {
    if (pendingDelete === null) return;
    const answer = await CT_BRIDGE.call("delete_customer", { customer_id: pendingDelete });
    pendingDelete = null;
    await load();
    const unlinked = Number((answer && answer.unlinked) || 0);
    document.getElementById("delete-count").textContent =
      countText(unlinked) + staysVerb(unlinked) + ", unlinked from this customer.";
    CT_LIVE.setStates(customers.length === 0 ? ["unlinked", "empty"] : ["unlinked"]);
  });

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await load();
  });
})();
