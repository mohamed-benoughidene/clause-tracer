// The window tabs of the shell (S12B-M7-T8): Home, one tab for each open review, and "+".
// The list of open reviews is kept by the shell's Api and reached through CT_BRIDGE only.
// Stored text goes in with textContent or setAttribute. The markup strings below hold no stored value.
// Loaded on every shell page after js/words.js; it does nothing on boot.html and index.html.
(function () {
  const PAGE = location.pathname.split("/").pop();
  const NO_STRIP_PAGES = ["boot.html", "index.html"];
  const REVIEW_PAGES = ["contract-check.html", "privacy-check.html", "running.html", "review.html", "output.html"];
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const NEW_TAB = "new";
  const PIE_C = 21.99;   // the ring length of prototype/app.js

  const urlReview = (function () {
    const value = new URLSearchParams(location.search).get("review");
    return value !== null && REVIEW_ID.test(value) ? value : null;
  })();
  const currentId = PAGE === "new-review.html" ? NEW_TAB : REVIEW_PAGES.includes(PAGE) ? urlReview : null;

  const progress = new Map();   // review id -> { checked, total }, from CT_TABS.progress
  const fetched = new Map();    // review id -> { checked, total }, from get_review_view
  const asked = new Set();      // review ids whose get_review_view was asked, answered or not
  let stored = [];              // the open reviews, in opening order, from the Api
  let failed = false;           // true when a bridge method is missing or fails: Home and "+" only
  let strip = null;

  function icon(name) {
    const template = document.createElement("template");
    template.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#i-' + name + '"/></svg>';
    return template.content.firstElementChild;
  }

  function pieFor(reviewId) {
    const share = progress.get(reviewId) || fetched.get(reviewId);
    if (!share) return icon("doc");
    const template = document.createElement("template");
    template.innerHTML =
      '<svg class="pie pie-tab" viewBox="0 0 20 20" aria-hidden="true" focusable="false">' +
      '<circle class="pie-ring" cx="10" cy="10" r="9"/>' +
      '<circle class="pie-fill" cx="10" cy="10" r="3.5" transform="rotate(-90 10 10)"/>' +
      '<circle class="pie-done" cx="10" cy="10" r="9.75"/>' +
      '<path class="pie-check" d="M6 10.4 8.6 12.9 14 7.4"/></svg>';
    const svg = template.content.firstElementChild;
    svg.setAttribute("data-pie-id", reviewId);
    svg.classList.toggle("is-full", share.checked === share.total);
    svg.querySelector(".pie-fill").style.strokeDashoffset = (PIE_C * (1 - share.checked / share.total)).toFixed(2);
    return svg;
  }

  function validTabs(answer) {
    const list = answer && Array.isArray(answer.tabs) ? answer.tabs : [];
    return list.filter(tab => tab && REVIEW_ID.test(tab.id) && typeof tab.title === "string" && typeof tab.page === "string");
  }

  function pageOf(tab) {
    return REVIEW_PAGES.includes(tab.page) ? tab.page : "home.html";
  }

  function tabNode(tab) {
    const on = tab.id === currentId;
    const wrap = document.createElement("div");
    wrap.className = "wintab" + (on ? " is-current" : "");
    const link = document.createElement("a");
    link.className = "wintab-link";
    link.setAttribute("href", tab.stored ? pageOf(tab) + "?review=" + tab.id : "new-review.html");
    if (on) link.setAttribute("aria-current", "page");
    link.append(pieFor(tab.id));
    const title = document.createElement("span");
    title.className = "wintab-title";
    title.textContent = tab.title;
    link.append(title);
    wrap.append(link);
    if (tab.stored) {
      const close = document.createElement("button");
      close.className = "wintab-close";
      close.type = "button";
      close.dataset.tab = tab.id;
      close.setAttribute("aria-label", "Close tab, " + tab.title);
      close.append(icon("x"));
      wrap.append(close);
    }
    return wrap;
  }

  function render() {
    if (!strip) return;
    const list = stored.map(tab => Object.assign({ stored: true }, tab));
    if (currentId === NEW_TAB) list.push({ id: NEW_TAB, title: "New review", page: "new-review.html", stored: false });
    strip.textContent = "";
    const home = document.createElement("a");
    home.className = "wintab-home";
    home.setAttribute("href", "home.html");
    home.setAttribute("aria-label", "Home");
    if (!currentId) home.setAttribute("aria-current", "page");
    home.append(icon("home"));
    strip.append(home);
    if (!failed) list.forEach(tab => strip.append(tabNode(tab)));
    const add = document.createElement("a");
    add.className = "wintab-new";
    add.setAttribute("href", "new-review.html");
    add.setAttribute("aria-label", "New review");
    add.append(icon("plus"));
    strip.append(add);
  }

  // The pie of a stored tab comes from the review's own view. A failed answer keeps the doc icon.
  async function askPie(reviewId) {
    if (asked.has(reviewId)) return;
    asked.add(reviewId);
    let view = null;
    try {
      const answer = await CT_BRIDGE.call("get_review_view", { review_id: reviewId });
      view = answer && answer.view ? answer.view : null;
    } catch (_) {
      return;
    }
    const checked = view ? view.checked : undefined;
    const total = view ? view.total : undefined;
    if (typeof checked !== "number" || typeof total !== "number" || !(total > 0)) return;
    fetched.set(reviewId, { checked: checked, total: total });
    render();
  }

  function askPies() {
    stored.forEach(tab => CT_LIVE.run(askPie(tab.id)));
  }

  async function apply(method, args) {
    try {
      stored = validTabs(await CT_BRIDGE[method](...args));
      failed = false;
    } catch (_) {
      stored = [];
      failed = true;
    }
    render();
    if (!failed) askPies();
  }

  async function open(reviewId, title, page) {
    if (!REVIEW_ID.test(reviewId)) return;
    asked.delete(reviewId);
    fetched.delete(reviewId);
    await apply("openTab", [reviewId, title, page]);
  }

  async function close(reviewId) {
    const wasCurrent = reviewId === currentId;
    await apply("closeTab", [reviewId]);
    if (wasCurrent) location.href = "home.html";
  }

  function reportProgress(reviewId, checked, total) {
    if (!REVIEW_ID.test(reviewId) || !(total > 0)) return;
    progress.set(reviewId, { checked: checked, total: total });
    render();
  }

  if (NO_STRIP_PAGES.includes(PAGE)) {
    window.CT_TABS = { open: async () => {}, close: async () => {}, progress: () => {} };
    return;
  }
  window.CT_TABS = { open: open, close: close, progress: reportProgress };

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    document.documentElement.classList.add("has-wintabs");
    strip = document.createElement("nav");
    strip.className = "wintabs";
    strip.setAttribute("aria-label", "Open reviews");
    strip.addEventListener("click", event => {
      const button = event.target.closest(".wintab-close");
      if (button) CT_LIVE.run(close(button.dataset.tab));
    });
    document.body.prepend(strip);
    await apply("listTabs", []);
  });
})();
