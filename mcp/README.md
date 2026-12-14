# CodexMusica MCP server

This drives the CodexMusica **deterministic workspace** as callable tools for AI
agents — the same canvas a human edits in the browser app, headless. An agent
seeds a tradition's default cards (identical to the app's "Current Recipe"), then
edits them: re-pick an instrument's **preface** (which deterministically re-derives
its variants/tuning/room/chain), swap a part variant, override room/chain/tuning,
add or remove instruments, add or remove traditions. State is passed in and out —
each recipe call returns the `workspace` to thread into the next. There is **no
scoring search and no auto-staple**: the recipe is reproducible and equal to what a
human sees in the app.

It reuses the shared SSOT modules in-process (`scripts/_workspace_ops.js` →
`_seed_workspace.js` / `_recipe_stack.js` / `_inverse_configure.js`, the catalog in
`references/`); it adds no new music logic.

## Tools

Native clients should use `connectConnector` in `client.js`; new lyrics default
to enforced creation order with host-owned execution receipts. Keep the connection
or privately persist its `snapshot()` for reconnecting. The CLI uses the same
client and requires `--session-file=FILE` for creation calls. An explicit host
`phase: 'edit'` (`--phase=edit` in the CLI) selects an existing-song task.
See [session workflow repairs](../docs/session-workflow-repairs.md) for continuation,
verification evidence, and the limitations of independent raw MCP calls.

Recipe edits include `move_instrument`, which preserves a card's settings while
changing its position (`before` omitted means first). The recipe renders one
environment, from the first card that has one; `set_environment` without a card
writes there, and a multi-select stage (`fx`) adds to its list (`clear` empties it).
Rich compression prioritizes explicitly pinned descriptors; inspect `render_warnings`
for explicit words — descriptors, prefaces, environment — absent from the result, or
an environment that moved or was overwritten (said on the edit that did it), and
`render_scope` for which shared environment is represented. `ENVIRONMENT_MOVED` speaks
for settings a `set_environment` wrote on the old environment card, and when a
`set_environment` clears every setting there so the next card's own settings render;
`ENVIRONMENT_OVERWRITTEN` for settings a `set_environment` wrote that a `set_preface`
then re-derived (a second `set_preface` that replaces what the first derived gives no
warning: nothing there was written by `set_environment`). A setting a `set_environment`
wrote on a card that does not render it is `ENVIRONMENT_NOT_RENDERED` on every response
while the card still holds it, render_recipe included; `edit` is there only on the call
that wrote it. A `set_environment` on the
environment card that sets or clears the same field (an added effect: that effect) settles
it, so repeating the edit without `card` ends the warning. Each card records what
`set_environment` (or a pick in that card's environment editor in the app) wrote on it
(`envWritten`, inside the workspace you thread), so a
tradition's stock settings and a room a `set_preface` re-derived never count, and a
workspace without the record has nothing written, so it gets no `ENVIRONMENT_MOVED` or
`ENVIRONMENT_OVERWRITTEN` for those settings either. The record holds only environment
fields and the catalog ids written under them; anything else sent back in it is dropped.
Where a warning or `render_scope` says a card's preface is auto-derived, that is a card
whose `preface_locked` is false in the response's `cards`: its preface word is worked out
from its settings, so a setting written there can still shape it. A pinned descriptor
counts only as a whole word in its own card's segment (`PINNED_DESCRIPTORS_NOT_LITERAL`
otherwise, even when another card prints it). In a Rich or Prose chunk that merges cards on
a trailing word, a card's own words are its head words (its preface, then its inner label),
which the renderer prints before that card's label. Printed only where the output cannot say
which card it describes (the part of a chunk pooling cards of the same label, the trailing
label or pooled descriptors a merged chunk's cards share, or a render with no per-card
segments), it is `PINNED_DESCRIPTORS_NOT_ATTRIBUTABLE`, with the cards that share the words
it is printed in under `shared_with` (only the same-label cards for their pooled part). A
pinned preface follows the same rule (`EXPLICIT_PREFACE_NOT_LITERAL`,
`EXPLICIT_PREFACE_NOT_ATTRIBUTABLE`). Present means printed in that card's part of the
recipe, not that the edit put it there.

| Tool | What it does |
|---|---|
| `start_recipe` | Seed a recipe from one or more `traditions` (the first leads; each listed tradition adds its instruments, and none is added unlisted). Returns the recipe and a per-card summary; on `/mcp` it opens a session (`session_id`), on a task endpoint it returns the `workspace` to pass on. |
| `edit_recipe` | Apply an ordered `edits` list (to the session's workspace, or a passed `workspace`): `set_preface` (re-derive an instrument toward a mood, labeled verbatim), `set_variant` (sets and pins one part; as in the app, an auto preface re-derives and a material part may move that card's other parts toward the preface), `set_environment`, `add_instrument` / `remove_instrument`, `move_instrument`, `add_tradition` / `remove_tradition`. |
| `render_recipe` | Re-render (e.g. different `format` or `max_chars`) without editing. |
| `search_catalog` | Free-text search → ids, across traditions, instruments, variants, rooms, tunings, arrangements, aesthetics, prefaces, chain. Resolve words before guessing. |
| `search_prefaces` | Mood/feel words → preface ids for `set_preface`. |
| `get_instrument` | The **knob catalog** — every part and the variant ids you pass to `set_variant`. |
| `get_tradition` / `list_traditions` | Full tradition record (incl. axis profile + default instruments); browse/filter traditions. |
| `list_options` | Enumerate `rooms` and `tunings` (ids `set_environment` takes), `chain_sections` (its stage names; chain ids come from `search_catalog types=["chain"]`), `tradition_families` (for `list_traditions`), and reference-only `archetypes`, `aesthetics`, `arrangements`, `instrument_families`, `axes`. |

**The lyric family** is a disjoint songwriting pipeline over the
[lyric harness](../lyric-harness/): planning, grading, writing and revision. It
shares no state with the recipe workspace. The connector reaches the harness CLI
through a serialized Python worker. Planning and grading use local code and
staged lexical data; `lyric_revise` maintains a run whose questions the caller
answers — the connector never writes a lyric line. Only the website chat's
in-process server (`buildServer({ kitchen: true })`) lets the service's Gemini
writer answer revise questions, because there Gemini writes the whole song. See [LYRICS_RUNTIME.md](./LYRICS_RUNTIME.md)
for time budgets, paid-work accounting, run recovery and deployment requirements.

| Tool | What it does |
|---|---|
| `lyric_screen` | Screen 2–12 words you mean to pair: every pair judged by the song grader itself — each relation it stands in, none, or the grader's own refusal. Use BEFORE writing. |
| `lyric_plan` | A declared integer seed → a complete, reproducible song shape: sections with bars/meter/start beat, each group's relation and placement, verbatim returns, hook slot, and a writer brief. Writes no words. Optional declarations — `relation`, `group_types` (one registry type index per group), `functions`, `title` — are CARRIED, never sampled. |
| `lyric_grade` | The whole-song verdict: re-derives the plan from the same seed AND the same declarations (without a session, a declaration dropped here grades a different plan; a session, and the website chat, restore every one the plan recorded and refuse one `lyric_plan` was not given), fills it with the draft, grades rhyme/returns/meter/functions/floor, and returns the rendered song (performance order, bracket headers) + the report. |
| `lyric_check` | Grade pasted lyrics without a plan: declare a letter scheme (one letter per line) or line-number groups (`N,N;N,N`), optional verbatim-return classes, an optional `relation`, an optional `group_types` (one registry type index per group, judging that group by that type alone), and an optional per-group `structures` declaration (`LABEL:NAME`) whose uncalibrated disclosure rides in the verdict. |
| `lyric_sweep` | Find seeds whose shape matches a declared want (`uses=bridge`, `before=verse,chorus`; declare a target length in `lines`) over a bounded window of consecutive seeds. Returns seeds in SEED ORDER and does not rank; its counts (swept, planned, planner-refused, accepted) are never summed; windows compose, so set `seed_from` to `next_seed_from` to continue. With `session_id`, omit `seed_from` on the first automatic sweep to draw a start once. Later omissions reuse the latest automatic start. An explicit start, including 0, is honored. Named forms and calls without `session_id` require `seed_from`. Pass its `want` list to `lyric_plan` as `wants`. |
| `lyric_revise` | Revise a draft under its declared plan or mandate. The loop asks the caller one question per call; answer with `answer`/`answers`. A session carries the run; without one, retain the returned `run_id` + `run_revision` (or `state`); a seed is not a run capability. |
| `lyric_recover` | The first step for pasted lyrics: counts sung lines and syllables, reads sections, and recovers the rhyme groups and returns the text carries as a `mandate` for `lyric_check` / `lyric_revise`; names the coordinates the caller must declare (always the meter). |
| `lyric_verify` | Did this revision earn it? Hand it a draft BEFORE and AFTER under the same mandate and it reports what the change FIXED and INTRODUCED, including bans it introduced. Read `accepted`, not `exit_code` — both verdicts exit 0. A DIFF, not a grade: it says nothing about defects the change left untouched. |
| `lyric_types` | The 9-axis rhyme-type coordinate for one word pair (taxonomy; for usable-or-banned use `lyric_screen`). |

## Quick start

```sh
cd mcp
npm ci          # install (or: npm install)
npm test        # engine checks against the deterministic workspace (server build needs the SDK)
```

### Local use (stdio — runs on your machine, zero hosting)

```sh
npm run stdio
```

Wire it into a desktop MCP client. Example client config entry:

```json
{
  "mcpServers": {
    "codex-musica": {
      "command": "node",
      "args": ["/absolute/path/to/CodexMusica/mcp/server_stdio.js"]
    }
  }
}
```

Inspect it interactively:

```sh
npm run inspect   # opens the MCP Inspector against the stdio server
```

### Hosted use (the Connectors menu)

Every AI host — Claude, ChatGPT or any MCP client — connects to the shared `/mcp`
endpoint: one connection, both tool families, workflow sessions the server keeps,
and background lyric operations (`begin_lyrics`, `get_operation`,
`resume_operation`). For ChatGPT's bundled skills and acceptance steps see the
[ChatGPT integration](../docs/chatgpt.md). `/mcp/recipe` and `/mcp/lyrics` are the
task-scoped raw views the maintained client uses.

This is what makes "CodexMusica" appear in Claude's **Connectors** list with its own
toggle. Deploy `server_http.js` to any Node host (Render, Fly, Railway, a VPS):

```sh
npm start         # serves Streamable HTTP on http://localhost:3000/mcp  (PORT overridable)
```

Then in Claude → **Add connectors → custom** → paste your public `https://…/mcp` URL.

#### Deploy to Render (one step)

A `render.yaml` blueprint is included at the repo root:

1. Render dashboard → **New + → Blueprint** → connect `WeningerII/CodexMusica` → **Apply**. It builds `mcp/Dockerfile` and probes `/health`.
2. Your endpoint is `https://<service-name>.onrender.com/mcp`.
3. Claude → **Add connectors → custom** → paste that `…/mcp` URL.

**Client timeout.** Lyrics grading and revision can take minutes. The MCP SDK's
60-second default can expire before a legitimate grading call completes; configure
an appropriate client timeout. The server's shared Python queue includes queue
wait in the call deadline and propagates cancellation. A disconnect or timeout
still does not prove whether an already dispatched model request executed. Keep
returned checkpoints and follow [the recovery protocol](./LYRICS_RUNTIME.md).

The Blueprint selects the Standard plan and a persistent lyrics disk, deploys from
`main`, and disables Render's automatic deployment. Applying the Blueprint
provisions billable storage; committing it does not apply or deploy it.

- **No account login is required.** Public recipe tools are deterministic compute.
  Lyrics revision mutates run state; connector calls spend no model credit. The
  server applies request limits, and the website chat (including its kitchen
  writer) draws on one model-accounting ledger.
- `GET /health` reports liveness, commit, source/configuration fingerprints and
  recovery-store status. It does not prove a successful chat kitchen run.
- **Scaling:** durable receipts, signing and accounting currently require one Node
  process on one instance with mounted storage. Multiple processes or replicas
  require a transactional shared store; recipe state passing does not make the
  lyrics runtime horizontally stateless.
- The full lyrics runtime requires Node, Python subprocesses and the configured
  storage. Changing the MCP transport alone does not port it to a worker-only
  hosting environment.

## Cost

Recipe tools use deterministic local computation and make no model calls. Local
lyrics planning and grading also use no model inference, but can require
substantial CPU and memory. Only the website `/chat` uses the service's Gemini key —
its conversation model and its kitchen writer. No connector endpoint calls Gemini.

Paid calls share the declared **$25 daily allowance** and **$2.50 per chat turn or
direct MCP operation allowance**, configurable through `CHAT_DAILY_USD` and
`CHAT_MAX_TURN_USD`. Admission reserves estimated cost before dispatch and settles
reported usage, including thinking tokens. Unknown usage retains a charge; these
engineering allowances are not an invoice guarantee. See the
[accounting limits](./LYRICS_RUNTIME.md#what-the-money-limits-establish).

## `/chat` — driving the tools for a caller with no MCP client

The published catalog page is static and cannot hold a model key, so its chat bar
posts here and this service calls Gemini. Chat can drive either the recipe tools
or the separate lyrics pipeline.

- `POST /chat` accepts `{message, history?, workspace?, lyric?, sig?, request_id?}`
  and returns the reply, tool trace and signed continuation envelope. The caller
  threads `history`, `workspace`, `lyric` and `sig` into the next turn. The HMAC
  prevents fabricating an envelope; it is not an account login.
- Supplying a cryptographically random `request_id` enables retained request,
  checkpoint and response recovery through `GET /chat/jobs/<request_id>`. This
  identifier is a bearer capability. The battery uses it on every attempt; an
  ordinary request without it has no recoverable request receipt.
- Completed `lyric_revise` work is protected against accidental repeat dispatch
  within the continued conversation, even after old transcript turns are trimmed.
  The signed task retains up to 4,096 compact completion keys without eviction.
  At capacity, new ordinary keyed revisions receive `REVISE_RECEIPTS_FULL` before
  execution; start a new conversation for new work. Existing repeats remain
  refused, while explicit `new_run`, checkpoint/state continuation and recovery
  retain their existing semantics. This is conversation-local protection, not
  cross-conversation deduplication. Old receipts already removed before this
  retention was introduced cannot be reconstructed.
- `GET /chat/status` reports model availability, declared pricing, usage and
  outstanding reservations against the shared daily allowance. Its `models` lists
  every model a request may pick, with its price per 1M tokens (`PRICING` in
  `gemini_agent.js`), and `writerModel` names the default lyric writer.
- `POST /chat` takes an optional `model` (the chat model) and `writer_model` (the
  lyric writer's model), each one of `models`. A field left out runs the
  deployment's own model. Any other value is refused with `UNKNOWN_MODEL` before a
  model is called. The same spend caps apply to every model.

The durable deployment retains request content and lyric progress; it is not
stateless. See [LYRICS_RUNTIME.md](./LYRICS_RUNTIME.md) for receipt retention and
[BATTERY_RECOVERY.md](./BATTERY_RECOVERY.md) for safe battery continuation.

The workspace is **removed from the function declarations** rather than reformatted: it
is a part-id → variant-id map over every part of every instrument and cannot be typed, so it reaches the
wire as an empty node, which restricted function-calling clients reject. The server holds
it and injects it. `mcp/gemini_tools.js` carries the arithmetic; `connector-gemini-legal`
gates the result off a live `tools/list`.

Configuration (the Blueprint pins deployed values):

| Env | Default or deployment value | What it controls |
|---|---|---|
| `GEMINI_API_KEY` | Unset | Required for `/chat` (and its kitchen writer); connector tools need no model key. |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Chat model; it must have declared pricing. |
| `LYRIC_PROPOSER_MODEL` | `gemini-3.5-flash-lite` in the Blueprint | The chat's kitchen writer model, pinned apart from `GEMINI_MODEL` (see `render.yaml`). |
| `LYRIC_RUNTIME_DIR` | Unset locally; `/data/lyrics` in the Blueprint | Mounted storage for request receipts, signing key and accounting. |
| `CHAT_SECRET` | Persisted generated key when runtime storage is configured; otherwise random per boot | Explicit envelope-signing override. Keep it stable to preserve signed continuations. |
| `CHAT_IP_RPM` / `CHAT_IP_RPH` | 4 / 30 | Per-IP chat request limits. |
| `CHAT_CONCURRENCY` | 2 | Simultaneous chat turns. |
| `CHAT_DAILY_USD` | 25 | The website chat's daily model allowance (conversation and kitchen writer), tracked with reservations and reported usage. |
| `CHAT_MAX_TURN_USD` | 2.5 | Per chat turn model allowance. |
| `CHAT_MAX_TURNS` | 50 | Messages per conversation. |

With correctly mounted runtime storage, counters, pending reservations and the
signing key survive restarts. Without it, local operation is process-local and
`/health.recovery.durable` is false. For storage overrides and failure handling,
see [LYRICS_RUNTIME.md](./LYRICS_RUNTIME.md).

## Privacy & support

See [PRIVACY.md](./PRIVACY.md). No account login is required. Lyrics and chat
content may be retained for recovery and sent to Gemini when a model is invoked.
Receipt identifiers, run identifiers and signed envelopes grant access to working
state; keep them and decrypted battery artifacts private. The battery workflow
requires a dedicated `BATTERY_RECOVERY_KEY` before paid work and uploads only
encrypted recovery data; see [archive setup](./BATTERY_RECOVERY.md#encrypted-workflow-artifacts).

- **Privacy policy:** https://github.com/WeningerII/CodexMusica/blob/main/mcp/PRIVACY.md
- **Support:** https://github.com/WeningerII/CodexMusica/issues

## Connectors Directory readiness

For submission to Anthropic's [Connectors Directory](https://claude.com/docs/connectors/building/submission), assess the current tool surface by operation:

- Recipe tools use local deterministic computation and carry
  `readOnlyHint: true`, `idempotentHint: true`, `openWorldHint: false`.
- `lyric_revise` carries `readOnlyHint: false`, `idempotentHint: false`,
  `openWorldHint: false`: it changes run state; the caller writes every line and no
  connector call reaches an external model. Do not describe every tool as
  read-only or deterministic.
- Lyrics calls can take minutes and return substantial state. Directory timing
  and payload requirements need separate verification; the recipe tools' speed
  does not establish lyrics compliance.
- The public endpoint requires no account login, but retained working state uses
  opaque capabilities and signed envelopes. Privacy policy and support are linked
  above. Use the deployed tool schemas and [runtime documentation](./LYRICS_RUNTIME.md)
  when describing these capabilities.

## Files

The backend image retains the approved Library Site catalog `5226b4fb…` beside
the current catalog, under `lyric-harness/library/snapshot/<snapshot_id>/`.
`mcp/Dockerfile` copies its admitted assets from the immutable qualified image
digest and `lyric-harness/quality/release_assets.py` checks each retained catalog's complete
census, byte hashes, and redistribution allowlist. Reader requests keep their
original snapshot and reading revision; advancing the connector never rewrites
them to the newest source. Image qualification runs a complete native reader
request against the retained snapshot as well as the current catalog.

- `engine.js` — the deterministic workspace surface (start/edit/render + discovery) over `scripts/_workspace_ops.js`; validation + state-passing response shaping.
- `tools.js` — MCP tool definitions (zod schemas) + `buildServer()`.
- `server_stdio.js` — stdio entry (local).
- `server_http.js` — Streamable HTTP entry (hosted connector) + the `/chat` mount.
- `gemini_tools.js` — live `tools/list` → Gemini function declarations (pure; no SDK).
- `lyric_tools.js` — the disjoint lyric family and Python bridge: plan, grade, screen and stateful revision through interview or kitchen writers.
- `gemini_agent.js` — one conversational turn: the tool loop, usage and measured cost.
- `chat.js` — the `/chat` router: admission, shared model accounting and signed envelopes.
- `job_store.js` — retained request receipts, signed checkpoint recovery and build identity.
- `paid_budget.js` — shared chat/kitchen reservations, usage settlement and Python admission broker.
- `test.mjs` — `npm test`.

### Explicit pronunciation choices

`lyric_grade` and `lyric_check` return `pronunciation_options` from the actual
English dictionary, with exact line text, one-based sung-token positions,
pronunciations, syllable counts, stress, and all matching line numbers. Select
what the word means in the lyric.
For example, the noun *record* in this chorus is declared as:

```json
{
  "pronunciations": [{
    "line": "Cut that record; let the bass shake glass",
    "token": 3,
    "word": "record",
    "phones": ["R", "EH1", "K", "ER0", "D"],
    "basis": "dictionary",
    "source": "Writer: record means the disc being played."
  }]
}
```

Pass the choices when grading, then revise. The maintained creation client and
Gemini workflow restore omitted graded pronunciation/fallback/voices settings.
A conflicting setting requires another grade.

A choice applies to every verbatim occurrence of its exact line, including
chorus returns. It never becomes a global dictionary entry. Editing the line
removes that binding; an unused declaration is reported as stale and prevents
certification. For independently performed variants of an identical line, this
API requires different line text; it does not offer separate repeat-instance
readings. Unsung asides follow `voices` and cannot shift sung-token indices.

`basis: "dictionary"` verifies the exact phones against CMUdict.
`basis: "declared"` accepts supplied ARPABET for a name, dialect, or performance
reading, with a required source. The source is a caller declaration, not proof
that the pronunciation was independently verified. Both choices and their
provenance appear in authenticated grading/finished results and coverage.
Unselected words retain each assessment layer's existing reading/fallback policy.

The Python equivalents are `--pronunciations=<JSON>` on `song`, `finish`, `brief`,
`revise`, `verify`, and `recover`. Limits are 128 choices, 128 phones per choice,
4000 characters per bound line, and 1000 characters per source. Existing writer
line/count/work limits still apply; supplied syllables count toward work limits.
Run `npm run test:pronunciations` to verify. The `qualify:session:workflow` replay
was removed on purpose in #902 (docs/session-workflow-repairs.md).
