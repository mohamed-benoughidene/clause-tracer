// Review: the sheets of the contract, the label column, the detail panel and Done.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const SAFE_ID = /[^A-Za-z0-9.()_-]/g;
  const LEVELS = ["walk_away", "unsure", "acceptable", "preferred"];
  const SHORT = {
    walk_away: "walk",
    unsure: "unsure",
    acceptable: "acceptable",
    preferred: "preferred",
  };
  const GROUPS = [
    ["walk_away", "group-walk", "list-walk", "count-walk"],
    ["unsure", "group-unsure", "list-unsure", "count-unsure"],
    ["acceptable", "group-acceptable", "list-acceptable", "count-acceptable"],
    ["preferred", "group-preferred", "list-preferred", "count-preferred"],
  ];
  const ZOOMS = [100, 125, 150];
  const reviewId = new URLSearchParams(window.location.search).get("review");
  const state = {
    review: null,
    view: null,
    checks: {},
    unticked: [],
    zoom: 0,
    open: null,
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function make(tag, className) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    return element;
  }

  function clauseElementId(clauseId) {
    return "c-" + String(clauseId).replace(SAFE_ID, "_");
  }

  function clauseOf(clauseId) {
    const clauses = (state.review && state.review.derived && state.review.derived.split) || [];
    return clauses.find(clause => clause.id === clauseId) || null;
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
      .sort((a, b) => a.start - b.start);
    const clauses = state.review.derived.split || [];
    let section = null;
    clauses.forEach((clause, index) => {
      if (index % 40 === 0) {
        section = make("section", "page");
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
    const number = make("span", "num");
    number.textContent = clause.number == null ? "" : String(clause.number);
    const text = make("span", "text");
    const start = clause.span.start;
    const end = clause.span.end;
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
    block.append(number, text);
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

  function drawPins() {
    const positions = (state.view && state.view.positions) || [];
    for (const position of positions) {
      const first = (position.clause_ids || [])[0];
      if (!first) continue;
      const block = byId(clauseElementId(first));
      if (!block) continue;
      const pin = make("button", "pin " + (SHORT[position.level] || ""));
      pin.type = "button";
      pin.dataset.id = String(position.position_id);
      pin.textContent = String(position.position_id);
      pin.setAttribute("aria-label", "Label " + position.position_id + ": " + position.level);
      block.prepend(pin);
      if (position.level === "walk_away" || position.level === "unsure") {
        const wash = position.level === "walk_away" ? "wash-walk" : "wash-unsure";
        for (const clauseId of position.clause_ids || []) {
          const target = byId(clauseElementId(clauseId));
          if (target) target.classList.add(wash);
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

  function showError(error) {
    window.location.href =
      "error.html?code=" + encodeURIComponent(String((error && error.code) || "unknown"));
  }

  async function load() {
    const review = await CT_BRIDGE.call("get_review", { review_id: reviewId });
    const view = await CT_BRIDGE.call("get_review_view", { review_id: reviewId });
    state.review = review.review || {};
    state.view = view.view || {};
    const row = state.review.row || {};
    byId("review-name").textContent = row.name || "";
    byId("file-name").textContent = row.name || "";
    drawSheets();
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    try {
      await load();
    } catch (error) {
      showError(error);
    }
  }

  byId("pages-toggle").addEventListener("click", toggleThumbs);
  byId("zoom-btn").addEventListener("click", cycleZoom);

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    void main();
  }
})();
