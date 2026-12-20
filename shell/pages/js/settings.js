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

  async function save(key, value) {
    try {
      const answer = await CT_BRIDGE.call("set_settings", { [key]: value });
      if (
        answer &&
        Array.isArray(answer.applies_at_restart) &&
        answer.applies_at_restart.length > 0
      ) {
        document.getElementById("restart-text").textContent =
          "This applies after a restart: " + answer.applies_at_restart.join(", ") + ".";
        CT_LIVE.setStates(["restart"]);
      } else {
        CT_LIVE.setStates(["saved"]);
      }
      if (answer && answer.deleted !== undefined) {
        document.getElementById("delete-count").textContent = deletedText(Number(answer.deleted));
      }
      if (answer && answer.settings) settings = Object.assign(settings, answer.settings);
    } catch (error) {
      if (error.code !== "config") throw error;
      CT_LIVE.setStates(["model-cant"]);
    }
  }

  function stepModels() {
    const models = {};
    document.querySelectorAll("#step-models [data-step]").forEach(input => {
      models[input.getAttribute("data-step")] = input.value;
    });
    return models;
  }

  async function load() {
    const answer = await CT_BRIDGE.call("get_settings");
    settings = (answer && answer.settings) || {};
    document.getElementById("theme").value = settings.theme || "system";
    document.getElementById("text-size").value = String(settings.text_size || 100);
    document.getElementById("notify-done").checked = Boolean(settings.notify_when_done);
    document.getElementById("private-default").checked = Boolean(settings.private_mode_default);
    document.getElementById("send-notes").checked = Boolean(settings.send_why_notes);
    document.getElementById("auto-delete-days").value = String(settings.auto_delete_days);
    document.getElementById("default-model").value = settings.default_model || "";
    document.getElementById("data-dir").textContent = settings.data_dir || "";
    document.getElementById("log-level").textContent = settings.log_level || "";
    const holder = document.getElementById("step-models");
    for (const [step, model] of Object.entries(settings.step_models || {})) {
      const label = document.createElement("label");
      label.textContent = step;
      const input = document.createElement("input");
      input.className = "input";
      input.setAttribute("data-step", step);
      input.value = String(model);
      input.addEventListener("change", () => {
        void save("step_models", stepModels());
      });
      label.appendChild(input);
      holder.appendChild(label);
    }
    const info = await CT_BRIDGE.appInfo();
    document.getElementById("about-version").textContent = String(
      (info && info.app_version) || ""
    );
  }

  document.getElementById("theme").addEventListener("change", event => {
    window.CT.applyTheme(event.target.value);
    void save("theme", event.target.value);
  });

  document.getElementById("text-size").addEventListener("change", event => {
    const size = Number(event.target.value);
    applyTextSize(size);
    void save("text_size", size);
  });

  for (const id of ["notify-done", "private-default", "send-notes"]) {
    document.getElementById(id).addEventListener("change", event => {
      const key = {
        "notify-done": "notify_when_done",
        "private-default": "private_mode_default",
        "send-notes": "send_why_notes",
      }[id];
      void save(key, event.target.checked);
    });
  }

  document.getElementById("default-model").addEventListener("change", event => {
    void save("default_model", event.target.value);
  });

  document.getElementById("auto-delete-days").addEventListener("change", async event => {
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
    await save("auto_delete_days", days);
    settings.auto_delete_days = days;
  });

  CT_LIVE.on("lower-yes", async function () {
    if (pendingDays === null) return;
    const days = pendingDays;
    pendingDays = null;
    await save("auto_delete_days", days);
    settings.auto_delete_days = days;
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
      const words = { key_empty: TEXT.key_empty, key_rejected: TEXT.key_rejected }[
        String(error.code)
      ];
      if (!words) throw error;
      document.getElementById("key-error").textContent = words;
      return;
    }
    document.getElementById("key-dialog").close();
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

  CT_LIVE.on("check-updates", function () {
    document.getElementById("update-warning").showModal();
  });

  CT_LIVE.on("update-continue", async function () {
    await CT_BRIDGE.openLink(RELEASES);
    document.getElementById("update-warning").close();
  });

  void (async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await load();
  })();
})();
