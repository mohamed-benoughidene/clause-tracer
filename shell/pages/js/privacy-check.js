// Privacy check: the list of replaced names, their controls, and the private mode.
(function () {
  const REVIEW_ID = /^[0-9a-f]{32}$/;
  const reviewId = new URLSearchParams(window.location.search).get("review");
  // The kind words are the owner's, from docs/ux-copy.md (`placeholder_label`).
  // words.js holds no such table, and this page may not edit it.
  const KIND = {
    person: "Person",
    company: "Company",
    address: "Address",
    email: "Email",
    phone: "Phone",
    id: "ID",
    bank: "Bank",
  };
  // The deck's words for a refusal that the privacy table does not hold.
  const EXTRA = {
    sending_closed: "Sending to the AI service is not open in this version. Nothing was sent.",
  };
  let entities = [];
  let unticked = [];
  let pendingMerge = null;
  let privateOn = true;

  function refusalText(code, context) {
    const table = (window.CT_TEXT && window.CT_TEXT.privacy_refusals) || {};
    let text = table[code] || EXTRA[code] || String(code);
    for (const [key, value] of Object.entries(context || {})) {
      text = text.split("[" + key + "]").join(String(value));
    }
    return text;
  }

  function showRefusal(error) {
    const holder = document.getElementById("refusals");
    holder.textContent = "";
    const notice = document.createElement("div");
    notice.className = "notice warn";
    notice.setAttribute("role", "note");
    const line = document.createElement("p");
    line.textContent = refusalText(error.code, error.context);
    notice.append(line);
    holder.append(notice);
  }

  async function reload() {
    const answer = await CT_BRIDGE.call("get_review", { review_id: reviewId });
    render(answer);
    void CT_TABS.open(reviewId, (((answer || {}).review || {}).row || {}).name || "", "privacy-check.html");
  }

  async function sendPrivacy(change) {
    try {
      await CT_BRIDGE.call("update_draft", { review_id: reviewId, privacy_changes: [change] });
      await reload();
    } catch (error) {
      showRefusal(error);
      if (error.code === "confirm_stale") await reload();
    }
  }

  function distinctTexts(entity, read) {
    const source = read.text || "";
    const seen = [];
    for (const span of entity.spans || []) {
      const value = source.slice(span.start, span.end);
      if (!seen.includes(value)) seen.push(value);
    }
    return seen;
  }

  function rowElement(entity, place, read) {
    const texts = distinctTexts(entity, read);
    const item = document.createElement("li");
    item.className = "repl";
    item.setAttribute("data-id", String(place));
    item.classList.toggle("name-variants", texts.length > 1);

    const main = document.createElement("label");
    main.className = "repl-main";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !unticked.includes(entity.id);
    box.setAttribute("data-act", "toggle");
    const placeholder = document.createElement("span");
    placeholder.className = "ph";
    placeholder.textContent = (KIND[entity.kind] || String(entity.kind)) + " " + entity.number;
    const value = document.createElement("span");
    value.className = "val";
    value.textContent = texts.length ? texts[0] : "";
    const count = document.createElement("span");
    count.className = "count";
    const places = (entity.spans || []).length;
    count.textContent = places + (places === 1 ? " place" : " places");
    main.append(box, placeholder, value, count);

    const tools = document.createElement("div");
    tools.className = "repl-tools";
    const merge = document.createElement("button");
    merge.className = "btn btn-sm";
    merge.type = "button";
    merge.setAttribute("data-act", "merge");
    merge.textContent = "Join with another";
    const select = document.createElement("select");
    select.className = "input";
    select.setAttribute("aria-label", "Name to split out");
    texts.forEach(function (text, index) {
      const option = document.createElement("option");
      option.value = String(index + 1);
      option.textContent = text;
      select.append(option);
    });
    const split = document.createElement("button");
    split.className = "btn btn-sm";
    split.type = "button";
    split.setAttribute("data-act", "split");
    split.textContent = "Split out";
    const variants = document.createElement("span");
    variants.className = "variants small muted";
    variants.textContent = texts.length + " names";
    tools.append(merge, select, split, variants);

    item.append(main, tools);
    return item;
  }

  function render(review) {
    pendingMerge = null;
    const one = (review && review.review) || {};
    const derived = one.derived || {};
    const read = derived.read || {};
    entities = derived.group || [];
    const count = entities.length;
    CT_LIVE.render(document.body, {
      row: one.row || {},
      back_href: "contract-check.html?review=" + reviewId,
      count_text: count + (count === 1 ? " item" : " items"),
    });
    const list = document.getElementById("repl-list");
    list.textContent = "";
    entities.forEach(function (entity, index) {
      list.append(rowElement(entity, index + 1, read));
    });
    document.getElementById("contract-text").textContent = read.text || "";
    if (one.row) privateOn = one.row.privacy_mode === "on";
    updatePrivate();
  }

  function updatePrivate() {
    document.getElementById("private-switch").setAttribute("aria-checked", String(privateOn));
    document.getElementById("private-off-warning").hidden = privateOn;
  }

  async function setPrivateMode(value) {
    try {
      await CT_BRIDGE.call("update_draft", { review_id: reviewId, private_mode: value });
      privateOn = value === "on";
      updatePrivate();
      await reload();
    } catch (error) {
      showRefusal(error);
    }
  }

  CT_LIVE.on("toggle", function (element, id) {
    const place = Number(id);
    const entity = entities[place - 1];
    if (!entity) return;
    if (element.checked) {
      const index = unticked.indexOf(entity.id);
      const n = index + 1;
      unticked.splice(index, 1);
      void sendPrivacy({ action: "restore", rows: [n] });
    } else {
      unticked.push(entity.id);
      void sendPrivacy({ action: "keep", rows: [place] });
    }
  });

  CT_LIVE.on("merge", function (element, id) {
    const place = Number(id);
    if (pendingMerge === null) {
      pendingMerge = place;
      element.closest(".repl").classList.add("is-merging");
      return;
    }
    const rows = [pendingMerge, place];
    pendingMerge = null;
    void sendPrivacy({ action: "merge", rows: rows });
  });

  CT_LIVE.on("split", function (element, id) {
    const select = element.closest(".repl").querySelector("select");
    void sendPrivacy({ action: "split", rows: [Number(id)], name: Number(select.value) });
  });

  CT_LIVE.on("start", function () {
    void (async function () {
      try {
        const position = await window.pywebview.api.event_position();
        await CT_BRIDGE.call("update_draft", { review_id: reviewId, confirm: true });
        await CT_BRIDGE.call("start_review", { review_id: reviewId });
        window.location.href = "running.html?review=" + reviewId + "&after=" + position;
      } catch (error) {
        showRefusal(error);
        if (error.code === "confirm_stale") await reload();
      }
    })();
  });

  CT_LIVE.on("view-real", function () {
    document.getElementById("viewer").classList.remove("ai");
  });
  CT_LIVE.on("view-ai", function () {
    document.getElementById("viewer").classList.add("ai");
  });

  document.getElementById("private-switch").addEventListener("click", function () {
    if (privateOn) document.getElementById("private-off").showModal();
    else void setPrivateMode("on");
  });

  CT_LIVE.on("private-ok", function () {
    CT_BRIDGE.expectYes = true;
    void setPrivateMode("off");
  });

  // The engine asks yes_no when private mode goes off. Only the dialog's yes is a yes.
  CT_BRIDGE.onEvent("ask_yes_no", function (event) {
    const wantsYes = CT_BRIDGE.expectYes === true;
    CT_BRIDGE.expectYes = false;
    const api = window.pywebview.api;
    if (api.answer_ask) api.answer_ask(event.ask_id, { yes: wantsYes });
  });

  if (reviewId !== null && !REVIEW_ID.test(reviewId)) {
    window.location.href = "error.html?code=unknown";
  } else if (reviewId !== null) {
    void (async function () {
      await CT_BRIDGE.applySettings();
      await CT_BRIDGE.ready();
      void CT_BRIDGE.startEvents(await window.pywebview.api.event_position());
      try {
        await reload();
      } catch (error) {
        window.location.href =
          "error.html?code=" + encodeURIComponent(String(error.code || "unknown"));
      }
    })();
  }
})();
