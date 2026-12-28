// Output: the message, its ask list, the names and the tone.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");
  const state = {
    view: {},
    message: null,
    shownText: null,
    items: [],
    ticks: new Set(),
    tone: "friendly",
    states: new Set(),
    report: { format: "summary", path: "" },
    reviewName: "",
    // The items the user confirmed while the Rewrite dialog is open.
    confirmed: [],
    // The rewrite that the dialog waits for, and whether it waits; a closed dialog drops its answer.
    rewriteRun: 0,
    rewriteWaiting: false,
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function make(tag, className) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    return element;
  }

  function words(key, values) {
    const table = (window.CT_TEXT && window.CT_TEXT.output) || {};
    let text = table[key] || "";
    for (const [name, value] of Object.entries(values || {})) {
      text = text.split("[" + name + "]").join(String(value));
    }
    return text;
  }

  function setState(name, on) {
    if (on) state.states.add(name);
    else state.states.delete(name);
    CT_LIVE.setStates([...state.states]);
  }

  function goToError(code) {
    window.location.href = "error.html?code=" + encodeURIComponent(String(code));
  }

  async function call(method, params) {
    try {
      return await CT_BRIDGE.call(method, params);
    } catch (error) {
      if (error && error.code === "not_ready_to_check") {
        goToError("not_ready_to_check");
        return null;
      }
      throw error;
    }
  }

  // The real names back, when the engine can do it; the stored text otherwise.
  async function restore(texts) {
    if (texts.length === 0) return texts;
    try {
      const answer = await call("restore_text", { review_id: reviewId, texts });
      if (answer && Array.isArray(answer.texts) && answer.texts.length === texts.length) {
        return answer.texts;
      }
    } catch (_) {
      // The stored text is still safe to show.
    }
    return texts;
  }

  function textOf(message) {
    const text = message && message.text;
    if (text && typeof text === "object") return String(text.text == null ? "" : text.text);
    return text == null ? "" : String(text);
  }

  function itemLine(item) {
    let line = String(item.topic == null ? "" : item.topic);
    if (item.clause_number != null && item.clause_number !== "") {
      line += " (clause " + item.clause_number + ")";
    }
    if (item.document != null && item.document !== "") line += " · " + item.document;
    if (item.kind === "suggestion") line += " · suggestion";
    return line;
  }

  function drawItems() {
    const list = byId("ask-list");
    list.replaceChildren();
    for (const item of state.items) {
      const label = make("label", "ask-line");
      const box = make("input");
      box.type = "checkbox";
      box.checked = state.ticks.has(item.key);
      box.setAttribute("data-key", String(item.key));
      box.addEventListener("change", () => {
        CT_LIVE.run(sendTicks());
      });
      const text = make("span", "item");
      text.textContent = itemLine(item);
      const left = make("span", "left-out");
      left.textContent = "Left out";
      label.append(box, text, left);
      list.append(label);
    }
    byId("ask-field").hidden = state.items.length === 0;
    setState("nothing-to-ask", state.items.length === 0);
  }

  async function applyMessage(answer, showNotice, options) {
    if (!answer || !answer.message) return;
    const settings = options || {};
    const message = answer.message;
    state.message = message;
    if (Array.isArray(answer.items)) state.items = answer.items;
    state.ticks = new Set(message.ticks || []);
    state.tone = message.tone || state.tone;
    if (settings.names) {
      byId("to").value = message.to_name || "";
      byId("from").value = message.from_name || "";
    }
    const shown = (await restore([textOf(message)]))[0];
    byId("message-text").value = shown;
    byId("both-message").textContent = shown;
    state.shownText = shown;
    // The line says there are no placeholders, so it shows only when code finds none.
    byId("no-placeholders").hidden = shown.includes("\u27e6");
    for (const button of document.querySelectorAll("[data-tone]")) {
      button.setAttribute("aria-pressed", String(button.dataset.tone === state.tone));
    }
    if (settings.items !== false) drawItems();
    if (showNotice) setState("labels-changed", Boolean(answer.rebuilt));
  }

  function drawnTicks() {
    return [...byId("ask-list").querySelectorAll("input[type=checkbox]")]
      .filter(box => box.checked)
      .map(box => box.getAttribute("data-key"));
  }

  async function sendTicks() {
    const answer = await call("build_message", { review_id: reviewId, ticks: drawnTicks() });
    await applyMessage(answer, false, { items: false });
  }

  async function sendTone(tone) {
    const answer = await call("build_message", { review_id: reviewId, tone });
    await applyMessage(answer, false);
  }

  // The name the last applied message was built with; empty when there was none.
  function appliedName(field) {
    const message = state.message || {};
    const name = field === "to" ? message.to_name : message.from_name;
    return String(name || "").trim();
  }

  async function sendNames() {
    const to = byId("to").value.trim();
    const from = byId("from").value.trim();
    const namesChanged = to !== appliedName("to") || from !== appliedName("from");
    if (!namesChanged) return;
    const answer = await call("build_message", {
      review_id: reviewId,
      to_name: to === "" ? null : byId("to").value,
      from_name: from === "" ? null : byId("from").value,
    });
    await applyMessage(answer, false);
  }

  async function saveText() {
    const text = byId("message-text").value;
    if (text === state.shownText) return;
    const answer = await call("edit_message", { review_id: reviewId, text });
    await applyMessage(answer, false);
  }

  async function regenerate() {
    const answer = await call("build_message", {
      review_id: reviewId,
      tone: state.tone,
      ticks: drawnTicks(),
    });
    await applyMessage(answer, false);
    setState("labels-changed", false);
    CT.toast("Message regenerated");
  }

  async function copyMessage() {
    try {
      await navigator.clipboard.writeText(byId("message-text").value);
      CT.toast("Copied");
    } catch (_) {
      CT.toast("Couldn't copy");
    }
  }

  function clearRewrite() {
    byId("rewrite-before").textContent = "";
    byId("rewrite-after").textContent = "";
    byId("rewrite-use").hidden = true;
    byId("rewrite-error").hidden = true;
    byId("rewrite-new").hidden = true;
    byId("rewrite-failed").hidden = true;
    byId("rewrite-failed").textContent = "";
  }

  function showRewriteError(text) {
    const line = byId("rewrite-error");
    line.textContent = text;
    line.hidden = false;
  }

  function reasonWords(reason) {
    if (reason === "nothing_to_ask") {
      return "Nothing to ask for from your playbook. This only means the contract matches your playbook. It doesn't mean it's safe to sign.";
    }
    return null;
  }

  // The words of a code that the dialog shows in place (question 7 (a) and (d)); null for other codes.
  function dialogWords(code) {
    const table = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
    return Object.prototype.hasOwnProperty.call(table, code) ? table[code] : null;
  }

  // Closing the dialog while the call waits sends one cancel. The run counter drops the late answer.
  // The run counter makes the late answer stale, so the finally block does not clear the line:
  // the line is cleared here.
  function closeRewriteDialog() {
    if (!state.rewriteWaiting) return;
    state.rewriteWaiting = false;
    state.rewriteRun += 1;
    setState("checking", false);
    call("cancel", { review_id: reviewId }).catch(() => {});
  }

  async function rewriteWithAi(confirmed = []) {
    clearRewrite();
    setState("checking", true);
    const run = state.rewriteRun + 1;
    state.rewriteRun = run;
    state.rewriteWaiting = true;
    try {
      const params = { review_id: reviewId };
      if (confirmed.length) params.confirmed = confirmed;
      const answer = await call("rewrite_message", params);
      if (run !== state.rewriteRun || !answer) return;
      if (answer.result === "rewritten") {
        byId("rewrite-before").textContent = String(answer.before == null ? "" : answer.before);
        byId("rewrite-after").textContent = String(answer.after == null ? "" : answer.after);
        byId("rewrite-use").hidden = false;
      } else if (answer.result === "not_allowed") {
        const text = reasonWords(answer.reason);
        if (text === null) goToError(answer.reason);
        else showRewriteError(text);
      } else if (answer.result === "failed") {
        byId("rewrite-failed").textContent = words("rewrite_failed");
        byId("rewrite-failed").hidden = false;
      } else if (answer.result === "needs_confirmation") {
        const items = (answer.new_items || []).map(one => one.text);
        state.newItems = items;
        byId("rewrite-new-text").textContent = CT_TEXT.new_details.replace("[items]", items.join(", "));
        byId("rewrite-new").hidden = false;
      }
    } catch (error) {
      if (run !== state.rewriteRun) return;
      const code = error && error.code ? error.code : "unknown";
      const words = dialogWords(code);
      if (words !== null) showRewriteError(words);
      else goToError(code);
    } finally {
      if (run === state.rewriteRun) {
        state.rewriteWaiting = false;
        setState("checking", false);
      }
    }
  }

  async function useRewrite() {
    const after = byId("rewrite-after").textContent;
    const answer = await call("edit_message", { review_id: reviewId, text: after });
    await applyMessage(answer, false);
    byId("rewrite-ai-dialog").close();
  }

  function setFormat(name) {
    state.report.format = name;
    for (const button of document.querySelectorAll("[data-report]")) {
      button.setAttribute("aria-pressed", String(button.dataset.report === name));
    }
    byId("report-full").hidden = name !== "full";
  }

  function suggestedName() {
    const cleaned = String(state.reviewName || "review")
      .replace(/[^A-Za-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "");
    const name = cleaned || "review";
    return name + (state.report.format === "full" ? "-full.pdf" : "-summary.pdf");
  }

  function noticeWords(notice) {
    if (notice === "report_unchecked") {
      const left = Math.max(Number(state.view.total || 0) - Number(state.view.checked || 0), 0);
      return words("report_unchecked", { count: left });
    }
    if (notice === "report_glyphs") return words("report_glyphs");
    return null;
  }

  function showReport(answer) {
    CT.toast("Saved");
    const lines = byId("report-lines");
    const unknown = byId("report-unknown");
    lines.replaceChildren();
    unknown.replaceChildren();
    for (const notice of answer.notices || []) {
      // The dialog showed this one before the user chose to save (ux-copy 4.8).
      if (notice === "report_notice") continue;
      const text = noticeWords(notice);
      const row = make("li");
      if (text === null) {
        row.textContent = String(notice);
        unknown.append(row);
      } else {
        row.textContent = text;
        lines.append(row);
      }
    }
    byId("report-details").hidden = unknown.children.length === 0;
  }

  function showReportError(code) {
    const line = byId("report-error");
    if (code === "report_not_ready") {
      line.textContent = words("report_not_ready", { id: reviewId });
    } else {
      const path = state.report.path;
      const folder = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : path;
      line.textContent = words("report_folder_missing", { folder });
    }
    line.hidden = false;
  }

  async function buildReport(path, force) {
    try {
      const answer = await call("build_report", {
        review_id: reviewId,
        output: path,
        format: state.report.format,
        include_notes: byId("include-notes").checked,
        force,
      });
      if (answer) showReport(answer);
    } catch (error) {
      const code = error && error.code;
      if (code === "report_exists" && !force) {
        state.report.path = path;
        byId("replace-report").showModal();
        return;
      }
      if (code === "report_folder_missing" || code === "report_not_ready") {
        showReportError(code);
        return;
      }
      goToError(code || "unknown");
    }
  }

  async function saveReport() {
    const path = await CT_BRIDGE.saveFile(suggestedName());
    if (!path) return;
    await buildReport(String(path), false);
  }

  function drawUnchecked() {
    const checked = Number(state.view.checked || 0);
    const total = Number(state.view.total || 0);
    const left = Math.max(total - checked, 0);
    const line = words("unchecked", { n: left });
    byId("unchecked-count").textContent = line;
    byId("unchecked-title").textContent = line;
    setState("unchecked", left > 0);
  }

  async function load() {
    const view = await call("get_review_view", { review_id: reviewId });
    state.view = (view && view.view) || {};
    // The practice review never uses the AI.
    byId("rewrite-ai").hidden = Boolean(state.view.practice);
    const review = await call("get_review", { review_id: reviewId });
    state.reviewName = (((review || {}).review || {}).row || {}).name || "";
    byId("report-name").textContent = state.reviewName;
    CT_LIVE.run(CT_TABS.open(reviewId, state.reviewName, "output.html"));
    const message = await call("get_message", { review_id: reviewId });
    await applyMessage(message, true, { names: true });
    drawUnchecked();
  }

  function wire() {
    for (const button of document.querySelectorAll("[data-tone]")) {
      button.addEventListener("click", () => {
        CT_LIVE.run(sendTone(button.dataset.tone));
      });
    }
    byId("to").addEventListener("blur", () => {
      CT_LIVE.run(sendNames());
    });
    byId("from").addEventListener("blur", () => {
      CT_LIVE.run(sendNames());
    });
    byId("message-text").addEventListener("blur", () => {
      CT_LIVE.run(saveText());
    });
    byId("copy-message").addEventListener("click", () => {
      CT_LIVE.run(copyMessage());
    });
    byId("regenerate").addEventListener("click", () => {
      CT_LIVE.run(regenerate());
    });
    byId("labels-keep").addEventListener("click", () => {
      setState("labels-changed", false);
      CT.toast("Message kept");
    });
    byId("labels-regenerate").addEventListener("click", () => {
      CT_LIVE.run(regenerate());
    });
    byId("unchecked-why").addEventListener("click", () => {
      byId("unchecked-dialog").showModal();
    });
    byId("unchecked-continue").addEventListener("click", () => {
      byId("unchecked-dialog").close();
      CT.toast("Continuing with unchecked positions");
    });
    // The button opens the dialog and starts a fresh rewrite, so no item is confirmed yet.
    byId("rewrite-ai").addEventListener("click", () => {
      state.confirmed = [];
      CT_LIVE.run(rewriteWithAi());
    });
    byId("rewrite-confirm").addEventListener("click", () => {
      state.confirmed = [...state.confirmed, ...state.newItems];
      CT_LIVE.run(rewriteWithAi(state.confirmed));
    });
    byId("rewrite-use").addEventListener("click", () => {
      CT_LIVE.run(useRewrite());
    });
    byId("rewrite-ai-dialog").addEventListener("close", closeRewriteDialog);
    for (const button of document.querySelectorAll("[data-report]")) {
      button.addEventListener("click", () => {
        setFormat(button.dataset.report);
      });
    }
    byId("include-notes").addEventListener("change", () => {
      byId("report-notes").hidden = !byId("include-notes").checked;
    });
    for (const id of ["save-pdf", "both-save-pdf"]) {
      byId(id).addEventListener("click", () => byId("save-pdf-dialog").showModal());
    }
    byId("save-pdf-yes").addEventListener("click", () => {
      byId("save-pdf-dialog").close();
      CT_LIVE.run(saveReport());
    });
    byId("open-report").addEventListener("click", () => {
      byId("tab-report").click();
    });
    byId("replace-report-yes").addEventListener("click", () => {
      byId("replace-report").close();
      CT_LIVE.run(buildReport(state.report.path, true));
    });
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    try {
      await load();
    } catch (error) {
      goToError(error && error.code ? error.code : "unknown");
    }
  }

  // The three links back to the review name this review, so they open it.
  function linkBackToReview() {
    const link = "review.html?review=" + encodeURIComponent(reviewId);
    const dialogLink = byId("unchecked-dialog").querySelector("a");
    for (const element of [byId("back-to-review"), byId("unchecked-back"), dialogLink]) {
      element.setAttribute("href", link);
    }
  }

  wire();
  if (reviewId === null || !REVIEW_ID.test(reviewId)) {
    goToError("unknown");
  } else {
    linkBackToReview();
    CT_LIVE.run(main());
  }
})();
