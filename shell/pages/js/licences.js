// The licences page: its list is made by the build; a source link opens after the warning.
(function () {
  let pending = null;

  document.getElementById("licences").addEventListener("click", function (event) {
    const link = event.target.closest('[data-act="open-source"]');
    if (!link) return;
    pending = link.getAttribute("data-url");
    document.getElementById("link-address").textContent = pending;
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
