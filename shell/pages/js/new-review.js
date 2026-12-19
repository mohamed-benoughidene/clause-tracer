// New review: the contract file or pasted text, and the playbook.
(function () {
  const state = {
    file: "no-file",
    warnings: [],
    playbook: [],
    noKey: false,
    offline: !navigator.onLine,
    reviewId: null,
    row: null,
    playbooks: [],
    chosen: null,
  };
  let pasteMode = false;

  function sync() {
    const names = [];
    if (state.noKey) names.push("no-key");
    if (state.offline) names.push("offline");
    if (state.file) names.push(state.file);
    names.push(...state.warnings, ...state.playbook);
    CT_LIVE.setStates(names);
  }

  function makeReviewId() {
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  }

  function fileLine(read) {
    const pages = Array.isArray(read.pages) ? read.pages.length : 0;
    if (pages) return pages + (pages === 1 ? " page" : " pages");
    return "read on this computer";
  }

  function playbookStates(row) {
    const names = [];
    const draftId = row ? row.playbook_id : null;
    const ids = state.playbooks.map(playbook => playbook.id);
    if (draftId && !ids.includes(draftId)) names.push("playbook-deleted");
    const hasStarter = state.playbooks.some(playbook => playbook.starter);
    const onlyStarter = state.playbooks.length === 1 && hasStarter;
    if (onlyStarter && !state.chosen) names.push("first-run");
    const entry = state.playbooks.find(playbook => playbook.id === (state.chosen || draftId));
    if (hasStarter && entry && !entry.starter && entry.customer_id === null) {
      names.push("copied-starter");
    }
    return names;
  }

  function applyDraft(review) {
    const one = review && review.review ? review.review : {};
    const read = (one.derived && one.derived.read) || {};
    const codes = (read.warnings || []).map(warning => warning.code);
    const tracked = read.tracked_changes || [];
    const warnings = [];
    if (codes.includes("scanned_page")) warnings.push("mixed");
    if (codes.includes("pdf_copy_off")) warnings.push("copy-off");
    if (codes.includes("not_english")) warnings.push("not-english");
    if (tracked.length) warnings.push("tracked-changes");
    state.row = one.row || null;
    state.file = null;
    state.warnings = warnings;
    state.playbook = playbookStates(state.row);
    sync();
    CT_LIVE.render(document.getElementById("file-panel"), {
      file_name: (state.row && state.row.name) || "",
      file_line: fileLine(read),
    });
  }

  function stateForError(code, context) {
    if (code === "scanned_pdf") return "scanned";
    if (code === "input_too_large") {
      if ("words" in context) return "too-many-words";
      if ("size_bytes" in context || "size_chars" in context) return "too-large";
      return null;
    }
    if (code === "empty_input") return "empty";
    if (code === "not_text") return "not-text";
    if (code === "old_word_file") return "old-word";
    if (code === "encrypted_pdf") return "locked";
    return null;
  }

  function applyError(code, context) {
    const name = stateForError(code, context);
    if (name) {
      state.file = name;
      state.warnings = [];
      state.playbook = [];
      sync();
      return;
    }
    window.location.href = "error.html?code=" + encodeURIComponent(String(code));
  }

  async function makeDraft(source) {
    state.reviewId = makeReviewId();
    const params = Object.assign({ review_id: state.reviewId }, source);
    if (state.chosen) params.playbook_id = state.chosen;
    try {
      await CT_BRIDGE.call("create_draft", params);
      const review = await CT_BRIDGE.call("get_review", { review_id: state.reviewId });
      applyDraft(review);
    } catch (error) {
      applyError(error.code, error.context || {});
    }
  }

  function showPaste(on) {
    pasteMode = on;
    document.getElementById("paste-panel").hidden = !on;
    document.querySelector(".dropzone").hidden = on;
    if (on) {
      document.getElementById("file-panel").hidden = true;
      CT_LIVE.setStates([]);
    } else {
      sync();
    }
  }

  function fillPlaybooks() {
    const select = document.getElementById("playbook");
    select.textContent = "";
    for (const playbook of state.playbooks) {
      const option = document.createElement("option");
      option.value = playbook.id;
      option.textContent = playbook.name || playbook.id;
      select.appendChild(option);
    }
  }

  CT_LIVE.on("pick-file", function () {
    void (async function () {
      const path = await CT_BRIDGE.pickFile();
      if (!path) return;
      await makeDraft({ path: path });
    })();
  });

  CT_LIVE.on("mode-file", function () {
    showPaste(false);
  });
  CT_LIVE.on("mode-paste", function () {
    showPaste(true);
  });
  CT_LIVE.on("add-party", function () {
    const dialog = document.getElementById("add-party");
    if (dialog) dialog.showModal();
  });

  CT_LIVE.on("continue", function () {
    void (async function () {
      if (!pasteMode) return;
      const text = document.getElementById("paste-inline").value;
      if (!text.trim()) return;
      await makeDraft({ text: text });
    })();
  });

  document.getElementById("playbook").addEventListener("change", function (event) {
    state.chosen = event.target.value;
    state.playbook = playbookStates(state.row);
    sync();
  });

  window.addEventListener("offline", function () {
    state.offline = true;
    sync();
  });
  window.addEventListener("online", function () {
    state.offline = false;
    sync();
  });

  void (async function () {
    await CT_BRIDGE.ready();
    const key = await CT_BRIDGE.call("check_key");
    state.noKey = !(key && key.has_key);
    const list = await CT_BRIDGE.call("list_playbooks");
    state.playbooks = (list && list.playbooks) || [];
    fillPlaybooks();
    sync();
  })();
})();
