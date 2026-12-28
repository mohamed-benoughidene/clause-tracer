"""The words of the command line (S6-M4-T7, Q-C0 to Q-C6).

One table, equal to ux-copy 4.19. Code writes these words; the AI never
does (AGENTS.md). A row with several variants gives each variant the same text.
"""

from collections.abc import Mapping
from types import MappingProxyType

from clause_tracer.core import (
    ClauseTracerError,
    DuplicateRecordError,
    InputTooLargeError,
    RateLimitedError,
    ReviewCancelled,
    StarterPlaybookError,
)

SERVICE_NAME = "OpenRouter"
"""The one service that the app sends to today (owner, 12 Dec 2026).

The words that name it take the name from here, as the slot `service`.
"""

_WORDS: dict[tuple[str, str | None], str] = {
    ("internal", None): (
        "Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. "
        "Report the code below on GitHub. Code: {code}"
    ),
    ("config", None): (
        "A setting in {file} isn’t usable: {setting}. Fix it, then run the command again."
    ),
    ("config", "unreadable"): (
        "{file} isn’t a settings file Clause Tracer can read. Fix it or remove it, then run "
        "the command again."
    ),
    ("network_unavailable", None): (
        "The internet dropped at step {n}. Nothing done so far is lost. Check your "
        "connection, then run clause-tracer resume --review {id} to carry on."
    ),
    ("service_failed", None): (
        "The AI service has a problem at step {n}. Nothing done so far is lost. Try again in "
        "a few minutes with clause-tracer resume --review {id}."
    ),
    ("invalid_api_key", None): (
        "{service} turned down your key at step {n}. Nothing done so far is lost. Check your "
        "key, then run clause-tracer resume --review {id} to carry on."
    ),
    ("no_credit", None): (
        "Your {service} credit ran out at step {n}. Add credit, then run clause-tracer "
        "resume --review {id}. Nothing done so far is lost."
    ),
    ("rate_limited", "wait"): (
        "The AI service is busy, or your key’s limit is reached. It asked for a wait of "
        "{retry_after_seconds} seconds. Run clause-tracer resume --review {id} after that "
        "wait. Finished steps aren’t paid for again."
    ),
    ("rate_limited", None): (
        "The AI service is busy, or your key’s limit is reached. It gave no wait time, so try "
        "again in a minute with clause-tracer resume --review {id}. Finished steps aren’t "
        "paid for again."
    ),
    ("no_private_model", None): (
        "No private-mode model is available for step {n} right now. Wait, then run "
        "clause-tracer resume --review {id}. Nothing done so far is lost."
    ),
    ("model_timeout", None): (
        "The AI service didn’t answer at step {n}. Nothing done so far is lost. Run "
        "clause-tracer resume --review {id} to try again."
    ),
    ("request_refused", None): (
        "The AI service turned down the app’s request at step {n}. Nothing done so far is "
        "lost. Check that the app is up to date, then run clause-tracer resume --review {id}."
    ),
    ("spend_limit_reached", None): (
        "A limit of paid runs is reached at step {n}. Nothing done so far is lost."
    ),
    ("no_cost_reported", None): (
        "{service} sent a reply with no cost at step {n}, so the paid run stopped. Nothing "
        "done so far is lost."
    ),
    ("spend_ledger_unreadable", None): (
        "The file that keeps the total of paid runs cannot be read or written, so the paid "
        "run stopped. Nothing done so far is lost."
    ),
    ("model_reply_invalid", None): (
        "The AI service sent a reply that the app couldn’t read, at step {n}. Nothing done so "
        "far is lost. Run clause-tracer resume --review {id} to try again."
    ),
    ("secret_store_unavailable", None): (
        "The system’s password store didn’t answer, so the key that unlocks your reviews "
        "can’t be read. Nothing is lost. Unlock your password store, then run the command "
        "again."
    ),
    ("secret_store_unavailable", "locked"): (
        "The password store is locked or not set up yet, so the key for your reviews can’t "
        "be used. Unlock it or set it up, then run the command again."
    ),
    ("wrong_passphrase", None): (
        "That passphrase doesn’t open your reviews. Run the command again and type the "
        "passphrase you chose when your reviews were first saved."
    ),
    ("storage_corrupt", None): (
        "The review store on this computer can’t be read. Report the code below on GitHub. "
        "Code: {code}"
    ),
    ("detector_failed", None): (
        "The personal-data check couldn’t finish on this computer, so nothing was sent "
        "anywhere. Report the code below on GitHub. Code: {code}"
    ),
    ("detector_failed", "model_missing"): (
        "The language model that finds names and addresses isn’t installed with this copy of "
        "Clause Tracer, so the personal-data check can’t run. Nothing was sent anywhere. "
        "Install Clause Tracer again, then run the command again."
    ),
    ("detector_failed", "model_wrong"): (
        "The language model that finds names and addresses isn’t the version this copy of "
        "Clause Tracer needs. Nothing was sent anywhere. Install Clause Tracer again, then run "
        "the command again."
    ),
    ("detector_failed", "engine_failed"): (
        "The personal-data check stopped with a fault. Nothing was sent anywhere. Run the "
        "command again. If it stops again, report the code below on GitHub. Code: {code}"
    ),
    ("schema_too_new", None): (
        "These reviews were saved by a newer version of Clause Tracer. Install that version "
        "to open them. Nothing was changed."
    ),
    ("engine_busy", None): (
        "Another Clause Tracer command is using your reviews. Wait for it to finish, then "
        "run this command again."
    ),
    ("review_not_found", None): (
        "No review has the id {id}. Run clause-tracer list to see your reviews."
    ),
    ("review_cancelled", None): (
        "Review {id} stopped at step {n}. Finished steps are kept. Run clause-tracer resume "
        "--review {id} to carry on."
    ),
    ("review_cancelled", "draft"): (
        "Review {id} stopped before its privacy check. Finished steps are kept. Run "
        "clause-tracer privacy --review {id} to carry on."
    ),
    ("not_interrupted", None): (
        "Review {id} isn’t interrupted, so there’s nothing to resume. Its status is {status}."
    ),
    ("not_ready_to_rerun", None): (
        "Review {id} can't be re-run yet. Its status is {status}. A review can be re-run only "
        "when it is ready to check or done. Finish or resume it first."
    ),
    ("playbook_deleted", None): (
        "The playbook of review {id} was deleted, so the review can't be re-run. Its results "
        "are kept. Start a new review with another playbook to check the contract again."
    ),
    ("rerun_party_kept", None): ("Your party details were kept."),
    ("rerun_reset", None): (
        "{position} changed in the playbook, so its decision and your label were cleared. "
        "Your note was kept."
    ),
    ("rerun_orphan", None): (
        "{position} is no longer in the playbook. Its decision and note are kept."
    ),
    ("unreadable_file", None): (
        "This file is damaged or isn’t a kind Clause Tracer can read, so it can’t be "
        "checked. Save a fresh copy from the program that made it and load that, or save the "
        "text as a .txt file and load that."
    ),
    ("unreadable_file", "too_slow"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_crashed"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "memory"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_invalid"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_too_large"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_reply_unencodable"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "child_error_code_unknown"): (
        "Reading this file stopped before it finished, so it can’t be checked. Save a fresh "
        "copy from the program that made it and load that, or save the text as a .txt file "
        "and load that."
    ),
    ("unreadable_file", "page_too_slow"): (
        "Reading page {n} of this file took too long, so the file can’t be checked. Save a "
        "fresh copy from the program that made it and load that, or save the text as a .txt "
        "file and load that."
    ),
    ("unreadable_file", "word_alt_chunk"): (
        "This Word file holds content pulled in from another file, which Word shows but "
        "Clause Tracer can’t read. Open it in Word, save a copy as PDF, then load that PDF."
    ),
    ("scanned_pdf", None): (
        "This PDF is pictures of pages, so its text can’t be read. Load a Word version, or "
        "save the text as a .txt file and load that."
    ),
    ("old_word_file", None): (
        "This Word file can’t be read. It is an old Word file (.doc), or it is protected by "
        "a password. Open it in Word, remove any password, save it as .docx, then load that."
    ),
    ("encrypted_pdf", None): (
        "This PDF is locked, so its text can’t be read. Load a copy that has no password."
    ),
    ("empty_input", None): (
        "This file has no text. Load another file, or save the text as a .txt file and load that."
    ),
    ("not_text", None): "This file doesn’t look like text. Load another file.",
    ("not_utf8", None): (
        "This text file isn’t saved as UTF-8, so it can’t be read. Save it again as UTF-8 "
        "text, then load it."
    ),
    ("input_too_large", "size"): (
        "This file is more than 20 MB. The limit is 20 MB. Load a copy with only the pages "
        "you want reviewed."
    ),
    ("input_too_large", "words"): (
        "This file has more than 50,000 words. The limit is 50,000. Load a copy with only "
        "the pages you want reviewed."
    ),
    ("input_too_large", "chars"): (
        "This PDF has more than 400,000 characters of text. The limit is 400,000. Load a "
        "copy with only the pages you want reviewed."
    ),
    ("input_too_large", "pages"): (
        "This PDF has more than 1,000 pages. The limit is 1,000. Load a copy with only the "
        "pages you want reviewed."
    ),
    ("input_too_large", "hidden_items"): (
        "This file has more than 50,000 pieces of hidden text, such as invisible characters "
        "or text that can’t be seen. The limit is 50,000. Load a clean copy, such as a PDF "
        "saved again from the program that made it, or a .txt file of the text."
    ),
    ("input_too_large", "part"): (
        "This Word file holds more than Clause Tracer can read. Save the text as a .txt file "
        "and load that."
    ),
    ("word_symbol_unread", None): (
        "This Word file uses symbols that may be missing or read as the wrong character, "
        "such as ticks or boxes from a symbol font. Check any tick box or symbol in the main "
        "text yourself."
    ),
    ("word_numbering_unknown", None): (
        "Some list numbers in this Word file use a style Clause Tracer can’t rebuild, so "
        "those items have no number. Clauses near them may be split wrongly."
    ),
    ("word_notes", None): (
        "This Word file has footnotes or endnotes. Their words aren’t checked against your "
        "playbook, so read them yourself."
    ),
    ("contrast_not_checked", None): (
        "Page {n} is too large to check for text the same colour as the page, so hidden text "
        "on it may be missed. Read page {n} yourself."
    ),
    ("layers_not_checked", None): (
        "The layers of this PDF couldn’t be read, so text in a hidden layer may be missed. "
        "Check the PDF in a PDF reader that shows its layers."
    ),
    ("pdf_form_fields", None): (
        "Page {n} has filled form fields. Text typed into them isn’t read, so check those "
        "fields yourself."
    ),
    ("pdf_annotations", None): (
        "Page {n} has comments or other additions, such as text boxes or stamps. Their words "
        "aren’t read, so check them yourself."
    ),
    ("pdf_copy_off", None): (
        "This PDF asks for its text not to be copied. Clause Tracer reads it to check it."
    ),
    ("scanned_page", None): (
        "Page {n} is a picture, not text, so it is skipped. Read page {n} yourself."
    ),
    ("lookalike_letters", None): (
        "Some words in this contract have letters from another alphabet that look like "
        "English ones, so they may not say what they seem to. Check names, amounts and key "
        "words yourself."
    ),
    ("undecodable_page", None): (
        "Some text on page {n} can’t be read as letters, so it is left out. Read page {n} yourself."
    ),
    ("not_english", None): (
        "This contract doesn’t look like it’s in English. Clause Tracer is built and tested "
        "for English contracts only. Fewer names and addresses are found for you, and more "
        "labels may be wrong or unsure. Check the privacy list carefully."
    ),
    ("unreadable_file", "cannot_open"): (
        "This file can’t be opened. Check its name and folder, then run the command again."
    ),
    ("playbook_format", "wrong_format"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. Playbook files end "
        "in .ctplaybook."
    ),
    ("playbook_format", "not_json"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. Playbook files end "
        "in .ctplaybook."
    ),
    ("playbook_format", "unreadable"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. Playbook files end "
        "in .ctplaybook."
    ),
    ("playbook_format", "too_large"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. It is larger than "
        "256 KB, the limit for a playbook file."
    ),
    ("playbook_format", "duplicate_key"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. It names the same "
        "field twice, so what it says isn’t clear."
    ),
    ("playbook_format", "newer_version"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. It was saved by a "
        "newer version of Clause Tracer. Install that version to use it."
    ),
    ("playbook_format", "bad_content"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. A field is missing, "
        "too long, or holds a value Clause Tracer doesn’t accept."
    ),
    ("playbook_format", "hidden_characters"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. It holds hidden "
        "characters, which can change what its text says."
    ),
    ("playbook_format", "why_notes"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. It holds “why this "
        "matters” notes, which a playbook file never has."
    ),
    ("playbook_format", "playbook_problem"): (
        "That file isn’t a Clause Tracer playbook, so it can’t be used. One of its positions "
        "can’t be checked, such as two positions with the same id or limits in the wrong "
        "order."
    ),
    ("storage_corrupt", "unfinished"): (
        "The review store was not finished when it was made, so it holds no reviews. Delete "
        "reviews.db and key-source.json in {folder}, then run the command again."
    ),
    ("not_a_draft", None): (
        "Review {id} was already sent, so it can’t change here. Its status is {status}."
    ),
    ("not_confirmed", None): (
        "Review {id} has no confirmed privacy check, so it can’t be sent. Run "
        "clause-tracer privacy --review {id}, check the list, then confirm it."
    ),
    ("pick_playbook", None): (
        "The playbook of review {id} was deleted, so the review can’t be sent. Start a new "
        "review with another playbook."
    ),
    ("passphrase_mismatch", None): (
        "The two passphrases don’t match. Run the command again and type the same passphrase twice."
    ),
    ("passphrase_empty", None): (
        "The passphrase is empty. Run the command again and type a passphrase."
    ),
    ("passphrase_unreadable", None): (
        "The passphrase holds characters Clause Tracer can’t read. Run the command again and "
        "type it again."
    ),
    ("no_terminal", None): (
        "Your reviews are kept safe with a passphrase, and it can only be typed in a "
        "terminal. Run the command in a terminal."
    ),
    ("stopped_by_user", None): ("Clause Tracer stopped because you pressed Ctrl+C."),
    ("draft_saved", None): (
        "Review {id} is saved as a draft. Clauses: {clauses} · Personal details found: "
        "{items} · Warnings: {warnings}"
    ),
    ("next_privacy", None): (
        "Next, check the personal details: run clause-tracer privacy --review {id}."
    ),
    ("privacy_heading", None): ("What gets replaced in review {id} · Items: {count}"),
    ("privacy_row", None): ("Item {row}: {placeholder}, shown as {variants}, in {places} places"),
    ("privacy_row", "hidden"): ("Item {row}: {placeholder}, in {places} places"),
    ("privacy_row", "one"): ("Item {row}: {placeholder}, shown as {variants}, in 1 place"),
    ("privacy_row", "hidden_one"): ("Item {row}: {placeholder}, in 1 place"),
    ("privacy_hidden_note", None): (
        "Real names are shown only on the screen, so this list shows placeholders only."
    ),
    ("privacy_caution", None): (
        "The check can miss things. Read the contract for any name or detail it missed."
    ),
    ("privacy_empty", None): ("No personal details were found in review {id}."),
    ("next_confirm", None): (
        "If the list is right, confirm it: run clause-tracer privacy --review {id} --confirm."
    ),
    ("privacy_confirmed", None): (
        "The privacy check of review {id} is confirmed. Next, send it: run "
        "clause-tracer send --review {id}."
    ),
    ("review_ready", None): ("Review {id} ran every step and is ready to check."),
    ("cache_missed", None): (
        "{n} calls asked {service} to reuse a part it had seen, and it did not. Check the "
        "result before the next paid run."
    ),
    ("key_prompt", None): ("OpenRouter key (the typed key is not shown):"),
    ("key_saved", None): ("The {service} key is saved. Check it with clause-tracer key check."),
    ("key_empty", None): ("No key was typed. Run clause-tracer key set and type the key."),
    ("key_ok", None): ("{service} accepts the key."),
    ("key_rejected", None): (
        "{service} turned down the key. Run clause-tracer key set to save a new one."
    ),
    ("key_not_checked", None): (
        "Clause Tracer could not reach {service} to check the key. Check your connection, "
        "then run clause-tracer key check again."
    ),
    ("no_key", None): (
        "No {service} key is saved yet. Run clause-tracer key set, then run this command again."
    ),
    ("review_outdated", None): (
        "The saved results of this review can't be used for a rewrite any more. "
        "Run the review again first. Nothing was sent."
    ),
    ("practice_no_ai", None): (
        "The practice review never uses the AI service. Nothing was sent. "
        "Start a real review to use it."
    ),
    ("private_off_ask", None): (
        "Turn private mode off for this review? The contract goes to AI models that may keep "
        "it. Names and addresses are still replaced. Type yes to turn it off:"
    ),
    ("private_is_on", None): ("Private mode is on for review {id}."),
    ("private_is_off", None): (
        "Private mode is off for review {id}. The contract goes to AI models that may keep it. "
        "Names and addresses are still replaced."
    ),
    ("list_row", None): ("Review {id}: {name}, {status}, last changed {date}"),
    ("list_row", "hidden"): ("Review {id}: {status}, last changed {date}"),
    ("list_row", "damaged"): ("Review {id}: this review is damaged, so it can’t be shown."),
    ("list_empty", None): ("No reviews yet."),
    ("status", "draft"): "Draft",
    ("status", "running"): "Running",
    ("status", "ready_to_check"): "Ready to check",
    ("status", "interrupted"): "Interrupted",
    ("status", "failed"): "Failed",
    ("status", "done"): "Done",
    ("placeholder_label", "person"): "Person {number}",
    ("placeholder_label", "company"): "Company {number}",
    ("placeholder_label", "address"): "Address {number}",
    ("placeholder_label", "email"): "Email {number}",
    ("placeholder_label", "phone"): "Phone {number}",
    ("placeholder_label", "id"): "ID {number}",
    ("placeholder_label", "bank"): "Bank {number}",
    ("playbook_imported", None): ("Playbook “{name}” · Side: {side} · Positions: {positions}"),
    ("passphrase_intro", None): (
        "This computer has no password store, so a passphrase keeps your reviews safe. If "
        "you forget it, your reviews can’t be opened again."
    ),
    ("passphrase_new", None): "Choose a passphrase:",
    ("passphrase_again", None): "Type the passphrase again:",
    ("passphrase_ask", None): "Passphrase for your reviews:",
    ("ask_add", None): "Text to replace, as the contract writes it:",
    ("ask_your_name", None): "Name of the {side} in this contract (your side):",
    ("ask_other_name", None): "Name of another party, or press Enter to finish:",
    ("ask_address", None): "That party’s address, or press Enter to leave it empty:",
    ("ask_which_party", None): (
        "Which party in this contract is the {side}? Type its number, or press Enter to "
        "keep {name}:"
    ),
    ("party_row", None): "{row}. {name}",
    ("party_saved", None): "Party details saved.",
    ("party_needs_name", None): (
        "Your party needs a name, so nothing was saved. Run clause-tracer privacy --review "
        "{id} --party again and type your name."
    ),
    ("bad_party_number", None): (
        "There is no party {row}, so nothing changed. Run clause-tracer rerun --review {id} "
        "again and type a number from 1 to {count}."
    ),
    ("next_party", None): (
        "Next, type the party details: run clause-tracer privacy --review {id} --party."
    ),
    ("need_party", None): (
        "Review {id} has no party details, so its list can’t be confirmed. Run clause-tracer "
        "privacy --review {id} --party."
    ),
    ("privacy_added", None): "Replaced in {places} places, as {placeholder}.",
    ("privacy_added", "one"): "Replaced in 1 place, as {placeholder}.",
    ("add_not_found", None): (
        "That text isn’t in the contract, so nothing changed. Run the command again and type "
        "it as the contract writes it."
    ),
    ("add_already", None): (
        "That text is already replaced, so nothing changed. Run clause-tracer privacy "
        "--review {id} to see its item."
    ),
    ("add_empty", None): (
        "No text was typed, so nothing changed. Run the command again and type the text."
    ),
    ("bad_row", None): (
        "There is no item {row} in the list. Run clause-tracer privacy --review {id} to see "
        "the item numbers."
    ),
    ("bad_kept_row", None): (
        "There is no unticked line {row}. Run clause-tracer privacy --review {id} to see the "
        "unticked lines."
    ),
    ("bad_variant", None): (
        "Item {row} has no name {variant}. Run clause-tracer privacy --review {id} and count "
        "its names from the left."
    ),
    ("split_one", None): (
        "Item {row} has only one name, so it can’t be split. Pick an item with two names or more."
    ),
    ("same_row", None): "Both numbers are the same item. Give two different item numbers.",
    ("same_kind", None): (
        "Items {first} and {second} are different kinds, so they can’t be joined. Join two "
        "items of the same kind."
    ),
    ("keep_party", None): (
        "Item {row} comes from the party details, so it’s always replaced. To change them, run "
        "clause-tracer privacy --review {id} --party."
    ),
    ("change_hint", None): (
        "To replace something the check missed, run clause-tracer privacy --review {id} --add "
        "person. To leave an item in the text, run clause-tracer privacy --review {id} "
        "--untick with its number."
    ),
    ("kept_heading", None): "Unticked by you, so not replaced:",
    ("kept_row", None): "Unticked {row}: {variants}",
    ("kept_row", "hidden"): "Unticked {row}: hidden",
    ("doubt_heading", None): "Check these. None of them changes what is replaced.",
    ("doubt_row", "short_name"): (
        "Item {row}: the name ends in a word of one or two letters, so part of it may be missing."
    ),
    ("doubt_row", "near_duplicate"): (
        "Item {row}: another item is spelled almost the same. If they’re one name, join them "
        "with --same."
    ),
    ("doubt_row", "two_kinds"): (
        "Item {row}: the same text is also listed as another kind. Read both items before you "
        "confirm."
    ),
    ("doubt_place", "skipped_common"): (
        "Clause {clause}: “{text}” is also an ordinary word, so it isn’t replaced here. To "
        "replace it, use --add."
    ),
    ("doubt_place", "no_cue_run"): (
        "Clause {clause}: “{text}” may be a name, and it isn’t replaced. If it’s a name, use --add."
    ),
    ("doubt_place", "hidden"): (
        "Clause {clause}: some words may need replacing. They’re shown only on the screen."
    ),
    ("doubt_place", "skipped_common_top"): (
        "Outside the clauses: “{text}” is also an ordinary word, so it isn’t replaced here. To "
        "replace it, use --add."
    ),
    ("doubt_place", "no_cue_run_top"): (
        "Outside the clauses: “{text}” may be a name, and it isn’t replaced. If it’s a name, "
        "use --add."
    ),
    ("doubt_place", "hidden_top"): (
        "Outside the clauses: some words may need replacing. They’re shown only on the screen."
    ),
    ("report_saved", None): "Report for review {id} saved to {file}.",
    ("report_notice", None): (
        "This PDF isn’t encrypted, and auto-delete won’t remove it. It has your contract text "
        "and real names."
    ),
    ("report_unchecked", None): "Not checked yet: {count}.",
    ("report_glyphs", None): (
        "The report font can’t draw {count} of the characters in this report. They show as a "
        "replacement mark."
    ),
    ("report_not_ready", None): ("Review {id} hasn’t finished its steps, so it has no report yet."),
    ("report_exists", None): (
        "{file} already exists. Choose another name, or add --force to replace it."
    ),
    ("report_folder_missing", None): (
        "The folder {folder} doesn’t exist. Make it first, or choose another file."
    ),
    ("confirm_stale", None): (
        "The privacy check of review {id} changed after it was confirmed, so it can’t be sent. "
        "Run clause-tracer privacy --review {id}, check the list, then confirm it."
    ),
}

WORDS: Mapping[tuple[str, str | None], str] = MappingProxyType(_WORDS)


def variant_of(error: ClauseTracerError) -> str | None:
    """The variant a context names, or None for the general row."""

    if isinstance(error, InputTooLargeError):
        for name in ("hidden_items", "chars", "pages", "words"):
            if name in error.context:
                return name
        names_a_part = "part" in error.context or "paragraphs" in error.context
        if names_a_part:
            return "part"
        return "size"
    if isinstance(error, RateLimitedError):
        return None if error.retry_after_seconds is None else "wait"
    reason = error.context.get("reason")
    return reason if isinstance(reason, str) else None


def words_key(error: BaseException, *, draft: bool = False) -> tuple[str, str | None]:
    """The row that holds the words for one error (Q-C0)."""

    if not isinstance(error, ClauseTracerError):
        return ("internal", None)
    is_app_fault = isinstance(error, (DuplicateRecordError, StarterPlaybookError))
    if is_app_fault:
        return ("internal", None)
    if isinstance(error, ReviewCancelled):
        return ("review_cancelled", "draft") if draft else ("review_cancelled", None)
    return (error.code, variant_of(error))


def words_for(key: str, variant: str | None, values: Mapping[str, str | int]) -> str:
    """Fill one row's text. A missing row for a named variant falls back to the general one."""

    return _text_for(key, variant).format_map({"service": SERVICE_NAME, **values})


def plain_words(key: str, variant: str | None, values: Mapping[str, str | int]) -> str:
    """One row's text with no code, for an output line or a prompt."""

    return words_for(key, variant, values)


def shown_code(key: str, variant: str | None) -> str:
    """The code printed after the words (Q-C0): the key, and its variant when it has one."""

    return key if variant is None else f"{key}:{variant}"


def message_line(key: str, variant: str | None, values: Mapping[str, str | int]) -> str:
    """One line: the words, then its code, unless the words already hold the code."""

    text = _text_for(key, variant)
    if "{code}" in text:
        filled = {"service": SERVICE_NAME, **values}
        filled["code"] = shown_code(key, variant)
        return text.format_map(filled)
    return (
        text.format_map({"service": SERVICE_NAME, **values}) + " Code: " + shown_code(key, variant)
    )


def _text_for(key: str, variant: str | None) -> str:
    if (key, variant) in _WORDS:
        return _WORDS[(key, variant)]
    if (key, None) in _WORDS:
        return _WORDS[(key, None)]
    return _WORDS[("internal", None)]
