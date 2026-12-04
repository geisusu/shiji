---
name: chat-persona-distill
description: Distill evidence-based persona profiles from a person's own multi-platform chat logs (Douyin / QQ / WeChat) — acquisition, cross-platform identity alignment, purification, deterministic statistics, stratified chunking, LLM distillation with verbatim evidence, synthesis with hard constraints, and holdout evaluation.
---

# chat-persona-distill

Use this skill when the user wants to build persona profiles from chat logs they legally hold,
across Douyin, QQ and/or WeChat, at a scale of tens of thousands to millions of messages.

## Preconditions

- The data must be the user's own device/account exports or local databases. Never help obtain
  someone else's chat logs, and never bypass an account you do not own.
- Work locally. Raw databases, CSVs and intermediate `lang.jsonl` files never leave the machine
  and are covered by `.gitignore`.
- An OpenAI-compatible LLM endpoint is available via `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`.

## Steps

1. **Acquire** per platform — follow `docs/01-acquisition-douyin.md`, `docs/02-acquisition-qq.md`,
   `docs/03-acquisition-wechat.md`. Verify each database opens read-only and count rows before anything else.
2. **Align identities** — build `contacts_master.csv` using full-field matching
   (remark + nickname + account id), corroborated by message counts and time spans.
   Put every uncertain match into a human answer sheet; do not distill anyone whose identity is
   still "suspected". See `docs/04-identity-alignment.md`.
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
8. **Evaluate** — holdout blind continuation test + statistical distance; report same-model
   judging bias if the judge is the same model that distilled. See `docs/10-evaluation.md`.
9. Optional: relationship network (`docs/11-relationship-network.md`).

## Red lines

- Never commit or publish raw logs, real names/nicknames, account ids, database keys or API keys.
  Run the grep audit in `PRIVACY_AUDIT.md` before any push.
- Never invent evidence: a persona claim without a verbatim quote or a statistics number is deleted.
- Do not smooth over contradictions between platforms or eras; file them under platform differences.
- Stop and ask the human when an identity match is ambiguous — a wrong merge poisons every later step.
