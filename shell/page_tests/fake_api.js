// A fake window.pywebview.api for the page tests.
// TABLE maps a method name to its result, or to {error: {code, context}}.
// EVENTS is the queue the fake next_events serves; a reader never takes from it.
// TABLE[method] = {hold: true, answer} keeps the answer back until window.__release() runs.
// TABLE null installs no api, so a test can check that the bridge waits for it.
// TABLE.next_events === "reject" makes every next_events call reject.
// TABLE.tabs is the list the window tab methods start from; TABLE.without_tab_methods
// names the tab methods (list_tabs, open_tab, close_tab) that the fake api must not have.
(() => {
  const TABLE = __TABLE__;
  const EVENTS = __EVENTS__;
  const calls = { nextEvents: [], calls: [], openLink: [] };
  window.__fake = calls;

  // A test may expose window.__record: it hears every method name, even after the page navigates away.
  function log(method, params) {
    calls.calls.push({ method: method, params: params });
    if (typeof window.__record === "function") window.__record(method);
  }

  // A held entry, {hold: true, answer} or {hold: true, error}, answers only when the test calls window.__release().
  const held = [];
  window.__release = () => {
    for (const release of held.splice(0)) release();
  };

  function call(method, params) {
    log(method, params);
    const entry = TABLE[method];
    if (entry && typeof entry === "object" && entry.hold) {
      return new Promise(resolve => {
        held.push(() => {
          if ("error" in entry) resolve({ ok: false, error: entry.error });
          else resolve({ ok: true, result: entry.answer === undefined ? null : entry.answer });
        });
      });
    }
    if (entry && typeof entry === "object" && "error" in entry) {
      return Promise.resolve({ ok: false, error: entry.error });
    }
    return Promise.resolve({ ok: true, result: entry === undefined ? null : entry });
  }

  function nextEvents(after) {
    calls.nextEvents.push(after);
    if (TABLE && TABLE.next_events === "reject") return Promise.reject(new Error("no engine"));
    const fresh = EVENTS.filter(event => event.seq > after);
    if (fresh.length === 0) return new Promise(() => {});
    return Promise.resolve({ events: fresh, last: Math.max(...fresh.map(event => event.seq)) });
  }

  // The window tabs: the list lives in the page, as it lives in the shell's Api.
  let tabs = Array.isArray(TABLE && TABLE.tabs) ? TABLE.tabs.map(tab => Object.assign({}, tab)) : [];
  const tabList = () => ({ tabs: tabs.map(tab => Object.assign({}, tab)) });
  const tabMethods = {
    list_tabs: () => {
      log("list_tabs", {});
      return tabList();
    },
    open_tab: (reviewId, title, page) => {
      log("open_tab", { review_id: reviewId, title: title, page: page });
      const found = tabs.find(tab => tab.id === reviewId);
      if (found) {
        found.title = title;
        found.page = page;
      } else {
        tabs.push({ id: reviewId, title: title, page: page });
      }
      return tabList();
    },
    close_tab: reviewId => {
      log("close_tab", { review_id: reviewId });
      tabs = tabs.filter(tab => tab.id !== reviewId);
      return tabList();
    },
  };
  const withoutTabs = (TABLE && TABLE.without_tab_methods) || [];
  for (const name of Object.keys(tabMethods)) {
    if (withoutTabs.includes(name)) delete tabMethods[name];
  }

  if (TABLE !== null) {
    window.pywebview = {
      api: Object.assign(
        {
          call: call,
          next_events: nextEvents,
          event_position: () => EVENTS.reduce((highest, event) => Math.max(highest, event.seq), 0),
          // Every read takes the next value of TABLE.start_states; the last one stays.
          start_state: () => {
            const states = (TABLE && TABLE.start_states) || [];
            if (states.length > 1) return states.shift();
            return states[0] || { state: "ready", code: "", reason: "" };
          },
          pick_file: () => "/tmp/picked.txt",
          keep_form: () => ({ ok: true }),
          take_form: () => ({ form: null }),
          save_file: suggested => "/tmp/" + suggested,
          open_link: url => {
            calls.openLink.push(url);
            return { ok: true };
          },
          app_info: () => (TABLE && TABLE.app_info) || { app_version: "t", protocol_version: "1.0.0" },
        },
        tabMethods
      ),
    };
  }
})();
