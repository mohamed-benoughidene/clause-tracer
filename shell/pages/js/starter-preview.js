// The starter preview: the starter's positions as text, and a copy to the user's playbooks.
(function () {
  const TEXT = (window.CT_TEXT && window.CT_TEXT.playbooks) || {};
  const LEVEL = {
    preferred: "Preferred",
    acceptable: "Acceptable",
    walk_away: "Walk-away",
    unsure: "Unsure",
  };
  let fileText = "";

  function level(name) {
    return LEVEL[name] || String(name == null ? "" : name);
  }

  function typeText(position) {
    if (position.type === "number") {
      const direction = position.direction === "lower_is_better" ? "lower" : "higher";
      return "Number (" + position.unit + "), " + direction + " is better";
    }
    if (position.type === "yes_no") return "Yes/no";
    return "Words";
  }

  function limitText(position, limit) {
    const comparison = position.direction === "lower_is_better" ? "At or under " : "At or over ";
    return comparison + limit;
  }

  function walkAwayText(position) {
    if (position.type === "number") {
      const comparison = position.direction === "lower_is_better" ? "Above " : "Below ";
      return comparison + position.acceptable_limit;
    }
    if (position.type === "words") return position.walk_away;
    return "—";
  }

  function preferredText(position) {
    if (position.type === "number") return limitText(position, position.preferred_limit);
    if (position.type === "yes_no") return level(position.yes_level);
    return position.preferred;
  }

  function acceptableText(position) {
    if (position.type === "number") return limitText(position, position.acceptable_limit);
    if (position.type === "yes_no") return level(position.no_level);
    return position.acceptable;
  }

  function shape(position, index) {
    return {
      number: String(index + 1),
      topic: position.topic,
      type_text: typeText(position),
      preferred: preferredText(position),
      acceptable: acceptableText(position),
      walk_away: walkAwayText(position),
      missing: level(position.missing_level),
    };
  }

  function newPlaybookId() {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  }

  async function load() {
    const list = await CT_BRIDGE.call("list_playbooks");
    const starter = ((list && list.playbooks) || []).find(entry => entry.starter);
    if (!starter) return;
    const answer = await CT_BRIDGE.call("get_playbook", { playbook_id: starter.id });
    fileText = (answer && answer.file) || "";
    if (!fileText) return;
    const playbook = JSON.parse(fileText);
    document.getElementById("starter-name").textContent = playbook.name || "";
    document.getElementById("starter-line").textContent = String(TEXT.starter_line || "").replace(
      "[side]",
      playbook.side || ""
    );
    CT_LIVE.render(document.body, {
      positions: (playbook.positions || []).map(shape),
    });
  }

  document.getElementById("copy-starter").addEventListener("click", async function () {
    if (!fileText) return;
    const playbookId = newPlaybookId();
    await CT_BRIDGE.call("save_playbook", { playbook_id: playbookId, file: fileText });
    window.location.href = "playbook-editor.html?id=" + playbookId;
  });

  void (async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await load();
  })();
})();
