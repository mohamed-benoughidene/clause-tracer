// The command palette (Ctrl+K) of the shell pages. app.js builds the palette with the prototype's
// list; this file replaces that list with the shell's own list on every page (S12D-M4-T7, points 3
// and 4). A review page adds the group "Review", which acts on that review. Each link goes to a page
// of shell/pages, or does what its label says on the page it is on.
(function () {
  const palette = document.getElementById("palette");
  if (!palette) return;
  const GO_TO = [
    ["Reviews", "home.html"],
    ["New review", "new-review.html"],
    ["Playbooks", "playbooks.html"],
    ["Customers", "customers.html"],
    ["Settings", "settings.html"],
    ["Help", "help.html"],
  ];
  const START = [
    ["Try a sample contract", "review.html?sample"],
    ["First launch", "index.html"],
  ];
  // The review's actions, set by review.js: next, find, suggestions and the Output link (or null).
  let review = null;

  // A link that runs an action closes the palette first and does not navigate.
  function item(text, key, href, action) {
    const row = document.createElement("li");
    const link = document.createElement("a");
    link.href = href;
    const label = document.createElement("span");
    label.textContent = text;
    link.append(label);
    if (key) {
      const kbd = document.createElement("kbd");
      kbd.textContent = key;
      link.append(kbd);
    }
    if (action) {
      link.addEventListener("click", event => {
        event.preventDefault();
        palette.close();
        action();
      });
    }
    row.append(link);
    return row;
  }

  function group(name, rows) {
    const row = document.createElement("li");
    const heading = document.createElement("h4");
    heading.textContent = name;
    const list = document.createElement("ul");
    list.append(...rows);
    row.append(heading, list);
    return row;
  }

  function reviewRows() {
    const rows = [
      item("Next unchecked label", "J", "#", review.next),
      item("Find in contract", "Ctrl+F", "#", review.find),
      item("Suggestions", "", "#", review.suggestions),
    ];
    if (review.outputHref) rows.push(item("Output", "", review.outputHref, null));
    return rows;
  }

  function render() {
    const groups = [];
    if (review) groups.push(group("Review", reviewRows()));
    groups.push(group("Go to", GO_TO.map(([text, href]) => item(text, "", href, null))));
    groups.push(group("Start", START.map(([text, href]) => item(text, "", href, null))));
    palette.querySelector("ul").replaceChildren(...groups);
  }

  window.CT_PALETTE = {
    setReview(actions) {
      review = actions;
      render();
    },
  };
  render();
})();
