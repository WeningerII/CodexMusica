# Codex Musica — guide for AI agents

This repository publishes a **static, server-free "API"**: pre-compiled recording
**recipes** for **7755 recorded-music traditions** and data for **1671 instruments**.
There is no server to call, no API key, and no rate limit — every "endpoint" is just a
plain JSON file you fetch and read.

## What you get

For any tradition, you get:

- `recipe` — a compressed descriptor-stack string (≤1000 chars) describing **how to
  record a song in that style**: ensemble timbres, instruments, room, signal chain,
  tuning. No prose, no artist names. <!-- @promise: recipe-char-ceiling -->
- `config` — the structured arrangement behind that recipe (instruments + chosen part
  variants, room, chain, tuning, aesthetic), every id resolvable against the catalog. <!-- @promise: every-id-resolves -->

## How to use it (zero setup)

Base URL: `https://codexmusica.com`

**Fastest path — one fetch for everything:** `…/api/all.json` returns all 7755
traditions with their `recipe` strings in a single file (~4.2 MB; ~0.56 MB served compressed). Fetch it once and you
have the whole catalog; no per-id requests needed. <!-- @promise: all-traditions-one-fetch -->

**Do NOT fetch `codex.html`** — it is the human GUI shell (it lazy-loads this same `api/`
at runtime), not a machine-readable payload. Use the JSON endpoints.

For full structured arrangements (ensemble, room, chain, tuning) per tradition:

1. **Discover ids** — fetch the index:
   - `…/api/traditions/index.json` → `{ count, items: [{ id, name, family, href }] }`
   - `…/api/instruments/index.json`
2. **Fetch one entry** by id:
   - `…/api/traditions/{id}.json`, with an `id` from the traditions index
   - `…/api/instruments/{id}.json`, with an `id` from the instruments index
3. **Read the `recipe` field** for the human-usable answer; read `config` if you need
   the structured breakdown.

`…/api/index.json` is the machine-readable endpoint map and catalog counts.

### Shape of a tradition record (abridged)

```json
{
  "id": "<tradition id>",
  "name": "<display name>",
  "family": "<family>",
  "recipe": "<descriptor stack, at most 1000 characters>",
  "recipe_chars": <number>,
  "score": <number>,
  "config": { "traditions": ["<tradition id>", …], "instruments": [ … ], "room": "<room id>", "archetype": "<archetype id>", "inline_chain": { … }, "tuning": "<tuning id>", "aesthetic": …, "arrangement": …, "fx_extras": [ … ] }
}
```

## Live MCP connector (hosted — no clone, no setup)

For native SDK/CLI integration, use `mcp/client.js`. New lyrics default to creation
mode with executed sweep/plan/screen/grade/revise receipts; retain the connection
or its private snapshot. CLI creation calls require the same `--session-file=FILE`
on every call. An explicit host `phase: 'edit'` is for an existing song only.
The raw endpoint cannot enforce an external host's user intent. See
`docs/session-workflow-repairs.md` for the exact integration and verification scope.

`edit_recipe` also supports `move_instrument` (`card`, optional `before`); omitting
`before` moves that existing card to the front without rebuilding its settings — its
tradition leads the header, and the environment moves with it only if the card has one.
Rich compression prioritizes explicitly pinned part descriptors. Inspect the returned
`render_warnings` for requested words — part descriptors, prefaces, environment
settings — absent from the actual output, and `render_scope` for the one shared
environment and the card it comes from; neither a preface nor a chain description
establishes a measured audio result. A pinned part descriptor counts as printed only as a
whole word in its own card's segment of the output: the same word printed on another card,
or inside a longer word, is `PINNED_DESCRIPTORS_NOT_LITERAL`. Where Rich or Prose merges
cards that share a trailing word into one chunk, each card's preface is printed right before
its own inner label (`cold humbucker-solid-body-electric street-pulsing
dreadnought-acoustic guitar`), so those head words are that card's own, and a word printed
only in another card's head is `NOT_LITERAL` for this one. A word printed only where the
output cannot say which card it describes is `PINNED_DESCRIPTORS_NOT_ATTRIBUTABLE`, with the
cards that share the words it is printed in under `shared_with`: in the part of a chunk that
pools cards of the same label (those cards), in the trailing label or pooled descriptors a
merged chunk's cards share (all of them), or in a render with no per-card segments. A pinned preface is
judged the same way, as consecutive whole words: `EXPLICIT_PREFACE_NOT_LITERAL` when the
card's own part does not print it (even if another card or the header does),
`EXPLICIT_PREFACE_NOT_ATTRIBUTABLE` in those three cases. Present means printed in that card's part of the recipe, not that the
edit put it there.

A hosted **Model Context Protocol** server is the headless twin of the browser app — it
exposes the full *editable* engine as tools. Seed a recipe from any tradition, then edit
it (re-pick a preface, swap a part variant, override room/chain/tuning, add/remove
instruments or traditions) and re-render. Recipe operations are deterministic; on `/mcp` the server
keeps the workspace in a session (the task endpoints pass it in and out instead). A separate lyrics
pipeline plans and grades songs whose every line you write; no connector call reaches a model provider.

- **Endpoint** (Streamable HTTP, no auth): `https://mcp.codexmusica.com/mcp`
- **Add in Claude:** Settings → Connectors → Add custom connector → paste the URL.
- **Server card** (capabilities, for clients that auto-discover): `https://mcp.codexmusica.com/.well-known/mcp.json`
- **Recipe tools:** `start_recipe`, `edit_recipe`, `render_recipe`, `search_catalog`, `search_prefaces`, `get_instrument`, `get_tradition`, `list_traditions`, `list_options`.
- **Lyric tools:** `lyric_sweep`, `lyric_screen`, `lyric_plan`, `lyric_grade`, `lyric_revise`, `lyric_recover`, `lyric_check`, `lyric_verify`, `lyric_types`.
  A new song: `begin_lyrics` → `lyric_sweep` → `lyric_plan` → `lyric_screen` → write the draft →
  `lyric_grade` → `lyric_revise` (answer each question it asks until it stops). A sweep without
  a form declaration chooses a compatible catalog setting and draws omitted dimensions.
  With `session_id`, omit `seed_from` on the first automatic sweep to draw a start once. Later
  omissions reuse the latest automatic start. An explicit start, including 0, is honored. Named
  forms and calls without `session_id` require `seed_from`. Set `seed_from` to `next_seed_from` to
  continue.
  Carry the recorded catalog selection forward. A new song's form is a catalog form: a sweep
  that sends `form` is refused before anything runs (`CREATION_FORM`); `form` remains for raw,
  low-level callers and for songs planned before. A sweep that names `catalog_form` states length
  (`lines`), sections (`functions`) and time (`melody`) with a value or its field in `draw`.
  A new song takes no one rhyme kind for the whole song (`relation`): the seed draws each rhyme's
  kind, one that rhymes at both line ends for a rhyme the shape sets at line ends, any eligible
  kind for every other rhyme. A `want` on `lines`, on `sections`, `sections.F`, `uses` or `before`,
  or on `beats_per_line`, `bars_per_line` or `slots_per_line` also states that thing.
  A length is an exact `lines` count, a `want` on `lines`, or `lines` in `draw`, as the user chose. Lyrics the user pasted: `begin_lyrics {phase:"edit"}` → `lyric_recover` → `lyric_check` → `lyric_revise` without a seed.
- **Session controls** (on `/mcp`): `begin_lyrics`, `get_operation`, `resume_operation`.
  A finished `lyric_grade` or `lyric_revise` read with `get_operation` is the song and a short
  verdict: status fields, `blocking` (what stands, and each line a requested obligation could not
  be judged on), a count of notes with `notes_by_code` (the count by kind), `not_checked`
  (each coverage layer the request did not ask, such as the syllable-to-pulse setting), and,
  after a grade at exit 0 or 3, `next` (the call that takes this exact draft on). Under a plan
  that replaced the session's first plan, the plan, grade and revise results also carry
  `plan_lineage`: what the first plan declared and the planner bound that this one does not.
  `get_operation` with `detail` (`findings`, `report`,
  `coverage`, `pronunciations` or `full`, narrowed by `lines`) returns the rest. A finished
  `lyric_check` is the same short verdict with no song, and takes the same `detail`. A finished
  `lyric_screen` is one line per pair and the report's counts; `detail` `pairs` returns every pair.
  A finished `lyric_plan` is its brief, whole, and its verdict without the structured copy of
  that brief (`detail` `plan` returns the copy). A finished `lyric_sweep` gives each planner
  reason as the refusal's first line; `detail` `refusals` returns each with its complete text.
- `render_recipe` takes `format`: `rich` (default), `tags`, `prose`, `compact`. Every one of
  them returns the byte-identical string the app shows for the same workspace.
  <!-- @promise: connector-render-parity -->
- **The recipe's environment comes from ONE card: the first card that has one.** Tuning, room and
  every signal-chain stage are rendered, whole, from that card (`envCardOf` in
  `scripts/_recipe_stack.js`, mirrored in the browser, whose Recording environment panel edits the
  same card) — in all four formats. Instruments come from every card; the environment comes from
  one, and every response names it in `render_scope.environment_card`. So a space for the whole
  recording is a SINGLE `set_environment` edit, and `card` is optional there — omit it and it
  lands on that card. Settings a `set_environment` wrote on a card that is not, or is no longer,
  the environment card don't set the rendered environment. Every `edit_recipe` and
  `render_recipe` response says so (`ENVIRONMENT_NOT_RENDERED`) while the card still holds them.
  Its `edit` names the writing edit only on that edit's call. Only what a `set_environment` wrote
  counts. Each card records it in the workspace (`envWritten`), so stock settings and settings a
  `set_preface` re-derived never warn. A workspace saved without the record has nothing written,
  so neither this warning nor `ENVIRONMENT_MOVED` nor `ENVIRONMENT_OVERWRITTEN` speaks for the
  settings it already holds. The warning ends when any of these happens:
  - the field is cleared there;
  - a `set_preface` re-derives it;
  - the card becomes the environment card;
  - a `set_environment` on the environment card sets or clears that field. For `fx`, adding an
    effect there settles that effect.

  So repeating the edit without `card` ends it, which `scripts/check_env_advice.mjs` checks in
  every tradition. The environment lives on its card: removing or moving that card hands the
  environment to the next card that has one, and a `set_preface` on it re-derives its room,
  tuning and chain. `render_warnings` reports both on the edit that does it. `ENVIRONMENT_MOVED`
  covers settings a `set_environment` wrote there, and a `set_environment` that clears every
  setting on the environment card so the next card's own settings render.
  `ENVIRONMENT_OVERWRITTEN` covers settings a `set_environment` wrote that a `set_preface` then
  re-derived, so a second `set_preface` replacing what the first derived says nothing; on any
  other card it names the environment card.
- `set_variant` does exactly what picking a variant does in the app: it sets and pins the part (your
  choice is never reverted), and on a card whose preface is still auto-derived it re-derives the
  preface label from the new sound. A **material** part (woods, strings and other shared materials)
  also runs the inverse cascade a preface pick runs, so other parts of that card may move toward the
  preface — most edits move nothing else. Room, tuning and the chain never move. The `envWritten` record a `set_environment`
  keeps on a card is also written by a pick in that card's environment editor in the app (the
  Recording environment panel on the environment card, or any other card's own editor), which
  records and settles exactly as a `set_environment` on that card does: a pick on the
  environment card settles what it names on the other cards, and a pick on any other card
  records the write there and settles nothing, so it is `ENVIRONMENT_NOT_RENDERED` as the
  connector's own write there would be. Nothing else the app
  does writes it, and a preface picked in the app drops the fields it re-derives, as
  `set_preface` does. Its saves and exports carry it, and a card the app duplicates gets the values
  without the record, since nothing was written on the copy.
  <!-- @promise: connector-edit-parity -->
- **What each tool touches.** Recipe computation is deterministic and closed-world, and no tool on
  any connector surface reaches a model provider or the open web (`openWorldHint: false`
  throughout); the website chat's own server is the only one whose `lyric_revise` calls a model.
  On the raw engine (`/mcp/recipe`, `/mcp/lyrics`, stdio) every tool is read-only and idempotent
  except `lyric_revise`, which advances its run, and `lyric_sweep`, which is read-only but, when it
  names no form, draws its catalog form from its seed_from; a caller-managed client threads the returned
  `workspace`. On the session endpoints (`/mcp`, `/mcp/chatgpt*`) the lookups and `get_operation`
  are read-only, and every tool that opens or takes a `session_id` records the session, so it is
  annotated as a write: a repeat with the same `session_id` and arguments returns the same
  operation, except `start_recipe` and `begin_lyrics`, which open a new session each call, and
  `lyric_sweep` and `lyric_revise` on `/mcp`, whose calls without a `session_id` run the raw
  engine. You write every lyric line:
  no connector surface hands a song to the service's own writer, which runs only inside the
  website chat. `/chat` persists request receipts, accepted progress, signed continuations and
  accounting when durable storage is configured. Preserve `run_id` and `run_revision` for direct
  continuations, and `request_id` for chat recovery. See `mcp/LYRICS_RUNTIME.md`.
  <!-- @promise: connector-tool-effects -->
- Use `/mcp` for one shared connection. Consume initialization instructions and
  full tool descriptions/schemas. The shared `/mcp` endpoint exposes both families and
  cannot infer an external host's task. Use session IDs for saved recipe workspaces and background lyrics; caller-managed state remains supported. Recipes default to Rich with a 1,000-character
  ceiling. A recipe request does not authorize lyric work. On `/mcp` and `/mcp/chatgpt`, a
  request to write a song is a lyric request.
- Published tool schemas on every connector surface — the raw engine and the session endpoints
  alike — stay inside the shape a restricted function-calling client can represent: no
  `additionalProperties`, `propertyNames`, `anyOf`/`oneOf`/`allOf`, `$ref` or empty schema nodes,
  beyond a short exemption list enumerated and justified in the gate itself.
  <!-- @promise: connector-schema-subset -->
- Each card in a recipe response carries `changed` — the parts, room, tuning and chain stages that
  differ from the card as it was seeded (or as `add_instrument` built it), and a pinned preface the
  card now shows instead of the one it would show — so an edit can be confirmed without diffing the
  workspace or trusting a recipe string that may have been truncated. Absent on an untouched card.
  <!-- @promise: connector-edit-visible -->
- A chain id never needs guesswork: `search_catalog types=["chain"]` returns each hit with the
  `stage` that accepts it (a chain id is only usable as `chain: {<stage>: <id>}`, and there are
  eight stages), and a real id offered to the wrong stage is refused with the stage that would
  take it rather than a bare "Unknown".
  <!-- @promise: chain-id-stage-known -->
- The tool surface also drives **restricted function-calling clients** (Gemini and the like), whose
  schema dialect is narrower than MCP's. The declarations `mcp/gemini_tools.js` derives from a live
  `tools/list` — of the website chat's own server and of every connector surface — carry no keyword
  such a client rejects and no `workspace` or `state` parameter: the caller holds those and threads
  them (a session caller holds only its `session_id`), so the model never emits one.
  <!-- @promise: connector-gemini-legal -->
- A chain override is validated for **shape** as well as id. A multi-select stage such as `fx` holds
  a list; passing one id is accepted, lifted and **added** to the list (as picking an effect does in
  the app), `clear: ["fx"]` empties it, and anything else is refused loudly rather than written
  through and silently dropped at render time.
  <!-- @promise: chain-stage-validated -->

**No MCP client?** Then use the static JSON above — it is the default recipe per tradition,
read-only. Editing needs the connector; there is no HTTP fallback that edits.

**The default seed is scaffolding, not the answer.** `start_recipe` returns a
tradition's stock cards, and its `guidance` field maps the user's words to `edit_recipe`
actions.

**There are no coherence fences.** Nothing is anachronistic, out-of-region, or
physically impossible here — recipes are *words for audio generation*, so any
combination of instrument, tradition, room and chain is exactly as renderable as
the period-correct default. The catalog's researched defaults are flavor to
keep or override, never a wall. Every id-valid combination renders; an edit is
refused only for an unknown id, a misspelled field, or doing nothing (a tradition
already in the recipe, an environment edit with nothing to set, a batch that
leaves no cards), and the refusal names what to do instead.

Use the connector for *composition*; the static JSON above is the browse layer —
read it when you only need a tradition's default recipe as reference.

## Full functionality (clone & run)

The JSON endpoints above serve the **default** recipe per tradition — read-only. The
**full engine** runs from the repo and does much more: blend multiple genres, add/remove
instruments, swap part variants, axis-target search, and add/edit/delete catalog
entities. An agent with a shell gets all of it: <!-- @promise: documented-commands-run -->
Every file path those commands name is checked to exist, in this file and in every `*.md` the repository tracks — including the `$ python3 …` transcripts under `lyric-harness/`. A path that is gone on purpose has to say so where it is cited, so a deleted fixture cannot go on reading as a runnable example. <!-- @promise: documented-paths-exist -->

```sh
git clone https://github.com/WeningerII/CodexMusica
cd CodexMusica && npm ci

node scripts/recipe.js --traditions <id>,<id>                      # blend genres
node scripts/recipe.js --tradition <id> --exclude-instrument=<instrument id> --swap-variant=<instrument>:<part>:<variant>
node scripts/recipe.js --diff --weight=0.6 <id> <id>               # weighted blend
node scripts/recipe.js --axis-target "harm:<number>,density:<number>,intensity:<number>"
npm run validate                                                   # reference-integrity check
```

`SKILL.md` in the repo is the complete contract: data model, every flag, CRUD, output
rules, and invariants. Source: <https://github.com/WeningerII/CodexMusica>

## Notes

- **Static & deterministic.** Files are generated by running this repo's recipe engine
  at build time (`npm run build:api`). The intelligence is in the dataset + compiler;
  fetching costs you nothing and invokes no model.
- **A tradition's recipe answers only to its own record.** The engine scores a
  tradition against neighbouring ones — that adjacency is deliberate and is how a
  variant nobody pinned still surfaces where it belongs. What it does NOT read is
  what those neighbours are *called*: a name is a label, edited for readers, and
  renaming one record can never move another record's picks.
  <!-- @promise: name-isolation -->
- **Stable URLs.** The `{id}` values are the catalog ids listed in the index files.
  A tradition merged into a duplicate keeps its id as an alias: `traditions/{id}.json`
  still answers with the record of the tradition it was merged into (plus
  `merged_from`), the index files list every alias, and the CLI, the connector and
  the app all accept it. <!-- @promise: retired-ids-resolve -->
- **Reproduce locally.** Clone the repo and run `node scripts/recipe.js --tradition <id>`
  for live generation, or `npm run build:api` to regenerate the whole static set.

## Provenance

Generated from `references/` by `scripts/build_static_api.js` +
`scripts/build_discovery.js`. See the repo `README.md` and `SKILL.md` for the full data
model and engine.
