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
    // A yes/no position has no missing level of its own: missing counts as no.
    yes_no: ["pos-topic", "yn-yes", "yn-no"],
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
  // True for a new playbook until its first save.
  let isNew = false;

  // As the engine reads a limit: up to 6 digits, then up to 2 decimals.
  const LIMIT = /^(0|[1-9][0-9]{0,5})(\.[0-9]{1,2})?$/;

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

  // The fields of each type, empty: a limit of 0 that nobody typed would be a real limit.
  const EMPTY = {
    number: () => ({
      unit: "days",
      direction: "lower_is_better",
      preferred_limit: "",
      acceptable_limit: "",
      missing_level: "unsure",
    }),
    yes_no: topic => ({
      question: topic,
      yes_level: "preferred",
      no_level: "acceptable",
      missing_level: "acceptable",
    }),
    words: () => ({ preferred: "", acceptable: "", walk_away: "", missing_level: "unsure" }),
  };

  function newPosition() {
    return { type: "number", id: nextPositionId(), topic: "", ...EMPTY.number() };
  }

  // Another type keeps the id, the topic and the note; the levels start again.
  function withType(position, type) {
    const made = { type: type, id: position.id, topic: position.topic, ...EMPTY[type](position.topic) };
    if (position.why_note) made.why_note = position.why_note;
    return made;
  }

  // What the user must still fill in. The engine refuses a file with an empty field as a whole,
  // so it is asked only when every field holds something.
  function missingParts() {
    const lines = [];
    if (model.name.trim() === "") lines.push(TEXT.need_name);
    if (model.side.trim() === "") lines.push(TEXT.need_side);
    if (model.positions.length === 0) lines.push(TEXT.need_position);
    for (const position of model.positions) {
      const need = code => lines.push(problemLine({ code: code, position_id: position.id }));
      if (position.topic.trim() === "") need("need_topic");
      if (position.type === "number") {
        const isLimit = value => LIMIT.test(value);
        const limitsAreFilled = isLimit(position.preferred_limit) && isLimit(position.acceptable_limit);
        if (!limitsAreFilled) need(position.unit === "percent" ? "need_percent" : "need_number");
      }
      if (position.type === "words") {
        const texts = [position.preferred, position.acceptable, position.walk_away];
        if (texts.some(text => text.trim() === "")) need("need_text");
      }
    }
    return lines;
  }

  function problemLine(problem) {
    const index = model.positions.findIndex(one => one.id === String(problem.position_id));
    const position = model.positions[index] || {};
    const words = TEXT.problem_words[String(problem.code)];
    if (!words || index < 0) return String(problem.code) + " \u00b7 " + String(problem.position_id);
    const text = words
      .replace("[than]", position.direction === "higher_is_better" ? "less than" : "more than")
      .replace("[value]", position.preferred_limit);
    return TEXT.problem_line.replace("[n]", String(index + 1)).replace("[text]", text);
  }

  function renderList() {
    const list = document.getElementById("position-list");
    CT_LIVE.render(list, {
      positions: model.positions.map(position => ({
        id: position.id,
        topic: position.topic.trim() === "" ? TEXT.untitled_position : position.topic,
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
    document.getElementById("pos-type").value = position.type;
    document.getElementById("pos-unit").value = position.unit || "";
    const isNumber = position.type === "number";
    document.getElementById("n-pref-name").textContent = isNumber ? "Preferred limit" : "Preferred reads as";
    document.getElementById("n-accept-name").textContent = isNumber ? "Acceptable limit" : "Acceptable reads as";
    for (const id of ["n-pref", "n-accept"]) {
      document.getElementById(id).placeholder = isNumber ? "" : "Describe this level in a sentence";
    }
    document.getElementById("pos-why").value = position.why_note || "";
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
      lines.push(problemLine(problem));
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
    const missing = missingParts();
    if (missing.length > 0) {
      problems = [];
      formatError = false;
      CT_LIVE.setStates(isNew ? ["blank"] : []);
      markProblems();
      // A new playbook that nobody typed in yet shows no list of what is missing.
      document.getElementById("problems").textContent = changed() ? missing.join("\n") : "";
      document.getElementById("save").disabled = true;
      return;
    }
    try {
      const answer = await CT_BRIDGE.call("check_playbook", { file: fileText() });
      if (seq !== checkSeq) return;
      problems = (answer && answer.problems) || [];
      formatError = false;
      CT_LIVE.setStates(isNew ? ["blank"] : []);
      markProblems();
    } catch (error) {
      if (seq !== checkSeq) return;
      if (error.code !== "playbook_format") throw error;
      showFormatError(error);
    }
  }

  function updateExport() {
    document.getElementById("export-playbook").disabled = model === null || isNew || changed();
  }

  function cleanName(name) {
    const clean = String(name)
      .replace(/[^A-Za-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    return clean || "playbook";
  }

  function showTitle() {
    const empty = isNew ? TEXT.blank_title : "";
    document.getElementById("editor-title").textContent = model.name || empty;
  }

  function touch() {
    if (!model) return;
    showTitle();
    CT_LIVE.run(checkNow());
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
      // The question of a yes/no position is its topic, unless the file gave it another.
      if (position.type === "yes_no" && position.question === position.topic) position.question = value;
      position.topic = value;
      renderList();
    });
    document.getElementById("pos-type").addEventListener("change", event => {
      if (selected < 0) return;
      model.positions[selected] = withType(model.positions[selected], event.target.value);
      showForm();
      touch();
    });
    on("pos-why", (position, value) => {
      // A note is one line: the playbook file refuses line breaks as hidden characters.
      const note = value.replace(/\s+/g, " ").trim();
      if (note === "") delete position.why_note;
      else position.why_note = note;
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
      if (position.type !== "yes_no") return;
      position.no_level = value;
      position.missing_level = value;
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
    CT_LIVE.run(checkNow());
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
    CT_LIVE.run(checkNow());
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
    if (isNew) {
      isNew = false;
      const customerId = document.getElementById("pb-customer").value;
      if (customerId) await linkCustomer(customerId);
      history.replaceState(null, "", "playbook-editor.html?id=" + playbookId);
    }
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

  function linkCustomer(customerId) {
    const params = { playbook_id: playbookId, customer_id: customerId || null };
    return CT_BRIDGE.call("link_playbook", params);
  }

  document.getElementById("pb-customer").addEventListener("change", CT_LIVE.caught(async function (event) {
    // A new playbook is linked by its first save.
    if (model && !isNew) await linkCustomer(event.target.value);
  }));

  document.getElementById("back-link").addEventListener("click", event => {
    if (!changed()) return;
    event.preventDefault();
    document.getElementById("leave-text").textContent =
      isNew ? TEXT.leave_blank : TEXT.leave_changed.replace("[name]", model.name || "");
    document.getElementById("leave-dialog").showModal();
  });

  function showCustomers(answer) {
    const customer = document.getElementById("pb-customer");
    for (const one of (answer && answer.customers) || []) {
      const option = document.createElement("option");
      option.value = String(one.id);
      option.textContent = String(one.name);
      customer.appendChild(option);
    }
  }

  // Create blank (Spec 4.1): no name, no side, and one empty position to start from.
  async function loadBlank() {
    showCustomers(await CT_BRIDGE.call("list_customers"));
    isNew = true;
    playbookId = CT_LIVE.newId();
    model = { format: "clause-tracer-playbook", version: 1, name: "", side: "", positions: [] };
    model.positions.push(newPosition());
    savedText = fileText();
    selected = 0;
    showTitle();
    renderList();
    showForm();
    CT_LIVE.run(checkNow());
    document.getElementById("pb-name").focus();
  }

  async function load() {
    const query = new URLSearchParams(window.location.search);
    playbookId = query.get("id") || "";
    if (!playbookId) {
      if (query.get("state") === "blank") await loadBlank();
      return;
    }
    const [list, customers, answer] = await Promise.all([
      CT_BRIDGE.call("list_playbooks"),
      CT_BRIDGE.call("list_customers"),
      CT_BRIDGE.call("get_playbook", { playbook_id: playbookId }),
    ]);
    const file = (answer && answer.file) || "";
    if (!file) return;
    model = JSON.parse(file);
    savedText = fileText();
    showCustomers(customers);
    const customer = document.getElementById("pb-customer");
    const playbooks = (list && list.playbooks) || [];
    const current = playbooks.find(one => one.id === playbookId);
    const starter = playbooks.find(one => one.starter);
    customer.value = current && current.customer_id != null ? String(current.customer_id) : "";
    document.getElementById("pb-name").value = model.name || "";
    document.getElementById("pb-side").value = model.side || "";
    showTitle();
    renderList();
    updateExport();
    if (starter && current && !current.starter && current.name === model.name) {
      CT_LIVE.setStates(["copied"]);
    }
  }

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    wireForm();
    await load();
  });
})();
