// The import preview: one imported playbook as text, before the user keeps it.
(function () {
  const LEVEL = {
    preferred: "Preferred",
    acceptable: "Acceptable",
    walk_away: "Walk-away",
    unsure: "Unsure",
  };

  function level(name) {
    return LEVEL[name] || String(name == null ? "" : name);
  }

  function typeText(position) {
    if (position.type === "number") return "Number (" + position.unit + ")";
    if (position.type === "yes_no") return "Yes/no";
    return "Words";
  }

  function levelsText(position) {
    if (position.type === "number") {
      return (
        "Preferred " +
        position.preferred_limit +
        " · Acceptable " +
        position.acceptable_limit +
        " · Missing " +
        level(position.missing_level)
      );
    }
    if (position.type === "yes_no") {
      return (
        "Yes " +
        level(position.yes_level) +
        " · No " +
        level(position.no_level) +
        " · Missing " +
        level(position.missing_level)
      );
    }
    return (
      "Preferred " +
      position.preferred +
      " · Acceptable " +
      position.acceptable +
      " · Walk-away " +
      position.walk_away +
      " · Missing " +
      level(position.missing_level)
    );
  }

  function shape(position, index) {
    return {
      number: String(index + 1),
      topic: position.topic,
      type_text: typeText(position),
      levels: levelsText(position),
    };
  }

  async function load() {
    const id = new URLSearchParams(window.location.search).get("id");
    if (!id) return;
    const answer = await CT_BRIDGE.call("get_playbook", { playbook_id: id });
    const fileText = (answer && answer.file) || "";
    if (!fileText) return;
    let playbook;
    try {
      playbook = JSON.parse(fileText);
    } catch (_) {
      return;
    }
    const positions = playbook.positions || [];
    document.getElementById("import-name").textContent = "Import \u201c" + (playbook.name || "") + "\u201d?";
    document.getElementById("import-line").textContent =
      (playbook.name || "") +
      " \u00b7 side: " +
      (playbook.side || "") +
      " \u00b7 " +
      positions.length +
      (positions.length === 1 ? " position" : " positions");
    CT_LIVE.render(document.body, { positions: positions.map(shape) });
    document.getElementById("import-button").setAttribute(
      "href",
      "playbooks.html?imported=" + encodeURIComponent(id)
    );
  }

  CT_LIVE.run(async function () {
    await CT_BRIDGE.ready();
    await CT_BRIDGE.applySettings();
    await load();
  });
})();
