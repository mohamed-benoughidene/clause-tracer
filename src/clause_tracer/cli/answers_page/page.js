const state = {contract: null, openId: null};
const messages = new Map();
let pending = Promise.resolve();
let released = Promise.resolve();

function inTurn(step) {
  pending = pending.then(step).catch(() => {});
}

document.addEventListener(
  "mousedown",
  (event) => {
    const onSelect = event.target instanceof Element && event.target.closest("select") !== null;
    if (event.button !== 0 || onSelect) {
      return;
    }
    released = new Promise((resolve) => {
      document.addEventListener("mouseup", () => setTimeout(resolve, 0), {once: true});
    });
  },
  true,
);

const levelWords = {
  preferred: "Preferred",
  acceptable: "Acceptable",
  walk_away: "Walk-away",
  unsure: "Unsure",
};

function token() {
  return document.querySelector('meta[name="answers-token"]').content;
}

async function api(method, path, body) {
  const headers = {"X-Answers-Token": token()};
  const options = {method, headers};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "request_failed");
  }
  return data;
}

function setMessage(text) {
  document.getElementById("message").textContent = text;
}

function statusText(contract) {
  if (contract.status === "not_started") {
    return "Not started";
  }
  if (contract.status === "partly") {
    return `Partly done, ${contract.answered} of ${contract.total}`;
  }
  if (contract.status === "done") {
    return "Done";
  }
  if (contract.status === "stale") {
    return "Changed since you answered";
  }
  return "Cannot be read";
}

async function showList() {
  state.contract = null;
  state.openId = null;
  messages.clear();
  setMessage("");
  let data;
  try {
    data = await api("GET", "/api/contracts");
  } catch (error) {
    setMessage(`Not loaded: ${error.message}`);
    return;
  }
  document.getElementById("title").textContent = "Your contracts";
  const view = document.getElementById("view");
  view.replaceChildren();
  const list = document.createElement("ul");
  list.id = "contracts";
  for (const contract of data.contracts) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.dataset.contract = contract.id;
    button.textContent = `${contract.id}. ${statusText(contract)}`;
    button.addEventListener("click", () => showContract(contract.id));
    item.append(button);
    list.append(item);
  }
  view.append(list);
}

async function showContract(id) {
  messages.clear();
  setMessage("");
  let data;
  try {
    data = await api("GET", `/api/contracts/${encodeURIComponent(id)}`);
  } catch (error) {
    setMessage(`Not loaded: ${error.message}`);
    return;
  }
  state.contract = data;
  state.openId = null;
  render();
}

async function reloadContract() {
  const id = state.contract.id;
  const data = await api("GET", `/api/contracts/${encodeURIComponent(id)}`);
  await released;
  state.contract = data;
  render();
}

function answerFor(contract, positionId) {
  return contract.answers.find((answer) => answer.position_id === positionId) || null;
}

function currentAnswer(positionId) {
  if (state.contract === null) {
    return null;
  }
  return answerFor(state.contract, positionId);
}

function isDone(answer) {
  if (answer === null || answer.kind === null || answer.later) {
    return false;
  }
  return answer.kind === "missing" || answer.quotes.length > 0;
}

function answerObject(answer, changes) {
  const base = {
    kind: answer === null ? null : answer.kind,
    numbers: answer === null ? [] : answer.numbers.slice(),
    no_limit: answer === null ? false : answer.no_limit,
    level: answer === null ? null : answer.level,
    quotes:
      answer === null
        ? []
        : answer.quotes.map((quote) => ({start: quote.start, end: quote.end})),
    later: answer === null ? false : answer.later,
  };
  return Object.assign(base, changes);
}

function save(positionId, build) {
  inTurn(async () => {
    try {
      const answer = build(currentAnswer(positionId));
      await api(
        "POST",
        `/api/contracts/${encodeURIComponent(state.contract.id)}/answers/${encodeURIComponent(positionId)}`,
        answer,
      );
      messages.set(positionId, "Saved");
      await reloadContract();
    } catch (error) {
      messages.set(positionId, `Not saved: ${error.message}`);
      render();
    }
  });
}

function actionButton(label, act) {
  const button = document.createElement("button");
  button.dataset.act = act;
  button.textContent = label;
  return button;
}

function numberLine(unit, value, editor) {
  const line = document.createElement("label");
  line.className = "number-line";
  const name = document.createElement("span");
  name.textContent = unit;
  const input = document.createElement("input");
  input.className = "number";
  input.type = "text";
  input.inputMode = "decimal";
  input.value = value;
  input.addEventListener("change", () => saveNumbers(editor));
  line.append(name, input);
  return line;
}

function saveNumbers(editor) {
  const positionId = editor.dataset.position;
  const values = Array.from(editor.querySelectorAll("input.number"))
    .map((input) => input.value.trim())
    .filter((value) => value !== "");
  const box = editor.querySelector('[data-act="no-limit"]');
  const noLimit = box !== null && box.checked;
  const numbers = noLimit ? [] : values;
  const kind = numbers.length > 0 || noLimit ? "numbers" : null;
  save(positionId, (answer) => answerObject(answer, {kind, numbers, no_limit: noLimit}));
}

function selectionQuote() {
  const selection = window.getSelection();
  if (selection === null || selection.rangeCount === 0 || selection.isCollapsed) {
    return null;
  }
  const range = selection.getRangeAt(0);
  const startBlock = blockOf(range.startContainer);
  const endBlock = blockOf(range.endContainer);
  if (startBlock === null || startBlock !== endBlock) {
    return null;
  }
  const base = Number(startBlock.dataset.start);
  const start = base + offsetIn(startBlock, range.startContainer, range.startOffset);
  const end = base + offsetIn(startBlock, range.endContainer, range.endOffset);
  if (start >= end) {
    return null;
  }
  return {start, end};
}

function blockOf(node) {
  const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
  return element === null ? null : element.closest(".block");
}

function offsetIn(block, node, offset) {
  const range = document.createRange();
  range.selectNodeContents(block);
  range.setEnd(node, offset);
  return Array.from(range.toString()).length;
}

function toggleQuote(positionId, start, end) {
  save(positionId, (answer) => {
    const quotes =
      answer === null
        ? []
        : answer.quotes.map((quote) => ({start: quote.start, end: quote.end}));
    const index = quotes.findIndex((quote) => quote.start === start && quote.end === end);
    if (index === -1) {
      quotes.push({start, end});
    } else {
      quotes.splice(index, 1);
    }
    const kind = answer !== null && answer.kind === "missing" ? null : answer === null ? null : answer.kind;
    return answerObject(answer, {kind, quotes});
  });
}

function addQuote(positionId, quote) {
  save(positionId, (answer) => {
    const quotes =
      answer === null
        ? []
        : answer.quotes.map((item) => ({start: item.start, end: item.end}));
    if (!quotes.some((item) => item.start === quote.start && item.end === quote.end)) {
      quotes.push(quote);
    }
    const kind = answer !== null && answer.kind === "missing" ? null : answer === null ? null : answer.kind;
    return answerObject(answer, {kind, quotes});
  });
}

function renderEditor(position, answer) {
  const editor = document.createElement("div");
  editor.className = "answer";
  editor.dataset.position = position.id;

  if (position.type === "number") {
    const values = answer !== null && answer.numbers.length > 0 ? answer.numbers : [""];
    for (const value of values) {
      editor.append(numberLine(position.unit, value, editor));
    }
    const add = actionButton("Add another number", "add-number");
    add.addEventListener("click", () =>
      inTurn(() => {
        const current = document.querySelector(`.answer[data-position="${position.id}"]`);
        if (current === null) {
          return;
        }
        const button = current.querySelector('[data-act="add-number"]');
        const line = numberLine(position.unit, "", current);
        current.insertBefore(line, button);
        line.querySelector("input").focus();
      }),
    );
    editor.append(add);
    const tick = document.createElement("label");
    tick.className = "tick";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.dataset.act = "no-limit";
    box.checked = answer !== null && answer.no_limit;
    box.addEventListener("change", () => saveNumbers(editor));
    tick.append(box, " No limit");
    editor.append(tick);
  }

  if (position.type === "yes_no") {
    const yes = actionButton("Yes", "yes");
    yes.addEventListener("click", () =>
      save(position.id, (current) =>
        answerObject(current, {kind: "yes", numbers: [], no_limit: false, level: null}),
      ),
    );
    const no = actionButton("No", "no");
    no.addEventListener("click", () =>
      save(position.id, (current) =>
        answerObject(current, {kind: "no", numbers: [], no_limit: false, level: null}),
      ),
    );
    editor.append(yes, no);
  }

  if (position.type === "words") {
    const select = document.createElement("select");
    select.className = "level";
    const choices = [
      ["", "Choose one"],
      ["preferred", "Preferred"],
      ["acceptable", "Acceptable"],
      ["walk_away", "Walk-away"],
      ["unsure", "Unsure"],
    ];
    for (const [value, label] of choices) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      select.append(option);
    }
    select.value = answer !== null && answer.level !== null ? answer.level : "";
    select.addEventListener("change", () => {
      const level = select.value;
      if (level === "") {
        save(position.id, (current) =>
          answerObject(current, {kind: null, numbers: [], no_limit: false, level: null}),
        );
      } else {
        save(position.id, (current) =>
          answerObject(current, {
            kind: "level",
            numbers: [],
            no_limit: false,
            level,
          }),
        );
      }
    });
    editor.append(select);
  }

  const missing = actionButton("Not in the contract", "missing");
  missing.addEventListener("click", () =>
    save(position.id, (current) =>
      answerObject(current, {
        kind: "missing",
        numbers: [],
        no_limit: false,
        level: null,
        quotes: [],
      }),
    ),
  );
  editor.append(missing);

  if (position.type === "number" || position.type === "yes_no") {
    const unclear = actionButton("The contract is not clear", "unclear");
    unclear.addEventListener("click", () =>
      save(position.id, (current) =>
        answerObject(current, {kind: "unclear", numbers: [], no_limit: false, level: null}),
      ),
    );
    editor.append(unclear);
  }

  const answerButtons = ["yes", "no", "missing", "unclear"];
  for (const button of editor.querySelectorAll("button")) {
    if (answerButtons.includes(button.dataset.act)) {
      const chosen = answer !== null && answer.kind === button.dataset.act;
      button.setAttribute("aria-pressed", String(chosen));
    }
  }

  const later = actionButton("Come back to this later", "later");
  later.addEventListener("click", () =>
    save(position.id, (current) =>
      answerObject(current, {later: current === null ? true : !current.later}),
    ),
  );
  editor.append(later);

  const clear = actionButton("Clear answer", "clear");
  clear.addEventListener("click", () => save(position.id, () => answerObject(null, {})));
  editor.append(clear);

  const use = actionButton("Use the selected words", "use-selection");
  use.addEventListener("mousedown", (event) => event.preventDefault());
  use.addEventListener("click", () => {
    const quote = selectionQuote();
    if (quote !== null) {
      addQuote(position.id, quote);
    }
  });
  editor.append(use);

  return editor;
}

function labelLine(position, answer) {
  if (position.type === "words" || answer === null || answer.label === null) {
    return null;
  }
  const line = document.createElement("p");
  line.className = "label";
  line.append("Your playbook says: ");
  if (answer.label === "walk_away") {
    const mark = document.createElement("span");
    mark.className = "walk-mark";
    mark.textContent = "✕ ";
    const word = document.createElement("span");
    word.className = "walk-word";
    word.textContent = "Walk-away";
    line.append(mark, word);
  } else {
    line.append(levelWords[answer.label] || "");
  }
  return line;
}

function savedText(position, answer) {
  const message = messages.get(position.id);
  if (message !== undefined && message.startsWith("Not saved")) {
    return message;
  }
  if (answer !== null && answer.rule_changed) {
    return "The rule changed. Answer again.";
  }
  if (
    answer !== null &&
    answer.kind !== null &&
    answer.kind !== "missing" &&
    answer.quotes.length === 0
  ) {
    return "Saved. Click the clause that says it.";
  }
  if (message !== undefined) {
    return message;
  }
  return "";
}

function renderText(contract) {
  const section = document.createElement("section");
  section.id = "text";
  const head = document.createElement("h2");
  head.textContent = "Contract text. Click a clause.";
  section.append(head);
  const openAnswer = state.openId === null ? null : answerFor(contract, state.openId);
  for (const block of contract.blocks) {
    const element = document.createElement("div");
    element.className = "block";
    element.dataset.start = block.start;
    element.dataset.end = block.end;
    element.textContent = block.text;
    if (
      openAnswer !== null &&
      openAnswer.quotes.some(
        (quote) => quote.start >= block.start && quote.end <= block.end,
      )
    ) {
      element.dataset.quoted = "true";
    }
    element.addEventListener("click", () => {
      if (state.openId === null) {
        return;
      }
      const selection = window.getSelection();
      if (selection !== null && !selection.isCollapsed) {
        return;
      }
      toggleQuote(state.openId, Number(element.dataset.start), Number(element.dataset.end));
    });
    section.append(element);
  }
  return section;
}

function renderPositionBody(position, contract) {
  const body = document.createElement("div");
  body.className = "position-body";
  for (const rule of position.rules) {
    const line = document.createElement("p");
    line.className = "rule";
    line.textContent = rule;
    body.append(line);
  }
  if (position.why_note !== null) {
    const why = document.createElement("p");
    why.className = "why";
    why.textContent = `Why: ${position.why_note}`;
    body.append(why);
  }
  const answer = answerFor(contract, position.id);
  body.append(renderEditor(position, answer));
  const label = labelLine(position, answer);
  if (label !== null) {
    body.append(label);
  }
  const saved = savedText(position, answer);
  if (saved !== "") {
    const line = document.createElement("p");
    line.className = "saved";
    line.textContent = saved;
    body.append(line);
  }
  return body;
}

function renderPositions(contract) {
  const section = document.createElement("section");
  section.id = "positions";
  const head = document.createElement("h2");
  head.textContent = `What you look for: ${contract.positions.length} positions`;
  section.append(head);
  for (const position of contract.positions) {
    const article = document.createElement("article");
    article.className = "position";
    article.dataset.position = position.id;
    const button = document.createElement("button");
    button.className = "position-head";
    button.textContent = `${position.id}. ${position.topic}`;
    button.addEventListener("click", () => {
      state.openId = state.openId === position.id ? null : position.id;
      render();
    });
    article.append(button);
    const answer = answerFor(contract, position.id);
    if (answer !== null && answer.later) {
      const word = document.createElement("span");
      word.className = "position-state";
      word.textContent = "later";
      article.append(word);
    } else if (isDone(answer)) {
      const word = document.createElement("span");
      word.className = "position-state";
      word.textContent = "done";
      article.append(word);
    }
    if (state.openId === position.id) {
      article.append(renderPositionBody(position, contract));
    }
    section.append(article);
  }
  return section;
}

async function keepAnswers() {
  try {
    await api(
      "POST",
      `/api/contracts/${encodeURIComponent(state.contract.id)}/rematch`,
      {},
    );
    await reloadContract();
  } catch (error) {
    setMessage(`Not saved: ${error.message}`);
  }
}

function renderStale(contract) {
  const box = document.createElement("div");
  box.className = "stale";
  const line = document.createElement("p");
  line.textContent = "The contract text changed after you answered.";
  const rematch = document.createElement("button");
  rematch.id = "rematch";
  rematch.textContent = "Keep my answers";
  rematch.addEventListener("click", () => keepAnswers());
  const note = document.createElement("p");
  note.textContent = "A clause that changed must be clicked again.";
  box.append(line, rematch, note);
  return box;
}

function render() {
  const contract = state.contract;
  if (contract === null) {
    return;
  }
  document.getElementById("title").textContent = contract.id;
  const view = document.getElementById("view");
  const oldList = document.getElementById("positions");
  const listTop = oldList === null ? 0 : oldList.scrollTop;
  view.replaceChildren();
  const back = document.createElement("button");
  back.id = "back";
  back.textContent = "All contracts";
  back.addEventListener("click", () => inTurn(showList));
  view.append(back);
  if (contract.status === "stale") {
    view.append(renderStale(contract));
  }
  const columns = document.createElement("div");
  columns.id = "columns";
  columns.append(renderText(contract));
  columns.append(renderPositions(contract));
  view.append(columns);
  document.getElementById("positions").scrollTop = listTop;
}

showList();
