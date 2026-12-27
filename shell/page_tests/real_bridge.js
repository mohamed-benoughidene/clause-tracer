// The bridge of the journey test: every api method goes to the Python `__call`.
// `window.__holdMs` (set by the test before this script) keeps each answer back for that many
// milliseconds, so a journey can run slowly and the pending states can be seen.
(() => {
  const holdMs = Number(window.__holdMs || 0);
  const wait = ms => new Promise(done => setTimeout(done, ms));
  window.pywebview = {
    api: new Proxy({}, {
      get: (_, name) => async (...args) => {
        const answer = await window.__call(name, args);
        if (holdMs > 0) await wait(holdMs);
        return answer;
      },
    }),
  };
})();
