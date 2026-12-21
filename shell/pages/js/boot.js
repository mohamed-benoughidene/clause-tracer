// The first page: it applies the engine's settings and picks the screen.
// The passphrase dialog opens when the engine asks, and its answer goes back (M8).
(function () {
  let ask = null;

  function open(askId, kind, text) {
    ask = { id: askId, kind: kind };
    const dialog = document.getElementById("passphrase");
    const fields = dialog.querySelectorAll(".field");
    const labels = dialog.querySelectorAll("label");
    const inputs = dialog.querySelectorAll("input");
    const isYesNo = kind === "yes_no";
    const isNew = kind === "new_passphrase";
    for (const input of inputs) input.value = "";
    fields[0].hidden = isYesNo;
    fields[1].hidden = !isNew;
    document.getElementById("passphrase-title").textContent = isYesNo
      ? text || ""
      : isNew
        ? "Choose a passphrase:"
        : "Passphrase for your reviews:";
    if (!isYesNo) labels[0].textContent = isNew ? "Choose a passphrase:" : "Passphrase for your reviews:";
    if (!dialog.open) dialog.showModal();
    if (!isYesNo) inputs[0].focus();
  }

  function answer(result) {
    if (ask === null) return;
    const pending = ask;
    ask = null;
    document.getElementById("passphrase").close();
    window.pywebview.api.answer_ask(pending.id, result);
  }

  function onOk(event) {
    event.preventDefault();
    if (ask === null) return;
    if (ask.kind === "yes_no") {
      answer({ yes: true });
      return;
    }
    const inputs = document.querySelectorAll("#passphrase input");
    const first = inputs[0].value;
    if (first === "") return;
    if (ask.kind === "passphrase") {
      answer({ passphrase: first });
      return;
    }
    const second = inputs[1].value;
    if (second !== first) return;
    answer({ first: first, second: second });
  }

  function onCancel(event) {
    event.preventDefault();
    if (ask === null) return;
    answer(ask.kind === "yes_no" ? { yes: false } : { cancelled: true });
  }

  const buttons = document.querySelectorAll("#passphrase .dialog-foot button");
  buttons[0].addEventListener("click", onCancel);
  document.getElementById("passphrase").addEventListener("cancel", onCancel);
  buttons[1].addEventListener("click", onOk);

  async function main() {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    const key = await CT_BRIDGE.call("check_key");
    window.location.href = key && key.has_key ? "home.html" : "index.html";
  }

  CT_BRIDGE.onEvent("ask_passphrase", event => open(event.ask_id, "passphrase", ""));
  CT_BRIDGE.onEvent("ask_new_passphrase", event => open(event.ask_id, "new_passphrase", ""));
  CT_BRIDGE.onEvent("ask_yes_no", event =>
    open(event.ask_id, "yes_no", (event.context || {}).text || "")
  );
  void main();
})();
