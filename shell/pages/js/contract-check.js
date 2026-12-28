// Contract check: the split clauses, the facts and the warnings of the read.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");

  function listWords(items) {
    if (items.length === 0) return "";
    if (items.length === 1) return String(items[0]);
    return items.slice(0, -1).join(", ") + " and " + items[items.length - 1];
  }

  function pageWords(pages) {
    return (pages.length === 1 ? "page " : "pages ") + listWords(pages);
  }

  // The clauses are named only when every piece has a clause with a number: a Word header or a
  // comment has no place in the clauses, and the sentence would be wrong about it.
  function hiddenLine(hidden) {
    const numbers = hidden.map(entry => {
      const at = entry.span ? entry.span.start : -1;
      const clause = clauses.find(one => one.span.start <= at && at < one.span.end);
      return clause ? clause.number : null;
    });
    const isPlaced = numbers.every(number => number != null);
    return (
      "Found " + hidden.length + (hidden.length === 1 ? " piece" : " pieces") + " of hidden text" +
      (isPlaced ? " in " + listWords([...new Set(numbers)]) : "") +
      ": text a reader can't see. It's kept and marked so you can see it. " +
      "Any label that rests on it becomes unsure."
    );
  }

  function changeKind(change) {
    if (change.earlier && change.new) return "Changed";
    if (change.new) return "Added";
    return "Removed";
  }

  function changeText(change) {
    if (change.earlier && change.new) return change.earlier + " → " + change.new;
    return change.new || change.earlier || "";
  }

  // What the page shows now. `source` is the contract text, and `index` turns the engine's
  // offsets into string indexes. `cut` is the place in one box where Split will cut.
  let source = "";
  let index = CT_LIVE.indexes("");
  let clauses = [];
  let hiddenSpans = [];
  let draft = null;
  let canFix = false;
  let focused = -1;
  let cut = null;
  let dragged = -1;
  let busy = false;

  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "#" + name);
    svg.append(use);
    return svg;
  }

  function labelOf(place) {
    const clause = clauses[place];
    return clause.number == null ? String(place + 1) : String(clause.number);
  }

  // The start and the end of the words of one box, as string indexes.
  function bodyOf(place) {
    const { start, end } = clauses[place].span;
    const stop = index.unit(end);
    return [CT_LIVE.bodyStart(source, index.unit(start), stop, clauses[place].number, hiddenSpans), stop];
  }

  // The heading of a clause is also the start of its words. The box shows it once, in bold.
  function headingLength(place, start) {
    const heading = clauses[place].heading || "";
    return source.startsWith(heading, start) ? heading.length : 0;
  }

  function fillText(place) {
    const text = document.querySelector("#box-" + place + " .box-text");
    const [start, end] = bodyOf(place);
    const at = cut !== null && cut.place === place ? cut.at : null;
    text.textContent = "";
    // The text changes its look at each edge of hidden text, and at the cut.
    const edges = new Set([start, end]);
    if (at !== null) edges.add(at);
    const headingEnd = start + headingLength(place, start);
    edges.add(headingEnd);
    for (const span of hiddenSpans) {
      for (const edge of [span.start, span.end]) if (edge > start && edge < end) edges.add(edge);
    }
    const sorted = [...edges].sort((a, b) => a - b);
    for (let n = 0; n + 1 < sorted.length; n += 1) {
      const [from, to] = [sorted[n], sorted[n + 1]];
      if (from === at) {
        const mark = document.createElement("span");
        mark.className = "cut-mark";
        text.append(mark);
      }
      const holder = to <= headingEnd ? document.createElement("strong") : null;
      if (holder) text.append(holder);
      const isHidden = hiddenSpans.some(span => span.start <= from && span.end >= to);
      const piece = isHidden ? document.createElement("mark") : document.createTextNode("");
      if (isHidden) piece.className = "hidden-text";
      piece.textContent = source.slice(from, to);
      (holder || text).append(piece);
    }
  }

  function toolButton(place, name, label, act) {
    const button = document.createElement("button");
    button.className = "icon-btn";
    button.type = "button";
    button.setAttribute("aria-label", label);
    button.setAttribute("data-act", act);
    button.append(icon(name));
    return button;
  }

  function clauseBlock(place) {
    const clause = clauses[place];
    const item = document.createElement("li");
    item.className = "box";
    item.id = "box-" + place;
    item.setAttribute("data-id", String(place));
    const grip = document.createElement("span");
    grip.className = "grip";
    const number = document.createElement("span");
    number.className = "box-num";
    number.textContent = clause.number == null ? "" : String(clause.number);
    const body = document.createElement("div");
    if (clause.heading && headingLength(place, bodyOf(place)[0]) === 0) {
      const heading = document.createElement("h3");
      heading.className = "h3";
      heading.textContent = clause.heading;
      body.append(heading);
    }
    const text = document.createElement("p");
    text.className = "box-text";
    body.append(text);
    item.append(grip, number, body);
    if (!canFix) return item;
    item.tabIndex = 0;
    if (place + 1 < clauses.length) {
      grip.append(icon("i-drag"));
      grip.draggable = true;
    }
    const tools = document.createElement("div");
    tools.className = "box-tools";
    const split = toolButton(place, "i-scissors", "Split box " + labelOf(place), "split");
    split.disabled = true;
    tools.append(split);
    if (place + 1 < clauses.length) {
      const words = "Merge box " + labelOf(place) + " with the box below";
      tools.append(toolButton(place, "i-merge", words, "merge"));
    }
    item.append(tools);
    return item;
  }

  // One box has the focus: only its buttons answer to the keys M and S.
  function focusBox(place) {
    if (place === focused) return;
    if (cut !== null && cut.place !== place) setCut(cut.place, null);
    for (const box of document.querySelectorAll(".box")) {
      const isFocused = box.id === "box-" + place;
      box.classList.toggle("focus", isFocused);
      for (const [act, key] of [["merge", "M"], ["split", "S"]]) {
        const button = box.querySelector('[data-act="' + act + '"]');
        if (button && isFocused) button.setAttribute("data-key", key);
        else if (button) button.removeAttribute("data-key");
      }
    }
    focused = place;
  }

  // Where Split may cut: before every word of the box but the first.
  function cutPlaces(place) {
    const [start, end] = bodyOf(place);
    return [...source.slice(start, end).matchAll(/\S+/g)].slice(1).map(word => start + word.index);
  }

  function setCut(place, at) {
    cut = at === null ? null : { place: place, at: at };
    fillText(place);
    document.querySelector("#box-" + place + ' [data-act="split"]').disabled = at === null;
    const word = at === null ? null : /^\S+/.exec(source.slice(at));
    document.getElementById("cut-word").textContent = word === null ? "" : "“" + word[0] + "”";
  }

  // The string index under the mouse, or null. Two names: the standard one, and WebKit's.
  function indexUnder(event, text, start) {
    let node = null;
    let offset = 0;
    if (document.caretPositionFromPoint) {
      const found = document.caretPositionFromPoint(event.clientX, event.clientY);
      if (found) [node, offset] = [found.offsetNode, found.offset];
    } else if (document.caretRangeFromPoint) {
      const found = document.caretRangeFromPoint(event.clientX, event.clientY);
      if (found) [node, offset] = [found.startContainer, found.startOffset];
    }
    if (node === null || !text.contains(node)) return null;
    const before = document.createRange();
    before.setStart(text, 0);
    before.setEnd(node, offset);
    return start + before.toString().length;
  }

  function cutUnder(event, place) {
    const text = document.querySelector("#box-" + place + " .box-text");
    if (!text.contains(event.target)) return;
    const at = indexUnder(event, text, bodyOf(place)[0]);
    const places = cutPlaces(place);
    if (at === null || places.length === 0) return;
    // The start of the word under the mouse, or the first place when it is before all of them.
    setCut(place, places.filter(one => one <= at).pop() || places[0]);
  }

  function moveCut(place, step) {
    const places = cutPlaces(place);
    if (places.length === 0) return;
    const now = cut === null ? (step > 0 ? -1 : places.length) : places.indexOf(cut.at);
    setCut(place, places[Math.min(Math.max(now + step, 0), places.length - 1)]);
  }

  // Save one fix, show the new split and keep the box in view.
  async function fix(kind, offset, words) {
    if (busy) return;
    busy = true;
    const place = focused;
    try {
      const change = { kind: kind, offset: offset };
      await CT_BRIDGE.call("update_draft", { review_id: reviewId, clause_fixes: [change] });
      show(await CT_BRIDGE.call("get_review", { review_id: reviewId }));
      if (words) CT_LIVE.toast(words);
      const box = document.getElementById("box-" + Math.min(place, clauses.length - 1));
      if (place >= 0 && box) box.focus({ preventScroll: true });
    } catch (error) {
      window.location.href = "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
    } finally {
      busy = false;
    }
  }

  function merge(place) {
    const [first, second] = [clauses[place], clauses[place + 1]];
    if (!second) return;
    const bothPrinted = first.number != null && second.number != null;
    const words = bothPrinted
      ? "Merged " + first.number + " and " + second.number
      : "Merged with the box below";
    CT_LIVE.run(fix("join", second.span.start, words));
  }

  function showBox(place) {
    const box = document.getElementById("box-" + place);
    if (!box) return;
    box.scrollIntoView({ block: "center" });
    if (canFix) box.focus({ preventScroll: true });
  }

  // The card "One box looks cut": a cut box, or the one that was fixed last.
  function cutCard() {
    const found = draft && draft.cut_boxes[0];
    const numberOf = id => String((clauses.find(clause => clause.id === id) || {}).number);
    if (found) {
      const [before, after] = [numberOf(found.before), numberOf(found.after)];
      return {
        can_fix: true,
        line:
          before + " ends mid-sentence and " + after + " starts with its end. “" + found.words +
          "” probably belongs at the end of " + before + ".",
      };
    }
    const last = draft && draft.last_fix;
    if (!last || last.kind !== "move") return null;
    const place = clauses.findIndex(clause => clause.span.start === last.offset);
    if (place < 1) return null;
    const names = clauses[place - 1].number + " and " + clauses[place].number;
    return { can_fix: false, line: "Fixed. " + names + " each hold one whole sentence now." };
  }

  function show(review) {
    const one = (review && review.review) || {};
    const derived = one.derived || {};
    const read = derived.read || {};
    clauses = derived.split || [];
    draft = one.draft || null;
    source = read.text || "";
    index = CT_LIVE.indexes(source);
    hiddenSpans = (read.hidden || [])
      .filter(entry => entry.span)
      .map(entry => ({ start: index.unit(entry.span.start), end: index.unit(entry.span.end) }));
    focused = -1;
    cut = null;
    const tracked = read.tracked_changes || [];
    const hidden = read.hidden || [];
    const undecodable = read.undecodable || [];
    const paragraphSplit = clauses.every(clause => clause.numbering_source === "paragraphs");
    // The engine takes fixes only in a draft whose clauses have numbers.
    canFix = draft !== null && !paragraphSplit;
    const card = canFix ? cutCard() : null;
    const schedules = clauses.map(clause => clause.number).filter(name => /^schedule\b/i.test(name || ""));

    CT_LIVE.render(document.body, {
      row: one.row || {},
      back_href: "new-review.html?review=" + reviewId,
      facts: {
        clauses: clauses.length,
        pages: (read.pages || []).length,
        schedules: listWords(schedules),
      },
      cut: card || { can_fix: false, line: "" },
      tracked: {
        title: "Tracked changes · " + tracked.length,
      },
      hidden: {
        line: hiddenLine(hidden),
      },
      unreadable: { pages: pageWords(one.unreadable_pages || []) },
      changes: tracked.map(change => ({
        author: change.author,
        kind: changeKind(change),
        text: changeText(change),
      })),
    });

    const list = document.getElementById("clause-list");
    list.textContent = "";
    clauses.forEach(function (clause, place) {
      list.append(clauseBlock(place));
      fillText(place);
    });

    const states = [];
    if (tracked.length) states.push("tracked-changes");
    if (undecodable.length) states.push("unreadable-text");
    if (paragraphSplit) states.push("paragraph-split");
    if (hidden.length) states.push("hidden-text");
    if (card) states.push("cut-box");
    if (!canFix) states.push("no-fix");
    if (canFix && draft.last_fix && !(card && !card.can_fix)) states.push("can-undo");
    CT_LIVE.setStates(states);
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    try {
      const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      show(answer);
      CT_LIVE.run(CT_TABS.open(reviewId, (((answer || {}).review || {}).row || {}).name || "", "contract-check.html"));
    } catch (error) {
      window.location.href = "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
    }
  }

  CT_LIVE.on("dismiss-hint", function () {
    document.getElementById("drag-hint").remove();
  });
  CT_LIVE.on("merge", (element, id) => merge(Number(id)));
  CT_LIVE.on("split", function () {
    if (cut !== null) CT_LIVE.run(fix("split", index.point(cut.at), "Split at the cursor"));
  });
  CT_LIVE.on("undo", () => CT_LIVE.run(fix("undo", draft.last_fix.offset, "")));
  CT_LIVE.on("fix-cut", function () {
    const [box] = draft.cut_boxes;
    const numbers = [box.before, box.after].map(id => clauses.find(clause => clause.id === id).number);
    CT_LIVE.run(fix("move", box.offset, "Fixed " + numbers.join(" and ")));
  });
  CT_LIVE.on("show-cut", function () {
    showBox(clauses.findIndex(clause => clause.id === draft.cut_boxes[0].before));
  });
  CT_LIVE.on("show-hidden", function () {
    const mark = document.querySelector("#clause-list .hidden-text");
    if (mark) showBox(Number(mark.closest(".box").getAttribute("data-id")));
  });

  const list = document.getElementById("clause-list");
  const placeOf = target => Number(target.closest(".box").getAttribute("data-id"));
  list.addEventListener("focusin", function (event) {
    if (canFix) focusBox(placeOf(event.target));
  });
  list.addEventListener("click", function (event) {
    if (!canFix || !event.target.closest(".box") || event.target.closest("button")) return;
    focusBox(placeOf(event.target));
    cutUnder(event, placeOf(event.target));
  });
  list.addEventListener("keydown", function (event) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!canFix || !step || !event.target.classList.contains("box")) return;
    event.preventDefault();
    moveCut(placeOf(event.target), step);
  });
  list.addEventListener("dragstart", function (event) {
    if (!(event.target instanceof Element) || !event.target.closest(".grip")) return;
    dragged = placeOf(event.target);
    event.dataTransfer.setData("text/plain", labelOf(dragged));
    event.dataTransfer.effectAllowed = "move";
  });
  // Only the next box takes the drop.
  list.addEventListener("dragover", function (event) {
    const box = event.target.closest(".box");
    const isNext = dragged >= 0 && box !== null && placeOf(box) === dragged + 1;
    if (isNext) event.preventDefault();
    if (box !== null) box.classList.toggle("drop", isNext);
  });
  list.addEventListener("dragleave", function (event) {
    const box = event.target instanceof Element ? event.target.closest(".box") : null;
    if (box !== null) box.classList.remove("drop");
  });
  list.addEventListener("drop", function (event) {
    event.preventDefault();
    const place = dragged;
    dragged = -1;
    if (place >= 0) merge(place);
  });
  list.addEventListener("dragend", function () {
    dragged = -1;
    for (const box of list.querySelectorAll(".drop")) box.classList.remove("drop");
  });

  CT_LIVE.on("continue", function () {
    window.location.href = "privacy-check.html?review=" + reviewId;
  });

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    // A named review with a bad id is an error; no id at all just shows an empty page.
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    CT_LIVE.run(main());
  }
})();
