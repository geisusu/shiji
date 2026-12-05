---
name: shiji
description: Distill evidence-based persona profiles from a person's own multi-platform chat logs (core platforms Douyin / QQ / WeChat, with tiered expansion to more platforms) — acquisition, cross-platform identity alignment, purification, deterministic statistics, stratified chunking, LLM distillation with verbatim evidence, synthesis with hard constraints, holdout evaluation, and optional digital-persona reply.
---

# 《史记》· 蒸馏通鉴 (shiji)

This skill follows the Agent Skills (SKILL.md) format and works with any agent that supports it.
The pipeline itself is plain Python plus any OpenAI-compatible LLM endpoint (see "Usable models"
in `README.md`); running the steps manually along `docs/` works just as well.

Use this skill when the user wants to build persona profiles from chat logs they legally hold —
core platforms Douyin, QQ and WeChat, expandable in tiers to further platforms (see Step 1b) —
at a scale of tens of thousands to millions of messages.

## Preconditions

- The data must be the user's own device/account exports or local databases. Never help obtain
  someone else's chat logs, and never bypass an account you do not own.
- Work locally. Raw databases, CSVs and intermediate `lang.jsonl` files never leave the machine
  and are covered by `.gitignore`.
- An OpenAI-compatible LLM endpoint is available via `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`.
- Model division (field-tested; see the "Usable models" table in `README.md`): distillation
  workhorse Qwen Plus; planning and hard problems DeepSeek Pro; independent second review
  step-5; code work MiniMax M4, in small steps only.

## Step 0 — Privacy gate (mandatory, before anything else)

- **Default mode is SYNTHETIC.** With fictional/example data (like `tests/fixtures/` and
  `examples/`) you may run anything in this repo without asking.
- **Real-data mode requires explicit authorization confirmation.** Before touching any real
  chat database or export, stop and get the data owner to confirm, in so many words:
  (a) the data is their own, from devices/accounts they own, and they are a party to the
  conversations; (b) the purpose of the run; (c) whether any output will be shared or
  published, and if so, that the other parties have consented or the output is irreversibly
  anonymized. No confirmation, no run — do not infer it from context.
- **Sensitive inference is forbidden in any shareable output.** A persona must never infer or
  state sensitive attributes of a person — health or mental-health status, political views,
  sexual orientation, religious beliefs, and similar — even if chat content hints at them.
  Such material stays out of `persona.md` entirely; when in doubt, leave it out.
- Checkpoints that enforce this gate: Step 1 (authorization confirmed before acquisition),
  Step 2 (no suspected identities), Step 8/red lines (redact audit 0 hits before any push).
- **Intermediate artifacts stay de-identified and short-lived**; logs record counts only,
  never raw message text. See `docs/12-privacy-and-ethics.md`.

## Steps

1. **Acquire** per platform — follow `docs/01-acquisition-douyin.md`, `docs/02-acquisition-qq.md`,
   `docs/03-acquisition-wechat.md`. After copying (WAL trio included, see the checkpoint below),
   verify each database opens read-only and count its rows before any parsing or distillation.
   **Checkpoint (WAL trio):** whenever you copy a local database file, copy its `-wal` and `-shm`
   siblings with it, unrenamed, into the same directory — copying the main file alone silently
   loses the newest messages. Confirm all three (or that no `-wal` exists) before opening.
   The QQ local-open helper is an optional, standalone step at `src/acquisition/qq_decrypt.py`:
   never run it automatically; its file header carries the legal-risk notice.
   **Open item:** the local-open boundary is not settled — `REVIEW.md` S9 records a stricter
   position ("legally exported databases and existing keys only") pending the maintainer's
   decision; the wording above is the current compromise, do not treat it as final.
1b. **Expand to more platforms (optional)** — three steps per platform, see
   `docs/15-multi-platform.md`: write the extractor, register the platform mapping
   in the schema, add the identity fields to the master table through the human answer sheet.
   Platforms are tiered; evidence grading differs by source — public posts are artifacts,
   not verbatim private chat. Feishu/DingTalk exports cover the authorized scope only and
   must never be labeled "full"; a mapping that has not been live-tested is registered as
   "pending test" only.
2. **Align identities** — build `contacts_master.csv` using full-field matching
   (remark + nickname + account id), corroborated by message counts and time spans.
   Put every uncertain match into a human answer sheet; do not distill anyone whose identity is
   still "suspected". See `docs/04-identity-alignment.md`.
   The master table is a **living table**, not a one-off build: new data enters the master
   table first and passes the answer sheet before any distillation; head contacts' profiles
   and the relationship network are refreshed with each incremental batch
   (see `docs/13-knowledge-base.md`, `docs/15-multi-platform.md`).
3. **Purify** — apply the paste filter, remove AI-generated texts, system rows and third-party
   rows in group chats. See `docs/05-purification.md`.
4. **Statistics first** — compute the deterministic fingerprint with code before any LLM call.
   See `docs/06-statistics.md`.
5. **Chunk stratified** — episodes split at 2h gaps; sample by era x scene; 60 messages per window;
   chunk count `max(12, min(48, round(lang/1800)))`. Reserve a holdout first if evaluating.
   See `docs/07-chunking.md`.
6. **Distill in three levels** — chunk features (verbatim quotes mandatory) -> group merge ->
   synthesis. Reject any feature whose quote cannot be found verbatim in its chunk.
   See `docs/08-distillation.md`.
7. **Synthesize with hard constraints** derived from statistics (turn-size p90, length median/p90,
   no-punctuation rate). See `docs/09-persona-output.md`.
   Two output shapes: for other people （列传） a single persona; for the user themselves
   （本纪） `persona_core` (cross-relationship base) + `facets` (sliced by relationship tier ×
   platform scene) + a `timeline` chronicle + a full-type inventory. Never collapse a
   self-distillation into one averaged persona.
8. **Evaluate** — holdout blind continuation test + statistical distance; report same-model
   judging bias if the judge is the same model that distilled. See `docs/10-evaluation.md`.
8b. **Incremental rerun** — when new conversations arrive for an existing person, run
   `src/incr.py` instead of a full rerun; version snapshots append, never overwrite.
   Collect Correction-layer material first (the owner's edits to digital-persona drafts;
   counterpart confusion reactions queued for review — see `docs/14-digital-reply.md`),
   then re-distill. Every re-distilled facet must re-pass the blind test; a facet whose
   score drops below its mode threshold is demoted automatically.
9. Optional: relationship network (`docs/11-relationship-network.md`).
   Mutual-acquaintance edges are graded in three tiers (proven / same-group /
   mention-inferred); mention-inferred edges are always labeled unverified, and every
   edge must link to its evidence source.
9b. **File into the knowledge base** — per the mapping in `docs/13-knowledge-base.md`:
   本纪 / 列传 / relationship network → `100-我自己/`, method docs → `30-知识/`, in-progress
   batches → `10-项目/`. Three iron rules: verbatim quotes and inferences are filed
   separately; append, never overwrite; no empty shells. Raw corpora never enter the
   knowledge base.
10. Optional: **digital-persona reply** (`docs/14-digital-reply.md`) — use a finished profile
    to draft or send replies. Default is draft mode (a human sends). Semi-automatic mode
    requires that facet's blind score ≥3.5/5; full-auto requires ≥4/5 **and** a one-week
    draft adoption rate ≥80%. Commitments, money, lending, taking sides, and health/privacy
    topics always go to a human. If asked whether it is an AI, answer truthfully. Profiles
    of other people are for private simulation only — never send outward in their name.

## Red lines

- Never commit or publish raw logs, real names/nicknames, account ids, database keys or API keys.
  Before any push, run `scripts/redact_check.sh /path/outside/repo/your_patterns.txt`
  (pattern list lives outside the repo, never committed) — **push is allowed only on 0 hits**.
  See `PRIVACY_AUDIT.md`.
- **Publishing the user's own profile requires a second, fictionalization pass**
  (`examples/showcase/REDACTION.md`, round 2) on top of de-identification: verbatim quotes
  replaced with same-style rewrites, concrete dates removed, years shifted, events
  generalized, and a file header noting the text is fictionalized. Health information is
  deleted outright, never generalized-and-kept. De-identification alone is not enough.
- **Deletion / exit requests** (`docs/12-privacy-and-ethics.md`): delete immediately, no threshold,
  no copies kept — persona, stats, work files, `lang.jsonl`, the relationship-network node
  and backups — then grep-verify 0 residue.

## Verify the repo itself

```bash
python tests/smoke_test.py   # fictional dataset with known answers; must print ALL PASSED
```

## Exit codes, expected logs, error table

Exit codes (scripts in this repo):

| Script | 0 | 1 | 2 |
|---|---|---|---|
| `tests/smoke_test.py` | all checks passed | a check failed (lines start `FAIL`) | — |
| `scripts/redact_check.sh` | 0 hits, push allowed | hits found, push forbidden | patterns file missing |
| `src/pipeline.py` / `src/incr.py` | run completed | exception (traceback; LLM failure surfaces as `llm failed after retries`) | argparse usage error |

Expected log lines from `src/pipeline.py` (one run, in order) — the sequence is mandatory:
if the lines appear out of order, or an earlier required line is missing, stop and diagnose
before trusting any output:

```text
[<name>] extracted rows=<N> third=<T>
[<name>] lang=<L> paste_filtered=<P>
[<name>] chunks=<C> target=<C>
[<name>] distill tally={'ok': ..., 'skip': ..., 'fail': 0}
[<name>] DONE calls={'<model>': <n>}
```

Error / failure table:

| Code | Symptom | Likely cause | Action |
|---|---|---|---|
| E-CONFIG | `config.json` placeholders (`YOUR_...`) still in place, self uid = 0 | config not filled | Fill from `config.example.json`; never commit the filled file |
| E-OPEN | Database opens but queries fail / return garbage | Wrong SQLCipher parameter set for that version, or `-wal`/`-shm` not copied with the db | Re-copy the WAL trio; check the tested-version table in docs/01–02; untested versions are unsupported, do not guess parameters |
| E-LLM | `llm failed after retries` | Endpoint down, key invalid, or model overloaded | Check `LLM_*` env vars; rerun — feature files already written are skipped (resume) |
| E-IDENT | A person is still `疑似` in the master table | Identity not confirmed by the owner | Stop; put them in the human answer sheet (docs/04). Never distill a suspected identity |
| E-REDACT | `redact_check.sh` reports hits | Real identifiers leaked into the repo tree | Remove them, regenerate examples with fictional data, re-run until 0 hits |
| E-COUNT | Raw rows ≠ kept + filtered (docs/05 conservation check) | A filter is double-counting or dropping silently | Fix the filter before any distillation; statistics computed on a broken denominator are worthless |

Resource cost (reference run): chunk count per person `max(12, min(48, round(lang/1800)))`,
4 concurrent LLM calls, roughly one call per chunk plus merge/synthesis calls —
tens of calls per person at the ≥5,000-message threshold.
- Hard rule: every persona claim must carry a verbatim quote or a statistics number; a claim
  with neither is deleted, no exceptions.
- Do not smooth over contradictions between platforms or eras; file them under platform differences.
- Stop and ask the human when an identity match is ambiguous — a wrong merge poisons every later step.
