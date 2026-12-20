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
  let current = null;

  function editedText(value) {
    const time = Date.parse(value);
    return Number.isNaN(time) ? "" : new Date(time).toISOString().slice(0, 10);
  }

  function deleteText(entry) {
    const due = Date.parse(entry.auto_delete_at);
    if (Number.isNaN(due)) return "";
    const days = Math.ceil((due - Date.now()) / (24 * 60 * 60 * 1000));
    if (days <= 0) return "Deletes today";
    return "Deletes in " + days + (days === 1 ? " day" : " days");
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

  async function load() {
    const answer = await CT_BRIDGE.call("list_reviews");
    const hasList = Boolean(answer) && Array.isArray(answer.reviews);
    const entries = hasList ? answer.reviews : [];
    const groups = emptyGroups();
    for (const entry of entries) {
      const one = shape(entry);
      groups[(STATUS[entry.status] || UNKNOWN).group].push(one);
    }
    const empty = entries.length === 0;
    CT_LIVE.render(document.body, {
      groups: groups,
      count_text: entries.length + (entries.length === 1 ? " review" : " reviews"),
    });
    showListState(empty);
    // null: the list did not come, so no tab may be judged gone from it.
    return hasList ? entries : null;
  }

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

  CT_LIVE.on("delete", function (element, id) {
    const row = element.closest("tr");
    if (row && row.getAttribute("data-group") === "running") {
      current = id;
      const dialog = document.getElementById("delete-running");
      if (dialog) dialog.showModal();
      return;
    }
    void remove(id);
  });

  CT_LIVE.on("confirm-delete", function () {
    if (current) {
      void remove(current);
      current = null;
    }
  });

  CT_LIVE.on("delete-now", function (element, id) {
    void remove(id);
  });

  CT_LIVE.on("resume", function (element, id) {
    void (async function () {
      const after = await window.pywebview.api.event_position();
      await CT_BRIDGE.call("resume_review", { review_id: id });
      window.location.href = "running.html?review=" + id + "&after=" + after;
    })();
  });

  CT_BRIDGE.onEvent("auto_deleted", function () {
    void load().then(entries => (entries === null ? undefined : closeGoneTabs(entries)));
  });

  window.addEventListener("online", function () {
    void load();
  });
  window.addEventListener("offline", function () {
    showListState(false);
  });

  void (async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await load();
    const fromUrl = CT_BRIDGE.afterFromUrl();
    const after = fromUrl === null ? await window.pywebview.api.event_position() : fromUrl;
    void CT_BRIDGE.startEvents(after);
  })();
})();
