// The bridge between a live page and the shell: window.pywebview.api.
// It also polls the engine's events, so a page change loses none.
(function () {
  const handlers = new Map();
  let last = 0;

  function api() {
    return window.pywebview.api;
  }

  function ready() {
    if (window.pywebview && window.pywebview.api) return Promise.resolve();
    return new Promise(resolve => {
      window.addEventListener("pywebviewready", () => resolve(), { once: true });
    });
  }

  async function call(method, params = {}) {
    const answer = await api().call(method, params);
    if (!answer.ok) {
      const error = new Error(answer.error.code);
      error.code = answer.error.code;
      error.context = answer.error.context;
      throw error;
    }
    return answer.result;
  }

  function onEvent(name, fn) {
    if (!handlers.has(name)) handlers.set(name, []);
    handlers.get(name).push(fn);
  }

  function emit(event) {
    (handlers.get(event.event) || []).forEach(fn => fn(event));
  }

  function goToError(code) {
    window.location.href = "error.html?code=" + encodeURIComponent(code);
  }

  function wait(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
  }

  async function startEvents(after) {
    let position = after;
    for (;;) {
      let answer;
      try {
        answer = await api().next_events(position);
      } catch (_) {
        await wait(1000);
        continue;
      }
      for (const event of answer.events || []) {
        if (event.event === "engine_gone") {
          // The first page says itself why the start failed.
          if (document.body.hasAttribute("data-start-page")) return;
          goToError("engine_gone");
          return;
        }
        emit(event);
      }
      position = answer.last;
      last = answer.last;
    }
  }

  function position() {
    return last;
  }

  // The event position to start from, when the address carries one.
  function afterFromUrl() {
    const value = new URLSearchParams(window.location.search).get("after");
    if (value === null || !/^\d+$/.test(value)) return null;
    const number = Number(value);
    return number <= 2000000000 ? number : null;
  }

  // The foot of the sidebar: the words of the page stay when the engine does not say.
  function showSidebarFoot(answer) {
    const lines = document.querySelectorAll(".sidebar-foot p");
    if (lines.length < 2) return;
    if (typeof answer.has_key === "boolean") {
      lines[0].lastChild.textContent = answer.has_key ? "OpenRouter key saved" : "No key saved";
    }
    if (typeof answer.settings.private_mode_default === "boolean") {
      lines[1].lastChild.textContent =
        "Private mode: " + (answer.settings.private_mode_default ? "On" : "Off");
    }
  }

  // Give the settings, or null when they did not come: the page then keeps its defaults.
  async function applySettings() {
    try {
      await ready();
      const answer = await call("get_settings");
      const settings = answer.settings;
      showSidebarFoot(answer);
      window.CT.applyTheme(settings.theme);
      document.documentElement.dataset.text = String(settings.text_size);
      document.body.style.zoom = settings.text_size === 100 ? "" : String(settings.text_size / 100);
      return settings;
    } catch (_) {
      return null;
    }
  }

  // The window chooses the id of a new review, so a request that is sent twice makes one review.
  function makeReviewId() {
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  }

  function pickFile() {
    return api().pick_file();
  }

  function saveFile(suggested) {
    return api().save_file(suggested);
  }

  function openLink(url) {
    return api().open_link(url);
  }

  function appInfo() {
    return api().app_info();
  }

  // The window tabs: the list of open reviews, kept by the shell's Api.
  function listTabs() {
    return api().list_tabs();
  }

  function openTab(reviewId, title, page) {
    return api().open_tab(reviewId, title, page);
  }

  function closeTab(reviewId) {
    return api().close_tab(reviewId);
  }

  // What the user typed, kept in the memory of the shell while another page is open.
  async function keepForm(form) {
    const answer = await api().keep_form(form);
    if (!answer.ok) throw new Error(answer.error.code);
  }

  async function takeForm() {
    return (await api().take_form()).form;
  }

  window.CT_BRIDGE = { makeReviewId, ready, call, onEvent, startEvents, position, afterFromUrl, applySettings, showSidebarFoot, pickFile, saveFile, openLink, appInfo, listTabs, openTab, closeTab, keepForm, takeForm };
})();
