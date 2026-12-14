const state = {contract: null, openId: null};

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

function answerFor(contract, positionId) {
  return contract.answers.find((answer) => answer.position_id === positionId) || null;
}

function isDone(answer) {
  if (answer === null || answer.kind === null || answer.later) {
    return false;
  }
  return answer.kind === "missing" || answer.quotes.length > 0;
}

function renderText(contract) {
  const section = document.createElement("section");
  section.id = "text";
  const head = document.createElement("h2");
  head.textContent = "Contract text. Click a clause.";
  section.append(head);
  for (const block of contract.blocks) {
    const element = document.createElement("div");
    element.className = "block";
    element.dataset.start = block.start;
    element.dataset.end = block.end;
    element.textContent = block.text;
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

function render() {
  const contract = state.contract;
  if (contract === null) {
    return;
  }
  document.getElementById("title").textContent = contract.id;
  const view = document.getElementById("view");
  view.replaceChildren();
  const back = document.createElement("button");
  back.id = "back";
  back.textContent = "All contracts";
  back.addEventListener("click", () => showList());
  const columns = document.createElement("div");
  columns.id = "columns";
  columns.append(renderText(contract));
  columns.append(renderPositions(contract));
  view.append(back);
  view.append(columns);
}

showList();
