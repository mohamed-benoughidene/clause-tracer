// The first page: it carries the settings to the next page and picks the screen.
// The passphrase dialog opens when the engine asks; the app answers the ask (M8).
(function () {
  function readName() {
    try {
      const value = JSON.parse(window.name || "{}");
      return value && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch (_) {
      return {};
    }
  }

  function mergeName(values) {
    const name = Object.assign(readName(), values);
    try {
      window.name = JSON.stringify(name);
    } catch (_) {}
  }

  function openPassphrase() {
    const dialog = document.getElementById("passphrase");
    if (dialog && !dialog.open) dialog.showModal();
  }

  async function main() {
    await CT_BRIDGE.ready();
    const answer = await CT_BRIDGE.call("get_settings");
    const settings = (answer && answer.settings) || {};
    mergeName({ "ct-theme": settings.theme, "ct-text": String(settings.text_size) });
    const key = await CT_BRIDGE.call("check_key");
    window.location.href = key && key.has_key ? "home.html" : "index.html";
  }

  CT_BRIDGE.onEvent("ask_passphrase", openPassphrase);
  CT_BRIDGE.onEvent("ask_new_passphrase", openPassphrase);
  void main();
})();
