// The bridge of the journey test: every api method goes to the Python `__call`.
(() => {
  window.pywebview = {
    api: new Proxy({}, { get: (_, name) => (...args) => window.__call(name, args) }),
  };
})();
