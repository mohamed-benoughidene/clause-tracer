// Privacy check: the list of replaced names, their controls, and the private mode.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");
  // The kind words are the owner's, from docs/ux-copy.md (`placeholder_label`).
  // words.js holds no such table, and this page may not edit it.
  const KIND = {
    person: "Person",
    company: "Company",
    address: "Address",
    email: "Email",
    phone: "Phone",
    id: "ID",
    bank: "Bank",
  };
  let entities = [];
  let keptRows = [];
  let source = "";
  let index = CT_LIVE.indexes("");
  let pendingMerge = null;
  let privateOn = true;
  // True while one change, Start or the private mode change is being saved, until the list is drawn again.
  let busy = false;

  function refusalText(code, context) {
    const table = (window.CT_TEXT && window.CT_TEXT.privacy_refusals) || {};
    const aiWords = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
    let text = table[code] || aiWords[code] || String(code);
    for (const [key, value] of Object.entries(context || {})) {
      text = text.split("[" + key + "]").join(String(value));
    }
    return text;
  }

  function showRefusal(error) {
    const holder = document.getElementById("refusals");
    holder.textContent = "";
    const notice = document.createElement("div");
    notice.className = "notice warn";
    notice.setAttribute("role", "note");
    const line = document.createElement("p");
    line.textContent = refusalText(error.code, error.context);
    notice.append(line);
    holder.append(notice);
  }

  async function reload() {
    const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
    render(answer);
    CT_LIVE.run(CT_TABS.open(reviewId, (((answer || {}).review || {}).row || {}).name || "", "privacy-check.html"));
  }

  // The place of a row is only right for the list that was drawn, so one change runs at a time.
  async function sendPrivacy(change) {
    if (busy) return false;
    busy = true;
    try {
      await CT_BRIDGE.call("update_draft", { review_id: reviewId, privacy_changes: [change] });
      document.getElementById("refusals").textContent = "";
      await reload();
      return true;
    } catch (error) {
      // The list is drawn again, so a tick that the engine refused goes back.
      await reload();
      showRefusal(error);
      return false;
    } finally {
      busy = false;
    }
  }

  // A tick clicked while a change runs goes back to what it was, so the list never lies.
  function listChange(element, change) {
    if (busy) {
      element.checked = !element.checked;
      return;
    }
    CT_LIVE.run(sendPrivacy(change));
  }

  function placeholderOf(entity) {
    return (KIND[entity.kind] || String(entity.kind)) + " " + entity.number;
  }

  // The different texts of one row, in the order of the contract, as the engine counts them.
  function distinctTexts(entity) {
    const spans = [...(entity.spans || [])].sort((a, b) => a.start - b.start);
    return [...new Set(spans.map(span => source.slice(index.unit(span.start), index.unit(span.end))))];
  }

  // The contract, with a mark on every text that will be replaced. The placeholder is an attribute
  // and not text, so the text of the page stays the text of the contract, letter for letter.
  function drawContract() {
    const holder = document.getElementById("contract-text");
    holder.textContent = "";
    const marks = entities.flatMap(entity =>
      (entity.spans || []).map(span => ({
        start: index.unit(span.start),
        end: index.unit(span.end),
        words: placeholderOf(entity),
      }))
    );
    marks.sort((a, b) => a.start - b.start);
    let at = 0;
    for (const mark of marks) {
      if (mark.start < at) continue;
      const swap = document.createElement("span");
      swap.className = "swap";
      swap.setAttribute("data-ph", mark.words);
      const real = document.createElement("span");
      real.className = "real";
      real.textContent = source.slice(mark.start, mark.end);
      swap.append(real);
      holder.append(document.createTextNode(source.slice(at, mark.start)), swap);
      at = mark.end;
    }
    holder.append(document.createTextNode(source.slice(at)));
  }

  function mainPart(isTicked, act, name, words, counted) {
    const main = document.createElement("label");
    main.className = "repl-main";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = isTicked;
    box.setAttribute("data-act", act);
    const parts = [["ph", name], ["val", words], ["count", counted]].map(function ([look, text]) {
      const part = document.createElement("span");
      part.className = look;
      part.textContent = text;
      return part;
    });
    main.append(box, ...parts);
    return main;
  }

  // A row that the user unticked: its texts stay in the contract. `place` is its place among those.
  function keptElement(row, place) {
    const item = document.createElement("li");
    item.className = "repl kept";
    item.setAttribute("data-id", String(place));
    item.append(mainPart(false, "restore", KIND[row.kind] || String(row.kind), row.texts.join(", "), ""));
    return item;
  }

  function rowElement(entity, place) {
    const texts = distinctTexts(entity);
    const item = document.createElement("li");
    item.className = "repl";
    item.setAttribute("data-id", String(place));
    item.classList.toggle("name-variants", texts.length > 1);
    const places = (entity.spans || []).length;
    const counted = places + (places === 1 ? " place" : " places");
    const main = mainPart(true, "keep", placeholderOf(entity), texts.length ? texts[0] : "", counted);

    const tools = document.createElement("div");
    tools.className = "repl-tools";
    const merge = document.createElement("button");
    merge.className = "btn btn-sm";
    merge.type = "button";
    merge.setAttribute("data-act", "merge");
    merge.textContent = "Join with another";
    const select = document.createElement("select");
    select.className = "input";
    select.setAttribute("aria-label", "Name to split out");
    texts.forEach(function (text, order) {
      const option = document.createElement("option");
      option.value = String(order + 1);
      option.textContent = text;
      select.append(option);
    });
    const split = document.createElement("button");
    split.className = "btn btn-sm";
    split.type = "button";
    split.setAttribute("data-act", "split");
    split.textContent = "Split out";
    const variants = document.createElement("span");
    variants.className = "variants small muted";
    variants.textContent = texts.length + " names";
    tools.append(merge, select, split, variants);

    item.append(main, tools);
    return item;
  }

  function render(review) {
    pendingMerge = null;
    const one = (review && review.review) || {};
    const derived = one.derived || {};
    const read = derived.read || {};
    entities = derived.group || [];
    keptRows = (one.draft && one.draft.kept_rows) || [];
    source = read.text || "";
    index = CT_LIVE.indexes(source);
    const count = entities.length;
    CT_LIVE.render(document.body, {
      row: one.row || {},
      back_href: "contract-check.html?review=" + reviewId,
      count_text: count + (count === 1 ? " item" : " items"),
    });
    const list = document.getElementById("repl-list");
    const focusedBox = [...list.querySelectorAll("input")].indexOf(document.activeElement);
    list.textContent = "";
    entities.forEach(function (entity, place) {
      list.append(rowElement(entity, place + 1));
    });
    keptRows.forEach(function (row, place) {
      list.append(keptElement(row, place + 1));
    });
    const boxes = list.querySelectorAll("input");
    if (focusedBox >= 0 && boxes.length) boxes[Math.min(focusedBox, boxes.length - 1)].focus();
    drawContract();
    if (one.row) privateOn = one.row.privacy_mode === "on";
    updatePrivate();
  }

  function updatePrivate() {
    document.getElementById("private-switch").setAttribute("aria-checked", String(privateOn));
    document.getElementById("private-off-warning").hidden = privateOn;
  }

  async function setPrivateMode(value) {
    if (busy) return;
    busy = true;
    try {
      await CT_BRIDGE.call("update_draft", { review_id: reviewId, private_mode: value });
      privateOn = value === "on";
      updatePrivate();
      await reload();
    } catch (error) {
      showRefusal(error);
    } finally {
      busy = false;
    }
  }

  CT_LIVE.on("keep", function (element, id) {
    listChange(element, { action: "keep", rows: [Number(id)] });
  });
  CT_LIVE.on("restore", function (element, id) {
    listChange(element, { action: "restore", rows: [Number(id)] });
  });

  const words = document.getElementById("hide-words");
  const kind = document.getElementById("hide-kind");
  for (const [value, name] of Object.entries(KIND)) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = name;
    kind.append(option);
  }

  // The words need a kind: the placeholder tells the AI what they are, so the page never guesses it.
  function updateReplace() {
    document.getElementById("replace-text").disabled = !words.value.trim() || !kind.value;
  }
  words.addEventListener("input", updateReplace);
  kind.addEventListener("change", updateReplace);

  document.getElementById("find-form").addEventListener("submit", function (event) {
    event.preventDefault();
    if (document.getElementById("replace-text").disabled) return;
    CT_LIVE.run(async function () {
      const change = { action: "add", kind: kind.value, text: words.value };
      if (!(await sendPrivacy(change))) return;
      words.value = "";
      kind.value = "";
      updateReplace();
      CT_LIVE.toast("Replaced. Check the marked words.");
    });
  });

  // The words the user dragged across, made whole, from the contract and not from the page.
  function draggedWords() {
    const holder = document.getElementById("contract-text");
    const selection = document.getSelection();
    if (!selection.rangeCount || selection.isCollapsed) return "";
    const range = selection.getRangeAt(0);
    if (!holder.contains(range.startContainer) || !holder.contains(range.endContainer)) return "";
    const before = document.createRange();
    before.setStart(holder, 0);
    before.setEnd(range.startContainer, range.startOffset);
    let start = before.toString().length;
    let end = start + range.toString().length;
    if (!source.slice(start, end).trim()) return "";
    while (/\s/.test(source[start])) start += 1;
    while (/\s/.test(source[end - 1])) end -= 1;
    const left = /[\p{L}\p{N}]+$/u.exec(source.slice(0, start));
    const right = /^[\p{L}\p{N}]+/u.exec(source.slice(end));
    if (left && /^[\p{L}\p{N}]/u.test(source.slice(start))) start -= left[0].length;
    if (right && /[\p{L}\p{N}]$/u.test(source.slice(0, end))) end += right[0].length;
    return source.slice(start, end).split(/\s+/).join(" ");
  }

  document.addEventListener("mouseup", function () {
    const found = draggedWords();
    if (!found || found.length > words.maxLength) return;
    words.value = found;
    updateReplace();
  });

  CT_LIVE.on("merge", function (element, id) {
    if (busy) return;
    const place = Number(id);
    if (pendingMerge === null) {
      pendingMerge = place;
      element.closest(".repl").classList.add("is-merging");
      return;
    }
    const rows = [pendingMerge, place];
    pendingMerge = null;
    CT_LIVE.run(sendPrivacy({ action: "merge", rows: rows }));
  });

  CT_LIVE.on("split", function (element, id) {
    const select = element.closest(".repl").querySelector("select");
    CT_LIVE.run(sendPrivacy({ action: "split", rows: [Number(id)], name: Number(select.value) }));
  });

  CT_LIVE.on("start", function () {
    if (busy) return;
    busy = true;
    CT_LIVE.run(async function () {
      // A started review leaves this page, so the guard stays on until then.
      let leaving = false;
      try {
        const position = await window.pywebview.api.event_position();
        await CT_BRIDGE.call("update_draft", { review_id: reviewId, confirm: true });
        await CT_BRIDGE.call("start_review", { review_id: reviewId });
        leaving = true;
        window.location.href = "running.html?review=" + reviewId + "&after=" + position;
      } catch (error) {
        // Only a refusal of this page is shown here; any other code opens the error page.
        const table = (window.CT_TEXT && window.CT_TEXT.privacy_refusals) || {};
        const isPageRefusal =
          error.code === "no_key" || error.code in table || error.code === "confirm_stale";
        if (!isPageRefusal) {
          window.location.href = "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
          return;
        }
        showRefusal(error);
        if (error.code === "confirm_stale") await reload();
      } finally {
        if (!leaving) busy = false;
      }
    });
  });

  CT_LIVE.on("view-real", function () {
    document.getElementById("viewer").classList.remove("ai");
  });
  CT_LIVE.on("view-ai", function () {
    document.getElementById("viewer").classList.add("ai");
  });

  document.getElementById("private-switch").addEventListener("click", function () {
    if (busy) return;
    if (privateOn) document.getElementById("private-off").showModal();
    else CT_LIVE.run(setPrivateMode("on"));
  });

  CT_LIVE.on("private-ok", function () {
    // Checked before the yes is set, so an ignored click cannot leave a yes for a later question.
    if (busy) return;
    CT_BRIDGE.expectYes = true;
    CT_LIVE.run(setPrivateMode("off"));
  });

  // The engine asks yes_no when private mode goes off. Only the dialog's yes is a yes.
  CT_BRIDGE.onEvent("ask_yes_no", function (event) {
    const wantsYes = CT_BRIDGE.expectYes === true;
    CT_BRIDGE.expectYes = false;
    const api = window.pywebview.api;
    if (api.answer_ask) api.answer_ask(event.ask_id, { yes: wantsYes });
  });

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    CT_LIVE.run(async function () {
      await CT_BRIDGE.applySettings();
      await CT_BRIDGE.ready();
      CT_LIVE.run(CT_BRIDGE.startEvents(await window.pywebview.api.event_position()));
      try {
        await reload();
      } catch (error) {
        window.location.href =
          "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
      }
    });
  }
})();
