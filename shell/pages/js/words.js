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
  start: {
    waiting_title: "Still starting",
    waiting: "Your system may be asking for the password of its password store. Look for that window and answer it. The key that opens your reviews is kept there.",
    failed_title: "Clause Tracer can't open your reviews",
    code_line: "Code: [code]",
    secret_store_unavailable: "The system's password store didn't answer, so the key that unlocks your reviews can't be read. Nothing is lost. Unlock your password store, then close Clause Tracer and open it again.",
    secret_store_unavailable_locked: "The password store is locked or not set up yet, so the key for your reviews can't be used. Unlock it or set it up, then close Clause Tracer and open it again.",
    wrong_passphrase: "That passphrase doesn't open your reviews. Close Clause Tracer, open it again and type the passphrase you chose when your reviews were first saved.",
    storage_corrupt: "The review store on this computer can't be read. Report the code below on GitHub.",
    schema_too_new: "These reviews were saved by a newer version of Clause Tracer. Install that version to open them. Nothing was changed.",
    engine_busy: "Clause Tracer is already open, or one of its commands is using your reviews. Close it, then close this window and open Clause Tracer again.",
    config: "The settings file isn't usable. Fix it or remove it, then close Clause Tracer and open it again.",
    other: "Clause Tracer stopped while it was starting. Your saved reviews are safe. Close it and open it again. If it stops again, report the code below on GitHub.",
  },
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
    add_empty: "No words were typed, so nothing changed. Type the words to replace.",
    add_not_found:
      "Those words aren't in the contract, so nothing changed. Type them as the contract writes them.",
    add_already: "Those words are already replaced, so nothing changed.",
    bad_kept_row: "The list changed while you were looking at it. Check it again.",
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
      service_failed: "service-failed",
      no_private_model: "no-private-model",
      rate_limited: "rate-limit-no-wait",
    },
    // The heading of a stop, and its line in the reading log, by state of the page.
    stop_title: "Interrupted at step [n] of 4 · [stage]",
    stop_lines: {
      "wrong-key": "Stopped at step [n]. OpenRouter turned down the key.",
      "no-credit": "Stopped at step [n]. Credit ran out.",
      "no-internet": "Stopped at step [n]. The internet dropped.",
      "service-failed": "Stopped at step [n]. The AI service has a problem.",
      "no-private-model": "Stopped at step [n]. No private-mode model was available.",
      "rate-limit-no-wait": "Stopped at step [n]. The AI service is busy.",
    },
  },
  // The words of a code that a dialog or a page shows in place (ux-copy, sending refusals).
  ai_codes: {
    review_outdated: "The saved results of this review can't be used for a rewrite any more. Run the review again first. Nothing was sent.",
    no_key: "No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent.",
    invalid_api_key: "OpenRouter didn't accept the key. Check it in Settings, then try again.",
    no_credit: "Your OpenRouter credit ran out, or your key's limit is reached. Add credit or raise the limit, then try again.",
    network_unavailable: "The AI service can't be reached. Check your internet connection, then try again.",
    service_failed: "The AI service has a problem. Try again in a few minutes.",
    model_timeout: "The AI service took too long to answer. Try again.",
    rate_limited: "The AI service is busy. Try again in a minute.",
    no_private_model: "No private-mode model is available right now. Try again later.",
  },
  // The words of both rewrite dialogs for a personal detail that is not on the privacy list.
  new_details: "New personal details: [items]. If you confirm, the AI gets a placeholder for each one, never the words themselves.",
  review: {
    // The banner when the steps ran in both modes. [on] and [off] are "step 2" or "steps 1 and 2".
    mixed_mode: "Mixed: [on] ran in private mode, [off] didn't.",
    // The banner when one stage has steps in both modes (the owner's words of the report).
    mixed_inside: "Private mode: On for some steps, off for others",
    // The answer card of the practice review (ux-copy 4.7, "Practice answer").
    practice: {
      title: "Practice review \u00b7 Position [id] \u00b7 [topic]",
      found: "You found it. This label was wrong: \u00a7 11.1 says your liability is unlimited, so it should be Walk-away, not Preferred. With no cap you could owe far more than the whole fee.",
      always_read: "Real reviews can be wrong too, so always read the clause.",
      your_position: "Your position: your liability is capped at the fees paid",
      tool_label: "Tool label",
      should_be: "It should be",
      fix: "Change it to Walk-away",
      back: "Back to the practice review",
      fixed: "Changed to Walk-away.",
    },
    suggestion_gone: "This new wording was lost. Rewrite the clause again.",
    checked: "[n] of [total] positions checked",
    rewrite_reasons: {
      clause_not_found: "This clause isn't in the contract any more. Open the review again.",
      hidden_text: "This clause has hidden text, so the rewrite can't be checked. Read it yourself.",
      nothing_to_aim_at: "No position in your playbook covers this clause, so there is nothing to aim the rewrite at.",
      not_missing_now: "The contract mentions this, so there is nothing to add. Rewrite the clause instead.",
      nothing_usable: "The AI service sent a reply that the app couldn't read. Try again.",
    },
    // The Missing list and the dialog of a new clause (ux-copy 4.7, question 7 (e)).
    add_clause: "Add this clause",
    add_clause_title: "Add a clause: [topic]",
    add_clause_aim: "The contract doesn't mention this. The AI aims for the preferred level of your playbook.",
    clause_not_missing: "The contract mentions this now, so the clause may not be needed.",
  },
  output: {
    unchecked: "[n] positions aren't checked yet.",
    rewrite_failed: "The rewrite didn't pass the check. The message stays as it is.",
    report_notice: "This PDF isn't encrypted, and auto-delete won't remove it. It has your contract text and real names.",
    report_unchecked: "Not checked yet: [count].",
    report_glyphs: "The report font can't draw some of the characters in this report. They show as a replacement mark.",
    report_not_ready: "Review [id] hasn't finished its steps, so it has no report yet.",
    report_folder_missing: "The folder [folder] doesn't exist. Make it first, or choose another file.",
  },
  playbooks: {
    no_match: "No playbooks match \u201c[search]\u201d.",
    used_by: "Used by [n] reviews",
    used_by_one: "Used by 1 review",
    not_used: "Not used by any review",
    copy_made: "Copy made",
    customer: "Customer: [name]",
    delete_title: "Delete \u201c[name]\u201d?",
    delete_used: "[n] reviews use this playbook. Those reviews keep their own copy and won't change. You can't re-run them. This can't be undone.",
    delete_unused: "No reviews use this playbook. This can't be undone.",
    delete_one: "1 review uses this playbook. That review keeps its own copy and won't change. You can't re-run it. This can't be undone.",
    starter_error: "Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. Report the code below on GitHub. Code: starter_playbook",
    import_failed: "That file isn't a Clause Tracer playbook, so it can't be imported. Playbook files end in .ctplaybook.",
    starter_line: "Starter \u00b7 side: [side] \u00b7 example positions, edit them for your situation.",
    file_exists: "[file] already exists. Choose another name, or add `--force` to replace it.",
    untitled_position: "Untitled position",
    blank_title: "New playbook",
    leave_changed: "If you leave now, you\u2019ll lose your changes to \u201c[name]\u201d.",
    leave_blank: "If you leave now, you'll lose this new playbook.",
    // What is still missing before the engine can check the playbook.
    need_name: "Enter a name.",
    need_side: "Enter a side.",
    need_position: "Add a position.",
    // One line for each problem of a position. The engine's codes name the last seven.
    problem_line: "Position [n]: [text]",
    problem_words: {
      need_topic: "Give the position a topic.",
      need_number: "Enter a number of 0 or more.",
      need_percent: "Enter a number from 0 to 100.",
      need_text: "Describe this level in a sentence.",
      limits_not_stricter: "Acceptable has to be [than] [value], the preferred limit.",
      limit_negative: "Enter a number of 0 or more.",
      limit_not_finite: "Enter a number of 0 or more.",
      percent_over_100: "Enter a number from 0 to 100.",
      level_text_empty: "Describe this level in a sentence.",
      yes_not_better: "The yes level must be better than the no level.",
      yes_no_level_unsure: "The yes level must be better than the no level.",
    },
    import_words: {
      too_large: "That file isn't a Clause Tracer playbook, so it can't be used. It is larger than 256 KB, the limit for a playbook file.",
      not_json: "That file isn't a Clause Tracer playbook, so it can't be used. Playbook files end in .ctplaybook.",
      duplicate_key: "That file isn't a Clause Tracer playbook, so it can't be used. It names the same field twice, so what it says isn't clear.",
      wrong_format: "That file isn't a Clause Tracer playbook, so it can't be used. Playbook files end in .ctplaybook.",
      newer_version: "That file isn't a Clause Tracer playbook, so it can't be used. It was saved by a newer version of Clause Tracer. Install that version to use it.",
      bad_content: "That file isn't a Clause Tracer playbook, so it can't be used. A field is missing, too long, or holds a value Clause Tracer doesn't accept.",
      hidden_characters: "That file isn't a Clause Tracer playbook, so it can't be used. It holds hidden characters, which can change what its text says.",
      why_notes: "That file isn't a Clause Tracer playbook, so it can't be used. It holds \u201cwhy this matters\u201d notes, which a playbook file never has.",
      playbook_problem: "That file isn't a Clause Tracer playbook, so it can't be used. One of its positions can't be checked, such as two positions with the same id or limits in the wrong order.",
      unreadable: "That file isn't a Clause Tracer playbook, so it can't be used. Playbook files end in .ctplaybook.",
    },
  },
  customers: {
    name_empty: "Enter a name.",
    name_unreadable: "The name holds characters Clause Tracer can't read.",
    name_too_long: "Enter a name of 100 characters or fewer.",
  },
  settings: {
    key_saved: "saved in your password store",
    key_none: "No key saved",
    key_works: "Key works. Saved.",
    key_removed: "Key removed",
    erased_title: "Everything deleted",
    erased: "Your reviews, playbooks, customers, settings and key are no longer on this computer. You can close this window. The next time you open Clause Tracer, it starts like the first time.",
    erase_failed_title: "Not everything was deleted",
    erase_files: "Some files are still on this computer, because another program uses them. Close this window, open Clause Tracer and delete everything again.",
    erase_keys: "Your reviews are deleted, but the password store still holds a key. Close this window, open Clause Tracer and delete everything again.",
    key_empty: "Paste your key first. It starts with sk-or-.",
    key_rejected: "OpenRouter didn't accept this key. Check you copied all of it, starting with sk-or-.",
  },
  passphrase: {
    intro: "This computer has no password store, so a passphrase keeps your reviews safe. If you forget it, your reviews can't be opened again.",
    empty: "The passphrase is empty.",
    mismatch: "The two passphrases don't match.",
  },
};
