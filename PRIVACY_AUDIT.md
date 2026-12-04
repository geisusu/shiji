# Privacy Audit

This repository contains **methods and sanitized templates only**. No real chat content,
real names/nicknames, account ids, database keys, or API keys are included.

## How the audit was done (2026-12-05, before first push)

1. Built an identifier pattern list **outside** the repo (in a temp directory, never committed)
   from the private source data:
   - every unified name / per-platform display name in the private contacts master table and alignment table;
   - every display name and conversation-id numeric segment in the private Douyin roster;
   - every WeChat conversation id (`wxid_...` / `...@chatroom`) and display name in the private export index;
   - every persona directory name in the private output tree;
   - every email-shaped string and every long alphanumeric id found in the private specs file;
   - the data owner's own real name, extracted from a private profile file.
   After cleaning out sub-3-character fragments and generic tokens, the list held **1,488 patterns**.
2. Searched the whole repo for each pattern individually:
   `grep -r -F --exclude-dir=.git -- <pattern> .` → **0 patterns matched**.
3. Secret-shape scan:
   `grep -r -E 'sk-[A-Za-z0-9]{16,}|nvapi-|AKIA[0-9A-Z]{16}|-----BEGIN' .` → **0 hits**.
4. Email-shape scan: `grep -r -E '[\w.+-]+@[\w-]+\.[\w.]+' .` → **0 hits**.
5. Long-digit scan: `grep -r -E -o '[0-9]{10,}' .` → only the fictional example ids in
   `examples/specs.example.json` (`100000000001`–`100000000003`).

## What is intentionally public

- Aggregate magnitudes only: ~1.76M messages across three platforms, 506 aligned contacts,
  37 distilled personas, largest single contact ~169k messages.
- The Douyin key **construction formula** (`byte<uid>imwcdb<uid>dance`) and the NTQQ key
  derivation recipe — both are formulas with placeholders, already published by upstream
  open-source projects; no real uid or key appears.
- Message-type numeric mappings (platform schemas), statistics definitions, chunking
  parameters, and prompt templates.

## Re-audit after the REVIEW P0/P1 + step-5 S1–S8 changes (2026-12-05)

- The gate is now a script: `scripts/redact_check.sh <patterns-file-outside-repo>`.
  The pattern file is read from an external path and never committed; **push is
  allowed only when the script reports 0 hits**.
- Re-run for this change set: pattern list regenerated from the same private
  sources (2,744 patterns after dropping short pure-digit counts and one generic
  phrase — a superset of the original 1,488-pattern method), plus secret-shape,
  email-shape and long-digit scans → **all 0 hits**, script exit 0.
- Self-reference note: the shape scans exclude `scripts/redact_check.sh` and this
  file, which contain the scan regexes themselves; the pattern-list scan covers
  the whole tree without exclusions.

## Re-audit before you publish your own fork

Regenerate the pattern list from *your* source data (names, ids, emails, your own name),
run the same greps, and only push when every count is 0. Examples must use fictional people.
