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
  // The start of the page, from the one get_review answer: the stage and the count of finished steps
  // it begins at. Null when every step is present (a Re-run), or while the answer is not there.
  let floor = null;
  // The stage on the screen, for the words of a stop.
  let shownStage = 0;
  // True once the answer is there. Events that come before it wait here, and are drawn after it.
  let started = false;
  const waiting = [];

  function stageOf(step) {
    return STEPS[step] || [0, String(step)];
  }

  function showStages(current) {
    shownStage = Math.max(current, 0);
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

  // Draws the pie at a count of steps. The count is never lower than the start.
  function showPie(index, total) {
    const pie = document.getElementById("live-pie");
    pie.setAttribute("data-index", String(index));
    pie.setAttribute("data-total", String(total));
    const fill = pie.querySelector(".pie-fill");
    if (fill && total > 0) {
      fill.style.strokeDashoffset = (PIE_C * (1 - index / total)).toFixed(2);
    }
  }

  // The start from review.derived: each step with a saved result is finished, and the first step
  // without one is the current one. When every step has one, the run does them all again: null.
  function startFrom(derived) {
    const order = Object.keys(STEPS);
    const first = order.findIndex(step => !Object.prototype.hasOwnProperty.call(derived, step));
    if (first === -1) return null;
    const [stage, line] = stageOf(order[first]);
    return { stage: stage, index: first, total: order.length, line: line };
  }

  function applyStart(answer) {
    const derived = (answer && answer.review && answer.review.derived) || {};
    floor = startFrom(derived);
    if (floor === null) {
      showStages(0);
    } else {
      showStages(floor.stage);
      document.getElementById("live-step").textContent = STAGES[floor.stage] || "";
      document.getElementById("live-sub").textContent = floor.line;
      showPie(floor.index, floor.total);
    }
    started = true;
    for (const event of waiting.splice(0)) handle(event);
  }

  function showStep(event, done) {
    const [eventStage, line] = stageOf(event.step);
    const stage = floor ? Math.max(eventStage, floor.stage) : eventStage;
    showStages(stage);
    document.getElementById("live-step").textContent = STAGES[stage] || String(event.step);
    document.getElementById("live-sub").textContent = stage === eventStage || !floor ? line : floor.line;
    const total = Number(event.total) || 0;
    const index = Number(event.index) || 0;
    showPie(floor ? Math.max(index, floor.index) : index, total);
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

  function showPrivacyFrom(answer) {
    const row = (answer && answer.review && answer.review.row) || {};
    if (row.privacy_mode === "on") showPrivacy(true);
    else if (row.privacy_mode === "off") showPrivacy(false);
    else showPrivacy(null);
  }

  // The one get_review of a load. Null when the call fails.
  async function loadReview() {
    try {
      return await CT_BRIDGE.call("get_review", { review_id: reviewId });
    } catch (_) {
      return null;
    }
  }

  async function refreshPrivacy() {
    showPrivacyFrom(await loadReview());
  }

  // Where and why the review stopped (ux-copy 4.6). The step is the stage number, 1 to 4.
  function showStop(event, state) {
    if (event.step) {
      const stage = stageOf(event.step)[0];
      showStages(floor ? Math.max(stage, floor.stage) : stage);
    }
    const values = { n: shownStage + 1, stage: STAGES[shownStage] || "" };
    const say = text => String(text || "").replace(/\[(n|stage)\]/g, (_, key) => String(values[key]));
    document.getElementById("stop-title").textContent = say(RUNNING.stop_title);
    document.getElementById("stop-sub").textContent = event.step ? stageOf(event.step)[1] : "";
    const liveFill = document.querySelector("#live-pie .pie-fill");
    document.querySelector("#stop-pie .pie-fill").style.strokeDashoffset = liveFill.style.strokeDashoffset;
    for (const place of document.querySelectorAll("[data-stop-step]")) {
      place.textContent = String(values.n);
    }
    for (const item of document.querySelectorAll("#live-log .running")) item.classList.remove("running");
    const line = document.createElement("li");
    line.className = "stop";
    const words = document.createElement("span");
    words.textContent = say((RUNNING.stop_lines || {})[state]);
    line.append(document.createElement("time"), words);
    document.getElementById("live-log").append(line);
  }

  function stop(event) {
    const code = event.code;
    const state = FAILURE_STATES[code];
    if (state) {
      showStop(event, state);
      CT_LIVE.setStates([state]);
      if (code === "no_private_model") CT_LIVE.run(refreshPrivacy());
      return;
    }
    // Only Cancel gives this code. It can arrive before the answer of the cancel call,
    // so it goes to the same page and never to the error page.
    if (code === "review_cancelled") {
      window.location.href = "home.html";
      return;
    }
    window.location.href = "error.html?code=" + encodeURIComponent(String(code));
  }

  function handle(event) {
    if (event.review_id !== reviewId) return;
    if (!started) {
      waiting.push(event);
      return;
    }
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
      stop(event);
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
    CT_LIVE.run(async function () {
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
    });
  }

  for (const button of document.querySelectorAll("[data-resume]")) {
    button.addEventListener("click", resume);
  }

  CT_LIVE.on("cancel", function () {
    const dialog = document.getElementById("cancel-review");
    if (dialog) dialog.showModal();
  });

  CT_LIVE.on("cancel-ok", function () {
    CT_LIVE.run(async function () {
      try {
        await CT_BRIDGE.call("cancel", { review_id: reviewId });
      } finally {
        window.location.href = "home.html";
      }
    });
  });

  CT_LIVE.on("private-off", function () {
    const dialog = document.getElementById("private-off");
    if (dialog) dialog.showModal();
  });

  // One request. It does not resume the review: Resume stays the user's own next step.
  CT_LIVE.on("private-off-ok", function () {
    CT_LIVE.run(async function () {
      try {
        await CT_BRIDGE.call("set_private_mode", { review_id: reviewId, private_mode: "off" });
      } catch (error) {
        window.location.href =
          "error.html?code=" + encodeURIComponent(String((error && error.code) || "unknown"));
        return;
      }
      showPrivacy(false);
      CT_LIVE.toast("Private mode off");
    });
  });

  CT_LIVE.on("open-credit", function () {
    CT_LIVE.run(CT_BRIDGE.openLink("https://openrouter.ai"));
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

  // The window tab of this review, from the answer of this load. No tab when the answer failed.
  function openOwnTab(answer) {
    const row = (answer && answer.review && answer.review.row) || {};
    if (answer) CT_LIVE.run(CT_TABS.open(reviewId, row.name || "", "running.html"));
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    // The place in the events is taken before the review is read, so no event between the two is lost.
    const opened = position !== null;
    if (!opened) position = await window.pywebview.api.event_position();
    const answer = await loadReview();
    showPrivacyFrom(answer);
    if (opened) {
      openOwnTab(answer);
    } else {
      const status = answer && answer.review && answer.review.row ? answer.review.row.status : "";
      if (status === "ready_to_check" || status === "done") {
        window.location.href = "review.html?review=" + reviewId;
        return;
      }
      if (status === "failed" || status === "interrupted") {
        window.location.href = "home.html";
        return;
      }
      openOwnTab(answer);
    }
    applyStart(answer);
    CT_LIVE.run(CT_BRIDGE.startEvents(position));
  }

  // Until the answer is there, no step is drawn as running or done.
  showStages(-1);

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    CT_LIVE.run(main());
  }
})();
