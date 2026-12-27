// Help: the shortcuts dialog and the links that leave the app, after the warning.
(function () {
  const LICENCE = "https://fsl.software/";
  let pending = null;

  CT_LIVE.on("all-shortcuts", function () {
    document.getElementById("all-shortcuts").showModal();
  });

  CT_LIVE.on("open-licence", function () {
    pending = LICENCE;
    document.getElementById("link-address").textContent = LICENCE;
    document.getElementById("link-warning").showModal();
  });

  CT_LIVE.on("open-link", async function () {
    if (pending === null) return;
    await CT_BRIDGE.openLink(pending);
    pending = null;
    document.getElementById("link-warning").close();
  });

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
  });
})();
