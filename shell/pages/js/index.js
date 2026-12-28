// The first-launch page: the welcome, the key field and its states.
(function () {
  CT_LIVE.run(async function () {
    await CT_BRIDGE.applySettings();
  });

  function keyField() {
    return document.getElementById("key");
  }

  function keyStatus() {
    return document.getElementById("key-status");
  }

  const motion = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Two views in one card; one shows at a time, and focus moves to the new heading.
  function view(name, moveFocus) {
    const welcome = document.getElementById("view-welcome");
    const keyView = document.getElementById("view-key");
    const toKey = name === "key";
    const from = toKey ? welcome : keyView;
    const to = toKey ? keyView : welcome;
    function show() {
      from.hidden = true;
      from.classList.remove("v-out");
      to.hidden = false;
      if (moveFocus) {
        (toKey ? document.getElementById("key-title") : document.getElementById("launch-title")).focus();
      }
    }
    if (!moveFocus || !motion || from.hidden) {
      from.hidden = true;
      to.hidden = false;
      return;
    }
    const dx = toKey ? 1 : -1;
    from.style.setProperty("--dx", dx);
    to.style.setProperty("--dx", dx);
    from.classList.add("v-out");
    window.setTimeout(function () {
      show();
      to.classList.add("v-pre");
      CT_LIVE.run(to.offsetWidth);
      to.classList.remove("v-pre");
    }, 150);
  }

  // Kept in the settings, so that the next start opens Home (Spec 3: first launch only).
  // Settings that can't be saved never hold the user on this page.
  async function keepWelcomeDone() {
    try {
      await CT_BRIDGE.call("set_settings", { welcome_done: true });
    } catch (_) {
      // The welcome then comes again at the next start.
    }
  }

  for (const link of document.querySelectorAll("[data-leaves-welcome]")) {
    link.addEventListener("click", function (event) {
      event.preventDefault();
      CT_LIVE.run(
        keepWelcomeDone().then(function () {
          window.location.href = link.getAttribute("href");
        })
      );
    });
  }

  async function saveKey() {
    const field = keyField();
    const value = field.value.trim();
    if (!value) {
      keyStatus().textContent = "Paste your key first. It starts with sk-or-.";
      field.focus();
      return;
    }
    CT_LIVE.setStates(["checking"]);
    try {
      const result = await CT_BRIDGE.call("set_key", { key: value });
      if (result && result.saved) {
        await keepWelcomeDone();
        CT_LIVE.setStates(["key-ok"]);
        window.setTimeout(function () {
          window.location.href = "home.html";
        }, 1200);
        return;
      }
      CT_LIVE.setStates(["key-error"]);
    } catch (error) {
      // Only a rejected key is the wrong-key state. A code with words says its words, and any
      // other code opens the error page.
      const code = error && error.code ? String(error.code) : "unknown";
      const aiWords = (window.CT_TEXT && window.CT_TEXT.ai_codes) || {};
      if (code !== "key_rejected") {
        if (!aiWords[code]) {
          window.location.href = "error.html?code=" + encodeURIComponent(code);
          return;
        }
        CT_LIVE.setStates([]);
        keyStatus().textContent = aiWords[code];
        field.focus();
        return;
      }
      CT_LIVE.setStates(["key-error"]);
    }
    field.setAttribute("aria-invalid", "true");
    field.focus();
  }

  CT_LIVE.on("to-key", function () {
    view("key", true);
  });
  CT_LIVE.on("to-welcome", function () {
    view("welcome", true);
  });
  CT_LIVE.on("save-key", function () {
    CT_LIVE.run(saveKey());
  });
  CT_LIVE.on("open-openrouter", function () {
    CT_LIVE.run(CT_BRIDGE.openLink("https://openrouter.ai"));
  });
  CT_LIVE.on("open-privacy", function () {
    CT_LIVE.run(CT_BRIDGE.openLink("https://openrouter.ai/settings/privacy"));
  });
  CT_LIVE.on("show-key", function () {
    const field = keyField();
    const button = document.getElementById("show-key");
    const hidden = field.type === "password";
    field.type = hidden ? "text" : "password";
    button.querySelector(".show-label").textContent = hidden ? "Hide" : "Show";
    button.setAttribute("aria-pressed", String(hidden));
  });

  keyField().addEventListener("input", function () {
    const field = keyField();
    const cleaned = field.value.trim();
    if (cleaned !== field.value) {
      field.value = cleaned;
      keyStatus().textContent = "Spaces removed.";
    } else {
      keyStatus().textContent = "";
    }
    document.getElementById("key-error").classList.remove("on");
    field.removeAttribute("aria-invalid");
  });

  // The links of Settings and Help open the key view, with the four steps unfolded.
  if (new URLSearchParams(window.location.search).get("state") === "key") view("key", false);
  if (window.location.hash === "#guide") document.querySelector(".key-how").open = true;
})();
