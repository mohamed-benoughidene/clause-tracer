// Review: the sheets of the contract, the label column, the detail panel and Done.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const SAFE_ID = /[^A-Za-z0-9.()_-]/g;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const SHORT = {
    walk_away: "walk",
    unsure: "unsure",
    acceptable: "acceptable",
    preferred: "preferred",
  };
  // What a suggestion card adds for a wording with no label.
  const SUGGESTION_WORD = { unsure: " · Unsure", not_rechecked: " · Not re-checked" };
  const LEVEL_WORD = {
    walk_away: "Walk-away",
    unsure: "Unsure",
    acceptable: "Acceptable",
    preferred: "Preferred",
  };
  const ICONS = {
    walk_away: "i-x",
    unsure: "i-help",
    acceptable: "i-approx",
    preferred: "i-check",
  };
  const GROUPS = [
    ["walk_away", "group-walk", "list-walk", "count-walk"],
    ["unsure", "group-unsure", "list-unsure", "count-unsure"],
    ["acceptable", "group-acceptable", "list-acceptable", "count-acceptable"],
    ["preferred", "group-preferred", "list-preferred", "count-preferred"],
  ];
  const ZOOMS = [100, 125, 150];
  const PIE_CIRCUIT = 21.99;
  const query = new URLSearchParams(window.location.search);
  let reviewId = query.get("review");
  const state = {
    review: null,
    view: null,
    positions: [],
    selected: null,
    arrived: null,
    unticked: [],
    zoom: 0,
    open: null,
    states: new Set(),
    // Engine offsets count code points; JS slices count UTF-16 units. Set once per load.
    offsets: [0],
    // Counts each panel draw, so a draw that was overtaken by a newer one does nothing.
    draws: 0,
    // The open rewrite dialog: its clause, the wording that was checked, and the new personal
    // details that the engine named and that the user confirmed.
    rewrite: null,
    // The saved suggestions and the one to remove.
    suggestions: [],
    removeClause: null,
    // The missing point whose new clause the user removes; null for a suggestion.
    removePosition: null,
    // The "Read first" row that is open, and how many pieces of hidden text "Show me" has shown.
    warning: null,
    hiddenShown: 0,
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function make(tag, className) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    return element;
  }

  function svgIcon(id, className) {
    const icon = document.createElementNS(SVG_NS, "svg");
    if (className) icon.setAttribute("class", className);
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#" + id);
    icon.append(use);
    return icon;
  }

  function words(key, values) {
    const table = (window.CT_TEXT && window.CT_TEXT.review) || {};
    let text = table[key] || "";
    for (const [name, value] of Object.entries(values || {})) {
      text = text.split("[" + name + "]").join(String(value));
    }
    return text;
  }

  function applyStates() {
    CT_LIVE.setStates([...state.states]);
  }

  function setState(name, on) {
    if (on) state.states.add(name);
    else state.states.delete(name);
    applyStates();
  }

  function clauseElementId(clauseId) {
    return "c-" + String(clauseId).replace(SAFE_ID, "_");
  }

  // Build the map once per load: index k is the UTF-16 offset of code point k.
  function buildOffsets(text) {
    const map = [0];
    let units = 0;
    for (const character of text) {
      units += character.length;
      map.push(units);
    }
    return map;
  }

  // Turn an engine offset (code points) into a JS string offset (UTF-16 units).
  function utf16(index) {
    const last = state.offsets.length - 1;
    return state.offsets[Math.min(Math.max(index, 0), last)];
  }

  function clauses() {
    return (state.review && state.review.derived && state.review.derived.split) || [];
  }

  function clauseOf(clauseId) {
    return clauses().find(clause => clause.id === clauseId) || null;
  }

  // "§ 4.1 · Fees", or only the heading when the clause has no number. Never the internal id.
  function clauseTitle(clause) {
    if (!clause) return "";
    const number = clause.number ? "§ " + clause.number : "";
    return [number, clause.heading || ""].filter(Boolean).join(" · ");
  }

  function positionOf(positionId) {
    return state.positions.find(position => position.position_id === positionId) || null;
  }

  function isChecked(position) {
    return Boolean(position.check && position.check.decision);
  }

  // What a screen reader says after the name of a label (ux-copy 4.7, "Pin names").
  function checkedWords(position) {
    return isChecked(position) ? ", checked" : ", not checked";
  }

  // The sheets: one block for each clause, in order, 40 to a page.
  function drawSheets() {
    const sheets = byId("sheets");
    sheets.replaceChildren();
    const read = state.review.derived.read || {};
    const source = read.text || "";
    const hidden = (read.hidden || [])
      .map(entry => entry.span)
      .filter(span => span)
      .map(span => ({ start: utf16(span.start), end: utf16(span.end) }))
      .sort((a, b) => a.start - b.start);
    let section = null;
    clauses().forEach((clause, index) => {
      if (index % 40 === 0) {
        section = make("section", "page sheet");
        section.id = "page-" + (Math.floor(index / 40) + 1);
        sheets.append(section);
      }
      section.append(clauseBlock(clause, source, hidden));
    });
    byId("page-counter").textContent = "1 / " + (sheets.children.length || 1);
    drawThumbs();
    drawPins();
  }

  function clauseBlock(clause, source, hidden) {
    const block = make("p", "clause");
    block.id = clauseElementId(clause.id);
    block.dataset.id = String(clause.id);
    const slot = make("span", "slot");
    const number = make("span", "num");
    number.textContent = clause.number == null ? "" : String(clause.number);
    const text = make("span", "text");
    const end = utf16(clause.span.end);
    const start = CT_LIVE.bodyStart(source, utf16(clause.span.start), end, clause.number, hidden);
    block.dataset.start = String(start);
    let cursor = start;
    for (const span of hidden) {
      if (span.end <= start || span.start >= end) continue;
      const from = Math.max(span.start, start);
      const to = Math.min(span.end, end);
      if (to <= Math.max(from, cursor)) continue;
      if (from > cursor) text.append(document.createTextNode(source.slice(cursor, from)));
      const mark = make("mark", "hidden-text");
      mark.textContent = source.slice(from, to);
      text.append(mark);
      cursor = to;
    }
    text.append(document.createTextNode(source.slice(cursor, end)));
    block.append(slot, number, text);
    return block;
  }

  function drawThumbs() {
    const thumbs = byId("thumbs");
    thumbs.replaceChildren();
    for (const section of byId("sheets").children) {
      const link = make("a");
      link.href = "#" + section.id;
      link.textContent = String(section.id).replace("page-", "");
      thumbs.append(link);
    }
  }

  // Remove the pins and the washes, so the sheets can be drawn again after a change.
  function clearSheetMarks() {
    for (const pin of document.querySelectorAll("#sheets .pin")) pin.remove();
    for (const block of document.querySelectorAll("#sheets .clause")) {
      block.classList.remove("wash-walk", "wash-unsure", "walk", "unsure");
    }
  }

  function drawPins() {
    clearSheetMarks();
    for (const position of state.positions) {
      const first = (position.clause_ids || [])[0];
      if (!first) continue;
      const block = byId(clauseElementId(first));
      if (!block) continue;
      const slot = block.querySelector(".slot");
      const pin = make("button", "pin " + (SHORT[position.level] || ""));
      pin.type = "button";
      pin.dataset.id = String(position.position_id);
      pin.textContent = String(position.position_id);
      pin.setAttribute(
        "aria-label",
        "Label " + position.position_id + ": " + (LEVEL_WORD[position.level] || position.level) + checkedWords(position)
      );
      if (position.pencilled) pin.classList.add("pencilled");
      if (isChecked(position)) pin.classList.add("inked");
      pin.addEventListener("click", () => selectPosition(position.position_id));
      if (slot) slot.append(pin);
      for (const clauseId of position.clause_ids || []) {
        const target = byId(clauseElementId(clauseId));
        if (!target) continue;
        // Walk-away wins: a block that holds a walk-away never shows the unsure wash.
        if (position.level === "walk_away") {
          target.classList.add("wash-walk", "walk");
          target.classList.remove("unsure");
        } else if (position.level === "unsure") {
          target.classList.add("wash-unsure");
          if (!target.classList.contains("walk")) target.classList.add("unsure");
        }
      }
    }
  }

  function toggleThumbs() {
    const thumbs = byId("thumbs");
    const toggle = byId("pages-toggle");
    thumbs.hidden = !thumbs.hidden;
    toggle.setAttribute("aria-pressed", thumbs.hidden ? "false" : "true");
  }

  function cycleZoom() {
    state.zoom = (state.zoom + 1) % ZOOMS.length;
    const sheets = byId("sheets");
    sheets.classList.remove("zoom-125", "zoom-150");
    if (ZOOMS[state.zoom] !== 100) sheets.classList.add("zoom-" + ZOOMS[state.zoom]);
    byId("zoom-btn").textContent = ZOOMS[state.zoom] + "% ▾";
  }

  function drawPie(pie, done, total) {
    if (!pie) return;
    const share = total ? done / total : 0;
    const fill = pie.querySelector(".pie-fill");
    if (fill) fill.style.strokeDashoffset = (PIE_CIRCUIT * (1 - share)).toFixed(2);
    pie.classList.toggle("is-full", total > 0 && done === total);
  }

  function uncheckedInOrder() {
    for (const [groupLevel] of GROUPS) {
      for (const position of state.positions) {
        if (position.level === groupLevel && !isChecked(position)) return position;
      }
    }
    return null;
  }

  function drawProgress() {
    const checked = Number(state.view.checked || 0);
    const total = Number(state.view.total || 0);
    drawPie(byId("checked-pie"), checked, total);
    drawPie(byId("title-pie"), checked, total);
    byId("checked-text").textContent = words("checked", { n: checked, total: total });
    const next = uncheckedInOrder();
    byId("all-checked").hidden = next !== null || Boolean(state.view.not_covered_read);
    byId("next-unchecked").hidden = next === null;
    setState("unsure-heavy", Boolean(state.view.unsure_heavy));
  }

  function labelRow(position) {
    const item = make("li");
    item.dataset.pid = position.position_id;
    if (position.position_id === state.selected) item.classList.add("selected");
    if (position.pencilled) item.classList.add("pencilled");
    if (isChecked(position)) item.classList.add("checked", "is-checked");
    const link = make("a");
    link.href = "#detail";
    link.dataset.detail = position.position_id;
    const pin = make("span", "pin " + (SHORT[position.level] || ""));
    if (position.pencilled) pin.classList.add("pencilled");
    if (isChecked(position)) pin.classList.add("inked");
    pin.textContent = String(position.position_id);
    const what = make("span", "what");
    const hidden = make("span", "visually-hidden");
    hidden.textContent = "Position " + position.position_id + " · ";
    what.append(hidden, document.createTextNode(position.topic || ""));
    const ref = make("span", "ref");
    ref.textContent = position.clause_number == null ? "" : "§ " + position.clause_number;
    const checked = make("span", "visually-hidden");
    checked.textContent = checkedWords(position);
    link.append(pin, what, ref, checked);
    link.addEventListener("click", event => {
      event.preventDefault();
      selectPosition(position.position_id);
    });
    item.append(link);
    return item;
  }

  function drawColumn() {
    for (const [groupLevel, groupId, listId, countId] of GROUPS) {
      const list = byId(listId);
      list.replaceChildren();
      const ids = (state.view.groups && state.view.groups[groupLevel]) || [];
      byId(countId).textContent = String(ids.length);
      byId(groupId).dataset.count = String(ids.length);
      for (const id of ids) {
        const position = positionOf(id);
        if (position) list.append(labelRow(position));
      }
    }
    byId("law-line").textContent = (state.view.law_line && state.view.law_line.text) || "";
    drawProgress();
    drawNotCovered();
    drawMissing();
    drawReadFirst();
    drawTabNames();
  }

  function drawTabNames() {
    const missing = (state.view.missing || []).length;
    const grey = (state.view.not_covered || []).length;
    byId("tab-button-labels").textContent = "Labels " + state.positions.length;
    byId("tab-button-grey").textContent = "Not covered " + grey;
    byId("tab-button-missing").textContent = "Missing " + missing;
  }

  function showTab(name) {
    for (const [tab, panel] of [
      ["labels", "tab-labels"],
      ["grey", "tab-grey"],
      ["missing", "tab-missing"],
    ]) {
      const on = tab === name;
      byId(panel).hidden = !on;
      byId("tab-button-" + tab).setAttribute("aria-selected", on ? "true" : "false");
    }
  }

  function drawNotCovered() {
    const list = byId("tab-grey");
    list.replaceChildren();
    const items = state.view.not_covered || [];
    const tick = make("li", "grey-confirm");
    const label = make("label", "check");
    const box = make("input");
    box.type = "checkbox";
    box.id = "grey-read";
    box.checked = Boolean(state.view.not_covered_read);
    box.addEventListener("change", () => {
      CT_LIVE.run(markNotCovered(box.checked));
    });
    const text = make("span");
    text.textContent = "I've read the " + items.length + " not-covered parts";
    label.append(box, text);
    tick.append(label);
    list.append(tick);
    for (const item of items) {
      const row = make("li");
      const link = make("a");
      link.href = "#" + clauseElementId(item.clause_id);
      const number = make("span", "mono");
      const clause = clauseOf(item.clause_id);
      number.textContent = clause && clause.number ? "§ " + clause.number : (clause && clause.heading) || "";
      const what = make("span", "what");
      const type = make("strong");
      type.textContent = item.clause_type;
      const line = String(item.first_line);
      const skip = CT_LIVE.bodyStart(line, 0, line.length, clause && clause.number, []);
      what.append(type, document.createTextNode(" · “" + line.slice(skip) + "”"));
      link.append(number, what);
      row.append(link);
      list.append(row);
    }
  }

  async function markNotCovered(read) {
    const answer = await CT_BRIDGE.call("mark_read", {
      review_id: reviewId,
      position_id: state.positions.length ? state.positions[0].position_id : "",
      read: read,
    });
    state.view.not_covered_read = Boolean(read);
    state.view.checked = answer.checked;
    state.view.total = answer.total;
    drawProgress();
    setDone(answer.status);
  }

  function drawMissing() {
    const box = byId("tab-missing");
    box.replaceChildren();
    const missing = state.view.missing || [];
    const section = make("section", "group");
    const head = make("div", "group-head");
    const title = make("h3");
    title.textContent = "Missing";
    head.append(title);
    section.append(head);
    const list = make("ul", "label-list");
    for (const item of missing) {
      const row = make("li");
      row.dataset.pid = item.position_id;
      const link = make("a");
      link.href = "#detail";
      link.dataset.detail = item.position_id;
      const what = make("span", "what");
      what.textContent = item.topic || "";
      link.append(what);
      link.addEventListener("click", event => {
        event.preventDefault();
        selectPosition(item.position_id);
      });
      row.append(link);
      if (newClauseFor(item.position_id) !== null || levelOf(item.position_id) !== "preferred") {
        row.append(newClauseSlot(item));
      }
      list.append(row);
      // An unconfirmed match has no searches, so it shows no "nothing found" block (owner item 7).
      if ((item.searches || []).length > 0) {
        const searches = make("details", "more");
        const summary = make("summary");
        summary.textContent = "Searched, nothing found · " + item.searches.length;
        searches.append(summary);
        const wordsList = make("ul", "label-list");
        for (const search of item.searches) {
          const one = make("li");
          one.textContent = search;
          wordsList.append(one);
        }
        searches.append(wordsList);
        list.append(searches);
      }
    }
    section.append(list);
    // A clause whose point is no longer in the list (found now, or left the playbook) stays visible,
    // so the user can still remove it. The report still prints it.
    const listed = new Set(missing.map(item => item.position_id));
    for (const saved of state.view.new_clauses || []) {
      if (!listed.has(saved.position_id)) section.append(savedClauseCard(saved, false));
    }
    box.append(section);
  }

  function levelOf(positionId) {
    const position = positionOf(positionId);
    return position ? position.level : null;
  }

  function newClauseFor(positionId) {
    return (state.view.new_clauses || []).find(one => one.position_id === positionId) || null;
  }

  // The clause saved for a missing point, or the button that writes one. A point whose missing
  // level is preferred gets no button: the contract may leave it out.
  function newClauseSlot(item) {
    const slot = make("div", "new-clause-slot");
    const saved = newClauseFor(item.position_id);
    if (saved !== null) {
      slot.append(savedClauseCard(saved, true));
      return slot;
    }
    const add = make("button", "btn btn-sm add-clause");
    add.type = "button";
    add.textContent = words("add_clause");
    add.addEventListener("click", () => openNewClause(item.position_id, item.topic || "", undefined));
    slot.append(add);
    return slot;
  }

  // A saved new clause: its text, its state and its level. Only a clause whose point is still
  // missing has Edit; a clause outside the list shows its topic, because no row names it.
  function savedClauseCard(saved, editable) {
    const card = make("div", "card stack sug-card new-clause");
    if (!editable && saved.topic) {
      const topic = make("p", "small");
      topic.textContent = saved.topic;
      card.append(topic);
    }
    const quote = make("p", "quote");
    quote.textContent = saved.text;
    // The text has placeholders until the names are restored; Edit waits for them.
    const restored = restoreTexts([saved.text]).then(([whole]) => {
      if (quote.isConnected) quote.textContent = whole;
      return whole;
    });
    CT_LIVE.run(restored);
    card.append(quote);
    if (saved.level) {
      const levelLine = make("p", "small faint");
      levelLine.textContent = "Position " + saved.position_id + ": " + (LEVEL_WORD[saved.level] || saved.level);
      card.append(levelLine);
    }
    if ((saved.flags || []).includes("not_missing")) {
      const note = make("p", "small faint");
      note.textContent = words("clause_not_missing");
      card.append(note);
    }
    const row = make("div", "row");
    const written = make("span", "small faint");
    written.textContent =
      (saved.written_by === "ai" ? "Written with AI" : "Written by you") +
      " · label is information only" +
      (SUGGESTION_WORD[saved.state] || "");
    row.append(written, make("span", "spacer"));
    if (editable) {
      const edit = make("button", "btn btn-sm edit");
      edit.type = "button";
      edit.textContent = "Edit";
      edit.addEventListener("click", () => {
        CT_LIVE.run(restored.then(text => {
          const position = positionOf(saved.position_id);
          openNewClause(saved.position_id, position ? position.topic : saved.topic || "", text);
        }));
      });
      row.append(edit);
    }
    const remove = make("button", "btn btn-sm remove");
    remove.type = "button";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      state.removeClause = null;
      state.removePosition = saved.position_id;
      byId("remove-sug").showModal();
    });
    row.append(remove);
    card.append(row);
    return card;
  }

  // Keeps the clause that the engine saved or checked for a missing point, in place of the old one.
  function keepNewClause(positionId, clause) {
    const entry = {
      position_id: positionId,
      state: clause.state,
      level: clause.level,
      text: clause.after.text,
      written_by: clause.after.written_by,
      flags: clause.flags || [],
    };
    const list = (state.view.new_clauses || []).filter(one => one.position_id !== positionId);
    list.push(entry);
    state.view.new_clauses = list;
    drawMissing();
  }

  async function removeNewClause(positionId) {
    await CT_BRIDGE.call("discard_new_clause", { review_id: reviewId, position_id: positionId });
    state.view.new_clauses = (state.view.new_clauses || []).filter(one => one.position_id !== positionId);
    drawMissing();
    CT_LIVE.toast("Suggestion removed");
  }

  function readFirstSection() {
    let section = byId("group-read");
    if (!section) {
      section = make("section", "group");
      section.id = "group-read";
      const title = make("h3", "group-title");
      title.id = "g-read";
      title.textContent = "Read first";
      const list = make("ul", "label-list read-first");
      list.id = "read-first";
      section.append(title, list);
      byId("tab-labels").prepend(section);
    }
    return section;
  }

  const isSameWarning = (one, other) =>
    one.warning === other.warning && (one.name || "") === (other.name || "");

  // The row turns faint and gets its tick, and it still opens.
  function showRead(row) {
    row.classList.add("is-read");
    row.querySelector(".tick").replaceChildren(svgIcon("i-check", "icon"));
  }

  // A warning counts as read after its action: "Show me" or "Got it" (Spec 4.4).
  async function markWarningRead(entry) {
    const readFirst = state.view.read_first;
    if ((readFirst.read || []).some(one => isSameWarning(one, entry.warning))) return;
    await CT_BRIDGE.call("mark_warning_read", { review_id: reviewId, ...entry.warning });
    readFirst.read = [...(readFirst.read || []), entry.warning];
    drawReadFirst();
  }

  // The rows of the warnings that can change every result: the row's state, its short name, its
  // icon, and the name the engine keeps its mark under.
  function warningEntries() {
    const readFirst = state.view.read_first || {};
    const entries = [];
    if (readFirst.hidden_text) {
      const count = readFirst.hidden_count;
      const text = count + (count === 1 ? " piece" : " pieces") + " of hidden text";
      const warning = { warning: "hidden_text" };
      entries.push({ state: "warn-hidden", text: text, icon: "i-eye-off", warning: warning });
    }
    for (const name of readFirst.unloaded_documents || []) {
      const warning = { warning: "unloaded_document", name: name };
      entries.push({ state: "doc-missing", text: name + " not loaded", icon: "i-doc", warning: warning });
    }
    if (readFirst.unedited_starter) {
      const text = "Example playbook, unedited";
      const warning = { warning: "unedited_starter" };
      entries.push({ state: "warn-starter", text: text, icon: "i-book", warning: warning });
    }
    return entries;
  }

  function hiddenMarks() {
    return document.querySelectorAll("#sheets mark.hidden-text");
  }

  function openWarning(entry) {
    state.warning = entry;
    if (entry.warning.warning === "unloaded_document") {
      byId("doc-missing-title").textContent = "\u201c" + entry.warning.name + "\u201d isn't loaded";
      byId("doc-missing").showModal();
      return;
    }
    byId("warning-title").textContent = entry.text;
    // Hidden text of a Word header or a comment has no place on the page: nothing is outlined.
    const isUnplaced = entry.warning.warning === "hidden_text" && hiddenMarks().length === 0;
    const shown = isUnplaced ? "hidden_text_unplaced" : entry.warning.warning;
    for (const card of byId("warning").querySelectorAll("[data-warning]")) {
      card.hidden = card.dataset.warning !== shown;
    }
    byId("side-list").hidden = true;
    byId("warning").hidden = false;
    byId("warning-title").focus();
  }

  // Back to the list, with the focus on the row that was opened.
  function closeWarning() {
    byId("warning").hidden = true;
    byId("side-list").hidden = false;
    const at = warningEntries().findIndex(one => isSameWarning(one.warning, state.warning.warning));
    const row = byId("read-first").children[at];
    if (row) row.querySelector("button").focus();
  }

  // The contract goes to a piece of hidden text; with more than one, each click goes to the next.
  function showHiddenText() {
    const marks = hiddenMarks();
    marks[state.hiddenShown % marks.length].scrollIntoView({ block: "center" });
    state.hiddenShown += 1;
    CT_LIVE.run(markWarningRead(state.warning));
  }

  function drawReadFirst() {
    const section = readFirstSection();
    const list = byId("read-first");
    list.replaceChildren();
    const readFirst = state.view.read_first || {};
    const entries = warningEntries();
    for (const entry of entries) {
      state.states.add(entry.state);
      const row = make("li", "warn-row");
      row.dataset.state = entry.state;
      const button = make("button");
      button.type = "button";
      const what = make("span", "what");
      what.textContent = entry.text;
      button.append(svgIcon(entry.icon, "icon"), what, make("span", "tick"), svgIcon("i-chev-right", "icon"));
      button.addEventListener("click", () => openWarning(entry));
      row.append(button);
      if ((readFirst.read || []).some(one => isSameWarning(one, entry.warning))) showRead(row);
      list.append(row);
    }
    byId("group-read").hidden = entries.length === 0;
    applyStates();
  }

  function selectPosition(positionId) {
    state.selected = positionId;
    for (const row of document.querySelectorAll(".label-list li")) {
      row.classList.toggle("selected", row.dataset.pid === positionId);
    }
    openPanel(positionId);
    showClauseOf(positionId);
  }

  // Two columns: the contract stays beside the label. One column: it lies above it.
  function isOneColumn() {
    const columns = getComputedStyle(document.querySelector(".review-body")).gridTemplateColumns;
    return columns.trim().split(/\s+/).length === 1;
  }

  function outlineClause(block) {
    for (const other of document.querySelectorAll("#sheets .clause.focus")) {
      other.classList.remove("focus");
    }
    if (block) block.classList.add("focus");
  }

  // The contract scrolls to the clause of the opened label and outlines it (Spec 4.4). A label with
  // no clause does not scroll. In one column a scroll would take the reader away from the label.
  function showClauseOf(positionId) {
    const position = positionOf(positionId);
    const first = position ? (position.clause_ids || [])[0] : undefined;
    const block = first ? byId(clauseElementId(first)) : null;
    outlineClause(block);
    if (block && !isOneColumn()) block.scrollIntoView({ block: "center" });
  }

  function openPanel(positionId) {
    const position = positionOf(positionId);
    if (!position) return;
    if (state.open !== positionId) {
      byId("detail-body").replaceChildren();
      state.arrived = positionId;
    }
    state.open = positionId;
    byId("detail").hidden = false;
    byId("warning").hidden = true;
    byId("detail-title").textContent = "Position " + positionId + " · " + (position.topic || "");
    byId("side-list").hidden = true;
    CT_LIVE.run(drawPanel(position));
  }

  // The parts of a panel by place (ux-copy 4.7, Order): the card with the label, the blocks of the
  // other level and the question, the check, and the source line that goes into "More".
  const CARD_PARTS = ["lead", "missing_text", "pencilled_line"];
  const CHECK_PARTS = ["what_to_check"];
  const BLOCK_PARTS = ["other_level", "reason", "reading_1", "reading_2", "question", "law", "note"];

  function orderedParts(parts) {
    const pick = names => names.flatMap(name => parts.filter(part => part.part === name));
    const known = [...CARD_PARTS, ...CHECK_PARTS, ...BLOCK_PARTS, "source_line"];
    const unknown = parts.filter(part => !known.includes(part.part));
    return {
      card: pick(CARD_PARTS),
      blocks: [...pick(BLOCK_PARTS), ...unknown],
      check: pick(CHECK_PARTS),
      more: pick(["source_line"]),
    };
  }

  function partElement(part, text) {
    const paragraph = make("p", "panel-part " + part);
    paragraph.dataset.part = part;
    if (part === "what_to_check") {
      paragraph.className = "notice";
      paragraph.append(svgIcon("i-search", "icon"));
    }
    if (part === "question") {
      const strong = make("strong");
      strong.textContent = "Question to ask: ";
      paragraph.append(strong);
    }
    paragraph.append(document.createTextNode(text));
    return paragraph;
  }

  // The practice review: the one label that is wrong on purpose, or null (Spec 14.1, screen 1).
  function plantedFor(positionId) {
    const practice = state.view.practice;
    return practice && practice.position_id === positionId ? practice : null;
  }

  function stampElement(level, pencilled) {
    const stamp = make("span", "stamp " + (SHORT[level] || ""));
    if (pencilled) stamp.classList.add("pencilled");
    const mark = make("span", "mark");
    if (ICONS[level]) mark.append(svgIcon(ICONS[level], null));
    const word = make("span", "word");
    word.textContent = LEVEL_WORD[level] || level;
    stamp.append(mark, word);
    return stamp;
  }

  // The answer takes the place of the panel, so the made-up reason is never shown as a real one.
  function drawAnswer(position, planted) {
    const text = CT_TEXT.review.practice;
    byId("detail-title").textContent = text.title
      .replace("[id]", position.position_id)
      .replace("[topic]", position.topic || "");
    const card = make("div", "detail-card");
    const found = make("p", "note");
    found.textContent = text.found;
    const always = make("p", "small muted");
    always.textContent = text.always_read;
    const evidence = (position.evidence || [])[0];
    const line = make("p", "small faint");
    const quote = make("blockquote", "quote walk");
    if (evidence) {
      const readText = state.review.derived.read.text || "";
      line.textContent = clauseTitle(clauseOf(evidence.clause_id));
      quote.textContent = readText.slice(utf16(evidence.start), utf16(evidence.end));
    }
    const yours = make("p", "small muted");
    yours.textContent = text.your_position;
    card.append(found, always, line, quote, yours);

    const labels = make("div", "row answer-labels");
    for (const [name, stamp] of [
      [text.tool_label, stampElement(position.level, position.pencilled)],
      [text.should_be, stampElement(planted.should_be, false)],
    ]) {
      const part = make("div", "stack");
      const title = make("span", "small faint");
      title.textContent = name;
      part.append(title, stamp);
      labels.append(part);
    }

    const actions = make("div", "stack");
    const isFixed = Boolean(position.check && position.check.your_label === planted.should_be);
    if (!isFixed) {
      const fix = make("button", "btn btn-primary btn-block");
      fix.type = "button";
      fix.id = "fix-planted";
      fix.textContent = text.fix;
      fix.addEventListener("click", CT_LIVE.caught(async () => {
        await decideLabel("changed", planted.should_be, false);
        CT_LIVE.toast(text.fixed);
      }));
      actions.append(fix);
    }
    const back = make("button", "btn btn-block");
    back.type = "button";
    back.textContent = text.back;
    back.addEventListener("click", closePanel);
    actions.append(back);
    byId("detail-body").replaceChildren(card, labels, actions);
  }

  async function drawPanel(position) {
    const planted = plantedFor(position.position_id);
    if (planted) {
      state.draws += 1;
      drawAnswer(position, planted);
      showArrival(position.position_id);
      return;
    }
    state.draws += 1;
    const draw = state.draws;
    const positionId = position.position_id;
    const parts = position.panel || [];
    let texts = parts.map(part => part.text);
    const note = (position.check && position.check.note) || "";
    texts = texts.concat([note]);
    let shown = texts;
    try {
      const answer = await CT_BRIDGE.call("restore_text", { review_id: reviewId, texts });
      if (answer && Array.isArray(answer.texts) && answer.texts.length === texts.length) {
        shown = answer.texts;
      }
    } catch (error) {
      shown = texts;
    }
    // A newer draw has started, or another position is open: this draw is stale.
    if (draw !== state.draws || state.open !== positionId) return;

    const body = byId("detail-body");
    body.replaceChildren();
    const restored = parts.map((part, index) => ({ part: part.part, text: shown[index] }));
    const restoredNote = shown[shown.length - 1] || "";
    const { card: cardParts, blocks, check, more: moreParts } = orderedParts(restored);
    const readText = state.review.derived.read.text || "";
    const decidable = isDecidable(position);

    // Order of ux-copy 4.7: the quote, the label and its lead sentence in one card; then the other
    // level and the question; then "What to check"; then the decision; the note; and "More".
    const card = make("div", "detail-card");
    const first = (position.evidence || [])[0];
    if (first) card.append(evidenceBlock(first, position.level, readText));
    const condition = conditionOf(position);
    if (condition) card.append(evidenceBlock(condition, position.level, readText));
    const links = make("div", "row detail-links");
    const show = make("button", "link");
    show.type = "button";
    show.textContent = "Show on the page";
    show.addEventListener("click", () => {
      if (first) markEvidence(first.clause_id, first.start, first.end);
    });
    links.append(show);
    const clauseId = (position.clause_ids || [])[0];
    if (clauseId) {
      const rewrite = make("button", "link");
      rewrite.type = "button";
      rewrite.id = "rewrite-clause";
      rewrite.textContent = "Rewrite this clause";
      rewrite.addEventListener("click", () => openRewrite(clauseId));
      links.append(rewrite);
    }
    card.append(links);
    const stampRow = make("div", "row");
    stampRow.append(stampElement(position.level, position.pencilled));
    if (position.pencilled) {
      const pencil = make("p", "small muted");
      pencil.textContent = "AI judgment";
      stampRow.append(pencil);
    }
    card.append(stampRow);
    for (const part of cardParts) card.append(partElement(part.part, part.text));
    body.append(card);

    for (const part of blocks) body.append(partElement(part.part, part.text));
    for (const part of check) body.append(partElement(part.part, part.text));

    const decision = make("div", decidable ? "decide-block" : "row");
    if (decidable) {
      const question = make("h3", "h3");
      question.textContent = decisionQuestion(position);
      decision.append(question, decisionChoices(position));
    } else {
      decision.append(othersChoices());
    }
    body.append(decision);

    const undo = make("button", "link");
    undo.type = "button";
    undo.id = "change-undo";
    undo.textContent = "Undo";
    undo.addEventListener("click", () => {
      CT_LIVE.run(decideUndo());
    });
    body.append(undo);

    const noteLink = make("button", "link note-link");
    noteLink.type = "button";
    noteLink.textContent = "Add a note";
    const noteField = make("div", "field");
    noteField.hidden = restoredNote === "";
    noteLink.hidden = restoredNote !== "";
    const noteLabel = make("label", "small");
    noteLabel.textContent = "Note";
    noteLabel.setAttribute("for", "note");
    const noteBox = make("textarea", "input");
    noteBox.id = "note";
    noteBox.placeholder = "Add a note (optional)";
    noteBox.maxLength = 2000;
    noteBox.value = restoredNote;
    noteBox.addEventListener("blur", () => {
      CT_LIVE.run(saveNote(noteBox.value));
    });
    noteLink.addEventListener("click", () => {
      noteLink.hidden = true;
      noteField.hidden = false;
      noteBox.focus();
    });
    noteField.append(noteLabel, noteBox);
    body.append(noteLink, noteField);

    const more = make("details", "more");
    const summary = make("summary");
    summary.textContent = "More";
    more.append(summary);
    for (const part of moreParts) more.append(partElement(part.part, part.text));
    const trailHeading = make("h3", "h3");
    trailHeading.textContent = "Evidence trail";
    const trail = make("ol", "trail");
    for (const evidence of position.evidence || []) {
      const item = make("li");
      item.append(make("span", "knot"));
      const line = make("span", "small faint");
      line.textContent = clauseTitle(clauseOf(evidence.clause_id));
      const quote = make("span", "small muted");
      quote.textContent = readText.slice(utf16(evidence.start), utf16(evidence.end));
      item.append(line, make("br"), quote);
      trail.append(item);
    }
    if ((position.evidence || []).length > 0) more.append(trailHeading, trail);
    body.append(more);
    showArrival(positionId);
  }

  // The three answers of a walk-away or an unsure label (ux-copy 4.7, Decision). They are actions,
  // not yes or no, so the two sides of a change are named by what they do.
  function isDecidable(position) {
    return position.level === "walk_away" || position.level === "unsure";
  }

  function decisionQuestion(position) {
    const clause = clauseOf((position.clause_ids || [])[0]);
    const number = clause && clause.number ? String(clause.number) : "";
    if (position.level === "unsure") {
      return number ? "Read " + number + " on the page. What do you want to do?" : "What do you want to do?";
    }
    return number ? "Read " + number + " on the page. Is this right?" : "Is this right?";
  }

  function decisionAnswer(key, decision, title, small) {
    const button = make("button");
    button.type = "button";
    button.dataset.decision = decision;
    const kbd = make("kbd");
    kbd.textContent = key;
    const span = make("span");
    const strong = make("strong");
    strong.textContent = title;
    const note = make("span", "small muted");
    note.textContent = small;
    span.append(strong, make("br"), note);
    button.append(kbd, span);
    return button;
  }

  function decisionChoices(position) {
    const box = make("div", "decide");
    const walk = position.level === "walk_away";
    const answers = [
      walk
        ? ["looks_right", "Yes, it's a walk-away", "Kept. Goes into the message."]
        : ["ask_about_it", "Ask about it", "Kept. Goes into the message."],
      ["change", walk ? "No, change the label…" : "Change the label…", "Opens Change it."],
      ["does_not_matter", "Doesn't matter for this deal", "Kept. Left out of the message."],
    ];
    answers.forEach(([decision, title, small], index) => {
      const button = decisionAnswer(String(index + 1), decision, title, small);
      if (decision === "change") {
        button.id = "change-it";
        button.addEventListener("click", () => openChange());
      } else {
        button.addEventListener("click", () => {
          CT_LIVE.run(decideLabel(decision, null));
        });
      }
      box.append(button);
    });
    return box;
  }

  // A label that is not walk-away or unsure: Looks right, or Change it (ux-copy 4.7, Decision).
  function othersChoices() {
    const row = make("div", "row");
    const looks = make("button", "btn btn-primary");
    looks.type = "button";
    looks.dataset.decision = "looks_right";
    looks.append(svgIcon("i-check", "icon"), document.createTextNode("Looks right"));
    looks.addEventListener("click", CT_LIVE.caught(async () => {
      await decideLabel("looks_right", null);
      // After the last label the page already says that every position is checked.
      if (uncheckedInOrder()) CT_LIVE.toast("Checked");
    }));
    const change = make("button", "btn");
    change.type = "button";
    change.id = "change-it";
    change.append(svgIcon("i-pencil", "icon"), document.createTextNode("Change it"));
    change.addEventListener("click", () => openChange());
    row.append(looks, change);
    return row;
  }

  // The condition of a conditional yes is the second quote, in the same clause as the first
  // (owner item 2). It is shown in the card, whatever the level.
  function conditionOf(position) {
    const list = position.evidence || [];
    const reasons = position.reasons || [];
    if (!reasons.includes("conditional_yes") || list.length < 2) return null;
    return list[1].clause_id === list[0].clause_id ? list[1] : null;
  }

  function evidenceBlock(evidence, level, readText) {
    const block = make("div", "evidence");
    const line = make("p", "small faint");
    line.textContent = clauseTitle(clauseOf(evidence.clause_id));
    const quote = make("blockquote", "quote " + (SHORT[level] || ""));
    quote.textContent = readText.slice(utf16(evidence.start), utf16(evidence.end));
    if (line.textContent) block.append(line);
    block.append(quote);
    return block;
  }

  // A label that was just opened starts at its top in the window, once its panel is drawn.
  // A redraw of the same label (after a decision) keeps the place the reader is at.
  function showArrival(positionId) {
    if (state.arrived !== positionId) return;
    state.arrived = null;
    byId("detail").scrollIntoView({ block: "start" });
  }

  function markEvidence(clauseId, start, end) {
    const block = byId(clauseElementId(clauseId));
    const clause = clauseOf(clauseId);
    if (!block || !clause) return;
    block.scrollIntoView({ block: "center" });
    const text = block.querySelector(".text");
    if (!text) return;
    // The first character the block shows, which may come after the printed number.
    const origin = Number(block.dataset.start);
    const from = utf16(start) - origin;
    const to = utf16(end) - origin;
    const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    let cursor = 0;
    for (const node of nodes) {
      const length = node.textContent.length;
      const begin = Math.max(from, cursor);
      const finish = Math.min(to, cursor + length);
      if (finish > begin) {
        const range = document.createRange();
        range.setStart(node, begin - cursor);
        range.setEnd(node, finish - cursor);
        const mark = make("mark", "evidence-mark");
        range.surroundContents(mark);
      }
      cursor += length;
    }
  }

  let chosenLevel = null;

  function openChange() {
    chosenLevel = null;
    const box = byId("change-levels");
    box.replaceChildren();
    for (const [level, name] of [
      ["walk_away", "Walk-away"],
      ["unsure", "Unsure"],
      ["acceptable", "Acceptable"],
      ["preferred", "Preferred"],
    ]) {
      const label = make("label", "check");
      const input = make("input");
      input.type = "radio";
      input.name = "change-level";
      input.value = level;
      input.addEventListener("change", () => {
        chosenLevel = level;
      });
      const text = make("span");
      text.textContent = name;
      label.append(input, text);
      box.append(label);
    }
    byId("change").showModal();
  }

  // The changes in flight: a decision, an undo or a note, with the refresh that follows it.
  // "Next unchecked" waits for them, so that it reads the labels after them.
  const inFlight = new Set();
  async function track(work) {
    const settled = work.then(() => {}, () => {});
    inFlight.add(settled);
    try {
      return await work;
    } finally {
      await settled;
      inFlight.delete(settled);
    }
  }

  async function untilSettled() {
    while (inFlight.size > 0) await Promise.all([...inFlight]);
  }

  // A decision moves on to the next unchecked label once it is saved (ux-copy 4.7, Decision). The
  // practice review keeps its own steps, so it asks for no move. A decision that is not saved
  // stays on its label, and so does an undo.
  async function decideLabel(decision, yourLabel, moveOn = true) {
    const positionId = state.open;
    const params = { review_id: reviewId, position_id: positionId, decision };
    if (yourLabel !== null) params.your_label = yourLabel;
    await track(
      CT_BRIDGE.call("set_label", params).then(answer => afterDecision(answer, positionId, moveOn))
    );
  }

  async function decideUndo() {
    const positionId = state.open;
    const work = CT_BRIDGE.call("undo_label", { review_id: reviewId, position_id: positionId });
    await track(work.then(answer => afterDecision(answer, positionId, false)));
    CT_LIVE.toast("Back to tool label, unchecked");
  }

  async function saveNote(value) {
    const positionId = state.open;
    const position = positionOf(positionId);
    if (!position) return;
    const stored = (position.check && position.check.note) || "";
    const note = value.slice(0, 2000);
    if (note === stored) return;
    const work = CT_BRIDGE.call("set_note", {
      review_id: reviewId,
      position_id: positionId,
      note: note === "" ? null : note,
    });
    await track(work.then(answer => applyAnswer(answer)));
  }

  async function applyAnswer(answer) {
    state.view.checked = answer.checked;
    state.view.total = answer.total;
    drawProgress();
    setDone(answer.status);
    await refreshView();
  }

  async function afterDecision(answer, positionId, moveOn) {
    CT_TABS.progress(reviewId, answer.checked, answer.total);
    await applyAnswer(answer);
    // The user opened another label, or the list, while this one was saved: leave them there.
    if (state.open !== positionId) return;
    if (moveOn) {
      openNextAfterDecision();
      return;
    }
    const position = positionOf(positionId);
    if (position) CT_LIVE.run(drawPanel(position));
  }

  // The next unchecked label opens after a decision. When none is left, the list comes back and the
  // page says so (the prototype's openNext).
  function openNextAfterDecision() {
    const next = uncheckedInOrder();
    if (next) {
      selectPosition(next.position_id);
      return;
    }
    CT_LIVE.toast("Every position is checked");
    closePanel();
  }

  async function refreshView() {
    try {
      const view = await CT_BRIDGE.call("get_review_view", { review_id: reviewId });
      state.view = view.view || state.view;
      state.positions = state.view.positions || state.positions;
      drawColumn();
      drawPins();
    } catch (error) {
      return;
    }
  }

  function goToError(code) {
    window.location.href = "error.html?code=" + encodeURIComponent(String(code));
  }

  function clauseText(clauseId) {
    const clause = clauseOf(clauseId);
    if (!clause) return "";
    const source = (state.review.derived.read || {}).text || "";
    const start = utf16(clause.span.start);
    const end = utf16(clause.span.end);
    return source.slice(CT_LIVE.bodyStart(source, start, end, clause.number, []), end);
  }

  async function restoreTexts(texts) {
    try {
      const answer = await CT_BRIDGE.call("restore_text", { review_id: reviewId, texts });
      if (answer && Array.isArray(answer.texts) && answer.texts.length === texts.length) {
        return answer.texts;
      }
    } catch (_) {
      // The stored text is still safe to show.
    }
    return texts;
  }

  // A wording holds the number of its clause; the page shows it beside the text, not in it.
  function withoutNumber(clauseId, text) {
    const clause = clauseOf(clauseId);
    return clause ? text.slice(CT_LIVE.bodyStart(text, 0, text.length, clause.number, [])) : text;
  }

  function rewriteReasonWords(reason) {
    const table = (window.CT_TEXT && window.CT_TEXT.review && window.CT_TEXT.review.rewrite_reasons) || {};
    return table[reason] || null;
  }

  function showRewriteError(text) {
    const line = byId("rewrite-error");
    line.textContent = text;
    line.hidden = false;
  }

  function drawRewriteLevels(levels) {
    const list = byId("rw-levels");
    list.replaceChildren();
    for (const entry of levels) {
      const row = make("li");
      row.textContent =
        "Position " + entry.position_id + ": " + (LEVEL_WORD[entry.level] || entry.level);
      list.append(row);
    }
  }

  // The requests and answer fields of a rewrite: a clause's suggestion, or a missing point's new clause.
  const CALLS = {
    clause: { write: "rewrite_clause", edit: "edit_suggestion", use: "use_suggestion", result: "suggestion" },
    new: { write: "write_new_clause", edit: "edit_new_clause", use: "use_new_clause", result: "new_clause" },
  };
  const AIM_CLAUSE = "The AI aims for the preferred level of every position this clause affects: ";

  function callsOf(rewrite) {
    return CALLS[rewrite.kind];
  }

  // The ids that a request of this rewrite names.
  function idsOf(rewrite) {
    if (rewrite.kind === "new") return { review_id: reviewId, position_id: rewrite.positionId };
    return { review_id: reviewId, clause_id: rewrite.clauseId };
  }

  // The wording that the user started from: a clause's text, or nothing for a new clause.
  function originalText(rewrite) {
    return rewrite.kind === "new" ? "" : clauseText(rewrite.clauseId);
  }

  // The dialog starts empty for the AI, or with a text that the user can type in.
  function openRewrite(clauseId, text) {
    const clause = clauseOf(clauseId);
    const title = clause && clause.number ? "Rewrite § " + clause.number : "Rewrite";
    startRewrite({ kind: "clause", clauseId: clauseId, checked: null, newItems: [], confirmed: [] }, title, clauseText(clauseId), text);
  }

  // Opens the dialog for a missing point: a new clause, with no "before" side.
  function openNewClause(positionId, topic, text) {
    const title = words("add_clause_title", { topic: topic });
    startRewrite({ kind: "new", positionId: positionId, clauseId: null, checked: null, newItems: [], confirmed: [] }, title, null, text);
  }

  function setAim(rewrite) {
    if (rewrite.kind === "new") {
      byId("rw-aim-words").textContent = words("add_clause_aim");
      byId("rw-positions").textContent = "";
      return;
    }
    const affected = state.positions.filter(position =>
      (position.clause_ids || []).includes(rewrite.clauseId)
    );
    byId("rw-aim-words").textContent = AIM_CLAUSE;
    byId("rw-positions").textContent = affected
      .map(position => position.position_id + " " + (position.topic || ""))
      .join(", ");
  }

  // Shows the dialog for a rewrite. `before` is null when there is no "before" side; `text` is
  // a wording the user starts from, or undefined to start with the AI.
  function startRewrite(rewrite, title, before, text) {
    state.rewrite = rewrite;
    byId("rewrite-t").textContent = title;
    byId("rw-instr").value = "";
    byId("rw-before-card").hidden = before === null;
    byId("rw-before").textContent = before || "";
    byId("rw-after").textContent = "";
    byId("rewrite-run").textContent = "Rewrite";
    setAim(rewrite);
    clearRewriteResult();
    // A rewrite that was cancelled while it ran left these two off.
    byId("rewrite-run").disabled = false;
    byId("rewrite-use").disabled = false;
    // The practice review never uses the AI, so there is only one way to write.
    const byAi = !state.view.practice;
    byId("rw-by-ai").hidden = !byAi;
    if (text === undefined && byAi) writeWithAi();
    else if (text === undefined) writeByHand(originalText(rewrite));
    else writeByHand(text);
    byId("rewrite").showModal();
  }

  function clearRewriteResult() {
    byId("rw-levels").replaceChildren();
    byId("rw-ai-line").hidden = true;
    byId("rewrite-error").hidden = true;
    byId("rewrite-new").hidden = true;
    byId("rewrite-unsure").hidden = true;
    byId("rewrite-use").hidden = true;
    byId("rw-actions").hidden = true;
    setState("rewrite-failed", false);
  }

  function pressWriter(byHand) {
    byId("rw-by-hand").setAttribute("aria-pressed", String(byHand));
    byId("rw-by-ai").setAttribute("aria-pressed", String(!byHand));
    for (const part of document.querySelectorAll('[data-rw="ai"]')) part.hidden = byHand;
    byId("rewrite-run").hidden = byHand;
    byId("rw-text").hidden = !byHand;
    byId("rw-after").hidden = byHand;
  }

  function writeWithAi() {
    pressWriter(false);
    byId("rw-after").textContent = "";
    clearRewriteResult();
  }

  function writeByHand(text) {
    pressWriter(true);
    clearRewriteResult();
    byId("rw-text").value = text;
    typedChanged();
  }

  // A typed wording is checked when the user takes it, so an older result goes away.
  function typedChanged() {
    const text = byId("rw-text").value;
    clearRewriteResult();
    state.rewrite.checked = null;
    byId("rewrite-use").hidden = false;
    byId("rewrite-use").disabled = text.trim() === "" || text === originalText(state.rewrite);
  }

  async function runRewrite() {
    const rewrite = state.rewrite;
    const instruction = byId("rw-instr").value.trim();
    const params = idsOf(rewrite);
    if (instruction) params.instruction = instruction;
    // A new AI wording replaces the one shown, so Confirm must not send that one as typed.
    rewrite.checked = null;
    if (await askRewrite(callsOf(rewrite).write, params)) {
      if (byId("rewrite-run").textContent === "Regenerate") CT_LIVE.toast("Regenerated");
      byId("rewrite-run").textContent = "Regenerate";
    }
  }

  function checkText(text) {
    const rewrite = state.rewrite;
    return askRewrite(callsOf(rewrite).edit, { ...idsOf(rewrite), text: text });
  }

  // Sends one rewrite or typed wording, and shows its result. Returns the suggestion or null.
  async function askRewrite(method, params) {
    const rewrite = state.rewrite;
    if (rewrite.confirmed.length) params.confirmed = rewrite.confirmed;
    clearRewriteResult();
    byId("rewrite-run").disabled = true;
    byId("rewrite-use").disabled = true;
    rewrite.waiting = true;
    setState("checking", true);
    try {
      const answer = await CT_BRIDGE.call(method, params);
      if (state.rewrite !== rewrite) return null;
      if (answer.result === "not_allowed") {
        const text = rewriteReasonWords(answer.reason);
        if (text === null) goToError(answer.reason);
        else showRewriteError(text);
        return null;
      }
      showNewItems(answer.new_items || []);
      if (answer.result !== "rewritten") return null;
      const saved = answer[callsOf(rewrite).result];
      await showSuggestion(rewrite, saved);
      return state.rewrite === rewrite ? saved : null;
    } catch (error) {
      if (state.rewrite !== rewrite) return null;
      const code = error && error.code ? error.code : "unknown";
      const words = dialogWords(code);
      if (words !== null) showRewriteError(words);
      else goToError(code);
      return null;
    } finally {
      rewrite.waiting = false;
      if (state.rewrite === rewrite) {
        byId("rewrite-run").disabled = false;
        byId("rewrite-use").disabled = false;
        setState("checking", false);
      }
    }
  }

  function showNewItems(items) {
    state.rewrite.newItems = items.map(one => one.text);
    const words = window.CT_TEXT.new_details.replace("[items]", state.rewrite.newItems.join(", "));
    byId("rewrite-new-text").textContent = words;
    byId("rewrite-new").hidden = items.length === 0;
  }

  // A clause has a list of levels, one for each position it affects. A new clause has one level.
  function levelsOf(rewrite, suggestion) {
    if (rewrite.kind !== "new") return suggestion.levels || [];
    if (!suggestion.level) return [];
    return [{ position_id: suggestion.position_id, level: suggestion.level }];
  }

  async function showSuggestion(rewrite, suggestion) {
    const whole = (await restoreTexts([suggestion.after.text]))[0];
    if (state.rewrite !== rewrite) return;
    const shown = withoutNumber(suggestion.clause_id, whole);
    rewrite.checked = shown;
    byId("rw-after").textContent = shown;
    byId("rw-text").value = shown;
    byId("rw-ai-line").hidden = suggestion.after.written_by !== "ai";
    byId("rw-actions").hidden = !byId("rw-text").hidden;
    drawRewriteLevels(levelsOf(rewrite, suggestion));
    const unsure = suggestion.state === "unsure";
    setState("rewrite-failed", unsure);
    byId("rewrite-use").hidden = unsure;
    byId("rewrite-unsure").hidden = !unsure;
  }

  // The same call again, with the new details the user agreed to.
  async function confirmNewItems() {
    const rewrite = state.rewrite;
    rewrite.confirmed = [...rewrite.confirmed, ...rewrite.newItems];
    if (rewrite.checked === null && byId("rw-text").hidden) await runRewrite();
    else await checkText(rewrite.checked === null ? byId("rw-text").value : rewrite.checked);
  }

  // A typed wording is checked first. It is saved at once, unless the user must decide something.
  async function useRewrite() {
    const rewrite = state.rewrite;
    const typed = byId("rw-text").hidden ? rewrite.checked : byId("rw-text").value;
    if (typed !== rewrite.checked) {
      const suggestion = await checkText(typed);
      if (state.rewrite !== rewrite) return;
      const mustDecide = suggestion === null || suggestion.state === "unsure" || rewrite.newItems.length > 0;
      if (mustDecide) return;
    }
    try {
      const answer = await CT_BRIDGE.call(callsOf(rewrite).use, idsOf(rewrite));
      // The engine may have saved it after the dialog closed, so the list follows the engine.
      const saved = answer[callsOf(rewrite).result];
      if (rewrite.kind === "new") keepNewClause(rewrite.positionId, saved);
      else keepSuggestion(rewrite.clauseId, saved);
      if (state.rewrite !== rewrite) return;
      closeRewrite();
      const unsure = saved.state === "unsure";
      CT_LIVE.toast(unsure ? "Saved as an unsure suggestion" : "Saved as a suggestion");
    } catch (error) {
      if (state.rewrite !== rewrite) return;
      if (error && (error.code === "suggestion_gone" || error.code === "new_clause_gone")) {
        showRewriteError(window.CT_TEXT.review.suggestion_gone);
      } else goToError(error && error.code ? error.code : "unknown");
    }
  }

  // Closes the rewrite dialog and forgets its rewrite at once. The close event comes later.
  function closeRewrite() {
    cancelWaitingRewrite();
    state.rewrite = null;
    byId("rewrite").close();
  }

  // Closing a dialog while its call waits sends one cancel for this review. The late answer is dropped.
  function cancelWaitingRewrite() {
    const rewrite = state.rewrite;
    if (!rewrite || !rewrite.waiting) return;
    rewrite.waiting = false;
    setState("checking", false);
    CT_BRIDGE.call("cancel", { review_id: reviewId }).catch(() => {});
  }

  // The words of a code that a dialog shows in place (question 7 (a) and (d)); null for other codes.
  function dialogWords(code) {
    const table = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
    return Object.prototype.hasOwnProperty.call(table, code) ? table[code] : null;
  }

  // Puts a saved suggestion in the list, in place of the one with the same clause.
  function keepSuggestion(clauseId, suggestion) {
    const index = state.suggestions.findIndex(one => one.clause_id === clauseId);
    if (index === -1) state.suggestions.push(suggestion);
    else state.suggestions[index] = suggestion;
  }

  async function drawSuggestions() {
    const suggestions = state.suggestions.slice();
    const texts = suggestions.map(one =>
      one.after && one.after.text ? one.after.text : ""
    );
    const whole = await restoreTexts(texts);
    const shown = suggestions.map((one, index) => withoutNumber(one.clause_id, whole[index]));
    const list = byId("sug-list");
    list.replaceChildren();
    byId("sug-t").textContent = "Suggestions · " + suggestions.length;
    suggestions.forEach((suggestion, index) => {
      const card = make("div", "card stack sug-card");
      const quote = make("p", "quote");
      quote.textContent = shown[index];
      const row = make("div", "row");
      const written = make("span", "small faint");
      const byAi = suggestion.after && suggestion.after.written_by === "ai";
      written.textContent =
        (byAi ? "Written with AI" : "Written by you") + " · label is information only" +
        (SUGGESTION_WORD[suggestion.state] || "");
      const edit = make("button", "btn btn-sm edit");
      edit.type = "button";
      edit.textContent = "Edit";
      edit.addEventListener("click", () => {
        byId("suggestions").close();
        openRewrite(suggestion.clause_id, shown[index]);
      });
      const remove = make("button", "btn btn-sm remove");
      remove.type = "button";
      remove.textContent = "Remove";
      remove.addEventListener("click", () => {
        state.removeClause = suggestion.clause_id;
        state.removePosition = null;
        byId("remove-sug").showModal();
      });
      row.append(written, make("span", "spacer"), edit, remove);
      card.append(quote, row);
      list.append(card);
    });
  }

  async function removeSuggestion() {
    const clauseId = state.removeClause;
    const positionId = state.removePosition;
    byId("remove-sug").close();
    if (positionId) {
      state.removePosition = null;
      await removeNewClause(positionId);
      return;
    }
    if (!clauseId) return;
    await CT_BRIDGE.call("discard_suggestion", { review_id: reviewId, clause_id: clauseId });
    state.suggestions = state.suggestions.filter(one => one.clause_id !== clauseId);
    await drawSuggestions();
    CT_LIVE.toast("Suggestion removed");
  }

  function closePanel() {
    state.open = null;
    byId("detail").hidden = true;
    byId("side-list").hidden = false;
  }

  // The find box (ux-copy 4.7). Ctrl+F or Cmd+F puts the focus in it. Enter goes to the next clause
  // that holds the words, and starts again after the last one. Case does not matter.
  const found = { words: "", clause: null };

  function focusFind() {
    byId("find").focus();
  }

  function findNext() {
    const words = byId("find").value.trim().toLowerCase();
    if (words === "") return;
    const hits = [...document.querySelectorAll("#sheets .clause")].filter(block =>
      block.textContent.toLowerCase().includes(words)
    );
    if (hits.length === 0) {
      found.words = "";
      found.clause = null;
      CT_LIVE.toast("No match in this contract");
      return;
    }
    const sameWords = words === found.words;
    const at = sameWords && found.clause ? hits.indexOf(found.clause) : -1;
    const hit = hits[(at + 1) % hits.length];
    outlineClause(hit);
    hit.scrollIntoView({ block: "center" });
    found.words = words;
    found.clause = hit;
  }

  // Keys that act before the page's own keys: Ctrl+F for the find box, and Escape for the label.
  // An open dialog or menu is left alone, so it closes first and the label stays open.
  function dialogOpen() {
    return Boolean(document.querySelector("dialog[open]"));
  }

  function menuOpen() {
    return Boolean(document.querySelector(".menu:not([hidden])"));
  }

  function onCaptureKey(event) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "f") {
      if (dialogOpen()) return;
      event.preventDefault();
      focusFind();
      return;
    }
    if (event.key !== "Escape") return;
    if (document.activeElement === byId("find")) {
      event.preventDefault();
      byId("find").blur();
      return;
    }
    if (dialogOpen() || menuOpen()) return;
    if (!byId("warning").hidden) {
      event.preventDefault();
      closeWarning();
      return;
    }
    if (state.open === null || byId("detail").hidden) return;
    event.preventDefault();
    // Leaving the note saves it, as it does on a click away; the save is sent before the panel closes.
    const note = byId("note");
    if (note && document.activeElement === note) note.blur();
    const positionId = state.open;
    closePanel();
    const row = document.querySelector('#side-list a[data-detail="' + positionId + '"]');
    if (row) row.focus();
  }

  function openSuggestions() {
    CT_LIVE.run(drawSuggestions());
    byId("suggestions").showModal();
  }

  // The review's own actions for the command palette: the group "Review" acts on this review.
  function publishPaletteActions() {
    if (!window.CT_PALETTE) return;
    const output = byId("output-button");
    CT_PALETTE.setReview({
      next: () => CT_LIVE.run(nextUnchecked()),
      find: focusFind,
      suggestions: openSuggestions,
      outputHref: output.hidden ? null : output.getAttribute("href"),
    });
  }

  // The labels are read after the changes in flight, so that a click right after a decision
  // goes on to the next unchecked label, not to the one just decided.
  async function nextUnchecked() {
    await untilSettled();
    const next = uncheckedInOrder();
    if (next) selectPosition(next.position_id);
  }

  // The stages of the sent review by private mode. A stage is "didn't" when one of its steps is off.
  function stagesPhrase(numbers) {
    if (numbers.length === 1) return "step " + numbers[0];
    const head = numbers.slice(0, -1).join(", ");
    return "steps " + head + " and " + numbers[numbers.length - 1];
  }

  // The banner words for the modes of the AI steps. Null when every step ran in one mode.
  // One stage with steps in both modes gives the owner's words; otherwise the stages are
  // all on or all off, and the words name them.
  function mixedBanner(modes) {
    const steps = CT_TEXT.running.steps;
    const stageModes = new Map();
    for (const [step, mode] of Object.entries(modes || {})) {
      const info = steps[step];
      if (!info) continue;
      const stage = info[0] + 1;
      if (!stageModes.has(stage)) stageModes.set(stage, new Set());
      stageModes.get(stage).add(mode);
    }
    const seen = new Set();
    for (const set of stageModes.values()) for (const mode of set) seen.add(mode);
    if (seen.size < 2) return null;
    const inside = [...stageModes.values()].some((set) => set.size === 2);
    if (inside) return CT_TEXT.review.mixed_inside;
    const numbers = (mode) =>
      [...stageModes.entries()]
        .filter(([, set]) => set.has(mode))
        .map(([stage]) => stage)
        .sort((a, b) => a - b);
    return CT_TEXT.review.mixed_mode
      .replace("[on]", stagesPhrase(numbers("on")))
      .replace("[off]", stagesPhrase(numbers("off")));
  }

  // Output shows for a review that is ready to check or done: its page warns about unchecked labels.
  function setDone(status) {
    byId("review-done").hidden = status !== "done";
    const output = byId("output-button");
    const readyOrDone = status === "ready_to_check" || status === "done";
    output.hidden = !readyOrDone;
    if (readyOrDone) output.setAttribute("href", "output.html?review=" + reviewId);
    setState("playbook-changed", state.view.banner === "playbook_changed");
    setState("sample", state.view.banner === "practice");
    const mixed = mixedBanner(state.view.private_modes);
    setState("mixed-mode", mixed !== null);
    byId("banner-mixed-text").textContent = mixed || "";
    byId("menu-rerun").hidden = state.view.banner === "practice";
    publishPaletteActions();
  }

  function buildMenu() {
    const menu = make("div", "menu");
    menu.id = "review-more";
    menu.hidden = true;
    for (const [id, text, dialog] of [
      ["menu-search-commands", "Search commands", "palette"],
      ["menu-suggestions", "Suggestions", "suggestions"],
      ["menu-rerun", "Re-run…", "rerun"],
      ["menu-start-over", "Start over…", "start-over"],
    ]) {
      const button = make("button");
      button.type = "button";
      button.id = id;
      button.textContent = text;
      button.addEventListener("click", () => {
        menu.hidden = true;
        if (dialog === "suggestions") CT_LIVE.run(drawSuggestions());
        byId(dialog).showModal();
      });
      menu.append(button);
    }
    const more = byId("more");
    more.parentElement.insertBefore(menu, more.nextSibling);
  }

  function rerunWords() {
    const entry = (window.CT_WORDS && window.CT_WORDS.review_running) || {};
    return entry.body || entry.title || "review_running";
  }

  function showRerunError(text) {
    let line = byId("rerun-error");
    if (!line) {
      line = make("p", "notice");
      line.id = "rerun-error";
      byId("rerun").append(line);
    }
    line.textContent = text;
    line.hidden = false;
  }

  async function rerun() {
    const position = await window.pywebview.api.event_position();
    try {
      await CT_BRIDGE.call("rerun_review", { review_id: reviewId });
    } catch (error) {
      const code = error && error.code;
      if (code === "review_running") showRerunError(rerunWords());
      else if (code === "no_key") showRerunError(dialogWords("no_key"));
      else window.location.href = "error.html?code=" + encodeURIComponent(String(code || "unknown"));
      return;
    }
    window.location.href = "running.html?review=" + reviewId + "&after=" + position;
  }

  async function startOver() {
    // The engine reads the names in the contract again, so it takes a moment: one click is enough.
    byId("start-over-yes").disabled = true;
    try {
      const newId = CT_BRIDGE.makeReviewId();
      await CT_BRIDGE.call("start_over", { review_id: reviewId, new_review_id: newId });
      window.location.href = "new-review.html?review=" + newId;
    } catch (error) {
      // The error page opens. "Try again" there can show this page as it was left.
      byId("start-over-yes").disabled = false;
      throw error;
    }
  }

  async function load() {
    const review = await CT_BRIDGE.call("get_review", { review_id: reviewId });
    const view = await CT_BRIDGE.call("get_review_view", { review_id: reviewId });
    state.review = review.review || {};
    CT_LIVE.run(CT_TABS.open(reviewId, (state.review.row || {}).name || "", "review.html"));
    state.suggestions = state.review.suggestions || [];
    state.view = view.view || {};
    state.positions = state.view.positions || [];
    const derived = state.review.derived || {};
    state.offsets = buildOffsets((derived.read || {}).text || "");
    const row = state.review.row || {};
    byId("review-name").textContent = row.name || "";
    byId("file-name").textContent = row.name || "";
    drawSheets();
    drawColumn();
    setDone(row.status);
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    try {
      if (reviewId === null) {
        const answer = await CT_BRIDGE.call("open_practice_review");
        reviewId = String(answer.review_id);
        history.replaceState(null, "", "review.html?review=" + reviewId);
      }
      await load();
    } catch (error) {
      window.location.href =
        "error.html?code=" + encodeURIComponent(String((error && error.code) || "unknown"));
    }
  }

  byId("pages-toggle").addEventListener("click", toggleThumbs);
  byId("zoom-btn").addEventListener("click", cycleZoom);
  byId("next-unchecked").addEventListener("click", CT_LIVE.caught(nextUnchecked));
  byId("detail-back").addEventListener("click", closePanel);
  byId("warning-back").addEventListener("click", closeWarning);
  byId("hidden-show").addEventListener("click", showHiddenText);
  for (const id of ["starter-read", "hidden-read"]) {
    byId(id).addEventListener("click", CT_LIVE.caught(async () => {
      await markWarningRead(state.warning);
      closeWarning();
    }));
  }
  byId("doc-missing-read").addEventListener("click", () => CT_LIVE.run(markWarningRead(state.warning)));
  byId("detail-next").addEventListener("click", CT_LIVE.caught(nextUnchecked));
  // ux-copy 4.15: ] and [ go to the next and the previous label, in the order of the list as it
  // stands; 1, 2 and 3 press the three answers of an open walk-away or unsure label, in the order
  // they stand. With no label open, the keys do nothing. Typing in a field, an open dialog or a
  // modifier key also leaves them alone.
  function labelsInListOrder() {
    const ids = [];
    for (const [groupLevel] of GROUPS) {
      for (const id of (state.view.groups && state.view.groups[groupLevel]) || []) ids.push(id);
    }
    return ids;
  }
  function keysMayAct(event) {
    const active = document.activeElement;
    const typing = Boolean(active && active.closest && active.closest("input, textarea, select, [contenteditable]"));
    const dialogOpen = Boolean(document.querySelector("dialog[open]"));
    return !typing && !dialogOpen && !event.ctrlKey && !event.metaKey && !event.altKey;
  }
  async function stepLabel(direction) {
    await untilSettled();
    if (state.open === null) return;
    const ids = labelsInListOrder();
    const at = ids.indexOf(state.open);
    const target = at < 0 ? undefined : ids[at + direction];
    if (target !== undefined) selectPosition(target);
  }
  function answerOpenLabel(index) {
    const position = state.open === null ? null : positionOf(state.open);
    const decidable = Boolean(position) && (position.level === "walk_away" || position.level === "unsure");
    if (!decidable || byId("detail").hidden) return;
    const button = byId("detail-body").querySelectorAll(".decide > button[data-decision]")[index];
    if (button) button.click();
  }
  document.addEventListener("keydown", onCaptureKey, true);
  byId("find").addEventListener("keydown", event => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    findNext();
  });
  document.addEventListener("keydown", event => {
    if (!keysMayAct(event)) return;
    const keyActions = {
      "]": () => stepLabel(1),
      "[": () => stepLabel(-1),
      "1": () => answerOpenLabel(0),
      "2": () => answerOpenLabel(1),
      "3": () => answerOpenLabel(2),
    };
    const action = keyActions[event.key];
    if (!action) return;
    event.preventDefault();
    CT_LIVE.run(action());
  });
  byId("tab-button-labels").addEventListener("click", () => showTab("labels"));
  byId("tab-button-grey").addEventListener("click", () => showTab("grey"));
  byId("tab-button-missing").addEventListener("click", () => showTab("missing"));
  byId("change-save").addEventListener("click", () => {
    if (chosenLevel === null) return;
    byId("change").close();
    const word = LEVEL_WORD[chosenLevel] || chosenLevel;
    CT_LIVE.run(decideLabel("changed", chosenLevel).then(() => CT_LIVE.toast("Saved. Your label: " + word)));
  });
  byId("rerun-yes").addEventListener("click", () => {
    CT_LIVE.run(rerun());
  });
  byId("start-over-yes").addEventListener("click", () => {
    CT_LIVE.run(startOver());
  });
  byId("banner-rerun").addEventListener("click", () => {
    byId("rerun").showModal();
  });
  byId("rewrite-run").addEventListener("click", () => {
    CT_LIVE.run(runRewrite());
  });
  byId("rewrite-cancel").addEventListener("click", closeRewrite);
  // Escape fires the cancel event before the dialog closes, so the rewrite is forgotten at once.
  byId("rewrite").addEventListener("cancel", () => {
    cancelWaitingRewrite();
    state.rewrite = null;
  });
  byId("rewrite").addEventListener("close", () => {
    // The close event comes after the close call. A dialog opened since then keeps its rewrite.
    if (!byId("rewrite").open) {
      cancelWaitingRewrite();
      state.rewrite = null;
    }
  });
  byId("rewrite-use").addEventListener("click", () => CT_LIVE.run(useRewrite()));
  byId("rewrite-unsure").addEventListener("click", () => CT_LIVE.run(useRewrite()));
  byId("rewrite-confirm").addEventListener("click", () => CT_LIVE.run(confirmNewItems()));
  byId("rw-text").addEventListener("input", typedChanged);
  byId("rw-by-ai").addEventListener("click", writeWithAi);
  byId("rw-by-hand").addEventListener("click", () => {
    writeByHand(byId("rw-after").textContent || originalText(state.rewrite));
  });
  byId("rw-edit").addEventListener("click", () => {
    writeByHand(state.rewrite.checked);
    byId("rw-text").focus();
  });
  byId("rw-copy").addEventListener("click", CT_LIVE.caught(async () => {
    await navigator.clipboard.writeText(state.rewrite.checked);
    CT_LIVE.toast("Copied");
  }));
  byId("remove-sug-yes").addEventListener("click", () => {
    CT_LIVE.run(removeSuggestion());
  });
  buildMenu();

  const isPracticeLink = reviewId === null && query.has("sample");
  const isReviewLink = reviewId !== null && REVIEW_ID.test(reviewId);
  if (!isPracticeLink && !isReviewLink) {
    window.location.href = "error.html?code=unknown";
  } else {
    CT_LIVE.run(main());
  }
})();
