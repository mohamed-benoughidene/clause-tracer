// The playbook editor: one playbook file as a form, checked by the engine on every edit.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.playbooks) || {};
  const PROBLEM_FIELD = {
    duplicate_position_id: "pos-topic",
    rule_type_mismatch: "pos-topic",
    limit_negative: "n-accept",
    percent_over_100: "n-accept",
    limits_not_stricter: "n-accept",
    yes_no_level_unsure: "yn-yes",
    yes_not_better: "yn-yes",
    missing_level_not_no_level: "n-missing",
    level_text_empty: "n-walk",
    limit_not_finite: "n-pref",
  };

  const ALL_FIELDS = [
    "pos-topic",
    "pos-unit",
    "dir-label",
    "n-pref",
    "n-accept",
    "n-walk",
    "n-missing",
    "yn-yes",
    "yn-no",
  ];
  const FIELDS_BY_TYPE = {
    number: ["pos-topic", "pos-unit", "dir-label", "n-pref", "n-accept", "n-missing"],
    yes_no: ["pos-topic", "yn-yes", "yn-no", "n-missing"],
    words: ["pos-topic", "n-pref", "n-accept", "n-walk", "n-missing"],
  };

  let playbookId = "";
  let model = null;
  let savedText = "";
  let selected = -1;
  let pendingDelete = -1;
  let problems = [];
  let formatError = false;
  let checkSeq = 0;

  function fileText() {
    return JSON.stringify(model, null, 2) + "\n";
  }

  function changed() {
    return model !== null && fileText() !== savedText;
  }

  function nextPositionId() {
    let number = model.positions.length + 1;
    let id = "p" + number;
    while (model.positions.some(position => position.id === id)) {
      number += 1;
      id = "p" + number;
    }
    return id;
  }

  function newPosition() {
    return {
      type: "number",
      id: nextPositionId(),
      topic: "Untitled position",
      unit: "days",
      direction: "lower_is_better",
      preferred_limit: "0",
      acceptable_limit: "0",
      missing_level: "unsure",
    };
  }

  function renderList() {
    const list = document.getElementById("position-list");
    CT_LIVE.render(list, {
      positions: model.positions.map(position => ({
        id: position.id,
        topic: position.topic,
      })),
    });
    document.getElementById("position-count").textContent = String(model.positions.length);
    markSelected();
  }

  function markSelected() {
    const current = selected >= 0 && selected < model.positions.length;
    const id = current ? model.positions[selected].id : null;
    list_rows().forEach(row => {
      row.classList.toggle("is-selected", id !== null && row.getAttribute("data-id") === id);
    });
  }

  function list_rows() {
    return Array.from(
      document.querySelectorAll("#position-list [data-act='select-position']")
    );
  }

  function showFields(type) {
    const shown = FIELDS_BY_TYPE[type] || [];
    ALL_FIELDS.forEach(id => {
      document.getElementById(id).closest("label").hidden = !shown.includes(id);
    });
  }

  function showForm() {
    const form = document.getElementById("position-form");
    const position = selected >= 0 ? model.positions[selected] : null;
    form.hidden = position === null;
    if (!position) return;
    showFields(position.type);
    document.getElementById("form-title").textContent = "Position " + (selected + 1);
    document.getElementById("pos-topic").value = position.topic || "";
    document.getElementById("pos-unit").value = position.unit || "";
    document.getElementById("dir-label").value = position.direction || "lower_is_better";
    document.getElementById("n-pref").value =
      position.type === "number" ? position.preferred_limit : position.preferred || "";
    document.getElementById("n-accept").value =
      position.type === "number" ? position.acceptable_limit : position.acceptable || "";
    document.getElementById("n-walk").value = position.walk_away || "";
    document.getElementById("n-missing").value = position.missing_level || "unsure";
    document.getElementById("yn-yes").value = position.yes_level || "preferred";
    document.getElementById("yn-no").value = position.no_level || "acceptable";
  }

  function markProblems() {
    document.querySelectorAll("[data-problem]").forEach(element => {
      element.removeAttribute("data-problem");
    });
    const lines = [];
    for (const problem of problems) {
      const field = PROBLEM_FIELD[String(problem.code)] || "pos-topic";
      const element = document.getElementById(field);
      if (element) element.setAttribute("data-problem", String(problem.code));
      const words = (TEXT.problem_words || {})[String(problem.code)];
      lines.push(words || String(problem.code) + " \u00b7 " + String(problem.position_id));
    }
    document.getElementById("problems").textContent = lines.join("\n");
    document.getElementById("save").disabled = problems.length > 0 || formatError;
  }

  function showFormatError(error) {
    const reason = String((error.context && error.context.reason) || "");
    const words = (TEXT.import_words || {})[reason] || reason;
    document.getElementById("format-error-text").textContent = words;
    formatError = true;
    problems = [];
    markProblems();
    CT_LIVE.setStates(["format-error"]);
    document.getElementById("save").disabled = true;
  }

  async function checkNow() {
    updateExport();
    if (!model) return;
    const seq = ++checkSeq;
    try {
      const answer = await CT_BRIDGE.call("check_playbook", { file: fileText() });
      if (seq !== checkSeq) return;
      problems = (answer && answer.problems) || [];
      formatError = false;
      CT_LIVE.setStates([]);
      markProblems();
    } catch (error) {
      if (seq !== checkSeq) return;
      if (error.code !== "playbook_format") throw error;
      showFormatError(error);
    }
  }

  function updateExport() {
    document.getElementById("export-playbook").disabled = model === null || changed();
  }

  function cleanName(name) {
    const clean = String(name)
      .replace(/[^A-Za-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    return clean || "playbook";
  }

  function touch() {
    if (!model) return;
    document.getElementById("editor-title").textContent = model.name || "";
    void checkNow();
  }

  function on(id, apply) {
    const element = document.getElementById(id);
    const run = () => {
      if (selected < 0 || selected >= model.positions.length) return;
      apply(model.positions[selected], element.value);
      touch();
    };
    element.addEventListener("input", run);
    element.addEventListener("change", run);
  }

  function numberField(value) {
    return value;
  }

  function wireForm() {
    document.getElementById("pb-name").addEventListener("input", event => {
      if (!model) return;
      model.name = event.target.value;
      touch();
    });
    document.getElementById("pb-side").addEventListener("input", event => {
      if (!model) return;
      model.side = event.target.value;
      touch();
    });
    on("pos-topic", (position, value) => {
      position.topic = value;
    });
    on("pos-unit", (position, value) => {
      if (position.type === "number") position.unit = value;
    });
    on("dir-label", (position, value) => {
      if (position.type === "number") position.direction = value;
    });
    on("n-pref", (position, value) => {
      if (position.type === "number") position.preferred_limit = numberField(value);
      else if (position.type === "words") position.preferred = value;
    });
    on("n-accept", (position, value) => {
      if (position.type === "number") position.acceptable_limit = numberField(value);
      else if (position.type === "words") position.acceptable = value;
    });
    on("n-walk", (position, value) => {
      if (position.type === "words") position.walk_away = value;
    });
    on("n-missing", (position, value) => {
      position.missing_level = value;
    });
    on("yn-yes", (position, value) => {
      if (position.type === "yes_no") position.yes_level = value;
    });
    on("yn-no", (position, value) => {
      if (position.type === "yes_no") position.no_level = value;
    });
  }

  CT_LIVE.on("select-position", function (element, id) {
    selected = model.positions.findIndex(position => position.id === id);
    showForm();
    markSelected();
  });

  CT_LIVE.on("add-position", function () {
    model.positions.push(newPosition());
    selected = model.positions.length - 1;
    renderList();
    showForm();
    void checkNow();
  });

  CT_LIVE.on("delete-position", function (element, id) {
    pendingDelete = model.positions.findIndex(position => position.id === id);
    if (pendingDelete < 0) return;
    const topic = model.positions[pendingDelete].topic || "";
    document.getElementById("delete-position-title").textContent =
      "Delete \u201c" + topic + "\u201d?";
    document.getElementById("delete-position").showModal();
  });

  CT_LIVE.on("confirm-delete-position", function () {
    if (pendingDelete < 0) return;
    model.positions.splice(pendingDelete, 1);
    pendingDelete = -1;
    selected = -1;
    document.getElementById("position-form").hidden = true;
    renderList();
    void checkNow();
  });

  CT_LIVE.on("save", async function () {
    if (document.getElementById("save").disabled) return;
    try {
      await CT_BRIDGE.call("save_playbook", { playbook_id: playbookId, file: fileText() });
    } catch (error) {
      if (error.code !== "playbook_format") throw error;
      showFormatError(error);
      return;
    }
    savedText = fileText();
    CT_LIVE.setStates(["saved"]);
    updateExport();
  });

  CT_LIVE.on("export-playbook", async function () {
    if (document.getElementById("export-playbook").disabled) return;
    const path = await CT_BRIDGE.saveFile(cleanName(model.name || "") + ".ctplaybook");
    if (!path) return;
    try {
      await CT_BRIDGE.call("export_playbook", { playbook_id: playbookId, path: path });
    } catch (error) {
      if (error.code !== "report_exists") throw error;
      const file = String(path).split(/[\\/]/).pop();
      document.getElementById("export-text").textContent = String(
        TEXT.file_exists || ""
      ).replace("[file]", file);
      CT_LIVE.setStates(["export-failed"]);
    }
  });

  CT_LIVE.on("leave", function () {
    window.location.href = "playbooks.html";
  });

  document.getElementById("pb-customer").addEventListener("change", async function (event) {
    if (!model) return;
    await CT_BRIDGE.call("link_playbook", {
      playbook_id: playbookId,
      customer_id: event.target.value || null,
    });
  });

  document.getElementById("back-link").addEventListener("click", event => {
    if (!changed()) return;
    event.preventDefault();
    document.getElementById("leave-text").textContent =
      "If you leave now, you\u2019ll lose your changes to \u201c" + (model.name || "") + "\u201d.";
    document.getElementById("leave-dialog").showModal();
  });

  async function load() {
    playbookId = new URLSearchParams(window.location.search).get("id") || "";
    if (!playbookId) return;
    const [list, customers, answer] = await Promise.all([
      CT_BRIDGE.call("list_playbooks"),
      CT_BRIDGE.call("list_customers"),
      CT_BRIDGE.call("get_playbook", { playbook_id: playbookId }),
    ]);
    const file = (answer && answer.file) || "";
    if (!file) return;
    savedText = file;
    model = JSON.parse(file);
    const customer = document.getElementById("pb-customer");
    for (const one of (customers && customers.customers) || []) {
      const option = document.createElement("option");
      option.value = String(one.id);
      option.textContent = String(one.name);
      customer.appendChild(option);
    }
    const playbooks = (list && list.playbooks) || [];
    const current = playbooks.find(one => one.id === playbookId);
    const starter = playbooks.find(one => one.starter);
    customer.value = current && current.customer_id != null ? String(current.customer_id) : "";
    document.getElementById("pb-name").value = model.name || "";
    document.getElementById("pb-side").value = model.side || "";
    document.getElementById("editor-title").textContent = model.name || "";
    renderList();
    updateExport();
    if (starter && current && !current.starter && current.name === model.name) {
      CT_LIVE.setStates(["copied"]);
    }
  }

  void (async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    wireForm();
    await load();
  })();
})();
