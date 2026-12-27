// Settings: every control saves one key at once, and the page follows the engine's answer.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.settings) || {};
  const RELEASES = "https://github.com/mohamed-benoughidene/clause-tracer/releases";
  let settings = {};
  let pendingDays = null;

  function applyTextSize(size) {
    document.documentElement.dataset.text = String(size);
    document.body.style.zoom = size === 100 ? "" : String(size / 100);
  }

  function deletedText(count) {
    return count === 1 ? "1 review was deleted." : String(count) + " reviews were deleted.";
  }

  // The page's own name for a setting, as the label of its row shows it. Never the key.
  function settingName(key) {
    const anchor = {
      send_why_notes: "send-notes",
      default_model: "default-model",
      step_models: "default-model",
      data_dir: "data-dir",
      log_level: "log-level",
    }[key];
    if (!anchor) return "";
    const label = document.querySelector('label[for="' + anchor + '"]');
    if (label) return label.textContent.trim();
    const heading = document.getElementById(anchor).previousElementSibling;
    return heading ? heading.textContent.trim() : "";
  }

  // The Colours and Text size buttons show the saved value as pressed.
  function pressSegment(attribute, value) {
    document.querySelectorAll("[" + attribute + "]").forEach(button => {
      button.setAttribute("aria-pressed", String(button.getAttribute(attribute) === value));
    });
  }

  // One group at a time: the list link or the address bar names the group; a link to a setting opens its group.
  function showGroup() {
    const id = decodeURIComponent(window.location.hash.slice(1));
    const target = id ? document.getElementById(id) : null;
    const panel = target ? target.closest(".set-panel") : null;
    const name = panel ? panel.id : "general";
    document.querySelectorAll(".set-panel").forEach(one => {
      one.hidden = one.id !== name;
    });
    document.querySelectorAll(".set-nav a").forEach(link => {
      if (link.getAttribute("href") === "#" + name) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  }

  // The controls show the engine's values again: after a save that the engine refused, or after
  // a load. Each control is set from the same source, so the page never shows a value it lacks.
  function showSettings(source) {
    applyTextSize(Number(source.text_size || 100));
    window.CT.applyTheme(source.theme || "system");
    pressSegment("data-theme-set", source.theme || "system");
    pressSegment("data-text-set", String(source.text_size || 100));
    document.getElementById("notify-done").checked = Boolean(source.notify_when_done);
    document.getElementById("private-default").checked = Boolean(source.private_mode_default);
    document.getElementById("send-notes").checked = Boolean(source.send_why_notes);
    document.getElementById("auto-delete-days").value = String(source.auto_delete_days);
    document.getElementById("default-model").value = source.default_model || "";
    document.querySelectorAll("#step-models [data-step]").forEach(input => {
      const step = input.getAttribute("data-step");
      input.value = String((source.step_models || {})[step] || "");
    });
  }

  // Returns true when the engine saved the value. A refused save puts the controls back to the
  // engine's value, and nothing else changes.
  async function save(key, value) {
    try {
      const answer = await CT_BRIDGE.call("set_settings", { [key]: value });
      const names = (answer && answer.applies_at_restart) || [];
      if (names.length > 0) {
        const shown = [...new Set(names.map(settingName).filter(Boolean))];
        document.getElementById("restart-text").textContent =
          "This applies after a restart: " + shown.join(", ") + ".";
        CT_LIVE.setStates(["restart"]);
      } else {
        CT_LIVE.setStates(["saved"]);
      }
      if (answer && answer.deleted !== undefined) {
        document.getElementById("delete-count").textContent = deletedText(Number(answer.deleted));
      }
      if (answer && answer.settings) settings = Object.assign(settings, answer.settings);
      return true;
    } catch (error) {
      showSettings(settings);
      if (error.code !== "config") throw error;
      const setting = (error.context && error.context.setting) || "";
      const isModel = setting === "default_model" || setting === "step_models";
      document.getElementById("settings-cant-text").textContent = CT_TEXT.start.config;
      CT_LIVE.setStates([isModel ? "model-cant" : "settings-cant"]);
      return false;
    }
  }

  function stepModels() {
    const models = {};
    document.querySelectorAll("#step-models [data-step]").forEach(input => {
      models[input.getAttribute("data-step")] = input.value;
    });
    return models;
  }

  function showKey(hasKey) {
    document.getElementById("key-place").textContent = hasKey ? TEXT.key_saved : TEXT.key_none;
    document.getElementById("remove-key").hidden = !hasKey;
  }

  async function load() {
    const answer = await CT_BRIDGE.call("get_settings");
    if (answer && typeof answer.has_key === "boolean") showKey(answer.has_key);
    settings = (answer && answer.settings) || {};
    showSettings(settings);
    document.getElementById("data-dir").textContent = settings.data_dir || "";
    document.getElementById("log-level").textContent = settings.log_level || "";
    const holder = document.getElementById("step-models");
    holder.replaceChildren();
    for (const [step, model] of Object.entries(settings.step_models || {})) {
      const label = document.createElement("label");
      label.textContent = step;
      const input = document.createElement("input");
      input.className = "input";
      input.setAttribute("data-step", step);
      input.value = String(model);
      input.addEventListener("change", () => {
        CT_LIVE.run(save("step_models", stepModels()));
      });
      label.appendChild(input);
      holder.appendChild(label);
    }
    const info = await CT_BRIDGE.appInfo();
    document.getElementById("about-version").textContent = String(
      (info && info.app_version) || ""
    );
  }

  document.querySelectorAll("[data-theme-set]").forEach(button => {
    button.addEventListener("click", () => {
      const theme = button.getAttribute("data-theme-set");
      window.CT.applyTheme(theme);
      CT_LIVE.run(save("theme", theme));
    });
  });

  document.querySelectorAll("[data-text-set]").forEach(button => {
    button.addEventListener("click", () => {
      const size = Number(button.getAttribute("data-text-set"));
      applyTextSize(size);
      CT_LIVE.run(save("text_size", size));
    });
  });

  window.addEventListener("hashchange", showGroup);
  showGroup();

  for (const id of ["notify-done", "private-default", "send-notes"]) {
    document.getElementById(id).addEventListener("change", event => {
      const key = {
        "notify-done": "notify_when_done",
        "private-default": "private_mode_default",
        "send-notes": "send_why_notes",
      }[id];
      CT_LIVE.run(save(key, event.target.checked));
    });
  }

  document.getElementById("default-model").addEventListener("change", event => {
    CT_LIVE.run(save("default_model", event.target.value));
  });

  document.getElementById("auto-delete-days").addEventListener("change", CT_LIVE.caught(async event => {
    const days = Number(event.target.value);
    if (!Number.isFinite(days) || days < 1) return;
    if (days < Number(settings.auto_delete_days)) {
      const answer = await CT_BRIDGE.call("auto_delete_preview", { days: days });
      pendingDays = days;
      document.getElementById("lower-title").textContent =
        "Lower auto-delete to " + days + " days?";
      const would = Number(answer.would_delete);
      document.getElementById("lower-count").textContent =
        would === 1
          ? "1 review hasn't changed in " + days + " days. It'll be deleted, unless you change it first."
          : String(would) +
            " reviews haven't changed in " +
            days +
            " days. They'll be deleted, unless you change them first.";
      document.getElementById("lower-autodelete").showModal();
      return;
    }
    if (await save("auto_delete_days", days)) settings.auto_delete_days = days;
  }));

  CT_LIVE.on("lower-yes", async function () {
    if (pendingDays === null) return;
    const days = pendingDays;
    pendingDays = null;
    if (await save("auto_delete_days", days)) settings.auto_delete_days = days;
  });

  CT_LIVE.on("change-key", function () {
    document.getElementById("key-error").textContent = "";
    document.getElementById("key-input").value = "";
    document.getElementById("key-dialog").showModal();
  });

  CT_LIVE.on("key-save", async function () {
    const key = document.getElementById("key-input").value;
    try {
      await CT_BRIDGE.call("set_key", { key: key });
    } catch (error) {
      // Each code with words shows them in the dialog, which stays open. Any other code opens
      // the error page.
      const code = error && error.code ? String(error.code) : "unknown";
      const aiWords = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
      const words = { key_empty: TEXT.key_empty, key_rejected: TEXT.key_rejected }[code] || aiWords[code];
      if (!words) {
        window.location.href = "error.html?code=" + encodeURIComponent(code);
        return;
      }
      document.getElementById("key-error").textContent = words;
      return;
    }
    document.getElementById("key-dialog").close();
    keyChanged(true, TEXT.key_works);
  });

  function keyChanged(hasKey, words) {
    showKey(hasKey);
    CT_BRIDGE.showSidebarFoot({ has_key: hasKey, settings: settings });
    CT_LIVE.toast(words);
  }

  CT_LIVE.on("remove-key", function () {
    document.getElementById("remove-key-dialog").showModal();
  });

  CT_LIVE.on("remove-key-yes", async function () {
    document.getElementById("remove-key-dialog").close();
    await CT_BRIDGE.call("remove_key");
    keyChanged(false, TEXT.key_removed);
  });

  CT_LIVE.on("delete-all", function () {
    document.getElementById("delete-all-dialog").showModal();
  });

  CT_LIVE.on("delete-all-yes", async function () {
    const answer = await CT_BRIDGE.call("delete_all");
    document.getElementById("delete-count").textContent = deletedText(
      Number((answer && answer.deleted) || 0)
    );
    document.getElementById("delete-all-dialog").close();
  });

  CT_LIVE.on("delete-everything", function () {
    document.getElementById("everything-error").textContent = "";
    document.getElementById("everything-dialog").showModal();
  });

  // Once the user said yes, the deletion can't be stopped: the question stays until it ends.
  let deleting = false;

  function setDeleting(on) {
    deleting = on;
    document.getElementById("everything-yes").disabled = on;
    document.getElementById("everything-cancel").disabled = on;
  }

  const question = document.getElementById("everything-dialog");
  question.addEventListener("cancel", event => {
    if (deleting) event.preventDefault();
  });
  // A browser may close a dialog at the second Esc without asking.
  question.addEventListener("close", () => {
    if (deleting) question.showModal();
  });

  // The engine ends after this, so the last words stay until the user closes the window.
  function showEnd(title, text) {
    setDeleting(false);
    document.getElementById("everything-dialog").close();
    document.getElementById("everything-end-title").textContent = title;
    document.getElementById("everything-end-text").textContent = text;
    const end = document.getElementById("everything-end");
    end.addEventListener("cancel", event => event.preventDefault());
    end.addEventListener("close", () => end.showModal());
    end.showModal();
  }

  CT_LIVE.on("everything-yes", async function () {
    setDeleting(true);
    // The page says itself how it ended: no error page when the engine goes.
    document.body.setAttribute("data-start-page", "");
    try {
      await CT_BRIDGE.call("delete_everything");
      showEnd(TEXT.erased_title, TEXT.erased);
    } catch (error) {
      const context = error.context || {};
      const start = CT_TEXT.start;
      const refused = start[error.code + "_" + context.reason] || start[error.code];
      if (refused) {
        // Nothing is deleted yet, and the engine goes on.
        document.body.removeAttribute("data-start-page");
        document.getElementById("everything-error").textContent = refused;
        setDeleting(false);
        return;
      }
      showEnd(TEXT.erase_failed_title, context.part === "keys" ? TEXT.erase_keys : TEXT.erase_files);
    }
  });

  CT_LIVE.on("check-updates", function () {
    document.getElementById("update-warning").showModal();
  });

  CT_LIVE.on("update-continue", async function () {
    await CT_BRIDGE.openLink(RELEASES);
    document.getElementById("update-warning").close();
  });

  // The engine's asks: the passphrase dialog answers them (M8).
  let ask = null;

  function openAsk(askId, kind, text) {
    ask = { id: askId, kind: kind };
    const dialog = document.getElementById("passphrase");
    const firstField = document.getElementById("passphrase-first-field");
    const secondField = document.getElementById("passphrase-second-field");
    const message = document.getElementById("passphrase-text");
    const title = document.getElementById("passphrase-title");
    const firstLabel = document.getElementById("passphrase-first-label");
    document.getElementById("passphrase-first").value = "";
    document.getElementById("passphrase-second").value = "";
    firstField.hidden = kind === "yes_no";
    secondField.hidden = kind !== "new_passphrase";
    // The intro for a new passphrase, the question for yes_no, and nothing for a passphrase.
    message.hidden = kind === "passphrase";
    message.textContent = kind === "new_passphrase" ? CT_TEXT.passphrase.intro : text || "";
    showProblem("");
    if (kind === "new_passphrase") {
      title.textContent = "Choose a passphrase:";
      firstLabel.textContent = "Choose a passphrase:";
    } else {
      title.textContent = "Passphrase for your reviews:";
      firstLabel.textContent = "Passphrase for your reviews:";
    }
    if (!dialog.open) dialog.showModal();
    if (kind !== "yes_no") document.getElementById("passphrase-first").focus();
  }

  // The reason Continue can't go on; an empty text hides it.
  function showProblem(text) {
    const problem = document.getElementById("passphrase-problem");
    problem.textContent = text;
    problem.hidden = text === "";
  }

  function answerAsk(result) {
    if (ask === null) return;
    const pending = ask;
    ask = null;
    showProblem("");
    document.getElementById("passphrase").close();
    CT_LIVE.run(window.pywebview.api.answer_ask(pending.id, result));
  }

  document.getElementById("passphrase-ok").addEventListener("click", function (event) {
    // The button submits the form; the form must not close the dialog by itself.
    event.preventDefault();
    if (ask === null) return;
    showProblem("");
    if (ask.kind === "yes_no") {
      answerAsk({ yes: true });
      return;
    }
    const first = document.getElementById("passphrase-first").value;
    if (first === "") {
      showProblem(CT_TEXT.passphrase.empty);
      return;
    }
    if (ask.kind === "passphrase") {
      answerAsk({ passphrase: first });
      return;
    }
    const second = document.getElementById("passphrase-second").value;
    if (second !== first) {
      showProblem(CT_TEXT.passphrase.mismatch);
      return;
    }
    answerAsk({ first: first, second: second });
  });

  function cancelAsk(event) {
    event.preventDefault();
    if (ask === null) return;
    answerAsk(ask.kind === "yes_no" ? { yes: false } : { cancelled: true });
  }

  document.getElementById("passphrase-cancel").addEventListener("click", cancelAsk);
  // Esc closes a modal dialog by itself; answer the ask instead, or the engine waits.
  document.getElementById("passphrase").addEventListener("cancel", cancelAsk);

  CT_BRIDGE.onEvent("ask_passphrase", event => openAsk(event.ask_id, "passphrase", ""));
  CT_BRIDGE.onEvent("ask_new_passphrase", event =>
    openAsk(event.ask_id, "new_passphrase", "")
  );
  CT_BRIDGE.onEvent("ask_yes_no", event =>
    openAsk(event.ask_id, "yes_no", (event.context || {}).text || "")
  );

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    CT_LIVE.run(CT_BRIDGE.startEvents(await window.pywebview.api.event_position()));
    await load();
  });
})();
