// A fake window.pywebview.api for the page tests.
// TABLE maps a method name to its result, or to {error: {code, context}}.
// EVENTS is the queue the fake next_events serves; a reader never takes from it.
// TABLE null installs no api, so a test can check that the bridge waits for it.
// TABLE.next_events === "reject" makes every next_events call reject.
(() => {
  const TABLE = __TABLE__;
  const EVENTS = __EVENTS__;
  const calls = { nextEvents: [], calls: [], openLink: [] };
  window.__fake = calls;

  function call(method, params) {
    calls.calls.push({ method: method, params: params });
    const entry = TABLE[method];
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

  if (TABLE !== null) {
    window.pywebview = {
      api: {
        call: call,
        next_events: nextEvents,
        event_position: () => EVENTS.reduce((highest, event) => Math.max(highest, event.seq), 0),
        pick_file: () => "/tmp/picked.txt",
        save_file: suggested => "/tmp/" + suggested,
        open_link: url => {
          calls.openLink.push(url);
          return { ok: true };
        },
        app_info: () => (TABLE && TABLE.app_info) || { app_version: "t", protocol_version: "1.0.0" },
      },
    };
  }
})();
