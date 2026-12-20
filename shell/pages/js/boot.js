// The first page: it applies the engine's settings and picks the screen.
// The passphrase dialog opens when the engine asks; the app answers the ask (M8).
(function () {
  function openPassphrase() {
    const dialog = document.getElementById("passphrase");
    if (dialog && !dialog.open) dialog.showModal();
  }

  async function main() {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    const key = await CT_BRIDGE.call("check_key");
    window.location.href = key && key.has_key ? "home.html" : "index.html";
  }

  CT_BRIDGE.onEvent("ask_passphrase", openPassphrase);
  CT_BRIDGE.onEvent("ask_new_passphrase", openPassphrase);
  void main();
})();
