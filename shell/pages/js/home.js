// Home: the review list, its groups and its row actions.
(function () {
  const STATUS = {
    draft: { group: "draft", word: "Draft", next: ["Continue", "new-review.html?review="] },
    running: { group: "running", word: "Running", next: ["Open", "running.html?review="] },
    interrupted: { group: "interrupted", word: "Interrupted", next: ["Resume", ""] },
    failed: { group: "failed", word: "Failed", next: ["Retry", "running.html?review="] },
    done: { group: "done", word: "Done", next: ["Open message", "output.html?review="] },
    ready_to_check: { group: "ready", word: "Ready to check", next: ["Check", "review.html?review="] },
  };
  const UNKNOWN = { group: "draft", word: "Draft", next: ["Continue", "new-review.html?review="] };
  const SOON_MS = 3 * 24 * 60 * 60 * 1000;
  // The page that Open shows; every other status opens the page of its next step.
  const OPEN_PAGE = { interrupted: "running.html?review=", done: "review.html?review=" };
  // The reviews on the page by id, and the one whose menu or dialog is open.
  let rows = new Map();
  let current = null;
  // The last list the engine gave, and the words in the search box. The search filters it in the page.
  let listed = [];
  let searchText = "";

  const MINUTE_MS = 60 * 1000;
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function isSameDay(one, other) {
    return (
      one.getFullYear() === other.getFullYear() &&
      one.getMonth() === other.getMonth() &&
      one.getDate() === other.getDate()
    );
  }

  // The date of the last change, in the time of the computer (ux-copy 4.2, "Date cells").
  function editedText(value) {
    const time = Date.parse(value);
    if (Number.isNaN(time)) return "";
    const edited = new Date(time);
    const now = new Date();
    const minutes = Math.floor((now.getTime() - time) / MINUTE_MS);
    if (minutes < 1) return "Edited just now";
    if (minutes < 60) return "Edited " + minutes + " min ago";
    if (isSameDay(edited, now)) {
      const hours = Math.floor(minutes / 60);
      return "Edited " + hours + (hours === 1 ? " hour ago" : " hours ago");
    }
    const yesterday = new Date(now.getTime());
    yesterday.setDate(now.getDate() - 1);
    if (isSameDay(edited, yesterday)) {
      const pad = number => String(number).padStart(2, "0");
      return "Yesterday, " + pad(edited.getHours()) + ":" + pad(edited.getMinutes());
    }
    return edited.getDate() + " " + MONTHS[edited.getMonth()] + " " + edited.getFullYear();
  }

  function deleteText(entry) {
    const due = Date.parse(entry.auto_delete_at);
    if (Number.isNaN(due)) return "";
    const days = Math.ceil((due - Date.now()) / (24 * 60 * 60 * 1000));
    if (days <= 0) return "Deletes today";
    return (deleteSoon(entry) ? "Deletes in " : "In ") + days + (days === 1 ? " day" : " days");
  }

  function deleteSoon(entry) {
    const due = Date.parse(entry.auto_delete_at);
    return !Number.isNaN(due) && due - Date.now() <= SOON_MS;
  }

  function shape(entry) {
    const meta = STATUS[entry.status] || UNKNOWN;
    const reviewId = String(entry.review_id || "");
    return Object.assign({}, entry, {
      status_word: meta.word,
      next_text: meta.next[0],
      next_href: meta.next[1] + reviewId,
      open_href: (OPEN_PAGE[entry.status] || meta.next[1]) + reviewId,
      more_text: "More for " + entry.name,
      edited_text: editedText(entry.last_change),
      auto_delete_text: deleteText(entry),
      delete_soon: deleteSoon(entry),
    });
  }

  function emptyGroups() {
    return { draft: [], running: [], interrupted: [], failed: [], done: [], ready: [] };
  }

  function showListState(empty) {
    const states = [];
    if (empty) states.push("empty");
    if (!navigator.onLine) states.push("offline");
    CT_LIVE.setStates(states);
  }

  // A review shows when its name holds the search words. A search with no hit shows no rows,
  // and the empty state is for a list with no reviews at all.
  function show(entries) {
    const wanted = searchText.trim().toLowerCase();
    const groups = emptyGroups();
    rows = new Map();
    for (const entry of entries) {
      if (wanted && !String(entry.name).toLowerCase().includes(wanted)) continue;
      const one = shape(entry);
      rows.set(String(entry.review_id), one);
      groups[(STATUS[entry.status] || UNKNOWN).group].push(one);
    }
    CT_LIVE.render(document.body, {
      groups: groups,
      count_text: entries.length + (entries.length === 1 ? " review" : " reviews"),
    });
    showListState(entries.length === 0);
  }

  async function load() {
    const answer = await CT_BRIDGE.call("list_reviews");
    const hasList = Boolean(answer) && Array.isArray(answer.reviews);
    listed = hasList ? answer.reviews : [];
    show(listed);
    // null: the list did not come, so no tab may be judged gone from it.
    return hasList ? listed : null;
  }

  document.getElementById("review-search").addEventListener("input", function (event) {
    searchText = event.target.value;
    show(listed);
  });

  async function remove(reviewId) {
    await CT_BRIDGE.call("delete_review", { review_id: reviewId });
    await CT_TABS.close(reviewId);
    await load();
  }

  // The auto-delete event names no review: close each open tab whose review is no longer listed.
  async function closeGoneTabs(entries) {
    const listed = new Set(entries.map(entry => String(entry.review_id || "")));
    let open = [];
    try {
      open = (await CT_BRIDGE.listTabs()).tabs || [];
    } catch (_) {
      return;
    }
    for (const tab of open) {
      if (!listed.has(tab.id)) await CT_TABS.close(tab.id);
    }
  }

  // The menu and the dialogs are shared by every row.
  CT_LIVE.on("row-menu", function (element, id) {
    current = rows.get(id) || null;
    if (current) document.getElementById("row-open").setAttribute("href", current.open_href);
  });

  CT_LIVE.on("rename", function () {
    if (!current) return;
    document.getElementById("row-menu").hidden = true;
    const input = document.getElementById("rename-input");
    input.value = current.name;
    document.getElementById("rename-save").disabled = false;
    document.getElementById("rename-review").showModal();
    input.select();
  });

  document.getElementById("rename-input").addEventListener("input", function (event) {
    document.getElementById("rename-save").disabled = event.target.value.trim() === "";
  });

  document.getElementById("rename-form").addEventListener("submit", function () {
    const reviewId = String(current.review_id);
    const typed = document.getElementById("rename-input").value;
    CT_LIVE.run(async function () {
      const params = { review_id: reviewId, name: typed };
      const answer = await CT_BRIDGE.call("rename_review", params);
      const open = ((await CT_BRIDGE.listTabs()) || {}).tabs || [];
      const tab = open.find(one => one.id === reviewId);
      if (tab) await CT_TABS.open(reviewId, answer.name, tab.page);
      await load();
      CT_LIVE.toast("Saved");
    });
  });

  // Deleting cannot be undone, so every way to it asks first.
  function askDelete() {
    if (!current) return;
    document.getElementById("row-menu").hidden = true;
    document.getElementById("delete-title").textContent = "Delete \u201c" + current.name + "\u201d?";
    document.getElementById("delete-running").hidden = current.status !== "running";
    document.getElementById("delete-review").showModal();
  }

  CT_LIVE.on("delete", askDelete);
  CT_LIVE.on("delete-now", function (element, id) {
    current = rows.get(id) || null;
    askDelete();
  });

  CT_LIVE.on("keep", async function (element, id) {
    const answer = await CT_BRIDGE.call("keep_review", { review_id: id });
    await load();
    CT_LIVE.toast("Kept for another " + answer.days + " days");
  });

  CT_LIVE.on("confirm-delete", function () {
    if (!current) return;
    const reviewId = String(current.review_id);
    current = null;
    CT_LIVE.run(remove(reviewId).then(() => CT_LIVE.toast("Review deleted")));
  });

  CT_LIVE.on("resume", function (element, id) {
    CT_LIVE.run(async function () {
      const after = await window.pywebview.api.event_position();
      await CT_BRIDGE.call("resume_review", { review_id: id });
      window.location.href = "running.html?review=" + id + "&after=" + after;
    });
  });

  // Auto-delete also runs at the start, before this page is open, so the page asks the engine.
  async function showAutoDeleted() {
    const deleted = await CT_BRIDGE.call("get_auto_deleted");
    const count = (deleted && deleted.count) || 0;
    if (count > 0) {
      document.getElementById("auto-delete-text").textContent =
        count === 1
          ? "1 review was deleted."
          : count + " reviews were deleted because they hadn't changed in " + deleted.days + " days.";
    }
    document.getElementById("auto-delete").hidden = count === 0;
  }

  CT_LIVE.on("dismiss-auto-delete", async function () {
    await CT_BRIDGE.call("dismiss_auto_deleted");
    document.getElementById("auto-delete").hidden = true;
  });

  CT_BRIDGE.onEvent("auto_deleted", function () {
    CT_LIVE.run(showAutoDeleted());
    CT_LIVE.run(load().then(entries => (entries === null ? undefined : closeGoneTabs(entries))));
  });

  // A review that stops or ends changes its row. Cancel answers before the engine has
  // written Interrupted, so the list is read again when the engine says the run ended.
  for (const name of ["review_interrupted", "review_ready", "review_failed"]) {
    CT_BRIDGE.onEvent(name, function () {
      CT_LIVE.run(load().then(showAutoDeleted));
    });
  }

  window.addEventListener("online", function () {
    CT_LIVE.run(load());
  });
  window.addEventListener("offline", function () {
    showListState(false);
  });

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    const settings = await CT_BRIDGE.applySettings();
    if (settings) {
      document.getElementById("delete-days").textContent = String(settings.auto_delete_days);
    }
    // The position is taken before the list is read, so no event between the two is lost.
    const fromUrl = CT_BRIDGE.afterFromUrl();
    const after = fromUrl === null ? await window.pywebview.api.event_position() : fromUrl;
    await load();
    await showAutoDeleted();
    CT_LIVE.run(CT_BRIDGE.startEvents(after));
  });
})();
