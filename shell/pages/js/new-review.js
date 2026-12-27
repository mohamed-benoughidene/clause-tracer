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
    saved: null,
  };
  const partyRows = [];
  let pasteMode = false;

  // Copy a starter returns here with the draft's id, so a loaded file is kept.
  function starterLink() {
    const link = document.getElementById("copy-starter-link");
    const review = state.saved ? "&review=" + state.saved : "";
    link.setAttribute("href", "starter-preview.html?from=new-review" + review);
  }

  // The one place that decides which notices and Continue buttons show.
  function sync() {
    starterLink();
    const names = [];
    if (state.noKey) names.push("no-key");
    if (state.offline) names.push("offline");
    if (state.file) names.push(state.file);
    if (!pasteMode) names.push(...state.warnings);
    if (pasteMode && !pasteBox().value.trim()) names.push("paste-empty");
    names.push(...state.playbook);
    CT_LIVE.setStates(names);
    document.getElementById("paste-panel").hidden = !pasteMode;
    document.querySelector(".dropzone").hidden = pasteMode;
    document.getElementById("file-panel").hidden = pasteMode || names.includes("no-file");
  }

  function pasteBox() {
    return document.getElementById("paste-inline");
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
    state.saved = state.reviewId;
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

  // Returns true when the draft was made, false when it ended in an error state.
  async function makeDraft(source) {
    state.reviewId = makeReviewId();
    const params = Object.assign({ review_id: state.reviewId }, source);
    if (state.chosen) params.playbook_id = state.chosen;
    try {
      await CT_BRIDGE.call("create_draft", params);
      const review = await CT_BRIDGE.call("get_review", { review_id: state.reviewId });
      applyDraft(review);
      return true;
    } catch (error) {
      applyError(error.code, error.context || {});
      return false;
    }
  }

  // After a pasted draft is made, the page shows the file, as after a picked file.
  function leavePasteAfterDraft() {
    pasteMode = false;
    sync();
  }

  function showPaste(on) {
    pasteMode = on;
    if (on && state.file === "no-file") state.file = null;
    if (!on && !state.row && !state.file) state.file = "no-file";
    sync();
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

  function field(grid, index, labelText, value) {
    const wrap = document.createElement("div");
    wrap.className = "field";
    const input = document.createElement("input");
    input.className = "input";
    input.id = "party-" + labelText.toLowerCase() + "-" + index;
    input.type = "text";
    input.value = value;
    const label = document.createElement("label");
    label.htmlFor = input.id;
    label.textContent = labelText;
    wrap.append(label, input);
    grid.append(wrap);
    return input;
  }

  function syncPartyValues() {
    for (const party of partyRows) {
      if (party.nameInput) party.name = party.nameInput.value;
      if (party.addressInput) party.address = party.addressInput.value;
    }
  }

  function renderParties() {
    syncPartyValues();
    const list = document.getElementById("party-list");
    list.textContent = "";
    partyRows.forEach(function (party, index) {
      const block = document.createElement("div");
      block.className = "party-block";
      block.setAttribute("role", "group");

      const option = document.createElement("label");
      option.className = "check party-option";
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "party";
      radio.checked = party.yours;
      radio.addEventListener("change", function () {
        partyRows.forEach(function (one, place) {
          one.yours = place === index;
        });
        list.querySelectorAll(".party-option input").forEach(function (input, place) {
          input.checked = place === index;
        });
        list.querySelectorAll(".party-tag").forEach(function (tag, place) {
          tag.textContent = place === index ? "Your party" : "Other side";
        });
      });
      const who = document.createElement("span");
      who.className = "party-who";
      const label = document.createElement("span");
      label.textContent =
        index === 0 ? "Your name" : index === 1 ? "Their name" : "Party " + (index + 1);
      const tag = document.createElement("span");
      tag.className = "party-tag";
      tag.textContent = party.yours ? "Your party" : "Other side";
      who.append(label, tag);
      option.append(radio, who);

      const grid = document.createElement("div");
      grid.className = "party-grid";
      party.nameInput = field(grid, index, "Name", party.name);
      party.addressInput = field(grid, index, "Address", party.address || "");

      block.append(option, grid);
      list.append(block);
    });
  }

  function addParty(name, address) {
    partyRows.push({ name: name, address: address, yours: false });
    renderParties();
  }

  function parties() {
    return partyRows.map(function (party) {
      const address = party.addressInput.value.trim();
      return {
        name: party.nameInput.value.trim(),
        address: address || null,
        yours: party.yours,
      };
    });
  }

  function refusalWords(code, context) {
    const table = (window.CT_TEXT && window.CT_TEXT.privacy_refusals) || {};
    let text = table[code] || code;
    for (const [key, value] of Object.entries(context || {})) {
      text = text.split("[" + key + "]").join(String(value));
    }
    return text;
  }

  function showRefusal(code, context) {
    const stack = document.querySelector(".notices");
    const notice = document.createElement("div");
    notice.className = "notice warn";
    notice.setAttribute("role", "note");
    const body = document.createElement("div");
    body.className = "notice-body";
    const line = document.createElement("p");
    line.textContent = refusalWords(code, context);
    body.append(line);
    notice.append(body);
    stack.append(notice);
  }

  CT_LIVE.on("pick-file", function () {
    CT_LIVE.run(async function () {
      const path = await CT_BRIDGE.pickFile();
      if (!path) return;
      await makeDraft({ path: path });
    });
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

  CT_LIVE.on("add-party-ok", function () {
    const name = document.getElementById("add-name").value.trim();
    if (!name) return;
    addParty(name, document.getElementById("add-address").value.trim());
  });

  CT_LIVE.on("continue", function () {
    CT_LIVE.run(async function () {
      if (pasteMode) {
        const text = pasteBox().value;
        if (!text.trim()) return;
        const made = await makeDraft({ text: text });
        if (made) leavePasteAfterDraft();
        return;
      }
      if (!state.reviewId) return;
      try {
        await CT_BRIDGE.call("update_draft", {
          review_id: state.reviewId,
          playbook_id: document.getElementById("playbook").value,
          parties: parties(),
          confirm: false,
        });
        window.location.href = "contract-check.html?review=" + state.reviewId;
      } catch (error) {
        if (error.code === "party_needs_name") {
          showRefusal(error.code, error.context || {});
          return;
        }
        applyError(error.code, error.context || {});
      }
    });
  });

  pasteBox().addEventListener("input", sync);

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

  // The playbook that a copy of the starter returned with, when the list holds it.
  function requestedPlaybook(playbooks) {
    const id = new URLSearchParams(window.location.search).get("playbook");
    if (!id || !/^[0-9a-f]{32}$/.test(id)) return null;
    return playbooks.some(playbook => playbook.id === id) ? id : null;
  }

  function startParties() {
    partyRows.length = 0;
    partyRows.push({ name: "", address: "", yours: true });
    partyRows.push({ name: "", address: "", yours: false });
    renderParties();
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    const key = await CT_BRIDGE.call("check_key");
    state.noKey = !(key && key.has_key);
    const list = await CT_BRIDGE.call("list_playbooks");
    state.playbooks = (list && list.playbooks) || [];
    fillPlaybooks();
    const picked = requestedPlaybook(state.playbooks);
    if (picked) {
      state.chosen = picked;
      document.getElementById("playbook").value = picked;
    }
    state.playbook = playbookStates(state.row);
    if (state.reviewId) {
      try {
        const review = await CT_BRIDGE.call("get_review", { review_id: state.reviewId });
        applyDraft(review);
      } catch (error) {
        applyError(error.code, error.context || {});
        return;
      }
    }
    sync();
  }

  startParties();
  const reviewQuery = new URLSearchParams(window.location.search).get("review");
  const reviewIdIsBad = reviewQuery !== null && !/^[0-9a-f]{32}$/.test(reviewQuery);
  if (reviewIdIsBad) {
    window.location.href = "error.html?code=unknown";
  } else {
    if (reviewQuery !== null) state.reviewId = reviewQuery;
    CT_LIVE.run(main());
  }
})();
