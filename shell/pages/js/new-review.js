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
    // Pasted text is only read by Continue, so the parties are not known before it.
    if (!pasteMode && !partyRows.some(party => party.yours)) names.push("no-party-picked");
    CT_LIVE.setStates(names);
    document.getElementById("paste-panel").hidden = !pasteMode;
    document.querySelector(".dropzone").hidden = pasteMode;
    document.getElementById("file-panel").hidden = pasteMode || names.includes("no-file");
  }

  // What the user typed or picked. The draft does not hold it before Continue.
  function typedForm() {
    return {
      review: state.saved,
      paste_mode: pasteMode,
      text: pasteBox().value,
      playbook: document.getElementById("playbook").value,
      parties: partyRows.map(party => ({
        name: party.nameInput.value,
        address: party.addressInput.value,
        yours: party.yours,
        filledName: party.filledName,
        filledAddress: party.filledAddress,
        foundName: party.foundName,
        role: party.role,
      })),
    };
  }

  // Put back what was typed before "Copy a starter" opened. Gives false when there is nothing for
  // this page, so text of another review never comes here.
  function putBack(form) {
    const isBack = new URLSearchParams(window.location.search).get("kept") === "1";
    if (!isBack || !form || form.review !== (state.reviewId || null)) return false;
    pasteBox().value = form.text;
    document.getElementById("party-list").textContent = "";
    partyRows.splice(0, partyRows.length, ...form.parties);
    partyRows.forEach(makeBlock);
    showParties();
    if (state.playbooks.some(playbook => playbook.id === form.playbook)) {
      state.chosen = form.playbook;
      document.getElementById("playbook").value = form.playbook;
    }
    if (form.paste_mode) showPaste(true);
    return true;
  }

  function pasteBox() {
    return document.getElementById("paste-inline");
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

  function applyDraft(review, keepParties) {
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
    if (!keepParties) fillParties(one.draft);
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
    const reviewId = CT_BRIDGE.makeReviewId();
    state.reviewId = reviewId;
    clearFilled();
    const params = Object.assign({ review_id: reviewId }, source);
    if (state.chosen) params.playbook_id = state.chosen;
    try {
      await CT_BRIDGE.call("create_draft", params);
      const review = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      // Another contract was loaded while this one was read.
      if (state.reviewId !== reviewId) return false;
      applyDraft(review);
      return true;
    } catch (error) {
      if (state.reviewId !== reviewId) return false;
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

  // One block for each party. `filledName` and `filledAddress` are the values that the app read in
  // the contract and put in the fields. A field that holds anything else was typed by the user, and
  // typed text stays. `foundName` and `role` are how the contract names the party.
  function newParty(name, address) {
    const unread = { filledName: "", filledAddress: "", foundName: "", role: "" };
    return Object.assign({ name: name, address: address, yours: false }, unread);
  }

  function valueOf(input) {
    return input.value.trim();
  }

  function isEmpty(party) {
    return valueOf(party.nameInput) === "" && valueOf(party.addressInput) === "";
  }

  function hasFilledName(party) {
    return party.filledName !== "" && valueOf(party.nameInput) === party.filledName;
  }

  function hasFilledAddress(party) {
    return party.filledAddress !== "" && valueOf(party.addressInput) === party.filledAddress;
  }

  // The party as the contract names it, or the general words when the app does not know the name.
  function partyLabel(party, index) {
    if (party.foundName !== "" && valueOf(party.nameInput) === party.foundName) {
      return party.foundName + (party.role ? " (\u201c" + party.role + "\u201d)" : "");
    }
    return index === 0 ? "Your name" : index === 1 ? "Their name" : "Party " + (index + 1);
  }

  // The labels, the tags and the line about the filled fields.
  function showParties() {
    const isPicked = partyRows.some(party => party.yours);
    partyRows.forEach(function (party, index) {
      party.radio.checked = party.yours;
      party.label.textContent = partyLabel(party, index);
      party.tag.hidden = !isPicked;
      party.tag.textContent = party.yours ? "Your party" : "Other side";
    });
    document.getElementById("party-filled").hidden = !partyRows.every(hasFilledName);
  }

  function syncParties() {
    showParties();
    sync();
  }

  function makeBlock(party, index) {
    const block = document.createElement("div");
    block.className = "party-block";
    block.setAttribute("role", "group");

    const option = document.createElement("label");
    option.className = "check party-option";
    party.radio = document.createElement("input");
    party.radio.type = "radio";
    party.radio.name = "party";
    party.radio.addEventListener("change", function () {
      for (const one of partyRows) one.yours = one === party;
      syncParties();
    });
    const who = document.createElement("span");
    who.className = "party-who";
    party.label = document.createElement("span");
    party.label.id = "party-label-" + index;
    block.setAttribute("aria-labelledby", party.label.id);
    party.tag = document.createElement("span");
    party.tag.className = "party-tag";
    who.append(party.label, party.tag);
    option.append(party.radio, who);

    const grid = document.createElement("div");
    grid.className = "party-grid";
    party.nameInput = field(grid, index, "Name", party.name);
    party.addressInput = field(grid, index, "Address", party.address || "");
    party.nameInput.addEventListener("input", syncParties);

    block.append(option, grid);
    document.getElementById("party-list").append(block);
  }

  function addParty(name, address) {
    const party = newParty(name, address);
    partyRows.push(party);
    makeBlock(party, partyRows.length - 1);
    syncParties();
    return party;
  }

  // Another contract: the values that the app read in the last one go, and typed text stays.
  function clearFilled() {
    for (const party of partyRows) {
      if (hasFilledName(party)) {
        party.nameInput.value = "";
        // The pick was for that name, so it goes with it.
        party.yours = false;
      }
      if (hasFilledAddress(party)) party.addressInput.value = "";
      Object.assign(party, { filledName: "", filledAddress: "", foundName: "", role: "" });
    }
    const kept = partyRows.filter((party, index) => index < 2 || !isEmpty(party));
    if (kept.length < partyRows.length) {
      for (const party of kept) {
        party.name = party.nameInput.value;
        party.address = party.addressInput.value;
      }
      document.getElementById("party-list").textContent = "";
      partyRows.splice(0, partyRows.length, ...kept);
      partyRows.forEach(makeBlock);
    }
    syncParties();
  }

  // Put one party of the engine in a block. A field with typed text is not touched.
  function fillBlock(party, one) {
    const address = one.address || "";
    if (valueOf(party.nameInput) === "") {
      party.nameInput.value = one.name;
      // An empty block had no party, so a pick made on it says nothing about this name.
      party.yours = false;
      party.filledName = one.name_found ? one.name : "";
    }
    if (valueOf(party.addressInput) === "") {
      party.addressInput.value = address;
      party.filledAddress = one.address_found ? address : "";
    }
    party.foundName = one.name_found ? one.name : "";
    party.role = one.role || "";
  }

  // The saved parties of the draft, or those of the opening lines when none is saved.
  function fillParties(draft) {
    const given = (draft && draft.parties) || { source: "contract", parties: [] };
    const free = partyRows.slice();
    const waiting = [];
    // A name that the user typed already keeps its block.
    for (const one of given.parties) {
      const same = free.findIndex(party => valueOf(party.nameInput) === one.name);
      if (same < 0) {
        waiting.push([one, null]);
      } else {
        waiting.push([one, free.splice(same, 1)[0]]);
      }
    }
    const empty = free.filter(isEmpty);
    const hadPick = partyRows.some(party => party.yours && !isEmpty(party));
    for (const [one, typed] of waiting) {
      const party = typed || empty.shift() || addParty("", "");
      fillBlock(party, one);
      if (one.yours && !hadPick) {
        for (const other of partyRows) other.yours = other === party;
      }
    }
    syncParties();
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

  document.getElementById("copy-starter-link").addEventListener("click", function (event) {
    event.preventDefault();
    const href = event.currentTarget.href;
    CT_LIVE.run(async function () {
      await CT_BRIDGE.keepForm(typedForm());
      window.location.href = href;
    });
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

  // The playbook that a copy of the starter returned with, when the list holds it.
  function requestedPlaybook(playbooks) {
    const id = new URLSearchParams(window.location.search).get("playbook");
    if (!id || !/^[0-9a-f]{32}$/.test(id)) return null;
    return playbooks.some(playbook => playbook.id === id) ? id : null;
  }

  function startParties() {
    for (const index of [0, 1]) {
      partyRows.push(newParty("", ""));
      makeBlock(partyRows[index], index);
    }
    showParties();
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    const key = await CT_BRIDGE.call("check_key");
    state.noKey = !(key && key.has_key);
    // Taken on every visit, so text that nobody came back for is forgotten.
    const form = await CT_BRIDGE.takeForm();
    const list = await CT_BRIDGE.call("list_playbooks");
    state.playbooks = (list && list.playbooks) || [];
    fillPlaybooks();
    const isPutBack = putBack(form);
    const picked = requestedPlaybook(state.playbooks);
    if (picked) {
      state.chosen = picked;
      document.getElementById("playbook").value = picked;
    }
    state.playbook = playbookStates(state.row);
    if (state.reviewId) {
      try {
        const review = await CT_BRIDGE.call("get_review", { review_id: state.reviewId });
        applyDraft(review, isPutBack);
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
