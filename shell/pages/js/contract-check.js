// Contract check: the split clauses, the facts and the warnings of the read.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");

  function listWords(items) {
    if (items.length === 0) return "";
    if (items.length === 1) return String(items[0]);
    return items.slice(0, -1).join(", ") + " and " + items[items.length - 1];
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

  function clauseBlock(clause, read) {
    const item = document.createElement("li");
    item.className = "box";
    const grip = document.createElement("span");
    grip.className = "grip";
    grip.textContent = "";
    const number = document.createElement("span");
    number.className = "box-num";
    number.textContent = clause.number == null ? "" : String(clause.number);
    const body = document.createElement("div");
    if (clause.heading) {
      const heading = document.createElement("h3");
      heading.className = "h3";
      heading.textContent = clause.heading;
      body.append(heading);
    }
    const text = document.createElement("p");
    text.className = "box-text";
    const end = clause.span.end;
    const source = read.text || "";
    const spans = (read.hidden || []).map(entry => entry.span).filter(span => span);
    const start = CT_LIVE.bodyStart(source, clause.span.start, end, clause.number, spans);
    const hidden = spans
      .filter(span => span.end > start && span.start < end)
      .map(span => [Math.max(span.start, start), Math.min(span.end, end)])
      .sort((a, b) => a[0] - b[0]);
    let cursor = start;
    for (const [from, to] of hidden) {
      const begin = Math.max(from, cursor);
      if (to <= begin) continue;
      if (begin > cursor) text.append(document.createTextNode(source.slice(cursor, begin)));
      const mark = document.createElement("mark");
      mark.className = "hidden-text";
      mark.textContent = source.slice(begin, to);
      text.append(mark);
      cursor = to;
    }
    text.append(document.createTextNode(source.slice(cursor, end)));
    body.append(text);
    item.append(grip, number, body);
    return item;
  }

  function show(review) {
    const one = (review && review.review) || {};
    const derived = one.derived || {};
    const read = derived.read || {};
    const clauses = derived.split || [];
    const tracked = read.tracked_changes || [];
    const hidden = read.hidden || [];
    const undecodable = read.undecodable || [];
    const unreadablePages = (read.warnings || [])
      .filter(warning => warning.code === "undecodable_page" && warning.page != null)
      .map(warning => warning.page);
    const paragraphSplit = clauses.every(clause => clause.numbering_source === "paragraphs");

    CT_LIVE.render(document.body, {
      row: one.row || {},
      back_href: "new-review.html?review=" + reviewId,
      facts: { clauses: clauses.length, pages: (read.pages || []).length },
      tracked: {
        title: "Tracked changes · " + tracked.length,
      },
      hidden: {
        line:
          hidden.length === 0
            ? ""
            : hidden.length +
              (hidden.length === 1 ? " piece" : " pieces") +
              " of hidden text found: text a reader can't see. It's kept and marked so you can see it.",
      },
      unreadable: { pages: listWords(unreadablePages) },
      changes: tracked.map(change => ({
        author: change.author,
        kind: changeKind(change),
        text: changeText(change),
      })),
    });

    const list = document.getElementById("clause-list");
    list.textContent = "";
    for (const clause of clauses) list.append(clauseBlock(clause, read));

    const states = [];
    if (tracked.length) states.push("tracked-changes");
    if (undecodable.length) states.push("unreadable-text");
    if (paragraphSplit) states.push("paragraph-split");
    if (hidden.length) states.push("hidden-text");
    CT_LIVE.setStates(states);
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    await CT_BRIDGE.ready();
    try {
      const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
      show(answer);
      void CT_TABS.open(reviewId, (((answer || {}).review || {}).row || {}).name || "", "contract-check.html");
    } catch (error) {
      window.location.href = "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
    }
  }

  CT_LIVE.on("continue", function () {
    window.location.href = "privacy-check.html?review=" + reviewId;
  });

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    // A named review with a bad id is an error; no id at all just shows an empty page.
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    void main();
  }
})();
