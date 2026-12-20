// The words of the app that the shell shows. Owner-approved 19 Dec 2026 (S12B-M3-T2).
// Source: docs/ux-copy.md. Words with [n], [row] and the like are filled in by the page.
// CT_WORDS: the error page, one entry for each code. CT_TEXT: every other screen.
window.CT_WORDS = {
  engine_gone: {
    title: "The review couldn't be opened",
    body:
      "The part of Clause Tracer that reads contracts stopped. Close the app and open it again. Your reviews are saved. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  timeout: {
    title: "The review couldn't be opened",
    body:
      "This took longer than expected. Nothing was lost. Click Try again. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  bad_url: {
    title: "The review couldn't be opened",
    body:
      "This link can't be opened from here. Only links that start with https or http open. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  unknown_method: {
    title: "The review couldn't be opened",
    body:
      "The window asked for something the app doesn't do. This is a fault in the app, not in your contract. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  bad_params: {
    title: "The review couldn't be opened",
    body:
      "The window sent a request in the wrong shape. This is a fault in the app, not in your contract. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  request_too_large: {
    title: "The review couldn't be opened",
    body:
      "That request was too large to send. Nothing was lost. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  paste_too_large: {
    title: "The review couldn't be opened",
    body:
      "This text is too long to paste in one go. Paste only the pages you want reviewed. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  review_running: {
    title: "The review couldn't be opened",
    body:
      "This review is running now. Wait for it to finish, or cancel it first. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  bad_fix: {
    title: "The review couldn't be opened",
    body:
      "That change doesn't fit this contract's text. Open the contract check again. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  not_ready_to_check: {
    title: "The review couldn't be opened",
    body:
      "This review isn't ready for that yet. Open it from Reviews. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  response_too_large: {
    title: "The review couldn't be opened",
    body:
      "The answer was too large to show. Nothing was lost. Click Try again. Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
  unknown: {
    title: "The review couldn't be opened",
    body:
      "Your files are safe. Copy the details and report the problem on GitHub, at github.com/mohamed-benoughidene/clause-tracer/issues.",
  },
};

window.CT_TEXT = {
  files: {
    word_alt_chunk: "This Word file pulls in content from another file, so it can't be read safely. Open it in Word, copy all the text into a new document, save it as .docx, then load that. Or paste the text.",
    paste_words: "This text has [words] words. The limit is 50,000 words. Paste only the pages you want reviewed.",
    paste_too_large: "This text is too long to paste in one go. Paste only the pages you want reviewed.",
    pdf_chars: "This PDF has [chars] characters of text. The limit is 400,000. Paste only the pages you want reviewed.",
    hidden_items: "This file has [hidden_items] hidden items, such as hidden words and the places they are shown. The limit is 50,000. Choose another file, or paste the text.",
    pdf_form_fields: "Page [page] has filled form fields. Text typed into them isn't read, so check those fields yourself.",
    pdf_annotations: "Page [page] has comments or other additions, such as text boxes or stamps. Their words aren't read, so check them yourself.",
  },
  privacy_refusals: {
    keep_party: "Item [row] comes from the party details, so it's always replaced.",
    bad_row: "There is no item [row] in the list.",
    same_kind: "Items [first] and [second] are different kinds, so they can't be joined. Join two items of the same kind.",
    same_row: "Both are the same item. Pick two different items.",
    split_one: "Item [row] has only one name, so it can't be split. Pick an item with two names or more.",
    bad_variant: "Item [row] has no such name.",
    confirm_stale: "The list changed while you were looking at it. Check it again, then start the review.",
    party_needs_name: "Each party needs a name. Add the name the contract uses.",
  },
  running: {
    stages: ["Reading the pages", "Matching clauses", "Judging the labels", "Writing the notes"],
    // engine step -> [index of the stage, small line under the title]
    steps: {
      read: [0, "Reading the pages"],
      split: [0, "Reading the pages"],
      links: [0, "Linking references and defined terms"],
      find: [0, "Reading the pages"],
      group: [0, "Reading the pages"],
      anonymise: [0, "Reading the pages"],
      sent_text: [0, "Reading the pages"],
      match: [1, "Matching clauses to positions"],
      extract: [1, "Pulling out the quotes and values"],
      judge: [2, "Judging the wording"],
      text: [3, "Writing the notes"],
      types: [3, "Writing the notes"],
    },
    // code of review_failed or review_interrupted -> state of the page
    failure_states: {
      invalid_api_key: "wrong-key",
      no_credit: "no-credit",
      network_unavailable: "no-internet",
      no_private_model: "no-private-model",
      rate_limited: "rate-limit-no-wait",
    },
  },
  review: {
    checked: "[n] of [total] positions checked",
    rewrite_reasons: {
      clause_not_found: "This clause isn't in the contract any more. Open the review again.",
      hidden_text: "This clause has hidden text, so the rewrite can't be checked. Read it yourself.",
      nothing_to_aim_at: "No position in your playbook covers this clause, so there is nothing to aim the rewrite at.",
    },
  },
  output: {
    unchecked: "[n] positions aren't checked yet.",
    rewrite_failed: "The rewrite didn't pass the check. The message stays as it is.",
    rewrite_count: "[n] new personal details. Check them on the Review screen first.",
    report_notice: "This PDF isn't encrypted, and auto-delete won't remove it. It has your contract text and real names.",
    report_unchecked: "Not checked yet: [count].",
    report_glyphs: "The report font can't draw some of the characters in this report. They show as a replacement mark.",
    report_not_ready: "Review [id] hasn't finished its steps, so it has no report yet.",
    report_folder_missing: "The folder [folder] doesn't exist. Make it first, or choose another file.",
  },
};
