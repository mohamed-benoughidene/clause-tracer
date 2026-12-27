// The binding layer of the live pages: it sets text and attributes from engine data.
// Every piece of text goes through textContent; this file builds no markup.
(function () {
  const ALLOWED_ATTRIBUTES = new Set([
    "href", "value", "title", "aria-label", "data-id", "aria-pressed", "aria-valuenow", "style-width",
  ]);
  const PAGE_HREF = /^[a-z-]+\.html(\?[A-Za-z0-9=&_-]*)?$/;
  const handlers = new Map();

  function getPath(data, path) {
    return path.split(".").reduce((value, key) => (value == null ? undefined : value[key]), data);
  }

  function asText(value) {
    return value == null ? "" : String(value);
  }

  function bindAttribute(element, spec, data) {
    const cut = spec.indexOf(":");
    if (cut < 0) return;
    const name = spec.slice(0, cut).trim();
    const value = getPath(data, spec.slice(cut + 1).trim());
    if (!ALLOWED_ATTRIBUTES.has(name)) return;
    if (name === "href") {
      if (typeof value === "string" && PAGE_HREF.test(value)) element.setAttribute("href", value);
      else element.removeAttribute("href");
      return;
    }
    if (name === "style-width") {
      const number = typeof value === "number" ? value : Number(value);
      if (Number.isFinite(number) && number >= 0 && number <= 100) element.style.width = number + "%";
      return;
    }
    element.setAttribute(name, asText(value));
  }

  function bindElement(element, data) {
    if (element.hasAttribute("data-bind")) {
      element.textContent = asText(getPath(data, element.getAttribute("data-bind")));
    }
    const attributes = element.getAttribute("data-bind-attr");
    if (attributes) {
      attributes.split(";").forEach(spec => {
        if (spec.trim()) bindAttribute(element, spec.trim(), data);
      });
    }
    if (element.hasAttribute("data-show")) {
      element.hidden = !getPath(data, element.getAttribute("data-show"));
    }
    if (element.hasAttribute("data-hide")) {
      element.hidden = !!getPath(data, element.getAttribute("data-hide"));
    }
  }

  function renderEach(template, data) {
    const list = getPath(data, template.getAttribute("data-each"));
    let next = template.nextElementSibling;
    while (next && next.hasAttribute("data-each-item")) {
      const after = next.nextElementSibling;
      next.remove();
      next = after;
    }
    if (!Array.isArray(list)) return;
    let anchor = template;
    for (const item of list) {
      const fragment = template.content.cloneNode(true);
      const nodes = Array.from(fragment.children);
      nodes.forEach(node => node.setAttribute("data-each-item", ""));
      anchor.parentNode.insertBefore(fragment, anchor.nextSibling);
      if (nodes.length) anchor = nodes[nodes.length - 1];
      nodes.forEach(node => render(node, item));
    }
  }

  function render(root, data) {
    [root, ...root.querySelectorAll("*")].forEach(element => bindElement(element, data));
    root.querySelectorAll("template[data-each]").forEach(template => renderEach(template, data));
  }

  function goToError(code) {
    window.location.href = "error.html?code=" + encodeURIComponent(code);
  }

  function showError(reason) {
    goToError(reason && reason.code ? String(reason.code) : "unknown");
  }

  // Every promise that no one waits for goes through here, so its error ends on the error page.
  // The window can't be relied on for it: the pages are files, and Chromium (the window of
  // Windows) sends no "unhandledrejection" to the script of a file.
  // `work` is a promise, or a function that is called now. An error the work catches stays its own.
  function run(work) {
    const result = typeof work === "function" ? work() : work;
    return Promise.resolve(result).catch(showError);
  }

  // The same for a listener: gives a function that runs `listener` and shows its error.
  function caught(listener) {
    return event => run(listener(event));
  }

  function on(name, handler) {
    if (!handlers.has(name)) handlers.set(name, []);
    handlers.get(name).push(handler);
  }

  document.addEventListener("click", event => {
    if (!(event.target instanceof Element)) return;
    const element = event.target.closest("[data-act]");
    if (!element) return;
    const holder = element.closest("[data-id]");
    const id = holder ? holder.getAttribute("data-id") : undefined;
    (handlers.get(element.getAttribute("data-act")) || []).forEach(handler => {
      run(handler(element, id));
    });
  });

  function setStates(names) {
    const wanted = new Set(names);
    document.querySelectorAll("[data-state]").forEach(element => {
      const tokens = element.getAttribute("data-state").split(/\s+/);
      element.classList.toggle("on", tokens.some(token => wanted.has(token)));
    });
    document.querySelectorAll("[data-state-hide]").forEach(element => {
      const tokens = element.getAttribute("data-state-hide").split(/\s+/);
      element.hidden = tokens.some(token => wanted.has(token));
    });
  }

  function toast(text) {
    if (window.CT && window.CT.toast) window.CT.toast(text);
  }

  // A rejection that still got past `run` ends there too, where the window reports it.
  window.addEventListener("unhandledrejection", event => showError(event.reason));

  // A clause span often starts with the printed number, which the pages show in their own column.
  // Give the index where the words start, or `start` when the span does not begin with the number.
  // Hidden text is never skipped. Indexes are positions in the JavaScript string.
  function bodyStart(source, start, end, number, hidden) {
    const printed = number == null ? "" : String(number);
    const text = source.slice(start, end);
    if (!printed || !text.startsWith(printed)) return start;
    const rest = /^[.):]?(?:\s+|$)/.exec(text.slice(printed.length));
    if (!rest) return start;
    const body = start + printed.length + rest[0].length;
    const hides = (hidden || []).some(span => span.start < body && span.end > start);
    return hides ? start : body;
  }

  // The engine counts characters, and a JavaScript string counts UTF-16 units: an emoji is one
  // character and two units. `unit` turns an engine offset into a string index, `point` turns it back.
  function indexes(source) {
    const units = [0];
    for (const character of source) units.push(units[units.length - 1] + character.length);
    const points = new Map(units.map((unit, point) => [unit, point]));
    return {
      unit: point => units[Math.min(Math.max(point, 0), units.length - 1)],
      point: unit => points.get(unit),
    };
  }

  // A new id for a review or a playbook: 32 hexadecimal characters.
  function newId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  }

  window.CT_LIVE = { render, on, run, caught, setStates, toast, bodyStart, indexes, newId };
})();
