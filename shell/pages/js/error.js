// The error page: shows the code, a short details block and the words of the code.
// The details hold only the app version, the step and the code (Spec 8.3).
(function () {
  const SAFE = /^[A-Za-z0-9_-]+$/;

  function param(name) {
    return new URLSearchParams(window.location.search).get(name) || "";
  }

  function safe(value) {
    return SAFE.test(value) ? value : "unknown";
  }

  function detailsFor(version, step, code) {
    return "Clause Tracer " + version + "\nstep: " + step + "\nerror: " + code;
  }

  async function main() {
    await CT_BRIDGE.applySettings();
    const code = safe(param("code"));
    const step = safe(param("step"));
    const info = await CT_BRIDGE.appInfo();
    const words = window.CT_WORDS[code] || window.CT_WORDS.unknown;
    const details = detailsFor(info.app_version, step, code);

    CT_LIVE.render(document.body, {
      error: { title: words.title, body: words.body, details: details },
    });
    CT_LIVE.on("copy-details", () => {
      if (navigator.clipboard) navigator.clipboard.writeText(details).then(() => CT_LIVE.toast("Copied"));
    });
    CT_LIVE.on("try-again", () => window.history.back());
  }

  CT_LIVE.run(main());
})();
