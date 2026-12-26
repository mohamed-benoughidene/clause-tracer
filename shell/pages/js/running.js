// Review running: the events of one review drive the stage list, the pie and the log.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");
  const RUNNING = (window.CT_TEXT && window.CT_TEXT.running) || {};
  const STAGES = RUNNING.stages || [];
  const STEPS = RUNNING.steps || {};
  const FAILURE_STATES = RUNNING.failure_states || {};
  const PIE_C = 21.99;
  const lines = new Map();
  let position = CT_BRIDGE.afterFromUrl();

  function stageOf(step) {
    return STEPS[step] || [0, String(step)];
  }

  function showStages(current) {
    const list = document.getElementById("stage-list");
    list.textContent = "";
    STAGES.forEach(function (name, index) {
      const item = document.createElement("li");
      item.setAttribute("data-stage", String(index));
      item.textContent = name;
      if (index < current) item.className = "done";
      else if (index === current) item.className = "running";
      list.append(item);
    });
  }

  function showStep(event, done) {
    const [stage, line] = stageOf(event.step);
    showStages(stage);
    document.getElementById("live-step").textContent = STAGES[stage] || String(event.step);
    document.getElementById("live-sub").textContent = line;
    const total = Number(event.total) || 0;
    const index = Number(event.index) || 0;
    const pie = document.getElementById("live-pie");
    pie.setAttribute("data-index", String(index));
    pie.setAttribute("data-total", String(total));
    const fill = pie.querySelector(".pie-fill");
    if (fill && total > 0) {
      fill.style.strokeDashoffset = (PIE_C * (1 - index / total)).toFixed(2);
    }
    let item = lines.get(event.step);
    if (!item || !done) {
      item = document.createElement("li");
      item.setAttribute("data-step", String(event.step));
      const time = document.createElement("time");
      time.textContent = "";
      const text = document.createElement("span");
      text.textContent = line;
      item.append(time, text);
      document.getElementById("live-log").append(item);
      lines.set(event.step, item);
    }
    item.classList.toggle("running", !done);
    if (done) item.classList.add("done");
  }

  // The private mode comes from the engine, so a reload or a second visit shows the same state.
  // `on` is true, false, or null when the mode is not known. Null shows neither line and no button.
  function showPrivacy(on) {
    const known = on !== null;
    document.getElementById("footer-private-on").hidden = !(known && on);
    document.getElementById("footer-private-off").hidden = !(known && !on);
    document.getElementById("private-off-open").hidden = !(known && on);
  }

  async function refreshPrivacy() {
    try {
      const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      const row = (answer && answer.review && answer.review.row) || {};
      if (row.privacy_mode === "on") showPrivacy(true);
      else if (row.privacy_mode === "off") showPrivacy(false);
      else showPrivacy(null);
    } catch (_) {
      showPrivacy(null);
    }
  }

  function stop(code) {
    const state = FAILURE_STATES[code];
    if (state) {
      CT_LIVE.setStates([state]);
      if (code === "no_private_model") void refreshPrivacy();
      return;
    }
    window.location.href = "error.html?code=" + encodeURIComponent(String(code));
  }

  function handle(event) {
    if (event.review_id !== reviewId) return;
    if (event.event === "step_started") {
      showStep(event, false);
      return;
    }
    if (event.event === "step_finished") {
      showStep(event, true);
      return;
    }
    if (event.event === "review_ready") {
      CT_LIVE.setStates(["done"]);
      window.location.href = "review.html?review=" + reviewId;
      return;
    }
    if (event.event === "review_interrupted" || event.event === "review_failed") {
      stop(event.code);
    }
  }

  // Resume: the same request as Resume on Home. One click sends one request (S12D-M2-T6).
  let resuming = false;

  function showResumeError(text) {
    const line = document.getElementById("resume-error");
    line.textContent = text;
    line.hidden = false;
  }

  function resume() {
    if (resuming) return;
    resuming = true;
    void (async function () {
      try {
        const after = await window.pywebview.api.event_position();
        await CT_BRIDGE.call("resume_review", { review_id: reviewId });
        window.location.href = "running.html?review=" + reviewId + "&after=" + after;
      } catch (error) {
        resuming = false;
        const code = error && error.code ? String(error.code) : "unknown";
        const aiWords = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
        if (code === "no_key") showResumeError(aiWords.no_key);
        else window.location.href = "error.html?code=" + encodeURIComponent(code);
      }
    })();
  }

  for (const button of document.querySelectorAll("[data-resume]")) {
    button.addEventListener("click", resume);
  }

  CT_LIVE.on("cancel", function () {
    const dialog = document.getElementById("cancel-review");
    if (dialog) dialog.showModal();
  });

  CT_LIVE.on("cancel-ok", function () {
    void (async function () {
      try {
        await CT_BRIDGE.call("cancel", { review_id: reviewId });
      } finally {
        window.location.href = "home.html";
      }
    })();
  });

  CT_LIVE.on("private-off", function () {
    const dialog = document.getElementById("private-off");
    if (dialog) dialog.showModal();
  });

  // One request. It does not resume the review: Resume stays the user's own next step.
  CT_LIVE.on("private-off-ok", function () {
    void (async function () {
      try {
        await CT_BRIDGE.call("set_private_mode", { review_id: reviewId, private_mode: "off" });
      } catch (error) {
        window.location.href =
          "error.html?code=" + encodeURIComponent(String((error && error.code) || "unknown"));
        return;
      }
      showPrivacy(false);
      CT_LIVE.toast("Private mode off");
    })();
  });

  CT_LIVE.on("open-credit", function () {
    void CT_BRIDGE.openLink("https://openrouter.ai");
  });

  for (const name of [
    "step_started",
    "step_finished",
    "review_ready",
    "review_interrupted",
    "review_failed",
  ]) {
    CT_BRIDGE.onEvent(name, handle);
  }

  // The window tab of this review, opened on every load once its row is known. A failure leaves no tab.
  async function openOwnTab() {
    try {
      const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      const row = (answer && answer.review && answer.review.row) || {};
      void CT_TABS.open(reviewId, row.name || "", "running.html");
    } catch (_) {
      // No tab for this load: the review page still runs.
    }
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    void refreshPrivacy();
    if (position !== null) {
      void openOwnTab();
    } else {
      const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      const status = answer && answer.review && answer.review.row ? answer.review.row.status : "";
      if (status === "ready_to_check" || status === "done") {
        window.location.href = "review.html?review=" + reviewId;
        return;
      }
      if (status === "failed" || status === "interrupted") {
        window.location.href = "home.html";
        return;
      }
      void CT_TABS.open(reviewId, (((answer || {}).review || {}).row || {}).name || "", "running.html");
      position = await window.pywebview.api.event_position();
    }
    void CT_BRIDGE.startEvents(position);
  }

  showStages(0);

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    void main();
  }
})();
