# Changelog

All notable changes to this project are recorded here. Format loosely follows
[Keep a Changelog](https://keepachangelog.com/). This file replaces the former
`docs/plans/` collection of point-in-time planning documents.

## [Unreleased]

### Fixed — a conversation that cannot go on no longer replaces the draft, reads "Finished", or meets the same stop again

When the lyric engine or the connector changed since a website conversation was saved, the chat stops
it (`LYRIC_CONTRACT_CHANGED`, `CONTINUATION_MIGRATION_REQUIRED`). Four things went wrong on the page
after that stop:

- The lines the stop offers back were loaded over the visitor's own draft by themselves. A reply that
  carries an error now offers its lines and never loads them unasked (`src/workbench.js`).
- A song the conversation had finished kept "Finished · certified". The stop now marks it as not
  certified (`mcp/chat.js`), and the page says "Stopped · the lyric engine changed" (`src/app.js`).
- With no lines, the chat showed an empty lines box with a Copy lyrics button, and the Lyrics page's
  writer card said "Your accepted draft is saved. 0 lines". An empty list now counts as no lines in
  both places (`src/app.js`, `src/pages/lyrics.js`).
- Every further message went out under the stopped conversation and met the same stop. The page now
  drops that conversation's continuation, says "Your next message starts a new conversation.", and the
  next message starts one; the conversation shown stays on screen.

### Fixed — a main commit whose test run was partly re-run can be deployed

When "re-run failed jobs" re-ran one job of a main test run, the image built in the run's first
attempt was refused by the qualification and the deploy ("Image manifest belongs to a different
verified CI attempt."), because the release id they admit it under named the run's latest attempt.
`scripts/verify_ci.mjs` now also returns `image_attempt`, the attempt that built the image, found by
the job's start time as `scripts/qualification_provenance.mjs` already finds its own components;
`scripts/qualification_image.mjs` and `.github/workflows/deploy-connector.yml` build the release id
from it. The manifest check itself is unchanged.

### Fixed — the website checks only the lines the visitor typed

The fourth front-door fault of the owner's ruling of 29 Nov 2026. In a conversation about lyrics the
visitor supplied, the website's model types the lines it sends to the checking tools, `lyric_recover`
and `lyric_check`. A line it changed, swapped, repeated or left out was checked as if the visitor had
written it.

Now (`mcp/gemini_agent.js`) the lines such a call sends, read as the tool reads them, must be one
unbroken run, in order, of the lines of one source: what the visitor typed in this conversation, the
Lyrics page's document, or a song the service already holds for the conversation. Otherwise the call is
not run and the turn stops (`LINES_NOT_AS_TYPED`). The reply says, with no tool names, that nothing was
checked, which line differs and how, and to send the lyrics again exactly as they should be checked.

### Fixed — the lyric tools' front door: a leading apostrophe, the byte order mark, and what the tool text says of a row

Three of the four front-door faults the owner ruled on (29 Nov 2026). The fourth, on the
website, is its own change.

- **A word that begins with an apostrophe** (`mcp/lyric_tools.js`, `WORD_RE`). `lyric_types` and
  `lyric_screen` refused every such word before the engine ran. The dictionary holds fifteen of
  them under entries of their own, and the engine reads each by its own entry. A word may now
  begin with a letter, or with one apostrophe and then a letter; any of the four apostrophe
  characters a keyboard or a word processor types is taken. A lone apostrophe, two in a row, a
  hyphen after the apostrophe, a leading hyphen and `--` stay refused, and the refusal says what
  a word may be.
- **The byte order mark at a row's ends** (`mcp/lyric_text.js`, `withoutEdgeMarks`). The two tools
  a pasted song goes through trimmed a row differently on this one character: `lyric_check`
  dropped it and `lyric_recover` kept it, so a paste that began with one had a first line that
  differed between the two by that mark, and a row holding only the mark was a blank row to one
  and a sung line to the other. `lyric_recover` now drops the mark from the white space at a
  row's two ends. Spaces, tabs, no-break spaces and blank rows never differed; a test pins them
  beside it.
- **The tool text says how a row is read.** The fields that take a draft said "every other row
  is a sung line exactly as written" while the tool removed the white space at a row's ends.
  They now say that the white space at its two ends is removed (only at its end when the song's
  catalog form reads a line's indentation) and the rest of the row is kept as written.
  `lyric_check`'s description now says it sets no row aside: every row but a blank one or one
  that is only a bracketed marker is a sung line there, a row `lyric_recover` sets aside included,
  so the lines `lyric_recover` returned are what to send.
  That difference is by design and is not changed; a test pins it so the sentence cannot go
  stale.

### Changed — the stop after an engine update says in plain words what happened and what to do

Lyric work recorded under one build of the engine is not continued under another. That stop
is kept (the owner's ruling of 29 Nov 2026). Its message is rewritten, once for each reader:

- **A raw `state` or `checkpoint`** (`mcp/state_codec.js`): the engine changed after the run
  was saved, nothing the run holds is lost, and `lyric_revise` with `recover_only: true` and
  only that state or checkpoint returns its lines and answers. Then `lyric_grade` for a
  planned song, or `lyric_check` for supplied lyrics. A run saved under another version of
  the connector gets the same route in its own sentence.
- **A session** (`mcp/workflow_sessions.js`): the same, addressed by `session_id`, and it says
  how to start again in a new session: plan the song again with `lines` set to the number of
  lines kept and grade the lines against that plan, for a new song, or `lyric_recover` and
  `lyric_check` for supplied lyrics. (A song planned at a length the sweep drew for itself
  would have `lyric_grade` refuse the kept lines by their count.) A session with no revision
  is told the export will say so.
- **One interrupted operation whose saved progress another engine wrote**, in a session the
  running engine recorded: only that operation stops. Its sentence says so and names the
  accepted lines, the export, and the calls that go on in the same session. It gave the raw
  sentence before, which names a state or a checkpoint a session caller does not hold. Its
  ending, and the same ending in the two older refusals beside it ("no safe revision
  checkpoint", "the last revision's outcome is unknown"), now says "call lyric_revise with
  that draft … using the session_id the grade's receipt returns" where the older two said
  "with it", which could be read as the id, and did not say which id the second call takes.
- **The website chat** (`mcp/chat.js`): two sentences with no tool names. One says the lines
  are safe, that the conversation shows them with the message, and to copy them into a new
  conversation. The other, for a conversation with no saved lines, says to start a new
  conversation and ask again. The stop reached through a changed engine identity gave a
  visitor the raw sentence, code included, before. `scripts/check_lyrics_page.js` gains a
  browser step that reads both sentences out of `mcp/chat.js` and drives what each names on
  the Lyrics page: the message with the lines and their Copy lyrics button, what that button
  copies, the writer card that reprints the sentence, and a new conversation that starts
  clean.

Some refusals moved from `CONTINUATION_MIGRATION_REQUIRED` to `CONTINUATION_INVALID`. The
raw stop now names the export, so it is given only for a continuation the export reads. One
the export refuses is refused as invalid, in the export's own words: a value that is not a
JSON object; a continuation of another connector version that is damaged, uses a codec this
build does not know, or is a version number with nothing behind it; and a damaged
continuation of this version that another engine wrote. Codes, statuses and what each stop
keeps are otherwise unchanged.

`scripts/ci_verify_costs.json` weights `mcp/test_creation_next.mjs` and
`mcp/test_connector_http.mjs` at their hosted walls, 140.3 and 169.9 seconds. The first
weights were part local and too low.

### Fixed — a Genres page check no longer fails by when the descriptions file lands

`scripts/check_genre_hydration_browser.js` typed its search as soon as the page was up. On a
loaded hosted machine the descriptions file (`api/browse_prose.json`) landed after the
check's click, the page redrew the whole list, and the check failed at its scroll: twice, on
two runs of main's tree of 30 Nov 2026. Each case now starts once the descriptions are in.
Every assertion of the check is unchanged.

Not fixed here, and no longer seen by any check: the page loses a press that is in progress
when the descriptions land after a search was typed. The redraw replaces the control between
the press and the lift, so no click arrives, on a search result and on an open genre's tab
alike. Pressing again works.

### Fixed — a revise from a saved session file stops when the planner no longer builds the plan the file recorded

The maintained client (the SDK client and the CLI's `--session-file`) keeps a new song's
receipts and checks a saved file at load for its version, contract number, task and phase,
not for the planner it was saved under. A `lyric_grade` was already stopped when the planner
had changed after `lyric_plan` ran. A `lyric_revise` from a saved grade was not: it started
its run under a plan the file had never recorded. Now the client sends the recorded plan's
hash beside a new song's `lyric_revise` (in the request's `_meta`, never as an argument),
and the tool rebuilds the seed's plan before its loop starts. When the two differ nothing is
run: the call returns the refusal a grade gives for the same cause, naming `lyric_plan`, and
the receipts mark the plan stale, so later calls are refused before they are sent. The
verdict of a revise that starts a run from a seed now carries `plan_sha256`, the hash of the
plan it ran under. A host that calls the raw tools itself can send the same key,
`codexmusica.com/expected-plan-sha256`, on `/mcp/lyrics` or on `/mcp` without a `session_id`.
The tool compares it with the plan it builds from that call's own settings, so such a host
sends the revise the settings its plan was made with; the tool's refusal names both ways the
two can differ (the planner changed, or the settings are not the plan's). When a key was
sent and the plan step gives no plan, the call also stops there. If the planner refuses the
settings, the refusal is the same code with the planner's first line, and the client marks
the plan stale and names `lyric_plan`, where it named the same revise again before. If the
step ended any other way (it died, or it stopped for something that is not the planner's
refusal, such as a word file that is not staged), its own verdict is returned and no run is
started, as `lyric_grade` does. A call that sends no key is checked against nothing, as
before. A `/mcp` session and the
website chat already refuse lyric work recorded under another engine build as a whole; there
this check is a second guard.

### Added — the website chat lets a visitor pick the chat model and the lyric writer's model

The chat panel has two model lists, one for the chat and one for the lyric writer. Each
lists the Gemini text models with a price on Google's pricing page, and each request sends
the visitor's choice. The server refuses any model not on its priced list, and the daily and
per-turn spend caps apply to every model. The pricing table now holds eleven models. Where
Google lists a dated price rise or a higher long-prompt price, the table holds the higher
price, so the caps never undercount.

### Changed — a new song's word-check comes after its plan; a session saved before this release screens once more

A new-song session now runs `lyric_sweep`, `lyric_plan`, `lyric_screen`, and the screen's
receipt names the plan it ran under; `lyric_grade` needs a screen receipt for its own plan.
A session saved before this release holds a screen receipt from before its plan, which names
no plan, so its next grade is refused until `lyric_screen` runs again under the recorded
plan. Where this release's planner builds that session's plan differently, the grade after
that screen reports the plan changed and names `lyric_plan`, so such a session runs one
screen and one grade before planning again. The old receipt is not accepted for the
recorded plan: it was answered before any rhyming line was planned, which is what the
new order corrects.

### Fixed — a setting `set_environment` wrote where it does not render is said while it stands; the environment warnings speak only for what it wrote (#671)

`ENVIRONMENT_NOT_RENDERED` was said only on the `edit_recipe` call that wrote the setting,
and `ENVIRONMENT_MOVED` judged what an edit had put on a card by comparing it with the
card's seed, so a room a `set_preface` re-derived reported as moved. Each card now records
what a `set_environment` wrote on it, inside the workspace, and the warnings read that record.

- **A setting the recipe does not render is said while it stands.** `ENVIRONMENT_NOT_RENDERED`
  was said only on the `edit_recipe` call whose `set_environment` wrote the setting, so the
  next `render_recipe` (or any later edit) returned no warning while `changed` still showed
  the room on that card, and a value written on the environment card said nothing once
  another card took the environment. It is now worked out from the workspace on every
  response that renders one (`edit_recipe` and `render_recipe`, on every surface, sessions
  included; a seed has nothing written), for what a `set_environment` wrote and nothing
  else: each card now carries `envWritten`, a record of the room, tuning and chain stages a
  `set_environment` wrote there (an `fx` list as the items it added), inside the
  `workspace` callers already thread. A field leaves it when it is cleared, when a `set_preface` changes it, or when a
  `set_environment` on the environment card sets or clears that field (an effect added
  there settles that effect only, since the list holds several): the caller has then
  chosen what renders, so repeating the edit without `card`, as the warning advises, ends
  it, and a later choice of the recording's room is not met with advice to copy the older
  one over it. `scripts/check_env_advice.mjs` (`npm run test:connector:advice`) follows
  the advice in every tradition with a second card, for a room, a tuning, a chain stage
  and an effect, both written on the wrong card and left behind when another card takes
  the environment: none still warns. A workspace without the record (an older session or client) has nothing
  written, so it stays silent until a new `set_environment` writes, and that write warns on
  its edit as before. The record holds only environment fields and the catalog ids written
  under them (an item once): anything else sent back in it is dropped when a call reads
  the workspace, before any op copies it, and does not come back in the returned
  `workspace`. The warning stands while the card still holds the
  value written (for `fx`, while any item written is in the list), on a card other than the
  environment card. On the call that wrote it, `edit` names that edit, one warning per card
  and set of fields, named by the latest edit that left that set standing (two effects
  added to one list are one warning, named by the second; the same room written twice in
  one call, which used to be two, is one, named by the write that stands); on every other
  response it is one warning per card with no `edit` key. Its `meaning` now says the
  setting does not set the rendered environment, and that while that card's preface is
  auto-derived it can still shape the card's preface word. A tradition's stock settings,
  and the room, tuning and chain a `set_preface` re-derives, never count, so the documented
  order (`set_preface` on each card, then one `set_environment` without `card`) gives
  none.
- **`ENVIRONMENT_MOVED` speaks only for what a `set_environment` wrote** on the card that
  was the environment card (its `envWritten`), so a room a `set_preface` re-derived there
  no longer reports as moved; a stock environment changing hands still says nothing, and
  clearing every setting on the environment card still reports the settings that take
  over. A `set_preface` that replaces a written setting on a card other than the
  environment card now gives `ENVIRONMENT_OVERWRITTEN` on that edit, naming the environment
  card (`environment_card`, `environment_instrument`) and saying that the settings it
  replaced never set the rendered environment and that `set_environment` without `card`
  does; its `ENVIRONMENT_NOT_RENDERED` clears. A batch that already does that after the
  `set_preface` (the documented order) gets neither. A workspace saved without the record
  (an older session or client) has nothing written there either, so moving or removing
  its environment card reports no `ENVIRONMENT_MOVED` for the settings that card held, as
  for a stock environment; clearing every setting on the environment card still reports
  the settings that take over.
- **No response calls a setting on another card "not used".** Beside
  `ENVIRONMENT_NOT_RENDERED`, which says such a setting can still shape that card's preface
  word while the preface is auto-derived, `ENVIRONMENT_MOVED` and `render_scope.environment`
  said it was "not used in the current rendered recipe", which is untrue for about one
  written setting in eight. `ENVIRONMENT_MOVED` now says the environment set on the old card
  "no longer sets the rendered recipe", `render_scope.environment` that settings on other
  cards "don't set the rendered environment; while a card's preface is auto-derived they can
  still shape its preface word", and `ENVIRONMENT_OVERWRITTEN` on a card other than the
  environment card that settings there "don't set the rendered environment", with how to
  change it.
- **`ENVIRONMENT_MOVED` says what the returned recipe renders.** It said the recipe "now
  takes its room, tuning and chain from" the first card left even when no card left had
  any (the environment card removed with only a bare card behind it), where the recipe
  renders no room, tuning or chain at all; it now says that no card carries an environment.
  Its no-card text was given only when a batch emptied the roster, and stayed when a
  tradition added later in that batch brought an environment back, and a batch that handed
  the environment on twice named the card in between. Both texts are now worked out against
  the card the response renders from, as `environment_card` already was, and
  `environment_instrument` follows it. `render_scope.environment` is branched the same way:
  with no card carrying an environment it said the environment was "taken from
  environment_card (none yet)", and now says the recipe renders no room, tuning or signal
  chain and that `set_environment` without `card` sets one.
- **`ENVIRONMENT_OVERWRITTEN` on the environment card reads the record too.** It compared
  the card with its seed, so a second `set_preface` on the environment card that moved the
  room the first one derived said it "replaced the environment you set", which nobody had
  set, and a `set_environment` that wrote the seeded room, then a `set_preface` that moved
  it, said nothing. It is now said for a field a `set_environment` wrote there whose value
  the `set_preface` changes, once (the field leaves the record with it), and a workspace
  saved without the record gets none.
- **The record lives on its card, is never shared, and a change to it alone counts.**
  `envWritten` holds field names and the catalog ids written under them, never a card id,
  so an import that mints fresh card ids carries it with nothing to remap, and a record put
  at workspace level is dropped. Every workspace an op or call returns gives each card its
  own copy, so changing one card's record never reaches another workspace's (it used to be
  shared through the per-op copy and through `render_recipe`'s returned cards). In the app,
  a change only to the record (writing a card's seeded value, or a write elsewhere settling
  it) is now its own history step: Undo and Redo restore it, and the warning it carries,
  and autosave and a reload keep it (it used to fold into the step before). Round trips
  through the engine, `/mcp/recipe`, both session endpoints, the app's save, open, fork,
  export, import, history and reload each give every record back exactly.
- **No recipe byte moves.** `check_app_parity.js` stays 7755/7755 in all four formats, and
  `regression_recipes.js` 1149/1149: no renderer reads `envWritten`. The browser app carries
  it through import, "Use recipe", Undo, saved copies and exports (`check_edit_parity.js`,
  `check_workbench.js`). Its Duplicate copies a card's values and not the record, which says
  what was written on the card copied: a copy of the environment card that carried it would
  be warned about on every response for settings nobody set there.
- **A pick in the app's Recording environment panel is a write.** The panel is the app's
  `set_environment`: the same card, the same fields. A room, tuning or chain stage picked
  there, the value already there included, now goes in the record as a `set_environment`
  without `card` puts it; "Not set" takes the field out as `clear` does; and the pick
  settles what it names on every other card, so a misdirected `set_environment` fixed from
  the panel stops warning. A room picked in the panel and then replaced by a connector
  `set_preface` was reported as `ENVIRONMENT_OVERWRITTEN` before the record existed and
  said nothing since; it is reported again, in the same words. Only the pick writes:
  opening the panel, a restore, Undo and Redo (which restore the record with the rest of
  the card) and every programmatic set leave it as it is.
- **A pick in any other card's environment editor is a write too**, as `set_environment`
  with that `card` is: the record holds it on that card and no other card is settled, so the
  connector answers it with `ENVIRONMENT_NOT_RENDERED` in the words that edit gets, and if
  that card later becomes the environment card (the old one moved away or removed), a
  `set_preface` on it reports `ENVIRONMENT_OVERWRITTEN` for the room picked. It used to write
  nothing, so the same choice warned on the connector and stayed silent in the app. The
  same rules hold: only the pick writes, the seeded value counts, "Not set" clears, Undo
  and Redo restore the record, and switching an effect off drops it from that card's
  record only.
- **A preface picked in the app drops what it re-derives from the record**, as `set_preface`
  does: a recorded field whose value the re-derivation changes leaves the record, and one it
  leaves as it was keeps it. The app left the record as it was, so a later preface that
  landed back on the written value (bluegrass: a room `ice_glacier` written on the second
  card, then the prefaces conspiring and shrieking) brought `ENVIRONMENT_NOT_RENDERED` back
  for a room the preface derived. `check_edit_parity.js` runs that sequence on both paths
  and compares the record with `set_preface`'s after every preface pick it makes.
- **An imported record is normalised.** A record arriving in an import, "Use recipe" or a
  restored session is read as the engine reads it: anything but an environment field holding
  catalog ids of that field is dropped, so junk no longer sits in history, autosave and the
  history key until the next engine call. No warning moves.

### Fixed — a pinned descriptor or preface is disclosed only on its own card; a filtered CLI swap says so (#671)

`render_warnings` decided whether a pinned part descriptor survived with a whole-recipe
substring test, so a sampler swapped to `mpc_modern` (whose only word is `modern`) counted
as disclosed because the bass printed `electric-bass: modern alder …`, and `postmodern`
would have counted too. Gangsta rap Rich and Tags and Irish trad session Tags were silent.

- **Own segment, whole word.** Each compressor in `scripts/_recipe_stack.js` can now report
  which span of its output renders which card, read off the chunk list it joined
  (`renderWorkspace(cards, { trace })`); the connector checks a pinned descriptor as a
  whole word inside that card's span only. Absent there is `PINNED_DESCRIPTORS_NOT_LITERAL`,
  whatever another card prints.
- **A merged chunk's head words.** Rich and Prose merge cards that share a trailing word
  into one chunk and print each card's preface right before its own inner label (48g:
  `cold humbucker-solid-body-electric street-pulsing dreadnought-acoustic guitar`). The
  trace records, for each card that is its part's only source, those head words as the
  renderer joins them, and a pinned word there is printed on that card; a word only in
  another card's head is that card's, so it is `NOT_LITERAL` for this one, also when this
  card is pooled with another of its label.
- **`PINNED_DESCRIPTORS_NOT_ATTRIBUTABLE`** (new): the word is printed, but only where the
  output cannot say which card it describes: the part of a chunk Rich or Prose pools from
  cards with the same label, the trailing label or pooled descriptors a merged chunk's cards
  share, or a render with no per-card segments. `shared_with` names the cards that share the
  words it is printed in (in a same-label part, only that label's other cards; in the words a
  merged chunk shares, every other card of the chunk), and the `meaning` says which of the
  three it is.
- **A pinned preface, by the same rule.** `EXPLICIT_PREFACE_NOT_LITERAL` tested
  `recipe.includes(preface)`, so the same preface pinned on another card (or a header word,
  or a longer word) hid that this card's was shed or that the card was hidden: Honky-tonk
  with `raging` pinned on the voice and the upright piano warned nothing at Tags 200 (the
  piano hidden) or Rich 150 (its preface shed). The preface's printed form now has to be
  consecutive whole words in the card's own part; printed only in one of the three places
  above is `EXPLICIT_PREFACE_NOT_ATTRIBUTABLE` (new), with `shared_with`. Both carry a
  `meaning`.
- **CLI.** `recipe.js --swap-variant` keeps stdout exactly as rendered and prints one
  stderr line per card naming the swapped descriptors its own clause does not print
  (`note: --swap-variant descriptor(s) not printed in the sampler_classic card's part of the
  recipe: modern (sampler_archetypes:mpc_modern)`; a word named there may still be printed
  by another card or the header). It decides "printed" with the connector's own
  test (`scripts/_whole_word.js`, shared with `mcp/engine.js`): a whole word anywhere in
  that card's clause, whichever part printed it, so a drum-kit `edge_round` swap no longer
  names `fundamental` while the clause reads `low fundamental tuning … drum kit`.
- **CLI: a swap with no card.** A `--swap-variant` on an instrument the recipe does not
  have (not in the roster, or removed by `--exclude-instrument`) used to be dropped with
  exit 0 and nothing said. stdout is still the recipe (or the `--json` config) without it,
  and stderr now says
  `note: <instrument> is not in the recipe, so --swap-variant <triple> was not applied (…)`,
  one line per such swap. `--json` no longer ends with `process.exit()`, which through a
  pipe could cut off the end of stderr (`--why` output, and now this note).
- **CLI: a part swapped twice.** `--swap-variant 'drum_kit:bearing_edges:edge_round;drum_kit:bearing_edges:edge_45'`
  printed what `edge_45` alone prints, and nothing named `edge_round` (already so on
  0888a1610). Last-wins stays, and is not refused; each other variant the part was given
  now gets
  `note: --swap-variant <instrument>:<part>:<variant> was replaced by a later --swap-variant for the same part (<variant used>)`,
  once, naming the variant the part ends up with (`a;b;a` names only `b`), before the other
  notes.
- **CLI: a flag given twice.** `--swap-variant=<a> --swap-variant=<b>` read only `<b>`, so
  the first flag's swaps were dropped with exit 0 and nothing said, even on another part
  (already so on 0888a1610; any flag given twice keeps its last value). That stays, so
  stdout does not change, and each value that was not read now gets
  `note: only the last --<flag> is read, so --<flag>=<value> was not (…)`, first; for
  `--swap-variant` it says to separate several swaps with `;` in one flag.
- **CLI: the notes under `--why-json` / `--why-prefaces-json`.** There stderr is pure JSON,
  so a note line would break it, and the notes were left out: a JSON consumer was never
  told. The same strings are now in that JSON's top-level `notes` array, after the keys it
  always had, which do not change (`[]` when there is no note).
- **No recipe byte moves.** `check_app_parity.js` stays 7755/7755 in all four formats, and
  `regression_recipes.js` 1149/1149.

### Changed — the lyrics runtime and session workflow documents state current rules; their history moves to an engineering log

`mcp/LYRICS_RUNTIME.md` and `docs/session-workflow-repairs.md` keep their paths and state
current rules and limits in the present tense. The history they carried (what changed and
when, causes, corpus measurements, witness lines, and commit and issue trails) moves
verbatim, labelled with its source path and commit `03a42ba83`, to
[docs/engineering-log.md](docs/engineering-log.md). The website's own reader-migration
rules for the Lyrics page and the Library tab move to
[docs/lyrics-reader-migration-dev.md](docs/lyrics-reader-migration-dev.md), stated as
current behaviour. The runtime document's open defects stay in it as "Known open
limitations (pre-existing items)". Documentation only; no runtime change.

### Changed — the descriptor tables and the tree's descriptions leave the lazy page: codex.html is 0.36 MB gzipped, not 0.46 MB

Two generated tables were still evaluated on every first view that never reads them:
`DESCRIPTOR_DF`, inside `src/app.js` (about 74 KB gzipped), and `TRADITION_SIGNATURES`,
which #512 had already made an engine table but wrote into `api/engine.json` as plain
JSON. Both are read only when a card is drawn, which already waits for the engine. The
genre tree's 300-odd node descriptions (about 33 KB gzipped) rode in the page too, and
only the tradition picker shows them.

- **Both tables travel encoded in `api/engine.json`** (`scripts/_engine_codec.js`). The
  descriptor frequencies are counts against the sorted set of descriptor and token words
  the other engine lines already carry, with a small remainder for the words they do not
  (5.5 KB gzipped, against 74 KB as JSON). The signatures use their own word list, and
  the 1,079 empty lists are left out, which the one reader already answers as `[]`. The
  codec's digest is folded into the engine digest, so a page and a file from different
  codecs are refused as stale. The decoder reads a count or index only when it is
  written whole.
- **The lazy build cuts the `DESCRIPTOR_DF` mirror** from `src/app.js`. The mirror stays
  for the embedded build and Node; deleting it (AUDIT F111) is still staged per F162.
- **The tree's descriptions move to `api/browse_prose.json`** under `"tree"`, which loads
  after the engine's bytes. Until it lands, a tree row leaves its description out and
  says nothing is missing; the picker redraws in place when it lands. The embedded build
  keeps them inline.
- **Both direct readers miss before the engine.** `_traditionSignatureFor` and
  `_ensureDescriptorDF` throw a counted `EngineNotReadyError` instead of answering `[]` or
  caching an empty map. Every caller is reached from a card, so neither fires on a
  working path; they are inert in the embedded build and Node.

**Measured** on one idle machine in one session, main (38e96d971) and this branch served
side by side with gzip and run interleaved. Slow phone: DevTools-applied 562.5 ms
latency, 1.47 Mbps, 4× CPU, the Lighthouse mobile viewport, medians of 3. Typical 4G:
170 ms, 9 Mbps, 4× CPU, medians of 2 (the early Add, 6). The early Add is issued 1 s
after the first view; times are from navigation. Lighthouse 13.5 mobile, simulated,
medians of 10.

| | main | this change |
|---|---|---|
| page `codex.html` gzipped | 462,992 B | **355,196 B** |
| page + boot index | 753,477 B | **645,681 B** |
| `api/engine.json` gzipped | 729,821 B | **712,192 B** |
| page + boot index + engine (add-path) | 1,483,298 B | **1,357,873 B** |
| **Slow phone:** first view | 5.43 s | **4.90 s** |
| engine ready, nobody waiting | 10.74 s | **10.40 s** |
| early Add done (its visible wait) | 10.99 s (4.66 s) | **10.60 s (4.66 s)** |
| saved session drawn | 9.83 s | **9.27 s** |
| **Typical 4G:** first view | 1.90 s | **1.71 s** |
| early Add done (its visible wait) | 3.89 s (0.82 s) | **3.88 s (1.02 s)** |
| saved session drawn | 2.85 s | 2.85 s |
| **Lighthouse** score | 0.535 | **0.595** |
| first contentful paint | 2.95 s | **2.49 s** |
| largest contentful paint | 5.25 s | **4.56 s** |
| total blocking time | 1.01 s | **0.93 s** |
| time to interactive | 5.26 s | **4.60 s** |

What it costs: decoding the two tables takes about 130–170 ms of main-thread time at 4×
CPU (a sampled profile of the engine load: the word walk, the sort and the decode),
work the page used to spend evaluating the literals before its first paint. On the slow
phone the bytes saved outweigh it. On typical 4G, which is CPU-bound, the early Add
comes out even and its visible wait is 0.2 s longer, because the first view comes
sooner. `api/browse_prose.json` grows by about 33 KB gzipped; it loads after the engine.

**Gates.**
- `scripts/check_engine_codec.js` (new, in `test:serial`): the round trip is exact, the
  word list does not depend on walk order, the inlined region decodes alone, and the
  encoder and decoder refuse what they cannot carry.
- `check_lazy_app.js`: E11 (both readers miss while the engine is held, then match the
  embedded build), a wider engine fingerprint (both tables, a descriptor sort with
  remainder words, every format for three genres), F4c with another codec, F4d with
  either line missing, F4g (lines that do not decode are refused whole), and W-tree (no
  node description before the prose, none claimed missing, redrawn in place, one Retry
  after a failure). E6 counts 78 direct reads.
- `check_api.js` recomputes the codec digest and the folded engine digest on its own,
  and decodes both lines against the references independently.
- `check_signature_tokens.js` also reads the table as `api/engine.json` carries it.
- `build_html.js --check` refuses a lazy page that declares either table or carries a
  tree description, and holds the inlined codec region to its digest.
- `faults.js`: 17 new classes (10a, 10c–10r), each caught by the gate named in its row.
- **Budgets** (`scripts/check_payload_budget.js`): page 573,440 → 389,120, critical
  778,240 → 710,656, inline-data 143,360 → 86,016; engine unchanged; and a new add-path
  budget of 1,399,808 for the page, the boot index and the engine together, the bytes an
  early Add or a saved session waits for. Main fails four of the five; so would the two
  tables written plain.

### Changed — atlas: one pin per placeable genre, and a list for the placeless

The 937 genres the arbitrary-pin review left without a single right place were sorted
again (`docs/geographic-attribution-audit.md`, "Applied: no fixed origin").

- **328 have documented places**, their own or a parent genre's. 275 moved to the first
  of those places, 53 were already within 60 km of one, and every listed origin is kept in
  `docs/geographic-attribution-audit/no-fixed-origin.csv`.
- **597 have none**: moods, functions, instruments, formats, techniques and playlist
  tags. `data/no-fixed-origin.json` lists them. `scripts/build_atlas_geo.js` leaves them
  off the map and writes the list into `data/atlas-geo.json`, and the atlas opens it from
  a "No fixed origin" row in the map key and from Map information.
- 12 unsure genres are unchanged. No recipe changed.

### Changed — tradition signatures leave the lazy page's first view

`TRADITION_SIGNATURES` used to be a generated block inside `src/app.js`, about 450 KB
raw once the gap fill grew it. It is now `references/10_tradition_signatures.js`,
still generated from `references/_tradition_signatures.json` by
`scripts/build_signatures.js`, and it is an engine table (`scripts/_page_tables.js`).

- **Embedded page:** the table is inline beside the other engine tables.
- **Lazy page:** it arrives in `api/engine.json`. Signatures are read only when a card
  is configured, which already waits for the engine.
- **Node:** the loader reads the same file.
- **Why:** after the gap fill and the merge, the first view (`codex.html` plus
  `api/browse_boot.json`) was 51 KB gzipped over its 778,240 B budget, and the
  `src/app.js` script block was 1028 KiB against its 1024 KiB ceiling. Both now pass
  without raising a budget.
- **Readers updated:** `check_signature_tokens.js` (it reads the generated file and
  `api/engine.json`) and `tandem.js`.

### Changed — merged 649 duplicate traditions; every retired id stays an alias

The duplicate pass's merge map was applied. 649 traditions were retired into 512
survivors: 316 were one tradition under two names, and 333 were era, market or mood
slices with no documented difference. That took this branch from 8362 to 7713; merged <!-- check_docs:ignore -->
with `main`'s 43 reviewed genres it is 7755. <!-- check_docs:ignore -->

Merging `main` raised two reconciliations:

- **`pop_minang`.** `main` added it while the gap fill also added it. One record
  remains, the gap-fill one that `scripts/check_gap_fill.js` holds.
- **Seven retired records `main` had repaired.** `lambada_carimbo`,
  `shona_mbira_praise`, `aggrotech`, `coco`, `dancehall_queen_style`,
  `merengue_de_calle` and `deep_eurodance` had their voice parts pinned on `main`. They
  now resolve to their survivors, and those repairs leave with the records.

**Held back.**

- 18 pairs that `scripts/_duplicate_rulings.json` had ruled distinct.
- 15 pairs whose survivor would have been an umbrella record.

**Which record survives.** For a "same" pair it is the better-documented record. In
138 clusters that overrides the pass's own pick, so hand-researched chains such as
`surf_rock`'s spring reverb are not lost. For a slice, the broader entry survives. No
surviving record was edited.

**Aliases.**

- **The registry.** `references/_tradition_aliases.json` maps each retired id to its
  survivor, and `scripts/_loader.js` exposes `resolveTraditionId`.
- **Every surface resolves it:** the CLIs, seeding and search, the connector's
  `start_recipe`, `add_tradition`, `remove_tradition` and `get_tradition` (which adds
  `merged_from`), saved workspaces, and the app's import, search, `?trad=` links and
  the atlas.
- **Static API.** `api/traditions/<alias>.json` serves the survivor's record plus
  `merged_from`, and the index files, `all.json` and `browse.json` carry the alias map.
- **Gates.** The new `scripts/check_aliases.js` (`npm run check:aliases`) checks every
  alias on every surface. `check_api.js` checks the alias files and now also fails on
  stale files in `api/traditions/`. `validate.js` and `placement_check.js` keep a
  retired id from shadowing or being reused. The `retired-ids-resolve` promise is
  documented in AGENTS.md.

**The retired records' side data.**

- **Removed:** their pins, signatures, signature rulings, images, review-list entries
  and voice overrides.
- **Repointed:** atlas routes and threads.
- **Carried over:** five distinct rulings now name the surviving pairs.
- **Preface fixtures:** the five on retired ids were repointed (two dropped as
  duplicates, one re-recorded).

**Effect on surviving recipes.**

- 876 recipe texts change through neighbour adjacency.
- No instrument, room, tuning or chain moved, and two archetypes were re-picked.
- 269 regression fixtures are re-recorded.
- The pairs are in `docs/geographic-attribution-audit/merge-recipe-changes.csv`.

### Changed — Arbitrary-pin review: 43 atlas pins moved to a documented origin

The rest of the geographic attribution audit's first recommendation is done. Every pin it called
arbitrary was reviewed, along with 4 that its reverse checks flagged: 1157 in all. Each
entry was classified, every proposed move was reviewed independently, and disputes
went to a tie-break.

- **43 moved** to a single documented origin. Examples: karaoke to Kobe, opera to
  Florence, popping to Fresno, the prepared piano to Seattle, goregrind to Liverpool,
  the handpan to Bern, Afro-soul to Johannesburg.
- **1058 have no single right place** and keep their pins: 893 placeless and 165
  multi-origin.
- **The moves run mostly into** North America (+6) and Europe (+2), because these are
  genres born there but pinned at one member's home abroad.

`deboxe` is also corrected. Its lineage and description named Rio Grande do Sul, but
sources place the brand in Brasília and Goiás, so the pin moves to Brasília. The ledger is
`docs/geographic-attribution-audit/arbitrary-pins.csv`.

### Added — Duplicate pass: a verified merge map (no entries merged)

The audit's 988 near-duplicate flags and 279 name-similarity pairs were judged, with a
skeptic re-check of every merge candidate.

- **Verdicts:** 339 same, 370 slice, 399 variant worth keeping, 156 distinct.
- **The merge map:** the confirmed pairs form 529 clusters, which would retire 681
  entries (371 Every Noise, 310 core).

No catalog data changed. The pairs and clusters are in
`docs/geographic-attribution-audit/duplicates.csv` and `duplicate-clusters.csv`.

### Added — Geographic gap fill, batch 3: Rodrigues and San Andrés

The atlas basemap's island supplement is renamed
`references/_natural_earth_10m_islands.json`. Next to Onotoa, it now adds the
Natural Earth 1:10m polygons for Rodrigues (Mauritius) and for San Andrés and
Providencia (Colombia). `scripts/build_atlas_basemap.js` promotes a single-Polygon
country to a MultiPolygon so the island can join it.

With the islands drawn, the two batch-2 candidates held back for want of a pin are
added at their true locations: `rodrigues_accordion_dances` and
`raizal_san_andres_providencia`.

Catalog totals: 8362 traditions and 1667 instruments. <!-- check_docs:ignore -->

### Added — Geographic gap fill, batch 2: 922 traditions from the remaining 21 regions

Batch 2 adds the rest of the audit's verified gap list. It covers:

- the 13 remaining regional sweeps;
- Western, Nordic and Southern Europe, and Japan and Korea;
- the two control regions;
- the Jewish/Roma and settler/diaspora sweeps.

The largest additions are the Caribbean, Mexico, Colombia and Venezuela (85), India (71),
West Africa (67), Russia's peoples and Siberia (61), and Brazil and the Southern Cone (57).
The new entries are pinned in 146 countries and territories.

The method is the same as batch 1: author, independent review, pinned
source-unspecified parts, sound-word signatures, and a render sweep that retuned 33
entries.

Nine candidates were not added. Four were duplicates, three lacked documentation, and
two islands, Rodrigues and San Andrés, are missing from the basemap.

Through neighbour adjacency, 659 existing static recipes move. No instrument, room,
tuning or chain changed, and 217 regression fixtures are re-recorded. Every pair is in
`docs/geographic-gap-fill/batch2-existing-recipe-changes.csv`.

Catalog totals: 8360 traditions and 1667 instruments. <!-- check_docs:ignore -->

### Added — Geographic gap fill, batch 1: 360 traditions from the five worst-covered regions

The geographic attribution audit's verified gap list is being added region by region,
worst-covered first. This batch covers:

- Maritime Southeast Asia: 115
- China, Hong Kong, Macao and Taiwan: 102
- Mainland Southeast Asia: 57
- Pakistan, Bangladesh, Nepal, Sri Lanka, Bhutan and Maldives: 45
- Central Africa and Angola: 41

How the entries were made and checked:

- **Sources and instruments.** Each entry was authored from its candidate's recording
  evidence using existing instrument cards. 185 lineages name a stand-in card.
- **Review.** An independent reviewer checked facts, duplicates, instruments, pins and
  rendered wording.
- **Pinned parts and signatures.** Every entry carries pinned, mostly
  source-unspecified part settings and a sound-word-only signature.
- **Wording sweep.** A final render sweep retuned 22 entries whose automatic preface
  named an unrelated culture.
- **Excluded candidates.** Two were merged into siblings and one was dropped as
  unverifiable. All three are recorded in the ledger.

The ledger is `docs/geographic-gap-fill.json` and the write-up is
`docs/geographic-gap-fill.md`. `scripts/check_gap_fill.js` joins `npm run test:geography`
and checks every row: anchor, pinned parts, seed/search survival, and browser/connector
parity in all four formats. Catalog totals: 7438 traditions and 1667 instruments. <!-- check_docs:ignore -->

### Changed — Atlas: 263 misattributed pins moved to where their traditions are

The geographic attribution audit (`docs/geographic-attribution-audit.md`) confirmed
264 pins as sitting in the wrong place. Most were Every Noise national labels pinned
at one sample artist's or label's city: "Indian classical" in Fairfax, Virginia,
"Algerian folk" in Paris, "Ethiopian pop" in Krems.

- **How each move was checked.** An adversarial verifier with web search confirmed
  every move, and an independent reviewer then checked each target against the
  atlas's own conventions: cultural centres, place-only labels and the contested
  region rulings.
- **What changed.** 259 moved to the audit's target and 4 to a better place the
  review found, e.g. a national label went to its main scene city (Bangui, Kyiv,
  Karachi). 1 stays put (`deboxe`): its Goiânia pin is right, and its lineage text
  is what needs fixing.
- **Coordinates.** 234 of the moves reuse the coordinate already in `data/geo.json`
  for that city. The other 29 go to places new to the atlas: 28 were looked up from
  web sources, and the tie-break reviewer supplied Bangui's.
- **Net change by sidebar region:** North America −53, Europe −48, Latin America &
  Caribbean +29, Africa +21, East Asia +17, South Asia +16, Middle East +13.
- **Records.** Every old and new coordinate is in
  `docs/geographic-attribution-audit/repins.csv`. `data/atlas-geo.json` is
  regenerated. The `data/geo-meta.json` note records that 28 of the moved ids are
  on its 2026-09-09 `reviewed` list.

### Changed — the instrument engine leaves the lazy page: codex.html is 0.50 MB gzipped, not 1.16 MB

The instrument engine is `INSTRUMENTS` with their parts and variants, the family parts,
`ROOMS`, `ROOM_CLUSTERS`, `CHAIN_SECTIONS`, `TUNINGS`, `INSTRUMENT_AXIS_DEFINITIONS` and
`PREFACE_LEXICON`. It was 92% of the lazy page's inline data gzipped (94% raw), by
`check_payload_budget.js`'s inline-data measure, and the first view reads none of it but
instrument names and families. The lazy `codex.html` is now 1,779,263 bytes, not
4,498,109: 497,884 B gzipped (Node zlib level 6), not 1,155,985. The page and the boot
index, all the first view waits for without a saved session, are 733,422 B gzipped, not
1,391,523. The embedded build still carries every table; like `api/engine.json`, it now
leaves out instruments' `description` and `sources`, which no page shows.

- **One internal file holds the engine** (`scripts/_page_tables.js` derives it;
  `scripts/check_api.js` holds it byte for byte and keeps it out of `api/index.json`):
  `api/engine.json` is the page's copy of references 01, 02, 03 and 07, unmerged and
  page-stripped, one JSON element per line. The page keeps an empty `let` slot per
  table, `CODEX_ENGINE_COMMIT` (fills every slot in one step), the file's digest
  (`CODEX_ENGINE_SHA`), the digest of its merge code (`CODEX_MERGE_SHA`), and
  `INSTRUMENT_INDEX`: each instrument's id, name, family and short name, 43 KB gzipped,
  which is all the first view reads.
- **The file leaves out what the page already has or never reads**, and is 653,140 B
  gzipped, not 713,371 as first committed. Instruments' `description` and `sources` are
  dropped, from the file and from both builds' pages (the page shows neither; the
  published per-instrument files and the CLI keep them; about 24 KB of the file
  gzipped). Each instrument's id, name, family and short are written as 0
  (`INDEX_FIELDS`) and filled back by position from `INSTRUMENT_INDEX`; the keys stay,
  so every instrument keeps its key order.
- **The file carries the merge plan** (`MERGE_PLAN`): the family-parts merge's
  universal-material choices for its four kinds, by position (the parts each kind
  targets and the variants it collects). `scripts/_merge.js` writes it at build time,
  and `scripts/_page_tables.js` proves that the merge with the plan builds the same
  objects as the merge without it before the file is written. The page passes the plan
  to the same merge, which then skips its predicate passes. It uses the plan only when
  its own merge code has the digest that wrote it (`CODEX_MERGE_SHA`); otherwise it
  merges the long way, to the same result. The lending pass now subtracts each part's
  held union positions as slices and reuses the collection pass's target set; Node
  callers pass no plan and get the same objects.
- **When the page asks for it.** At the first paint (`Engine.start`, from
  `uiAfterPaint`), or sooner when an action needs it (`Engine.ensure`). With a saved
  session that has cards, from `<head>`: `src/engine_preload.js`, inlined right after
  the boot index's preload, adds one
  `<link rel="preload" as="fetch" crossorigin="anonymous">` for the URL app.js fetches,
  so the file travels with the page rather than after app.js has run; app.js decides
  again when it runs (`ENGINE_AT_BOOT`). In Chromium, app.js's fetch reuses the
  preloaded response, and the file is downloaded once. Reuse in Firefox and Safari has
  not been verified; a browser that does not reuse it downloads `api/engine.json` twice
  for a saved session.
- **Loading.** The page checks the file against its digest and its instrument index: a
  file from another deploy is refused as stale. A file cut short (its closing line, or a
  table its header names, missing), and a response that is not the file at all (a
  captive portal's sign-in page answered 200, a host's fallback page, an empty body),
  are load failures that can be retried, with Retry rather than Reload. A copy
  with CRLF line endings reads the same (the file is `-text` in `.gitattributes`). The
  page parses a line per idle slice, fills the index fields back, merges the family
  parts with the plan, indexes and sorts on local objects, then commits: the tables go
  from absent to whole, never half-filled. Each instrument's variant index is built the
  first time `Variant` asks for it, not during the load (531,741 merged variant slots).
  Until the commit, `Inst`, `Room`, `Tuning`, `ChainItem` and `Variant` throw a counted
  `EngineNotReadyError`; nothing answers "unknown".
- **No optional download shares the link with the engine's bytes.** The background prose
  prefetch (`api/browse_prose.json`), the genre page's place names
  (`data/atlas-geo.json`) and photos (`api/tradition_images.json`), and the Instrument
  page's photo table (`api/instrument_images.json`) are requested once `api/engine.json`
  has arrived or failed (`Engine.fetched()`; at once in the embedded build). A reader
  that needs the prose sooner (a genre opened without it, a search, the tree, a deep
  link outside the starters) still asks for it at once. The AI writer's status check, a
  small cross-origin request, still goes out at the first paint, beside the engine's.
- **Before the engine lands, nothing acts without it and nothing calls it missing.** An
  action that creates or checks cards (adding a genre or an instrument, opening a saved
  session, import, "Use recipe") or shows one instrument (Inspect) says "Preparing the
  instrument data…" for the whole wait, then does what was asked: an Add sent to a genre
  stays in that genre even if the header's Add instrument is clicked meanwhile, and a
  deferred Inspect carries on only if the reader is still on the Instrument page. The
  Instrument page and the similar view's instruments that fit say they are loading, or
  that they could not load, with Retry. A failed load says "Could not load the
  instrument data — check your connection", with a Retry that redoes the action. A stale
  file says "This page is out of date. Reload to load the matching instrument data.",
  with Reload alone, and the Instrument page and the similar view say "This page is out
  of date for the instrument data.", with Reload, never Retry. A failed load is retried
  by an action, Retry or the browser coming back online, never on a timer.
- **An Add asks for its genre's record beside the engine, not after it**
  (`importTraditionWithFeedback`), so on a slow link the two waits overlap. A record
  that fails is reported, with Retry, once the engine is in, and no card is made.
- **A saved recipe holds the boot until the engine lands**, so it is drawn whole. A
  restore that misses the engine is a boot error that names `api/engine.json` and its
  cause: the file failed to load, it is another deploy's, or the restore reached the
  engine before it loaded. Nothing is written, and the session stays saved in the
  browser. Once the boot index lands, the boot looks again for a saved session, in case
  another tab saved one meanwhile.
- **A boot error is shown.** It takes the boot status's place, over the whole page. It
  was drawn in the editor panel, which the workbench hides until an editor opens, so
  the page was blank: the catalog's own boot error ("Couldn't load the catalog") since
  step 8, and the three saved-session errors above as first committed. The boot's
  promise is handled from the start, so a failure that lands while the page is still
  arriving (a saved session's engine request goes out from `<head>`) no longer reaches
  the "Something went wrong" toast before the boot error is drawn.
- **The preface datalist** fills when a card's preface section first draws, in both
  builds, rather than at start-up.
- **Gates.**
  - `build_html.js --check` asserts the eight slots by name in a lazy page (no table
    carried), and in the embedded one all eight tables, each with rows, and none of the
    four lazy names (`INSTRUMENT_INDEX`, `CODEX_ENGINE_COMMIT`, `CODEX_ENGINE_SHA`,
    `CODEX_MERGE_SHA`). It checks `INSTRUMENT_INDEX` and the digest against their
    derivation and that `CODEX_ENGINE_COMMIT` fills each slot, and prints the page's
    gzip size. It holds the head preload to one `<script>`, right after the boot index's
    link, which over a fixed table of 12 stored states adds exactly one link
    (`rel=preload`, `as=fetch`, `crossorigin=anonymous`, the URL `Engine` fetches) when
    the first stored session has a card, and nothing otherwise, and reads no key
    `storedSessionText` does not. CI's `verify` job now runs the embedded build's
    `--check` as well (`npm run build:html:embedded`, to `$RUNNER_TEMP`); nothing in CI
    ran it before.
  - `check_api.js` holds `api/engine.json` byte for byte to what
    `scripts/_page_tables.js` derives, requires its merge plan to come from the merge
    code in `scripts/_merge.js`, and keeps it out of `api/index.json`.
  - `check_lazy_app.js`, first view: ten states now (the nine before, and the Instrument
    page by its route), with the engine held. The first view makes no engine accessor
    read and requests the engine after it is drawn. Over the whole boot, restored
    sessions included, nothing that waits for the engine's bytes (the prose prefetch,
    `data/atlas-geo.json`, `api/tradition_images.json`, `api/instrument_images.json`) is
    requested before them; the non-starter deep link's prose is the one exception, asked
    for by its reader. A restored session waits at the boot status and has exactly one
    preload (`as=fetch`, `crossorigin=anonymous`, the URL of the one engine request); no
    other first view has one. The `<head>` preload is held to app.js's own
    `ENGINE_AT_BOOT` over 16 stored states (12 kinds, storage refused among them, plus
    one per key read in the shipped page, by `storedSessionText` or by the `<head>`
    script; 8 of them preload): it preloads exactly when app.js asks for the engine at
    boot, and app.js then makes one request, for the preload's URL. A key that one side
    reads and the other does not fails by name.
  - `check_lazy_app.js`, parity: a fingerprint of the merged engine in both builds, and
    the fetch discipline (one boot index; one engine file, its `?v=` the header digest's
    prefix; one prose file, after the engine's body; no `api/browse.json`).
  - `check_lazy_app.js`, a new `engine` section, E0–E10; each check but E6 (a census of
    the code) boots its own lazy page with the engine held. E0: one engine request,
    after the first view, and no prose or optional download while it is held. E1:
    `InstLite` against `Inst`. E2: a click sweep across every route, with no engine
    accessor read, no optional download, and never "0 instruments" or "Unknown
    instrument". E3: eight actions wait, then match the embedded build. E4: the similar
    view. E5: instrument search. E6: a census of the direct reads of the eight tables
    per file, per table and per enclosing function, over `src/` and the two regions the
    build inlines from `scripts/` (`_merge.js` and `_card_descriptors.js`, which read
    none) (`ENGINE_READERS`: 75 reads in `src/app.js`, `src/pages/instrument.js` and
    `src/workbench.js`, regenerated with `--print-readers`); a read added in one
    function and removed from another fails, which a per-table count would pass. E7: a
    wait keeps what was asked (an Add to the featured genre still says "Added voice to
    Delta blues" when the header's Add instrument is clicked during the wait; a deferred
    Inspect leaves a reader on Lyrics, with no new history entry; "Preparing the
    instrument data…" is still up 3.5 s into a wait, and down once it ends). E8: an Add
    asks for its genre's record during the wait, exactly once; a record lost to a
    network failure is reported only after the engine is in, with Retry, and makes no
    card. E9: the merge plan, counted through `mergeFamilyPartsSteps`: the page as built
    takes no predicate pass for any of the four kinds (8,335 steps over 1,667
    instruments), a copy whose `CODEX_MERGE_SHA` is another digest merges the long way
    (15,003 steps), and both merge to the embedded build's engine. E10: a CRLF copy of
    the file loads to the embedded build's engine. `--checks=E1,E3,…` runs some of them,
    for fault classes; an unknown id, or `--checks` with the engine section left out,
    exits 2, and the summary names the checks that ran.
  - `check_lazy_app.js`, `failure`, F1 and F4a–F4f. F1, the boot index unreachable, and
    every saved-session boot error below must be shown, not only drawn: no ancestor's
    computed style may hide the error or its Reload (jsdom cascades by source order
    alone, so this sees a rule that hides it at every width, as the editor panel's did).
    F1 and F4b hold the page's DOMContentLoaded handlers until the failure has landed,
    as a fast failure can in a browser, and fail on any unhandled rejection of the
    page's own. F4a: the engine unreachable with no saved session: the first view
    stands, with one request and none on a timer (at the end, every timer the page still
    has pending is run, whatever its delay, and none may ask again); adding a genre,
    adding an instrument and an import each make one more request and show the
    connection error with Retry; the Instrument page says it could not load, with a
    Retry that asks once more. F4b, F4c with a saved session, and F4f: the boot error's
    exact words for each cause (the file unreachable; another deploy's file; a session
    written in the instant after the boot's last look, so the restore reaches the engine
    before it loads). F4c: a stale file is refused with every slot empty; the Instrument
    page and the similar view offer Reload, never Retry, and the Add's toast offers
    Reload alone. F4d: a file cut short before its last table, without its closing line,
    or without a table's line, and a 200 that is not the file (a sign-in page, an empty
    body), are refused as load failures, not as stale, with every slot empty; an Add
    then shows the connection error with Retry. F4e: another deploy's index (one
    instrument fewer than `INSTRUMENT_INDEX`, an index field not 0, other
    `index_fields`) is refused as stale, with every slot empty. Each new check fails
    with its own sentence when the fix it guards is reverted in a scratch copy (27
    planted defects). A harness crash now prints the problems recorded before it.
  - `check_payload_budget.js` (new; `npm run check:budget`, `test:serial`, and CI's
    freshness job) holds four gzip budgets: the page (573,440 B), the page with the boot
    index (778,240 B), the inline data (143,360 B) and `api/engine.json` (778,240 B). A
    limit moves up only in a commit that cites a Lighthouse run.
  - `check_ui_foundation.js` and `check_mobile_layout.js` wait for the engine as they
    wait for the prose. `tandem.js` asserts that the shipped page declares one `let`
    naming exactly `ENGINE_TABLES` and no engine table with a value (by `const`, `let`
    or `var`), and carries `CODEX_ENGINE_COMMIT`, `INSTRUMENT_INDEX`, and
    `CODEX_ENGINE_SHA` and `CODEX_MERGE_SHA` equal to the source's digests.
  - `faults.js` has 36 classes for the split, 91 in all (55 before it). 9i–9w:
    engine-desync, engine-read-in-first-view, restore-without-engine,
    action-without-engine, engine-before-first-paint, sort-before-merge,
    similar-before-engine, engine-retry-loop, engine-skew-accepted, engine-in-page,
    engine-file-drift, page-over-budget, index-drift, prose-not-sequenced and
    prose-starved. 9ta–9tc: one for each other payload budget. 9x–9z and 9zi: the head
    preload disagreeing with app.js, unused, joined by a second preload script, and
    dropped. 9za–9zd: an Inspect without the engine (E2), a count while pending (E5), a
    table reader moved (E6), the boot error unmarked (F4b). 9ze: a misordered merge plan
    (parity's fingerprint). 9zf: a lending pass that drops its tail (`check_api.js`;
    neither the merge plan's proof nor a comparison of the two builds can see it, as
    both sides run the same merge code). 9zg: the genre's record requested after the
    wait (E8). 9zh: an optional download before the engine (E0). 9zj–9zo, from the
    review: the boot error drawn where nothing shows it (F1, F4b, F4c, F4f), an early
    boot failure left unhandled (F1, F4b), a 200 that is not the file refused as stale
    (F4d), a key only the `<head>` preload reads (`build_html.js --check`), an engine
    table missing from the embedded page (`build_html.js --embedded --check`), and an
    engine read in code the build inlines from `scripts/` (E6). 9p's timer is 30 s,
    longer than F4a itself. Each class planted for one check of the engine section runs
    that check alone (`--checks`). `--only=ID,…` runs the classes named, by number or by
    name; an unknown id, or a selection where nothing can run, exits 2, and a partial
    run never asserts completeness. Temporary copies are removed as each class records
    and at exit (`--keep` keeps them); a full run had been leaving about 16 GB in /tmp,
    and `tandem.js` now removes its 22 MB embedded build at exit too. A budget class
    whose unplanted page already fails `check_payload_budget.js` records a failure of
    its own (BASELINE-OVER) and the run goes on, rather than stopping at 9t with every
    class after it unreported. The last full run of the 85 classes before the review
    (`--fresh-api=api --fresh-html=codex.html`) caught all 85, 0 escapes, in 1,637 s
    locally; a full run of all 91 since caught all 91, 0 escapes.
  - CI's freshness job may now run 45 minutes, not 30. PR #501's run took 22m43s (the
    cold build 11m54s, fault injection 9m49s). This branch's first run took 32m01s
    cold (the build 12m40s, fault injection 18m22s), which 30 would have cancelled; 45
    leaves 13 minutes for a slow runner. Fault injection runs unless the run was cancelled
    (`!cancelled()`), so a budget failure or a reproducibility diff does not hide the
    fault verdicts; with no fresh build to inject into, it says so and fails at once.
  - The `lazy-shell-parity` promise now says "once the genre descriptions and the
    instrument data have loaded", that a saved recipe "waits for the instrument data"
    and asks for it as the page loads, and that an action that needs the instrument data
    "waits for it instead of acting without it", bound with `doc_terms`.

**Measured** on this branch, against the step-8 head and the split as first committed
(before the early-Add work), all three served side by side from one machine in one
session. The slow phone is throttling applied through the DevTools protocol: 562.5 ms
latency, 1.47 Mbps down, 4x CPU, Lighthouse's mobile viewport, a local gzip server;
medians of 3 runs. Typical 4G is 170 ms, 9 Mbps and 4x CPU, medians of 2 runs.
Lighthouse is 13.5 mobile with simulated throttling, median of 5. Times are from
navigation; the early Add is issued 1 s after the first view is drawn.

| | step-8 head | split, as first committed | this branch |
|---|---|---|---|
| slow phone: first view | 9.1 s | 5.2 s | 5.3 s |
| slow phone: engine ready, nobody waiting | with the page | 14.9 s | 10.0 s |
| slow phone: early Add done (its visible wait) | 11.0 s (1.05 s) | 14.6 s (8.4 s) | 10.2 s (4.0 s) |
| slow phone: saved session drawn | 9.2 s | 10.9 s | 9.2 s |
| typical 4G: first view | 3.7 s | 2.0 s | 2.0 s |
| typical 4G: early Add done (its visible wait) | 5.5 s (0.63 s) | 5.7 s (2.5 s) | 3.8 s (0.67 s) |
| typical 4G: saved session drawn | 4.0 s | 4.2 s | 2.9 s |
| Lighthouse score | 0.33 | 0.56 | 0.58 |
| first contentful paint | 6.39 s | 3.09 s | 3.09 s |
| largest contentful paint | 8.08 s | 4.86 s | 4.66 s |
| total blocking time | 1.87 s | 0.91 s | 0.81 s |
| time to interactive | 9.26 s | 4.88 s | 4.85 s |

What it costs: the genre page's photos and place names wait for the engine's bytes. On
the slow phone they finish at 14.1 s and 12.5 s: about half a second after they did
before the split (13.6 s and 12.1 s), and about 4.3 s later than on the split as first
committed (9.7 s and 8.2 s). On the slow phone an early Add still waits 4.0 s, against
1.05 s with the engine in the page, because it is bound by the engine's bytes, which
land at about 9.4 s; it finishes sooner because the first view comes 3.8 s sooner. A
saved session is drawn when it was before the split (9.18 s against 9.22 s): its
download alone, the page, the boot index and the engine, runs to 7.95 s.

### Changed — the lazy shell's first view waits for 0.24 MB of catalog, not 2.1 MB

`codex.html` booted from `api/browse.json`: every genre's name, axes and roster, and
every genre's lineage, description and exemplars, 2.13 MB gzipped, all before the
first view. The prose is 85% of that, and the first view shows one genre's.

- **Two internal files split it** (`scripts/_browse_tables.js` is the rule;
  `scripts/check_api.js` holds both, and now `browse.json` too, to the catalog):
  - `api/browse_boot.json` (235 KB gzipped): every genre without its prose, plus the
    prose of the six genres the Genre page opens on (`STARTER_TRADITIONS`), plus each
    genre's catalog status. The page boots from it and preloads only it.
  - `api/browse_prose.json` (1.88 MB gzipped): every genre's prose, requested at low
    priority once the first view has painted, and merged by id.
- **Before the prose lands**, nothing claims it is missing. A description, the
  Background tab's About and Recordings, and a list row's summary say they are
  loading, or that they could not be loaded, with Retry. A search covers names only
  and says so. The tradition picker leaves the prose out and redraws once it lands.
  When it lands, each slot is filled in place; nothing the reader may be pressing is
  rebuilt. A names-only search redraws once, as a keystroke would.
- **A deep link to a genre outside the six** (`codex.html?trad=…`) asks for the prose
  as soon as the boot index has parsed. Its frame paints with the rest of the first
  view, and its description fills in when the prose arrives.
- **`api/browse.json` is unchanged** and stays in `api/index.json`. The app no longer
  downloads it.
- **Fixed on the way:** the lazy Background tab never showed "Catalog status" (the
  boot index did not carry it), for the 6,970 genres that have one. It does now, and
  the parity gate's projection includes it.
- **Gates.** `check_lazy_app.js` now boots nine first views (default, List, phone,
  phone List, deep links to a starter, a non-starter and an unknown id, a restored
  recipe, a restored recipe in List) with the prose held back. Each must equal the
  embedded build; the two that draw pending slots must equal it outside them, with
  every pending slot a genre without prose. Then the prose is released: the page must
  equal the embedded build, with no control rebuilt. It also checks the window before
  the prose (names-only search, the exact name matches in the full search's order,
  "loading", never "none") and a prose failure (one request, no retry loop; Retry
  makes one more). `--only` and `--scenarios` restrict it for `faults.js`. New fault
  classes 9c–9h, and class 9 retargeted at the boot index.
- **Measured** (Lighthouse 13.5 mobile, simulated throttling, gzip served, 5 runs
  each, interleaved against the previous head): largest contentful paint 17.1 s →
  7.9 s in every run; total transfer 3,737 → 3,728 KiB; layout shift unchanged.


### Changed — Connector audit: the service writer is chat-only, and every tool says what it does

A full reading of the connector (2026-09-27) found its published text had drifted
from its behavior since the session layer shipped on 2026-09-13/14. Fixed:

- **The service's Gemini writer runs only inside the website chat**, where Gemini
  writes the whole song. `begin_lyrics` on `/mcp` had defaulted to it, so a host's
  draft was rewritten by Gemini in one hidden, paid step charged to the website's
  daily ledger. No outside surface (`/mcp`, `/mcp/recipe`, `/mcp/lyrics`,
  `/mcp/chatgpt*`, stdio) publishes a `writer` now; the caller writes every line
  and no connector call reaches a model provider. `buildServer({ kitchen: true })`
  is the chat's switch.
- **Session layer (`/mcp`).** A completed operation's content leads with the tool's
  own blocks, verbatim, then the receipt; the text on every wrapped tool is true in
  both modes; refusals name a call that works; recipe format no longer sticks;
  connector sessions have their own store (the `/chat` store's 128-payload cap had
  been evicting them); recipes still answer when the store refuses; `/chat/jobs`
  no longer serves a connector session's private receipt; `recover_only` works in a
  session; the `/mcp` instructions carry the engine's full guidance again.
- **Recipe tools.** A card-less `set_environment` edits the card the recipe renders
  its environment from (it had written to `cards[0]` and could wipe the whole
  chain); adding an effect keeps the others (`clear` empties a setting); card ids no
  longer collide across restarts; `render_warnings` covers the environment;
  `search_prefaces` ranks like `search_catalog`; no-op edits and duplicate
  traditions are refused with a next step.
- **Lyric tools.** `lyric_recover` no longer counts `[Verse]` marks as sung lines;
  `lyric_types` names ordinary rhymes again (`position`); the grade stamp names its
  real state instead of "refused"; banned entries name the binding words; a ban not
  asked reads as not asked, not 0; continue notes name `run_revision`; a `state`
  continuation keeps one run; stale counts, dates, ticket numbers and timing
  rationales are gone from published text.
- **Gates.** The contract gate checks every connector surface, not only the raw
  engine; `connector-tools-read-only` became `connector-tool-effects`, worded as
  enforced; `check_promises.js` binds promise wording to its doc paragraph;
  `check_doc_tools.mjs` (CI, `npm run check:doc-tools`) fails when a doc's tool
  list drifts from the served surface.
- **Docs.** Security, support, privacy, the directory submission, `docs/connector.md`,
  `mcp/README.md` and AGENTS.md describe the stateful, session-keeping connector
  that actually runs; `/mcp` is the endpoint for AI hosts. Connector version 3.2.0,
  reported alike by `/mcp`, its discovery card and `server.json`.

### Changed — Genre and Instrument browse in rows

Rows is the default layout of the Genre and Instrument catalogues and replaces
Grid; List stays as the other layout. All genres is one horizontally scrolling
row per first letter (# for digits, accents folded), A to Z within it, with an
A–Z bar that sticks under the tabs, scrolls to a row and marks the one in view;
All instruments is one row per family, largest first, and per class inside a
family, with a family bar. A card is the photo (a fixed height, its width from
the photo's proportions) with the name and one line (a genre's branch, an
instrument's family · class). Hover or keyboard focus shows Listen, Add and the
photo credit over the photo — always, on a touch screen; ⋮ opens Add or Remove,
Listen, Details and Photo credit; the photo and the name open the existing
details. Add shows ✓ once the genre is in Your recipe — an instrument, once it
is in the "Add to" group — and ✓ takes those cards out in one step, whose Undo
works only while it is the latest change. A jump takes focus to its row, a new
search starts at the top of its results, and sound targets are one ranked row
with each card's reason. On a touch screen every card control and jump letter
is 44px to a thumb. A row gets its cards only when it comes near the
screen, 30 at a time, so first paint costs the rows in view. The shared pieces
are `uiRowsHTML`, `uiRowsJumpHTML` and `uiTile` in `src/workbench.js`;
`check_ui_foundation.js` Q gates them, and Grid's code, styles and gate stage
are gone.

### Changed — one copy of each shared glyph; the nav glyph set is out of the page

`codex.html` loses 838,050 bytes (-16.5% against 5,083,570). The room and
preface glyph artwork (`NAV_GLYPH_SVGS`) is drawn only in the editor's Character
and Environment tabs, the preface browser and the Instrument page's character
lists, so the lazy shell leaves it out of the page and fetches
`api/nav_glyphs.json` (written by `build_static_api.js`, checked by
`check_api.js`) when a surface that draws it first opens — at load, when a card
is open on its Character tab. Until the file is here each of those glyphs draws
as its own emoji character in the same box, never blank, and the artwork is
swapped in place when it arrives. A failed fetch is retried with backoff and
when the browser comes back online, not once per render; `check_ui_foundation.js`
refuses the file, opens the preface browser, and requires no blank glyph, at
most two requests, and the artwork once it is served again. The embedded build
keeps the set. First paint never waits on it: the 75 codepoints the tradition
store and the nav store both carried in different Twemoji encodings rendered the
same side by side and within a few pixels at 64px, so each is stored once, in
the eager tradition store, with the newer (smaller) encoding. Every tradition
and instrument codepoint now has eager artwork (`TRADITION_GLYPH_SVGS`,
`EMOJI_SVGS`), and the nav store leaves out and draws from there every codepoint
they hold byte-for-byte. `check_glyph_skin.js` fails a first-paint codepoint
whose artwork is only in the lazy set (planted control: move the most-used one
there) and any codepoint stored twice; `build_nav_glyphs.js` refuses to write
such a split, and `build_html.js --check` fails a lazy page that ships
`NAV_GLYPH_SVGS`.

### Added — a catalog photo enlarges on a click, and one more click puts it back

Every catalog photo — the Instrument inspector's, a catalogue row's or card's,
a Similar instruments row's, and a Genre row's, card's and details' — is now a
button ("Enlarge photo of …", a zoom-in cursor). A click, Enter or Space shows
it as large as the window allows over the dimmed page, never cropped and never
past its natural size, with its "Photo: credit · licence" linked to the source
page. The thumb shows at once, scaled up; a 1280px Commons rendition (or the
full image) replaces it when it loads, and if none loads the thumb stays.
Nothing larger is fetched before the click. A click anywhere, Escape or Back
closes it and focus returns to the photo; the page underneath neither moves nor
scrolls. One shared helper does it for both pages (`uiPhoto` / `uiLightbox` in
`src/workbench.js`, a native modal `<dialog>`). A row's photo now sits beside
the row's own button instead of inside it, at the same place; a glyph there
still opens the row. The Instrument page's inlined manifest carries the full
image as a fifth field when it differs from the thumb.
`scripts/check_ui_foundation.js` O gates the behaviour on a desktop and a phone.

### Removed — the dead, legacy and unread weight in `codex.html`; the atlas shows genre photos

`codex.html` goes from 6,198,864 to 5,083,211 bytes (-18.0%). Removed: the
surfaces the redesigned shell only hid or rerouted (the old Add-instrument modal
body, the old empty state, the old app bar and its overflow sheet, the
fingerprint mini-charts, part-row thumbnails, the editor tab status and the AI
panel's title, meta and collapse); code no caller reaches; dead and overridden
CSS and 15 unused tokens; 40 unused Lucide icons and 50 aliases; tradition-glyph
and emoji artwork the nav glyph store already carries byte-for-byte; and the
old Commons photo pipeline. `scripts/build_html.js` now minifies the stylesheets
(`minifyCss` in `scripts/_minify.js`, gated by Chromium CSSOM equality in
`check_minified_equivalence.js`) and strips from the page, and only the page,
the catalog fields and tables no page code reads (`match_tokens`,
`canonical_tags`, the three CLI-only tables and smaller audit fields): 923 KB.
references/, api/, the connector and the CLI keep full data. The atlas read an
image-manifest shape that never existed and matched no entry; it now reads
`references/_image_manifest.json` with the Genre page's rules, so all 2,588
genres on the map have a credited photo. Since the tradition and emoji
tables now draw 29 codepoints only from `NAV_GLYPH_SVGS`,
`build_nav_glyphs.js` keeps every codepoint they rely on and
`check_glyph_skin.js` fails on any glyph that resolves nowhere.
`build_html.js` refuses unknown and retired flags (`--validate`, `--strict`)
instead of ignoring them.

### Fixed — a recipe chat turn always ends with a recipe; the tool-round ceiling is 50

A recipe brief with seven descriptors ("Folk gospel with deep delta blues …
fingerpicked acoustic guitar, fiddle, and brush-played snare") drew fourteen
tool calls — one search per descriptor, one model round each — and ended on
"No customized Rich recipe has been produced yet." beside "Stopped after the
maximum number of tool calls". Recipe surface only, in `mcp/gemini_agent.js`:
**the last two rounds of a recipe turn can only finish it** (Gemini
`functionCallingConfig` mode `ANY` limited to `start_recipe`, `edit_recipe` and
`render_recipe`, a round instruction saying how many steps are left, and any
other call on those rounds refused without running). **A recipe turn the model
did not end on a deliverable recipe is finished by the server** — whatever
ended it: the step limit, the turn or day budget, the wall clock, a provider
that stopped answering usably, a model that ignored the finishing rounds, or a
model that answered in text (a question such as "Which fiddle?"). The server
renders the current workspace through the same connector tool, host format and
1,000-character ceiling, or, with no workspace yet, seeds one from the
best-ranked tradition the turn's own `search_catalog` calls returned; the
model's own text is kept beside the recipe. Only a cancelled request and a
provider block are left alone, and only a turn with no workspace and no
search hit ends without a recipe (the model's words are then the reply). The
call is on the record as `by_server`, and `stopped_detail` says what the recipe
is (`finish`, with `applied` meaning an edit landed in this turn, and `note`:
"Reached the step limit — this is the recipe so far; ask for more changes to
refine it.", or that no change landed this turn, or that it is the starting
recipe); the page shows that note instead of "no recipe". **Owner-directed
contract change:** a model that ends in text without customizing used to
receive "No customized Rich recipe has been produced yet."; it now receives the
recipe so far with its words and a `RECIPE_UNFINISHED` stop, and a text answer
over a workspace an earlier turn customized is a finished turn. **Fewer
rounds**: every call in one model response already ran in that round, and the
recipe instructions now ask for all of a request's lookups in one step, then
one batched `edit_recipe`. On the owner's ruling the ceiling
(`LIMITS.maxSteps`) is **50** rounds for recipes and lyrics alike; the $2.50
turn cap and 40-minute wall are unchanged, and `turnBudget().surfaces` /
`/chat/status` report each surface on its own output budget (a worst-case
recipe turn is $0.78 and bounded by the step count; a worst-case lyric turn
meets the dollar cap at 40 rounds). Tests in `mcp/test.mjs`,
`mcp/test_chat_production.mjs` and `scripts/check_workbench.js`.

### Changed — the app ships as one `<script>` per source module, off the size ceiling

`codex.html` carried the whole application as a single `// ─── runtime ───`
block of 988 KiB, 96% of the 1024 KiB per-`<script>` ceiling that
`scripts/build_html.js --check` enforces, and the data chunker cannot split it.
The build now emits it as eight blocks in the old concatenation order — the
inlined merge and card-descriptor snippets, `src/layout.js`, `src/app.js`,
`src/workbench.js` and the four pages — so the largest block in the page is
`src/app.js` at 714 KiB (70%), with the runtime's other seven blocks at 133 KiB
or less. No code moved. Nothing that runs while a block loads reaches a later
block (every call into a later module happens from `DOMContentLoaded` onward),
and each block opens with an empty statement so the `'use strict'` that
`src/layout.js`, `src/workbench.js` and the pages start with stays the inert
string it always was in the concatenation instead of switching those files to
strict mode. `--check` now compiles every emitted block on its own, asserts one
block per runtime module and that none of them is strict-mode code, and names
the block that breaks the ceiling along with the remedy for its kind.

### Fixed — 242 cultural claims the catalog's own prose contradicts or never makes are gone from the tradition signatures

`references/_tradition_signatures.json` tagged a Yolŋu didgeridoo `celtic` and
`Scottish-influenced`, powwow and Inuit katajjaq `African-derived`, guqin and
samul nori with a Japanese court-music foundation (`gagaku-foundational`), and
Carnatic forms `dhrupad-suited`. Those words are published: the atlas searches
and ranks kin by them, and the connector and the app derive preface labels from
them, so samul nori rendered "wabi-sabi jing" and Finnish kantele "hiraeth
voice". Every token on a real tradition id is now classed cultural, style or
sonic in `references/_soundword_vocab.json`, and every (tradition, cultural
token) pair — 684 — carries a verdict against that tradition's own name,
lineage and description in `references/_signature_rulings.json`: 357 attested,
85 loose (kept), 242 false (71 core, 48 contradicted, 123 boundary) on 151
entries. The false pairs are deleted from the table and its `src/app.js` and
`codex.html` copies; nothing else in the table moved. The new gate
`scripts/check_signature_tokens.js` (promise `signature-attribution-ruled`)
fails on an unruled cultural pair, a false pair in any copy, or an unclassed
token, and runs in the CI `gate` job with `build_signatures.js --check`, which
its header had always said CI ran. 99 entries' seeded recipes change, every
change an auto-derived preface label and none a part, room, chain or tuning;
five preface fixtures were re-blessed to what the regression reported. Each
change is listed with the pair that moved it in `docs/signature-attribution.md`,
with the style-word pairs and new labels left for the owner.

### Fixed — the connector's session-contract refusal names its field, and rime riche reads the word's own onset

Two defects found by writing a twelve-line song through the hosted connector
(`MISSING.md` M-306). The revise step refused a session-mode call with
"Choose session_id or caller-managed state, never both" and no field name,
while the offending argument was `writer`, which `begin_lyrics` had already
fixed for the session and which nothing in the published schema marked as
caller-managed; a caller mirroring the schema could not tell which of its
arguments to drop. The refusal now names the fields, and every caller-managed
field (`writer`, `state`, `checkpoint`, `run_id`, `run_revision`, `workspace`,
`recover_only`, `recovery_part`) says so in its schema description. Separately,
the screen answered `rain ~ reign` as plain RHYME while `vain ~ vein` was RIME
RICHE on the same carrier lines: the syllabifier maximises onsets across the
word boundary, so `about rain` reads `abou-train`, and the identity test behind
rime riche compared that borrowed onset. Anchors now carry the word's own onset
beside the resyllabified one and identity reads that; the rhyme channels are
untouched. `lyric_harness.py` moved, so the comparator is repinned against a
fresh curve-check receipt and the next Production qualification runs cold by
design.

### Fixed — the weekly `tandem` cross-check reads the minified page again

The Monday `tandem` job went red on main with two findings that were both
false: "harvestDescriptors not found in built codex.html" and "source has
2588 traditions, HTML has 0". Both checks in `scripts/tandem.js` read the
built page by regexes that described its pretty-printed shape: a `\n}` before
the harvester's closing brace, and `^const NAME =` with a space before the
`=` to promote the data tables out of the vm context. The page has shipped
minified since 2026-09-14, so neither matched, and `build_html.js --check`
was moved to an in-context read-back that same day while the tandem copy was
left behind; the job runs only weekly, so this was its first look. The
harvester is now found by its declaration and read to its matching brace,
and the tables are read back by evaluating in the same context. The
invariants are unchanged: the production harvester must not pool
`match_tokens`, and the shipped tables must match the source count and
bijection.

### Fixed — lyric interview continuation and recovery

Batch replay now distinguishes its shared original draft from accepted edits;
structured and echoed single-line targets must match the pending question.
Suspended responses use authenticated counters and retain accepted lyrics.
Run revisions bind the exact continuation, the native client stores successor
revisions, and group retries retain attempt identity and prior-round feedback.
Uncertified exit-2 recovery remains distinct from rejected exit-3 lyrics.
Fresh-run regressions also repair floor checks applied to the wrong rhyme
anchors, ignored explicit stress readings, and missing repair questions for
text-dependent unknown checks. Broader candidate searches describe their
actual scope instead of claiming every suggestion shares an exact vowel.
Empty computed menus can ask the declared joint writer before exhausting
single-line attempts. Unknown groups are labelled unjudged instead of holding.
Admission and plan summaries follow the actual declared relation and line IDs.
Rewrites can retire removed occurrence pronunciations without transporting
phones to changed words or weakening stale-input and lost-coverage checks.
See `docs/lyrics-continuation-audit.md` for reproductions, compatibility policy,
fresh interview evidence, and the limits of local and deployed verification.

### Added — duplicate and remove on every workspace card

Each instrument card in the workspace tree now carries a duplicate and a
remove button at its bottom-right corner, the same two operations the detail
pane's action row offers at the far right of the screen. The card is a
`<button>`, so the pair is a sibling sharing the card's grid cell rather than
a child; a click on either never selects the card and never starts a drag,
and on phones the pair grows to the 44px touch minimum. The inline detail
panel that mobile inserts after the card auto-places into the next row.

### Removed — one preface, at the owner's request

The owner identified one preface id as an artist's name and asked for it to
be removed from the repository altogether, then for the name itself to be
scrubbed from this file and from `lyric-harness/MISSING.md`. M-281 had kept
it as a Diné word for harmony; that ruling is struck, not deleted, and the
owner's stands. The lexicon entry in `references/07_preface_lexicon.js`, its
glyph in `scripts/_nav_glyph_map.json` and `references/09_nav_glyphs.js`,
the diacritics example in `src/app.js` that cited it, and every pinned count
of the lexicon (741 → 740) went together. The frozen descriptor table is not
re-frozen: `build_descriptor_df.js --check` tolerates the nine moved counts,
so no recipe snapshot is re-blessed. The name survives only in git history.

### Changed — the genre and instrument lists are alphabetical

The flat genre list rendered `Catalog.all()` in catalog order — the order the
traditions were declared in `references/05_traditions.js`, which reads as
arbitrary (honky-tonk, Bakersfield, outlaw, bluegrass, old-time, conjunto…).
The instrument list was sorted by family and then by the `short` label while
each row displays `name`, so it read as scrambled inside every family. No
stated reason existed for either. Both views now sort the rows they show by
the name they show, case-insensitively, in `src/workbench.js`; a search already
did, and the family and branch navigation still group on the left. The global
`INSTRUMENTS` order and every recipe path are untouched.

### Changed — the page ships minified, and the connector compresses what it sends

Two delivery changes, neither touching the catalog, the engine, or any gate that
decides correctness.

**The connector compresses its responses.** `mcp/server_http.js` sent everything
uncompressed, and the largest response is the one every client fetches first.
`tools/list`, plain vs gzipped, per surface:

| surface | plain | gzipped | |
|---|---|---|---|
| `/mcp/chatgpt` | 100,470 | 16,626 | 83% off |
| `/mcp` | 76,378 | 16,194 | 79% off |
| `/mcp/lyrics` | 63,298 | 12,984 | 79% off |
| `/mcp/recipe` | 13,148 | 3,784 | 71% off |

Four fifths of every handshake was padding, paid once per connection by every
connector pointed at the URL. Tool results compress about as well:
`list_traditions` 3,919 → 939, `search_catalog` 3,308 → 788. A client that does
not offer gzip is still served the identical frame uncompressed.

Compression middleware buffers, so it is only safe where nothing is a long-lived
stream, and here nothing is: `GET` on an MCP path — the Streamable HTTP spec's
server-initiated SSE channel — is refused 405, `/chat` answers with one buffered
body and reports progress through polled receipts, and the `text/event-stream`
bodies the POST handler does emit carry a Content-Length and close.
`test_connector_http.mjs` asserts both halves in one place, so the change that
would quietly break this — enabling that GET channel — fails a test rather than
delaying events in production.

**codex.html is minified.** 97.7% of the 6.30 MB page was JavaScript printed the
way its sources are written, one property per line. Minified:

| | before | after | |
|---|---|---|---|
| raw | 6,300,611 | 5,430,553 | 13.8% off |
| gzipped | 1,512,024 | 1,415,498 | 6.4% off |

Those rows say different things and the order matters. Pages compresses text on
the wire, so the bandwidth win is the 6.4%. The 13.8% is the row worth more: it
is text the browser must parse and hold afterwards, and it is why the data is
chunked across nineteen `<script>` tags at all — a renderer was being OOM-killed
on one monolithic parse. The largest emitted block falls from 995 KiB to 749 KiB
against a 1024 KiB ceiling.

Nothing is renamed or rewritten. Measured at three settings, full compression and
mangling buy 8,003 more gzipped bytes — 0.6% of an already-compressed page —
against a mangler asked to rename cross-block globals it cannot see all uses of,
a catalog whose keys are reached dynamically, and a `compress` pass that would
merge away the literal `const CODEX_LAZY_API` that `ui_reachability_check.js`
reads to tell the two build variants apart. So: parse, reprint without whitespace
or comments, change nothing else. Two builds are byte-identical, which
`check_artifact_fresh.js` requires.

**Two things it broke on the way in, both now gated.**

`--check` read the catalog back by rewriting `^const (\w+) =` to
`globalThis.$1 =`, which depended on each declaration starting a line and putting
a space before its `=`. Minified output has neither, so the rewrite began
matching nothing — and failed in the worst available direction: the block still
parsed, the gate still printed PASS, every count silently vanished, and the
lazy-leak guard compared `undefined` against `undefined` and waved through
whatever it was handed. It now evaluates in the vm context instead, which has
nothing to match, and a table that does not read back is a build failure.

Worse: the whole application shipped commented out. Every block is introduced by
a `// ─── label ───` line, minifying stripped the newline that used to separate
that label from the runtime, and `//` ate 766 KB of app in one bite. The page was
well-formed, all 32 `<script>` tags parsed, the catalog still loaded, and only
the app was gone. Byte ceilings and parse checks are both blind to this —
commented-out code is valid and correctly sized. `--check` now fails if any
labelled block contains no executable code, verified two-sided by reintroducing
the defect.

### Changed — the mark is green on black, and its source is now a raster

The owner delivered a new icon as a favicon package: a 1254px master plus the
per-platform cuts a generator makes from it (16/32/48/64/96/128/256, a 180
apple-touch, 192/512 android-chrome, a 150 tile, and a six-size `.ico`). The
mark is the same slash and eighth note, redrawn — green on black inside a white
frame — not a recolor of the old paths.

That broke the one-source rule in the form it had. `favicon.svg` was the source
and `build_favicon.js` rendered every raster from it, with `--check` failing on
any drift. There is no vector of the new artwork, and hand-tracing one would
have shipped an approximation of the owner's art while claiming to be its
source. So the source of record is `assets/icon-master.png`, and the set splits:

- **Supplied** — the owner's own files, byte-for-byte, re-rendered by nothing.
  Pinned by SHA-256 in `build_favicon.js`, with their dimensions asserted beside
  the hash, so a silent edit or a file copied into the wrong slot still fails.
- **Derived** — what the package does not contain: `assets/icon-1024.png` and
  the mark inside `assets/og-image.png`. Rendered from the master and
  byte-compared, exactly as before.

`favicon.svg` and `assets/icon.svg` are deleted rather than left behind: both
drew the retired red mark, and `/favicon.svg` would still have been served to
any browser that prefers SVG. The fault-injection case that proved the gate now
repaints the master instead of recoloring the SVG, and still catches it.

The pages gain the rest of the package: `favicon.ico`, `site.webmanifest` (which
is what makes the 192/512 icons reachable on Android) and `browserconfig.xml`
for the Windows tile. The page-level `theme-color` stays `#ffffff` — the icon
changed, the browser chrome did not.


### Changed — `set_environment` without a `card` targets the primary card

The rendered recipe takes its tuning, room and signal chain from `cards[0]` and
no other — every format, in both `_recipe_stack.js` and `src/app.js`
(`buildStackParts(cards[0])`), which is why the app calls that card primary.
Instruments come from every card; the environment comes from one.

Measured on a 15-card `ethio_jazz` seed: setting room + tuning on a non-primary
card leaves the recipe BYTE-IDENTICAL. The same edit on card 1 changes the
environment line. A non-primary card's environment is very nearly inert — over 70
probes it moved the recipe 14 times, and only ever indirectly, by nudging that
one card's auto-derived preface label.

So "record the whole thing in a cathedral" has exactly one correct target, and
demanding the caller name it bought nothing: a missing `card` on
`set_environment` was the single most common recoverable error in the probe
suite, and the recovery reached for was usually to repeat the edit across every
instrument — nineteen writes, eighteen of which never reach the output. It now
defaults to the primary card. `set_preface` and `set_variant` are genuinely
per-instrument and still require an explicit card, because an omitted one there
is a real ambiguity rather than a single obvious target.

The rule is documented in AGENTS.md, both tool descriptions state it, and
`mcp/test.mjs` asserts the default moves the RECIPE (not merely that a field was
written — a default aimed at the wrong card would write successfully and change
nothing visible) while the per-instrument actions keep raising.

### Fixed — `set_variant` now edits like the app, and a gate proves it

Picking a variant in the browser runs an inverse cascade: the rest of the card
reshapes toward the preface the new sound implies, with the edited part PINNED so
the choice is never reverted (`src/app.js:reconfigureAfterPartEdit`). The
connector's `set_variant` was a bare field assignment. Same user action, two
different recipes — against a README that calls the connector "the headless twin
of the browser app".

The difference was not even hidden. `_inverse_configure.js` carried it in a
comment: *"the browser passes pin when a material edit triggers the cascade; the
connector/CLI don't pin today."* It survived because no gate covered it —
`check_app_parity.js` compares SEED + RENDER across all 2503 traditions and 4
formats, so anything that diverges strictly *between* a seed and a render is
invisible to it, and `tandem.js` compares artifacts (source / zip / HTML), not
edit semantics.

So `scripts/check_edit_parity.js` runs the browser's own
`reconfigureAfterPartEdit` against the connector's `setVariant` over a strided
catalog sample and requires parts, tuning, room, chain and preface to match. It
refuses to pass when no sampled case actually exercised the cascade — agreement
between two no-ops proves nothing. `faults.js` cuts the cascade back out and
confirms it goes red.

The headless app loader moved to `scripts/_load_app.js` so this gate and
`check_app_parity.js` share one way of running `src/app.js`; two copies of a
parity harness can drift, which is the failure the harness exists to catch.

### Fixed — `_preface_match.suggest` disagreed with the browser on ties

Writing the gate surfaced a second, older divergence. `suggestPrefaceForCard`
breaks score ties by raw shared-token count — "prefers more-specific cultural
matches" — then by id. The Node `suggest()` took `rank()`'s first row, which
tiebreaks score → id only, and did not even carry `shared`. On a
`cimbalova_muzika` fiddle the browser answers `erhuang` and Node answered
`elementary`, both at precision 0.5.

`equivalence.js` gates exactly this equality and never caught it, because a tie
needs an edited card to surface and every fixture is a freshly seeded one — the
defect was unreachable until `set_variant` started calling `suggest()`.

`rank()` now returns `shared`, the app's three-key comparator is exported as
`byAppRanking`, and `suggest()` uses it. `_recipe_stack.js` had already
hand-rolled that same tiebreak locally for the dedup path (with a comment
explaining why `rank()` alone was wrong); it now uses the shared comparator
instead of a second copy. `rank()`'s own order is deliberately unchanged — its
output is gated byte-for-byte against the browser catalog-wide, and reordering
underneath a passing gate to fix a different caller trades a known bug for an
unknown one.

### Changed — new mark, and the icon set is now derived instead of hand-exported

The favicon is a slash and an eighth note — `/♪`, which reads as a slash command
and a note at once. Authored as four SVG paths in `favicon.svg`, so it is about
430 bytes and stays crisp at every size instead of being a downscaled raster.

The more useful half is underneath. `favicon.svg` was source, and the six PNGs
beside it were derived from nothing in the repo — rendered once, elsewhere, and
committed. No script regenerated them and no gate compared them, so editing the
mark meant hand-exporting six files, or (far more likely) shipping a new SVG
next to five stale PNGs still showing the old one. `scripts/build_favicon.js`
makes every raster a pure function of the SVG, `--check` fails when they drift,
it runs in `npm test`, and `faults.js` proves it goes red on a planted edit.

`assets/og-image.png` is patched rather than rebuilt: the social card carries its
wordmark as pixels with no text source, and re-rendering type would make the
build depend on a font being installed. Only the mark is repainted, at a box
measured off the card's own pixels, so every glyph survives byte-identical.

`assets/ATTRIBUTION.md` no longer credits Material Design Icons for the icon.
The MDI `music-note-eighth` glyph the old tile composited is gone from every
shipped asset, so the attribution it required stopped applying — the note now
records the removal rather than deleting it silently.

### Added — a chat bar on the published page, and the Gemini adapter behind it

The catalog page was browsable but not askable: driving the engine in plain
language required an MCP client, which is most of a setup for someone you just
sent a link to. `codex.html` now carries a chat dock that drives the same nine
tools and hands back the recipe verbatim, with the tool calls that produced it
listed underneath.

The page is static, so the key lives in the Render service instead: page →
`/chat` → Gemini → the engine. The transcript and the workspace stay in the
browser and round-trip on every turn, so the server still stores nothing —
`connector-tools-read-only` is a gated promise, and holding a session would have
made it false. The envelope is HMAC-signed, so a caller can extend a transcript
this server wrote but cannot fabricate one and use the key as a completion proxy.
Rate limits, a daily spend cap and a tool-call ceiling are all in `mcp/chat.js`
and all env-overridable.

`workspace` is **removed** from the function declarations rather than encoded.
It is a part-id → variant-id map over 4051 part ids across 1406 instruments, so
it cannot be typed — the trick that fixed `chain` does not survive four thousand
of them — and it reaches the wire as an empty node, which Gemini rejects. The
adapter holds it and injects it; the model never emits or reads one. That deletes
the illegal node instead of negotiating with it, costs fewer tokens than any
encoding would, and makes a corrupted workspace impossible. Known limitation,
named in the code: one workspace per conversation, so no branching.

### Fixed — a chain id was findable but not usable

`search_catalog` returned chain hits as `{type, id, name}`. A chain id is only
usable as `chain: {<stage>: <id>}` and there are eight stages, so a successful
lookup ended in a one-in-eight guess — and the loop building the search index had
`sec.id` in hand the whole time. `list_options` could not close the gap either:
`chain_sections` enumerates the eight stage names, not their items.

Found by pointing the new probe at the real engine, not by reading code.
"haunted Appalachian murder ballad, banjo like it's underwater" resolved
`underwater` to `hydrophone_piezo` — correct, and the only hit in the catalog —
filed it under `fx`, and was refused. A hydrophone is a microphone. With nothing
reachable holding the stage, the model re-guessed four times and hit the step
ceiling: 14 calls, 93.5k tokens, no recipe. With the stage reported: 5 calls,
32.9k tokens. The model was not wrong about the catalog; the catalog was not
telling it.

Chain hits now carry `stage`, and the other dead-end refusals the probe surfaced
carry their recovery too: a real id in the wrong stage names the stage that would
take it, room and tuning name the lookup that answers them, `No card matching X`
lists the cards that are there, and `set_environment` without `card` says that
each edit targets one instrument.

Two new promises — `connector-gemini-legal` and `chain-id-stage-known` — gated in
`check_connector_contract.js` off the live `tools/list` / `tools/call` round-trip
it already runs, each proven to fail on the unfixed code in `faults.js`. Two of
those four fault classes ESCAPED on the first attempt: the gate imported the
adapter's own `WORKSPACE_PROPERTY` for both sides of its comparison, so pointing
that constant at a nonexistent property made the check agree with itself while
the removal it exists to verify had stopped happening. It asserts the literal now.

### Fixed — `scripts/**/*.mjs` matched no ESLint config block

`scripts/**/*.js` is configured as CommonJS and `mcp/**/*.mjs` as ESM, but ESM
under `scripts/` fell through both and was linted against the bare recommended
config with no Node globals — every `process` and `console` in a new `.mjs` there
reported as undefined. No file had occupied that gap before.

### Fixed — AGENTS.md advertised 1145 traditions against a real 2503

`api/all.json` holds every tradition (`count: 2503`), and the file it is
described in said 1145 — the number an agent reads to decide whether the one-shot
fetch is worth it. The stated size was stale the same way: `~0.8 MB` against an
actual 1.87 MB. One sentence, two hand-maintained copies of facts the catalog and
the artifact already hold, both rotted.

The gate that exists to catch exactly this reported **PASS** the whole time.
`check_docs.js` skips a count when a qualifier word follows the noun, because
"42 prefaces with 8 tokens" is a subset claim rather than a catalog total — and
"returns all 1145 traditions **with** their `recipe` strings" tripped that rule.

That suppression list is an open-world negative: it can only name the
disqualifiers someone has already been burned by, and its own history is three
widenings, each after an escape (quote decoration, line wraps, `recorded-music`).
Adding `with` would have been the fourth, and wrong — `with` really does mark a
subset elsewhere. What separates the two cases is not the qualifier but the
determiner: English marks totality up front, and a subset claim never carries
one. A leading `all` / `every` / `the full` now outranks a trailing qualifier,
which moves the completeness burden onto a closed set of determiners instead of
an open set of phrasings. It does not make the classifier complete; nothing over
free prose is.

### Added — `check_docs.js --fix`, so the counts stop being transcribed

The deeper cause is upstream of the gate: these numbers are a second copy of a
fact the catalog already holds, kept in sync by hand. `llms.txt` does not have
this problem — `build_discovery.js` interpolates `${tindex.count}` into it, so it
is structurally incapable of drifting. Two policies for one class of fact in one
repo, and the defect landed in the one that is not derived.

AGENTS.md cannot be generated the same way (it is served raw and is mostly prose),
but its numbers can stop being something anyone types. `npm run fix:docs`
rewrites every canonical count from the loader. Check and repair share one
classifier, so a repair can never touch a claim the check would not flag; the
source's own thousands-separator style is preserved; and `--fix` still exits 1
and still reports, so CI can never go green by rewriting the docs it audits.

### Added — a fault class for the phrasing that actually shipped

The existing count-drift class perturbs `"<n>-tradition"`, which no qualifier
rule touches — so it only ever proved the gate catches drift on the easy path,
and the gate stayed two-sided on paper while going green on the real defect. The
new class plants the suppressed shape (`all <n> traditions with …`) and is built
from the qualifier list itself rather than a literal `with`, so it keeps testing
the boundary if `QUALIFIERS` is edited.

### Fixed — a chain override on a multi-select stage deleted the section

`setEnvironment` validated chain **ids** but not chain **shape**. `fx` holds a
list; every other stage holds a single id. A bare string written into `fx` passed
validation and corrupted the card one edit later, because `clone()` spreads it:

```
seed tamil_filmi                     ->  chain.fx = ['plate_reverb']
set_environment fx:'fuzz_germanium'  ->  chain.fx = 'fuzz_germanium'
...any further edit, through clone   ->  ['f','u','z','z','_','g','e', ...]
render                               ->  resolves no character, so the WHOLE
                                         fx section disappears
```

The user lost the reverb they had *and* the fuzz they asked for, with no error —
verbatim the "does not fail, it DELETES" failure the comment above that loop
exists to prevent, and it had no coverage at all. Reachable straight through the
shipped connector schema, which typed `chain` as `z.record(z.string(),
z.string())` and so accepted a bare string at every stage.

Fixed in the SSOT (`scripts/_workspace_ops.js`), so the browser app and the
connector are both covered and cannot drift. A multi-select stage now lifts a
bare id into a one-element list rather than rejecting it — that is the shape
callers already send, so rejecting it would close working functionality. Arrays
validate every element, `null` clears, and the value is copied rather than
aliased. Eleven cases pin it, including the second edit that is what actually
reproduces the corruption; three of them fail against the previous code.

### Changed — connector 2.1.0: request and response shapes

All strictly additive. No accepted input is narrowed, no field removed.

- **`chain` publishes named stages.** `z.record` compiled to `propertyNames` +
  `additionalProperties`, both outside the shape a restricted function-calling
  client can represent — so the parameter that most needed describing was the one
  such a client could not read. The eight stages are now named properties derived
  from the catalog, not written down. `strictObject`, deliberately, at the cost of
  one `additionalProperties: false`: a plain `z.object` silently strips a typo'd
  stage, and a loud "Unknown chain stage" is worth one boolean.
- **Responses are no longer pretty-printed.** No tool declares an `outputSchema`
  and none returns `structuredContent`, so the block is opaque text whose only
  consumer is the model. The indent spent roughly a quarter of every response on
  leading spaces, competing with the recipe string the caller must reproduce
  verbatim.
- **Each card reports `changed`** — the parts, room, tuning and chain stages that
  differ from the card as seeded. The response returned the rendered recipe and
  the whole workspace, and neither answered "did my edit land?" cheaply: the
  recipe is capped and therefore lossy, the workspace is a 10KB blob with no
  baseline to diff against. Covers every field the seven edit actions can write,
  not parts alone. Absent on an untouched card, so a clean seed costs nothing.

### Added — the MCP surface is now gated

`scripts/check_connector_contract.js` asserts the tool surface, the annotations,
the published schema subset and edit visibility off **one live `listTools()` /
`callTool()` round-trip** through an in-memory client.

That detail decided the design. The SDK does not publish what a bare
`z.toJSONSchema()` produces — it converts with `{target:'draft-7'}` — so a gate
that compiles the schemas itself would gate a document the server never sends.
Reading the advertised output gave the real numbers: 31 out-of-subset findings,
of which only 4 are structural and `chain` was 2. The remaining two are empty
`workspace.cards.items` nodes that cannot be typed without either stripping
fields the engine needs or closing functionality, so they are enumerated
exemptions rather than pretended fixes.

Four promises join the registry (18 total, 0 orphans): `chain-stage-validated`,
`connector-tools-read-only`, `connector-schema-subset`, `connector-edit-visible`
— each with a doc marker, a `@covers` tag and a fault class. Fault injection is
27 gate-classes, 0 escapes.

**Rejected:** a content-addressed workspace handle store. It would make the
connector's own `readOnlyHint`/`idempotentHint` false, it reintroduces the
per-instance state `server_http.js` records as already tried and removed, and
decisively it is **ungatable** — `faults.js` and the `IMMUTABLE:` assertions
plant and assert in-process, so an adapter-side store sits outside their reach.
A gate that stays green because the violation moved out of its blast radius has
not preserved a promise; it has been blinded.


### Added — 281 traditions; catalog now 1,426

The first tradition import from the screened everynoise corpus. 296 candidates
authored by **23 agents across four concurrent workflows**, then cut to 281 on
merge.

Tradition records are far heavier than instruments — 19 fields across two
tables, including a 13-axis signature, a description, exemplars, a roster, and
a full room-and-chain specification. To keep the failure surface small the
agents were handed six generated vocabulary files (every legal room, tuning,
chain archetype, tree path and instrument id) rather than being asked to recall
them, and were told to omit the optional `parts` field, which is the field most
likely to produce unresolvable references.

**Fifteen records were dropped as duplicates of entries that already existed or
of each other**: `turkish_rock` against `anadolu_rock`, `brazilian_rock`
against `rock_nacional_brasileiro`, `intelligent_dance_music` against `idm`,
`rebel_blues` against `desert_blues`, `rap_francais` against `french_rap`,
`nigerian_pop` against `afrobeats`, `new_york_drill` against `brooklyn_drill`,
plus overlapping lo-fi, Mexican-regional and children's-music entries the
agents generated in parallel without seeing each other's work.

A further **27 pairs are ruled `distinct` with reasons on file** — `chicago
blues` against `electric blues` (one city scene versus the wider category),
`pop-punk` against `skate punk` (a 60 BPM gap and a different beat), `dangdut`
against `javanese dangdut` (koplo plays the kendang in double time), `milonga`
and `chacarera` against `folklore argentino` (members against their umbrella).

### Fixed — a malformed tree-path vocabulary

The generated `parent` path list doubled every prefix, because a tree node's
`id` is *already* the full dotted path and the generator concatenated it with
its parent's. Agents faithfully wrote `distortedRock.distortedRock.regional`.
The vocabulary was corrected mid-run, and the 243 affected paths plus 692
crossRefs were repaired deterministically by taking the longest valid suffix —
zero unrecoverable.

Also stripped **162 crossRefs that duplicated their own parent**, which
`audit.js` counts as an error rather than a warning.

### Fixed — the count-drift fault class had silently stopped working

`faults.js` plants a wrong tradition count in `package.json` and asserts that
`check_docs.js` catches it. The planted value was a hardcoded literal
(`1145-tradition` → `1144-tradition`), so the moment the catalog grew the
string-replace became a **no-op**: nothing was planted, the gate passed, and
fault injection reported an escape. It now derives the number from the file, so
the class cannot rot on the next catalog change.

Worth stating plainly: the gate did not fail because of a defect in the
catalog. It failed because a test fixture went stale — which is exactly what
fault injection exists to surface.

### Note — 137 recipe fixtures moved

Adding 281 traditions changed nearest-neighbour rankings across the similarity
graph, so 137 of 1,149 fixtures now name different neighbours (`indie folk`
becoming `ectofolk` in one list, for instance). The recipes themselves are
unchanged in structure; only the neighbour segment moved. Re-blessed.

### Added — the last 14 instruments; catalog now 1,406

Re-screening all 1,331 probe candidates against the merged catalog showed the
probe lists are exhausted: **836 present, 335 near-matches, 160 still reported
new** — but 134 of those 160 have their base name already in the catalog
(`nay egyptian` against `ney`, `dombra kazakh` against `dombyra`), leaving 26.
Twelve of the 26 are deliberate non-gaps already reasoned through — `bagpipe`
is covered by four specific pipes, `moog` and `hammond organ` are correctly
variants rather than instruments, `washboard` is `frottoir`, `jaw harp` is
`khomus` and `morsing`.

That left 14, now authored. Four of them fix an inconsistency introduced in
wave 3: `gender`, `saron`, `jegogan`, `kantilan`, `ugal`, `bonang` and `kenong`
were authored as separate gamelan instruments while `reyong`, `kempul`,
`kethuk` and `ceng-ceng` were left out for no principled reason — they fell
outside a bucket boundary. The other ten are `tololoche`, `archlute`, `regal`,
`prepared piano`, `chamberlin`, `schwyzerörgeli`, `arpa paraguaya`,
`arpa grande`, `kyl kiyak` and `t'rung`.

Zero records were rejected on merge — the first batch in four waves to validate
clean on the first pass.

**Exhausted means exhausted of the probe lists, not of the instrument
universe.** The three probes missed at 55%, 54% and 80%, so the universe is
much larger than what recall can enumerate. Sizing the remaining gap needs an
external instrument list.

### Known debt carried forward

The 335 near-match pairs from the final screen were never adjudicated. Most are
transliteration variants the catalog now absorbs, but some will be real
distinctions the similarity score blurred — the `violoncello piccolo` against
`violino piccolo` shape. A cleanup pass, not a blocker.

### Added — 229 more instruments, catalog now 1,392

Wave 3, run as two concurrent workflows of eight agents each. The probe moved
into the regions the first two waves had not touched — East and Southeast Asia,
the Turkic and Caucasian belt, historical European, and the deep South Asian
regional set — and the miss rate went **up**, not down: **466 candidates, 47
present, 133 near-matches, 286 new (80% miss)**. After removing 51 of the
probe's own qualifier artefacts, 235 genuine gaps.

Six were rejected on merge: two on short-label collisions with existing entries
(`qobyz`, `carnatic violin`) and four at the duplicate gate as the same
instrument entered twice — `dan_bau_vietnam` against `dan_bau`, `piwang_bhutan`
against `piwang_tibet`, `alghoza_punjabi` against `algoza`, and
`sitar_surbahar_pair`, which is a pairing rather than an instrument. Net
**+229**.

What landed: the Chinese literati and opera families (`zhongruan`, `liuqin`,
`konghou`, `xun`, `bawu`, `guanzi`, `yunluo`, `bianzhong`, `muyu`, `paigu`),
the full Javanese and Balinese gamelan component sets (`gender barung`,
`saron demung`, `jegogan`, `kantilan`, `ugal`, `selonding`), Thai, Khmer and
Burmese court ensembles (`ranat thum`, `khong wong yai`, `taphon`, `roneat`,
`kse diev`, `linkwin`), Japanese gagaku and narrative biwa (`komabue`,
`nohkan`, `wagon`, `chikuzen biwa`, `heike biwa`), Korean court (`ajaeng`,
`taepyeongso`, `pyeonjong`, `kkwaenggwari`), Turkic and Siberian
(`doshpuluur`, `chadagan`, `shoor`, `satar`, `kalun`, `ghijek`), Caucasian
(`panduri`, `chonguri`, `salamuri`, `chiboni`, `shichepshin`, `naghara`), and
European early music (`rauschpfeife`, `kortholt`, `zink`, `clavicytherium`,
`tangent piano`).

### The instrument tail does not thin, and that is the finding

| probe | catalog at the time | candidates | present | miss rate |
| --- | --- | --- | --- | --- |
| 1 | 871 | 401 | 97 | 55% |
| 2 | 1,056 | 238 | 44 | 54% |
| 3 | 1,163 | 466 | 47 | 80% |

Three passes, each against a catalog that had absorbed the previous one, and
the miss rate held or rose. These probes are sampling a much larger universe
rather than exhausting a finite list, so **the remaining gap cannot be sized by
probing** — it needs an external instrument list to supply a denominator, the
way everynoise did for the genres.

### Changed — re-froze the descriptor frequency table again

229 new instruments pushed token coverage to 97.07%, one-hundredth above the
97% floor with 496 tokens drifted. Re-froze rather than ship on the line:
**9,742 tokens, back to 100%**. Recipe snapshots and published artifacts
re-blessed in the same commit, as the freeze contract requires. This is now a
predictable cost of roughly every 250 catalog additions.

### Added — 107 more instruments, catalog now 1,163

Wave 2 of the instrument backfill. A second obscure 238-name probe returned
**44 present, 65 near-matches, 129 new**, of which 20 were the probe's own
qualifier artefact — **109 genuine gaps**, authored by eight parallel agents
and validated against the live catalog before insertion.

Two records were dropped at the gate as the same instrument entered twice
(`udu_igbo` against `udu`, `molo_hausa` against `molo`, which already carries a
Hausa variant). Net **+107**.

**The tail is not thinning.** Probe 1 missed at 55% against a 871-instrument
catalog; probe 2 missed at 54% against a 1,056-instrument catalog that had just
absorbed probe 1's additions. Two passes at a constant miss rate means these
probes are sampling a much larger universe rather than exhausting a finite
list, so the remaining gap cannot be sized by probing — it needs an external
instrument list, the way everynoise supplied a denominator for the genres.

`boula` and `boula_haitian` are ruled distinct: the Guadeloupean gwoka boula is
the steady low pulse under the marqueur, the Haitian Vodou boula the smallest
and highest of the three-drum battery. Same name across the Francophone
Caribbean, different drums; the Haitian record prints as `vodou boula` to keep
short labels unique.

### Changed — re-froze the descriptor frequency table

Adding 294 instruments across the two waves pushed token coverage to 95.61%,
under the 97% floor, because every new descriptor was unknown to the frozen
table and fell to df 999. `npm run freeze:df` re-counted from the live catalog
(**9,457 tokens, back to 100%**), which reorders descriptor output, so the
recipe snapshots and the published artifacts were re-blessed in this same
commit as the freeze requires.

### Added — 185 instruments, catalog now 1,056

The instrument catalog was not as complete as an earlier screen suggested. That
screen used a list of famous instrument names, which a catalog already carrying
83 fiddle-family entries was always going to answer well. A deliberately
obscure 401-name probe told a different story: **97 present, 79 near-matches,
225 new** — and after removing 32 that were an artefact of the probe's own
qualifiers (`tar arabic` against the catalog's `tār`), **193 genuine gaps**.

Those 193 are now authored. Eight parallel agents wrote ~25 records each, and
the merge was validated against the live catalog before insertion: id and short
label collisions, family/class agreement, and exactly one default per part
type. Eight records were dropped at the gate as duplicates of entries that
already existed or of each other — `bata_drum` against `batá`, `nay_egyptian`
and `ney_turkish` against `ney`, `dombra_kazakh` against `dombyra`, plus
`likembe`, `defi`, `cura_lute` and `dan_day_catru`. Net **+185**.

Where the gaps were: percussion (83), plucked (67), wind (48), bowed (20),
free reed (7). Bowed was thinnest precisely because the catalog was already
deepest there. The additions are concentrated in the regional tails — Indian
(`pulluvan veena`, `villadi vadyam`, `mizhavu`, `thimila`, `edakka`), Central
Asian (`chatkhan`, `zhetygen`, `sherter`, `adyrna`, `sybyzgy`), Iberian and
Italian (`viola amarantina`, `viola campanica`, `chitarra battente`,
`colascione`, `friscalettu`), West African (`gyil`, `atumpan`, `fontomfrom`,
`prempensua`, `bolon`) and Nordic keyed fiddles (`moraharpa`,
`silverbasharpa`, `kontrabasharpa`).

`torban` and `tiorba` are ruled distinct: both are large plucked lutes, so the
gate pairs them, but the Ukrainian torban is a Cossack court bass lute with
off-fingerboard trebles and the tiorba is the Italian continuo theorbo.

### Added — screened external genre corpus

Two external genre lists (musicgenreslist.com, curated; everynoise.com,
algorithmic) are now committed as screened candidate corpora in
`scripts/_candidates_traditions.txt` (1,328 entries) and
`scripts/_candidates_instruments.txt` (238), each re-screenable with
`check_duplicates.js --candidates`.

Neither list was written to seed a recording-recipe catalog, so the raw paste
carries a large amount that is not a tradition. Removed before committing, with
the classes recorded in the file header: bare country and region names; slash
joined pairs, split into both halves so neither is lost; artist and band names
presented as genres; everynoise facet modifiers (`deep X`, `classic X`,
`viral X`); non-music utility tags (`sleep`, `asmr`, `432hz`, `karaoke`); and
the largest class by far, place-scene tags (`atlanta indie`, `leeds indie`) —
kept only where the place names a genuinely distinct practice, as in
`delta blues`, `detroit techno`, `bakersfield sound`, `madchester`.

Bare instrument names were routed to the instrument corpus rather than
discarded, since finding missing instruments was the original reason for
pulling the lists.

### Result — the instrument catalog is close to complete

Screening 238 instrument names: **182 already present, 27 near-matches, 29 new**
— and most of the 29 are not gaps. `bagpipe` is covered by four specific pipes
(highland, gaita galega, gajda, Northumbrian smallpipes); `washboard` is
`frottoir`; `jaw harp` is `khomus` and `morsing`. `moog` and `hammond` are
correctly modelled as *variants* (`moog_ladder`, `tonewheel_hammond_b3`) rather
than instruments, and the gamelan components (`reyong`, `gambang`, `kempul`,
`kethuk`) are parts of the gamelan ensemble entries. The genuine absences are a
short list: `tololoche`, `laud`, `archlute`, `regal`, `prepared piano`,
`chamberlin`, `arpa grande`, `cuatro puertorriqueño`, `tidinit`, `ardin`.

### Result — traditions: 283 present, 402 already covered, 736 new

The 370 middle tier is the finding that justifies having built the duplicate
gate first: those candidates read as new to a plain string match but are
already in the catalog under a qualified name — `2-Tone` is `2-Tone ska
revival`, `Fuji Music` is `Fújì`, `Close Harmony` is `Croatian klapa Dalmatian
close-harmony`, `Conjunto` is `Texas conjunto`, `French House` is `French touch
/ filter house`. Importing the raw list would have created several hundred
duplicates.

A first filtering pass collapsed regional variants far too aggressively, on
the reasoning that a place in the name meant an audience rather than a
practice. That was wrong, and the catalog itself was the counter-evidence: it
already carried **UK drill, Chicago drill and Brooklyn drill as three separate
traditions**, alongside five salsa variants, five cumbia variants, and Phonk
against Drift phonk. Those differ in tempo, drum programming, roster and vocal
cadence — different recipes, not different listeners.

The corrected test is *does the recipe change*, not *is there a place in the
name*. A second pass restored ~330 regional variants, of which 150 were new:
the Brazilian funk family (`funk ostentação`, `funk mandelão`, `funk 150 bpm`,
`brega funk`, `piseiro`, `arrochadeira`), the regional Mexican family
(`duranguense`, `sierreño`, `tecnobanda`, `tamborazo`, `huapango`, `tierra
caliente`), Caribbean and Antillean styles (`gwoka`, `shatta`, `raboday`,
`kompa gouyad`, `dennery segment`, `trinibad`, `kaseko`), southern African
house (`bolobedu house`, `sgija`, `zim urban groove`), and the regional blues
lineages (`Texas`, `Memphis`, `Louisiana`, `Hill Country`, `Detroit`,
`St. Louis`, `West Coast`).

No catalog entries are added by this change — the corpus and its screen are
the input to authoring, which follows in reviewable batches.
### Removed — the REST/OpenAPI adapter and the plugin-directory material

The adapter existed to serve one goal: hand an ordinary chat model a URL and have
it drive the editable engine with no client, no config and no install. Every
operation was one GET, so fetching the URL *was* using it.

**That goal is not reachable, and we measured it rather than guessed.** A
four-arm test through ChatGPT — signed in, incognito, one arm per hypothesis —
came back negative on all four, including the arm where the exact address was
pasted into the prompt. The failure is not our URL, our hostname, our schema or
our indexing: ChatGPT's ordinary-chat web tool **searches** an index, it does not
**fetch** an arbitrary address on request. A GET-shaped API is therefore
unreachable from the surface it was built for, no matter how well-formed it is.
Server-side execution (a GPT Action, a plugin listing) is a different product
with a different setup cost, and is not what this repo is for.

So the adapter is dead weight, and dead weight in a repo is worse than absent
code — it invites the next reader to maintain a path that leads nowhere. Deleted:

- `mcp/rest.js` (827 lines) — the adapter itself, plus the `/robots.txt`,
  `/sitemap.xml` and `noindex` scoping it carried for the crawlability push.
- `mcp/openapi.js` (283) — the 3.1 and 3.0.3 generators.
- `scripts/check_rest_parity.js` (609) — the 86-assertion parity gate.
- `docs/openai-plugin-submission.md` (550).
- The `adapter-parity` promise, its `AGENTS.md` marker, its two fault classes,
  its CI step and its two npm scripts. `check_promises.js` still reports a
  bijection: 14 promises, 0 orphans.

The bare origin now answers `/` with a four-line pointer at `/mcp` instead of
express's default 404 page.

**What deliberately stayed.** `mcp/schemas.js` is the connector's own validation
contract (`mcp/tools.js` imports `TOOL_SCHEMAS` from it) and only ever lived
apart from `tools.js` so a caller could validate without standing up an MCP
server — that reason survives the adapter. The inbound request log stays: it
records MCP calls too, and it is the only way to check a claim that something
reached us against the server's own record. The static Pages JSON, `llms.txt`,
`sitemap.xml` and `robots.txt` predate the REST push and remain the read-only
mirror; `llms.txt`, `index.html` and `AGENTS.md` now lead with the MCP connector
rather than the HTTP grammar, since the connector is the only editable surface
left. `docs/connector-directory-submission.md` stays — that is Anthropic's
directory, for the path we are keeping.

### Changed — merged the duplicate Tibetan long horn

`tibetan_dungchen` and `dung_chen` were one instrument entered twice. `dung_chen`
survives; `tibetan_dungchen` is deleted and its two tradition references
(`vajrayana_broader`, `tibetan_yang_chant`) are repointed. `tibetan_yang_chant`
had listed *both* records, so it now names the horn once instead of twice.

The deleted record carried the richer decomposition, so its parts were carried
onto the survivor rather than discarded: `dung_chen` gains a **Length** part
type (extended ceremonial 3-4m telescoping), a **silver-ornamented sections**
body variant, and **Kagyu** and **Nyingma** monastic variants alongside the
existing Gelug one. Nothing was lost in the merge — the surviving record is
strictly richer than either input.

Catalog is now **871 instruments**; counts updated across the docs,
`package.json`, `server.json` and `index.html`.

### Changed — merged 22 duplicate traditions, catalog is now 1,145

The duplicate gate's review backlog is cleared. All 97 flagged pairs were
adjudicated with a written reason in `scripts/_duplicate_rulings.json`, and the
22 confirmed duplicate traditions have been merged by deleting the redundant
record and repointing every reference to the survivor.

Each pair was one genre entered twice: `new_wave`, `black_metal`, `post_punk`,
`cloud_rap`, `post_metal`, `microhouse`, `dream_pop`, `sophisti_pop`,
`bedroom_pop`, `chillwave`, `freak_folk`, `drone_metal`, `broken_beat`,
`synthpop`, `amapiano`, `kwaito`, `dub_techno`, `big_band`, `minimalist`,
`synthwave`, `jongo`, and Sardinian cantu a tenore.

The survivor is the correctly-parented record. Fourteen of the deleted twins
also sat in the wrong branch of the tree — `black_metal_norwegian` under
`metal.death`, `post_metal_2000s` under `metal.sludge`, `drone_metal_sustained`
under `metal.doom`, `outrun_synthwave` under `ambient` — so the merge fixes
placement as well as redundancy.

Repointed: `05_traditions.js`, `06_extras.js`, `_tradition_signatures.js`,
the per-tradition descriptor map in `src/app.js`, the expected-parent
assertions in `scripts/audit.js`, and 24 regression fixtures. Two blend
fixtures (`champeta_cartagenera`, `desert_rock_palm`) changed output because
they had been blending both halves of a merged pair — a tradition cannot blend
with itself, so the recipe is now built from one contribution instead of two.

### Fixed — the tradition count is no longer hardcoded

Capability eval S19 asserted a literal `1167`. It now derives the expected
count from `TRADITIONS.length`, so the published artifact is checked against
the catalog rather than against a number that rots on every merge. Catalog
counts in `README.md`, `index.html`, `SKILL.md`, `AGENTS.md`, `package.json`,
`server.json` and the connector docs are updated to 1,145, along with the
count-drift fault class in `scripts/faults.js`.

### Not merged — the four "umbrella" pairs

`trap`, `dubstep`, `kpop` and `afrobeats` were flagged against their specific
twins and looked like the same duplication. They are not. Each is one of 22
records carrying an explicit `umbrella: true` flag — a deliberate layer of
household genre names (Pop, Rock, Jazz, Blues, Classical, Hip-hop, …) that act
as broad entry points and are excluded from similarity scoring and search bias
in `scripts/score.js` and `scripts/search.js`. Overlapping exemplars with a
specific twin is what an umbrella is *for*. All four are now ruled `distinct`.

### Added — a near-duplicate gate for catalog entities

`validate.js` catches id collisions. Nothing caught the two failures that
actually matter at this size: **one real thing entered twice under different
ids**, and **two different things whose display labels are indistinguishable**.
Both were already in the catalog, undetected.

`scripts/check_duplicates.js` (`npm run check:dupes`, wired into `npm test` and
`scripts/build.js`) scans all 3,156 entities — instruments, traditions, rooms,
tunings, prefaces — in two tiers, because the available signals have very
different precision.

- **BLOCK — identity collision.** Two entities whose label is the same string
  once case, accents and punctuation are removed. Every hit is a defect of one
  kind or the other, so this fails the build. Proven by injecting a collision:
  the gate exits 1 and names the pair.
- **REVIEW — advisory, never auto-fatal** (`--strict` opts in). Three signals:
  shared exemplar *artists* between traditions (strong — two entries citing the
  same three artists are usually one genre twice); names that agree once the
  qualifier is stripped (`Amapiano` / `Amapiano (South African 2010s)`); and
  instrument name similarity within one family and class (weak, and labelled as
  such — organology is full of near-homographs that are genuinely different
  instruments).

**What it found on the first run:** 2 blocking-tier defects and 97 review pairs,
including `Afrobeats (Naija)` / `Afrobeats`, `Synthpop` / `Synthpop classic`,
`New wave` / `New wave (late 70s-early 80s)`, and `Black metal` / `Black metal
(Norwegian second wave)`.

- **`tibetan_dungchen` and `dung_chen` are one Tibetan long horn entered twice**
  — same family and class, axes agreeing, one referenced by no tradition at all.
- **`tar_persian` and `tar_azerbaijani` both print as "tar".** Genuinely
  different instruments, so not a data duplicate, but it breaks the
  catalog-wide unique-short-label invariant.

Both are recorded in `scripts/_duplicate_rulings.json` rather than resolved
here: one needs a merge decision about which record survives, the other a label
rename that churns the rendered recipe for three traditions. Rulings keep known
debt visible without failing the build, while any *new* collision blocks. A pair
ruled `distinct` is dropped from the report for good.

**Candidate screening**, the mode that matters for importing genres from an
external list: `--candidates <file> --kind=tradition` reports, for every
proposed name, whether the catalog already has it. This required matching on the
**head form** — 545 of 1,167 tradition names carry a qualifier (`Trap
(southern)`), while an imported list gives the bare name. Without it the scorer
was defeated by the catalog's own naming convention and reported `Zeuhl`,
`Tuareg desert blues` and `Merengue típico` as new when all three already exist
— the one failure direction that actively creates duplicates.

Deliberately *not* normalised away in the identity check: plural `s` and
stopwords. `afrobeat` and `afrobeats` are a 1970s Fela Kuti genre and a 2010s
Nigerian pop genre; any normaliser aggressive enough to merge them is wrong.

The gate is registered as promise `no-duplicate-entities` (SKILL.md invariant
I7 + `scripts/_promises.js`), so the three-way bijection CI enforces between doc
marker, registry row and gate tag holds — and it carries a fault class in
`scripts/faults.js`, because a promise-bound gate that has never been watched
to fail is not yet proven two-sided. Injecting a second room under an existing
room's name makes it exit 1 and name the pair: 27 gate-classes, 0 escapes.

### Fixed — a doc reference to a `.json` file read as a missing script

`check_docs.js` matched script references with `/scripts\/([a-z_0-9]+\.js)/`,
which also matches the first part of `scripts/_duplicate_rulings.json` and then
reports `_duplicate_rulings.js` as a file that does not exist. Any doc
referencing a `.json` under `scripts/` would have failed the same way. The
pattern now requires a boundary after `.js`.
### Fixed — no request was ever logged, so every external test was unfalsifiable

The team has run several "can an assistant actually reach this server?" tests and
read the model's own account of what happened as the result. That is not evidence.
`mcp/server_http.js` read `req.headers` zero times and `mcp/rest.js` read them
twice, both times only to build `self` links — nothing anywhere recorded that a
request had arrived, what asked for it, or what it got back.

- **Why prose is worse than no evidence.** Google documents that Gemini can report
  having fetched a URL it did not fetch. A model's narration of its own tool use is
  a claim, not a log line, and a failed test therefore had at least two
  indistinguishable explanations: the fetch never happened, or it happened and the
  answer was refused, empty or unusable. One failed test got three successive
  diagnoses on that basis — each plausible, each different, each acted on, none of
  them derived from a single observation made on our side of the wire. Both
  indexability defects below were found by reading the code, not by any of those
  tests, which is the whole point.
- **The fix.** One JSON line per request on stdout — Render captures stdout as the
  service log, so a question about crawler traffic becomes `grep '"ev":"http"' | jq`
  rather than a re-reading of somebody's session transcript. Fixed field order:
  `ev, t, method, url, status, ms, ua, referer, xff, aborted`. Absent headers log as
  `null` rather than being dropped, so "no user-agent" is a fact on the line instead
  of a shorter line.
- **Mount position is load-bearing.** It is the first middleware, above
  `express.json()` and above the CORS block that short-circuits OPTIONS with a 204,
  so a preflight and a body rejected by the JSON parser before any route runs both
  still appear. Mounted anywhere lower, the two request classes most likely to
  explain a silent client failure would be the two that leave no trace.
- **No bodies.** The endpoint is public and unauthenticated, so anything logged is
  volume we did not choose and content we did not vet. REST callers already put the
  entire call in the URL, which is logged; MCP arguments live in the body, which is
  not. Header values are capped at 300 characters; the URL is not, because Node
  already caps the request head at 16 KB and truncating a query string would defeat
  the reason for logging it. Emission is wrapped in try/catch — a log line is never
  worth a request — and duration comes from `process.hrtime.bigint()`, so a clock
  step cannot produce a negative.
- **`aborted` is derived from whether `finish` fired, not from
  `res.writableFinished`.** The first version used `writableFinished` and was
  measured, not assumed: it is still true after the peer has vanished, because a
  response written into a dead socket completes from the writer's side. That is a
  field that reads `"aborted":false` on every line including the aborted ones — a
  check that cannot fail. The reasoning is recorded at `mcp/server_http.js:107`.
- Observed against a real server on a random port: `GET /health` 200,
  `GET /v1/catalog?q=oud&limit=2` 200 carrying
  `"ua":"OAI-SearchBot/1.0; +https://openai.com/searchbot"`, and
  `GET /definitely-not-a-route` 404, one line each. `[mcp] <method>` still goes to
  stderr, unchanged.

### Fixed — we told every crawler to ignore the page we tell models to read

`mcp/rest.js` set `X-Robots-Tag: noindex` inside the shared `send()` wrapper: one
line, every REST response. The teaching index at `/`, both OpenAPI documents, every
catalog page and every unedited seed recipe carried it. llms.txt, SKILL.md,
AGENTS.md and index.html all point agents at that host.

- **Why this is worse than a missed search hit.** OpenAI runs an unverified-link
  gate: before an assistant auto-loads a URL it checks whether that exact address
  has been seen by an independent public web index, and an address with no match is
  refused or warned about (openai.com/index/ai-agent-link-safety/). Public
  indexability is not a marketing concern here, it is the precondition for a model
  being permitted to follow the links we hand it. We were pointing models at a host
  we had asked the world not to look at.
- **The header is scoped, not deleted.** The edit surface genuinely must not be
  indexed. State-is-the-URL means
  `?traditions=country&edit=set_preface;card=voice;preface=worn` is a transcription
  of something a person said they wanted, sitting in an address; making every
  refinement shareable must not make it public. So a new `carriesEdits(req)` decides
  per request, and it cannot be decided per route — a bare seed and a fully edited
  recipe are the same route and differ only by whether the caller attached edits.
- The request BODY is checked as well as the query, because a `POST /v1/recipe`
  answer carries a `self` link that spells the edits back out as a URL. Presence is
  tested, not truthiness: `?edit=` with an empty value is a malformed edit, and its
  400 echoes the caller's own string back. `Object.prototype.hasOwnProperty.call`,
  because Express 5's default query parser hands back a null-prototype object on
  which `q.hasOwnProperty` is not a function.

### Added — robots.txt and sitemap.xml on the host that does the editing

The Render instance served neither. The repo-root `sitemap.xml` is about GitHub
Pages, a different origin, and the string `onrender` appears in it zero times — so
the half of the product that actually edits recipes was declared to no index
anywhere, while the half that is read-only was declared 2,045 times.

- **`/robots.txt`** (`text/plain; charset=utf-8`), built per request so the
  `Sitemap:` line names the origin answering it. A group for `OAI-SearchBot` and a
  group for `*`, each carrying every rule: robots.txt groups are NOT additive, a
  crawler obeys only the most specific group matching its name, so the specific
  group has to repeat the rules rather than inherit them. It exists at all because
  OpenAI states content is not discoverable in ChatGPT if that crawler is blocked.
- **Disallowed by PARAMETER, not by path**, for the same reason the header is: there
  is no path prefix that separates a seed from an edited recipe. Six rules,
  `?`/`&`-anchored, and the anchor is load-bearing rather than decorative —
  `type=` ends in the literal substring `e=`, so an unanchored `Disallow: /*e=`
  would disallow `/v1/catalog?type=tradition` and with it the entire catalog.
- **`/sitemap.xml`** (`application/xml`), 1,179 `<loc>` entries, no duplicates, no
  `<lastmod>`. Built from the engine's in-memory tables rather than from disk, with
  origins from the same forwarded-host logic every `self` link uses, so a sitemap
  entry is byte-identical to the canonical URL the endpoint itself reports and a
  crawler and a caller cannot end up with two spellings of one recipe. The tradition
  list is pinned to `limit: E.counts.traditions`, because `listTraditions` pages at
  50 by default and a sitemap holding 50 of 1,167 traditions is indistinguishable
  from a complete one. The enumerable catalog types come from the route's own
  `OPTION_KINDS`, so a kind the route learns to serve cannot go missing here.
- **New gate section: THE CRAWLABLE SURFACE** in `scripts/check_rest_parity.js`,
  47 → 86 assertions. It is the only part of that file that opens a socket, because
  every claim in it is about a response header or a content type and neither is
  observable from a handler's return value: `mountRest` is what is under test, not
  `handleRecipe`. Run here: 86 passed, 0 failed.
  - 10 teaching URLs must carry no `X-Robots-Tag` and 4 edit URLs must carry it,
    including edits arriving in a POST body — with a seed POST as the control, so
    "POST is noindexed" cannot satisfy the check.
  - robots.txt is parsed and EXECUTED, not string-matched: a longest-match matcher
    runs allowed and disallowed URLs against both groups, and
    `/v1/catalog?type=tradition` is deliberately in the allowed set. "Contains the
    string OAI-SearchBot" is satisfied by a comment.
  - The sitemap is parsed with a real XML parser (a regex hunting for `<loc>` sails
    past an unescaped `&`; a parser refuses), the tradition floor is
    `E.counts.traditions` and never a typed number, and no `<loc>` may be Disallowed
    by the robots.txt just parsed. One request goes in with `Host: a&b<c".example`,
    without which "the sitemap is well-formed XML" is a check that cannot fail for
    the reason it was written — the catalog half of every URL is provably clean, so
    the request origin is the only hostile input it has.

### Fixed — a comment promised a teaching 404 that did not exist

The comment above `PATH_ALIASES` said any unknown path "gets the endpoint table and
a link to the index in the body of a 404". Nothing did that. The only fallback in
the file was the alias loop, scoped to the nine MCP tool names, so `/v1/recipes` —
one plausible plural — fell through to Express's bare HTML 404 and a model got back
no grammar at all, from the one server whose entire design premise is that it
teaches its own grammar on any hop.

- The catch-all now exists, which is what makes the sentence true. `/nonsense` and
  `/v1/recipes` are gated: a 404 carrying the endpoint table plus a runnable next
  hop, and the table is compared against the INDEX document's own rather than
  against a list retyped in the test, because two copies of a table drift the first
  time a query parameter is added to one of them.
- It stays a 404 rather than serving the index at 200. A host that answers 200 on
  every path is a soft-404: it tells a crawler that the 1,179 URLs in sitemap.xml
  and every typo anyone ever makes are equally real pages, and it tells a caller
  that its guess was a valid endpoint — the same class of quiet lie as substituting
  an id nobody asked for.
- It is registered from a `process.nextTick` callback, because a catch-all has to be
  last in the WHOLE app's stack and `mountRest` is not the last thing that runs:
  `server_http.js` calls it partway down and then registers
  `/.well-known/mcp.json` and the `/mcp` transport underneath. An `app.use()`
  appended synchronously inside `mountRest` would match those paths first and answer
  the connector's `initialize` POST with a 404 teaching document. The connector —
  the reason this server exists — would go dark, and silently, because a 404 with a
  helpful JSON body looks like a working endpoint in a log.

### Added — llms.txt is finally in the Pages sitemap, and leads with the engine

`sitemap.xml` 2045 → 2048 `<loc>` entries. The file every agent-facing document
names as the front door was not in the crawl manifest that declares this site, which
is the same defect class as the Render host declaring nothing: an address a public
index has never seen is the address the unverified-link gate refuses.

- Three root entry points added ahead of the per-record bulk: `/llms.txt`,
  `/SKILL.md`, `/server.json`. The two beyond the mandated one are the same defect —
  llms.txt and AGENTS.md both call SKILL.md "the complete contract" without ever
  giving a fetchable address, and README calls `server.json` part of the discovery
  surface.
- Deliberately still absent, with the reasoning written into `build_discovery.js` so
  nobody re-adds them as "missing": `index.html`, already served AT `${BASE}/`, and
  listing both gives one document two URLs; `codex.html`, the 5 MB GUI that llms.txt
  explicitly tells agents not to fetch — declaring it in the machine-readable crawl
  manifest would contradict that in the one place a machine looks; `api/browse.json`,
  the 2.4 MB lazy-app boot payload, listed in `api/index.json` for the app rather
  than for anyone to open cold. Cross-origin Render URLs are dropped by definition,
  which is why llms.txt is the bridge between the two origins.
- **New two-sided gate.** Entry-point URLs and an existence check now derive from
  one `ENTRY_POINTS` array, and the build refuses to declare a URL with no file
  behind it. A sitemap entry that 404s is worse than no entry — it is exactly the
  address no index can confirm — and it was invisible before, because nothing in
  that script has ever opened the documents it advertises. Exercised both ways in a
  fault-injected copy of the tree: the control builds 2,048 locs and exits 0;
  removing each backing file individually exits 1, names the URL and the missing
  path, and writes no sitemap at all.
- **llms.txt did not lead with the HTTP engine.** The static-JSON mirror was the
  first section and the engine section compensated by shouting "READ THIS SECTION
  FIRST", while both sections said "start here". Fixed by ordering rather than by
  volume: the live editable engine is now the first H2 and the only section that
  says START HERE, and the static section is retitled "Read-only mirror (static JSON
  — bulk reads, no editing)". A new Catalog section also gives every entry point as
  a real markdown link, since every URL in the file had previously appeared only as
  bare text inside prose bullets.

### Known — what the external-model tests actually showed, recorded for the first time

Before this entry, this changelog mentioned ChatGPT, OpenAI and Gemini exactly zero
times, across every test round the project has run against them. That is precisely
why one failed test could collect three different confident explanations: there was
no written record to contradict the newest guess.

- **One round has been run, and it is invalid.** It was run SIGNED OUT, which is not
  the surface the product is meant for, so nothing in it constrains what a signed-in
  session does. What was observed: ChatGPT declined, and declined honestly — it said
  it had not retrieved the page. Gemini Flash-Lite instead returned a "recipe" in a
  format this engine does not emit, which is a fabrication with no fetch behind it,
  and is exactly the failure mode Google documents.
- **The retest is blocked on the logging that shipped above, and should not be run
  before it is deployed.** Re-running signed in without a server-side record would
  produce the same class of evidence the first round produced — the model's prose —
  and would earn a fourth explanation rather than an answer. With the log in place
  the question becomes trivial: either a line exists with that user-agent at that
  minute, or the fetch did not happen.
- **The directory-submission requirements have NOT been read from primary source.**
  Every `*.openai.com` host is blocked by this sandbox's egress policy at the proxy
  (CONNECT tunnel 403), so what we currently believe about plugin submission and
  about whether an authless MCP server can be listed is search-index-derived text
  attributed to those pages, not pages anyone here has opened. It is a strong signal
  and it is not documentation. Do not plan a submission against it without reading
  the pages from an unblocked network first.

### Added — family glyphs on the instrument picker's headings

The instrument emoji were already assigned and already drawn on card thumbnails,
the detail header and the part rows; the picker — the one screen whose whole job
is *finding* an instrument — showed none of them.

- Each of the 11 family headings now carries a glyph, from a new `_family_header`
  map in `scripts/_instrument_emoji_map.json` emitted as `FAMILY_HEADER_EMOJI`.
- It is a separate map from `_family_fallback` on purpose. The fallbacks are
  per-instrument card art, where acoustic, electric and plucked-traditional all
  resolving to the guitar is correct; on three adjacent headings it is three
  identical pictures. The heading map is mutually distinct — the generator fails
  the build if it ever isn't — so electric-stringed takes the plug and
  plucked-traditional the banjo.
- The find-similar view also gained a per-row glyph. It is the one instrument
  list that is *not* grouped by family, so the glyph carries information there.

**Not done: a glyph on every picker row.** The registry resolves 872 instruments
to 16 distinct glyphs, and the picker is already grouped by family, so within a
block the glyph is constant — 1 distinct glyph across all 162 bowed instruments,
1 across 29 acoustic strings, 1 across 41 ensembles. A per-row glyph there
repeats the heading up to 162 times and tells the eye nothing. Worth doing only
after the instrument vocabulary is widened the way the room and preface ones
were; that is a data task, not a UI one.

### Fixed — re-running build_emoji.js corrupted the asset manifest

The script strips its previously emitted block before re-emitting, but the strip
pattern still looked for a heading (`EMOJI_REGISTRY`) that the script had stopped
writing (`EMOJI registries`). The strip silently no-opped and the whole block was
**appended** instead of replaced — a second `const EMOJI_SVGS` in the same file,
which is a hard syntax error in the browser build. It matches both headings now,
and asserts the strip actually removed the old block rather than trusting it.

### Added — 92 prefaces closing systematic gaps in the lexicon

The lexicon had 649 entries and whole families missing from it. It carried
`optimistic` with no `pessimistic`, `lustful` with no `virtuous`, `frantic` with
no `composed`, and nothing at all for the variety-stage register — no
`vaudevillian`, `cabaret`, `burlesque` or `music-hall`. A word a user types and
the app cannot match is a dead end, so the gaps were worth closing as families
rather than one word at a time.

Now 741. The eleven families added: seduction and flirtation, pessimism and
resignation, reluctance and hesitation, the theatrical register, carnal and
coarse, virtue and piety, mania and hysteria, composure and poise, complexity,
simplicity, and a run of common temperament words (`plaintive`, `jaunty`,
`brash`, `sullen`, `smug`, `aloof`, `reckless`, `maudlin`).

- Every token was drawn from the vocabulary existing prefaces already use, so
  the new entries sit in the same space rather than beside it. All ~740 token
  choices resolve against the production descriptor universe on the first pass —
  `check_prefaces.js` reports 741 prefaces, 6662 tokens, 0 issues.
- Each new word also carries a navigation glyph, which is not optional: the
  coverage gate added with the glyph vocabulary failed the build until all 92
  had one. That is the gate doing its job on the first change after it landed.
  Preface glyph count rises 421 → 519 distinct.
- 20 entries needed a `PREFACE_CAT_OVERRIDE`. The keyword rules put them in the
  wrong neighbourhood for legible reasons — `congregation-loud` reads as Sacred,
  so `bawdy` and `vulgar` filed under devotional; `clownish` scored Grief off its
  slide tokens; the minimal/beat-free simplicity words drifted into Ambient.
- Deliberately not added: `minstrel`. The word names a specific racist
  performance tradition, and nothing about the app needs it as an aesthetic a
  user applies to a recording.
- `composed` shares 🧘 with `calm`. Every distinct candidate was either taken or
  a weak literal; sharing the glyph of a true synonym is the documented
  exception, and it is the honest answer for two words this close.
### Fixed — a superseded build could overwrite the live site

The publish workflow had no gate on it, and it shipped a stale artifact to
production twice on consecutive merge pairs without anything going red.

- **What was happening.** `sync-pages.yml` checks out the exact commit CI
  validated, builds `codex.html` from it, then does `git checkout -B main
  origin/main` and copies that build onto whatever main is at push time. Those
  are two different trees the moment main advances in between. Publishes are
  serialized but **not ordered** (`concurrency: cancel-in-progress: false`), so
  when two PRs merge minutes apart the older run can land last and overwrite the
  live artifact with a build made before the newer merge existed. It did: once
  dropping PR #106's CSS, then again dropping an **823 KB** `09_nav_glyphs.js`
  data block, leaving the live app without its navigation glyph assets.
- **Why nobody caught it.** The auto-publish commit message was
  `"...from $(git rev-parse --short HEAD)"`, evaluated *after* the branch switch —
  so it always named main's tip and could never reveal that the artifact came
  from somewhere older. Every stale publish announced itself with the right sha.
- **The fix.** `scripts/publish_guard.sh` stands the job down when main carries
  source the artifact was not built from. It compares **source**, not shas, and
  that distinction is the whole design: main's tip is almost always an
  auto-publish commit, which by construction rewrites only the generated outputs
  and never reverts source, so a sha comparison would refuse every legitimate
  publish while a source comparison sees straight through it. Generated outputs
  (`codex.html`, `llms.txt`, `sitemap.xml`, `robots.txt`, `api/`) are excluded
  from the diff — they are what is about to be overwritten. `index.html` and
  `AGENTS.md` are deliberately *not* excluded: sync-pages copies both through
  verbatim from the built ref, so they are inputs.
- **Standing down is a no-op, not a failure.** Exit 10 means the newer commit has
  its own CI run and that run publishes it. The final `git push` stays a plain
  push, never a force: if main advances in the seconds after the guard runs, the
  push is no longer a fast-forward and git refuses it. The guard closes the wide
  window; non-fast-forward closes the narrow one.
- **New gate: `npm run check:publish`** (`scripts/check_publish_guard.js`) builds
  throwaway git repositories and replays the sequence — nothing moved, a newer
  merge, an auto-publish commit on top, a newer merge hidden *under* an
  auto-publish commit, a landing-page edit, and a missing or bogus `BUILT_SHA`.
  Verified two-sided in both directions: reverting the guard to always-publish
  fails 3 cases, and implementing it the obvious way — comparing shas — fails the
  auto-publish case, which is to say the naive fix would have silently blocked
  every real publish.

### Added — a navigation glyph vocabulary for rooms and prefaces

The tradition tree is fast to scan because every row carries a pair of
pictographs: a function glyph inherited from the root, and a second glyph for
the branch. Nothing else in the app had that. The room picker was 256 rows of
prose under seven text headings; the preface browser, 649 words under sixteen.
Both are now on the same two-axis system.

- **`ROOM_CLUSTER_GLYPH` / `ROOM_GLYPH`** — 7 cluster glyphs, one per room across
  all 256, 173 distinct glyphs in total.
- **`PREFACE_CAT_GLYPH` / `PREFACE_GLYPH`** — 16 category glyphs, one per preface
  across all 649, 428 distinct glyphs in total.
- Curated against the whole Twemoji set (3,720 glyphs) rather than the 16 the
  instrument registry reuses. A vocabulary that repeats is wallpaper: it costs
  page weight and returns no navigational information.
- Where a row sits under its own cluster heading it shows axis 2 alone — the
  heading already supplies axis 1. Loose chips (recently-used prefaces, the
  suggestion fan) and the composer's environment row carry the full pair,
  because nothing above them supplies the first axis.
- New `references/09_nav_glyphs.js`, generated by `scripts/build_nav_glyphs.js`
  from `scripts/_nav_glyph_map.json`. It got its own file rather than becoming a
  fourth writer of `08_asset_manifest.js`, whose three existing writers already
  carry a documented ordering footgun.
- The generator fails on an unassigned row, on an assignment to an id that has
  left the catalog, and on a row that would draw the same picture twice. The
  duplicate case is not hypothetical: it caught 25 of them. It lands on the
  archetypal member of a cluster (the cathedral in "large indoor", the taiga in
  "outdoor") and on the archetypal word of a category (`comforting` under
  TENDERNESS, `cutting` under BRIGHT & CUTTING) precisely because the same
  glyph is the obvious pick for both axes. Axis-1 glyphs are now reserved: a
  cluster or category glyph is never also a row glyph.
- **Cost: `codex.html` grows 4,369,051 → 5,191,886 bytes (+823 KB, +19%)**, all
  of it glyph artwork, embedded because both surfaces are modals that must open
  instantly. 92 of the 503 glyphs are also inlined in the tradition table in
  `src/app.js`; merging the two stores would return roughly 150 KB and is the
  obvious next move if the weight matters more than the isolation.

### Fixed — the skin convention is enforced instead of remembered

`✊` (protest song and topical song) and `🫠` shipped stock Twemoji yellow next to
`🤠`, `🥹` and `😴`, which had been recoloured to the codex green by hand. The
convention was real, undocumented, and applied by eye, so it drifted.

- Both glyphs recoloured. The mapping was derived from the glyphs that already
  followed the convention rather than invented: `#FFDC5D`/`#FFCC4D` → `#77bf57`,
  `#EF9645`/`#FFAC33` → `#6ab948`.
- `scripts/_glyph_skin.js` owns the convention; `build_nav_glyphs.js` applies it
  at build time, so new artwork cannot arrive yellow.
- `scripts/check_glyph_skin.js` enforces it, wired into `npm test` and
  `scripts/build.js`. Run against the pre-fix tree it flags exactly `270a` and
  `1fae0` — the two real defects — and nothing else.
- One documented exception: 🪷 LOTUS paints its flower centre with the skin
  colour. It is the only glyph in the 15.x set using a skin colour for something
  that is not skin, and greening it would turn its heart green.

### Changed — emoji vendoring can source from npm

`scripts/fetch_emoji.js` gained `--source=npm`, which pulls the same CC-BY
artwork from the `@twemoji/svg` package; sandboxes routinely allow the npm
registry and block the CDN, and this vocabulary needed 478 new assets.
Neither source overwrites an already-vendored file without `--force`, `--prune`
removes assets the map no longer references, and `_TWEMOJI_VERSION.txt` records
every source drawn from — the published package is 15.0.0 and has been through a
different SVGO pass, so its markup is not byte-identical to the CDN's 15.1.0.
The package's own MIT licence is deliberately *not* copied over the vendored
CC-BY text: it covers the packaging, not the artwork.
### Fixed — "Add instrument to tradition" dropped the instrument into Ungrouped

The sidebar's per-genre "Add instrument to tradition" button stashed the target
genre on `app._addToTradition` and opened the instrument picker — but no code
ever read that field back. The picker's add handlers called `addCard(iid)` with
no options, so the new card got `traditionId: null` and the sidebar filed it
under the `__ungrouped__` pseudo-group. The button's entire premise, choosing
*which* genre the instrument joins, had no effect on the result.

- The picker's two add paths (the instrument list and the similar-instruments
  view) now go through `addInstrumentFromPicker`, which consumes the pending
  genre context, configures the card from that tradition — tuning, room,
  recording chain, voice-part overrides and the amp variant that suits the
  instrument's class — and places it after the group's last card so it appends
  to the run rather than trailing the workspace. Adds without the context (the
  toolbar's Add button, the empty state) still produce a loose ungrouped card.
- The tradition→card derivation is now shared with `importTradition` rather
  than duplicated, so an instrument added by hand and one that shipped with the
  genre can't drift into different configurations.
- Each card in an imported tradition now gets its OWN chain object. They
  previously shared one, so editing one card's chain silently changed every
  other card in that tradition.
- Undo/redo snapshots the final position (the add is a single history entry),
  the target group expands if it was collapsed, and the toast names the
  destination: "Added harmonica to Garage rock".
### Fixed — a tradition's picks no longer depend on what its neighbours are called

The naming pass turned up a coupling: renaming `aussie_pub_rock` silently changed
`merseybeat` and `mod_60s_british`. This removes the mechanism rather than the
symptom.

- **What was happening.** `scoreVariant` consults nearest-neighbour traditions
  (neighbor-bias, `NEIGHBOR_WEIGHT_FACTOR = 0.15`) and the hill-climber staples a
  primary's crossRef siblings into the scoring stack on its own
  (`search.js traditionStapleMoves`). `build_static_api.js` seeds with **no**
  staples, so this is easy to miss by reading the seed — the stack is assembled
  during the climb. Both paths called `buildContext(otherId)`, which builds the
  other tradition's FULL context including source 1, `name + lineage`. A
  neighbour's **label** therefore became prose tokens the focal tradition scored
  against. `Aussie pub rock (70s-80s)` put `70s` and `80s` into merseybeat's
  context; the Marshall JCM800, descriptors "British 80s rock amp", collected the
  bonus. A tradition dated **1962-1968** compiled with a **1981 amplifier**, and a
  1970s hydraulic drumhead beside it.
- **Why the era guard didn't catch it.** `scoreVariant` already penalises
  anachronism, but `_getEraYear` parses only 4-digit years (`ERA_YEAR_RE = /\d{4}/`).
  "British 80s rock amp" contains no 4-digit year, so the -2.0 era-conflict
  penalty never fired. The decade form was invisible to the one guard built to
  stop exactly this. Left as-is here and recorded under Known below — widening it
  is a separate change with its own blast radius, and it should not ride along in
  a diff about names.
- **The fix.** `buildContext(tradId, { includeName: false })` builds the same
  context without the name half of source 1; lineage, family, parent path, room
  and archetype all still contribute. Both cross-tradition call sites — staple
  merge and neighbor-bias — now pass it. A tradition still scores against its
  **own** name at full weight, because that is self-description and is meant to
  matter: rename merseybeat and merseybeat moves, which is what anyone expects.
  What no longer happens is a neighbour's label moving it.
- **New gate: `npm run check:names`** (`scripts/check_name_isolation.js`,
  `@promise: name-isolation`). Compiles a sample of traditions twice; the second
  run first appends `1985 80s 90s modern digital tube tape analog vintage
  distorted` to every OTHER tradition's name. The observer's compiled config must
  be byte-identical. Configs are compared rather than recipe strings, because
  sentence 1 legitimately PRINTS the names of the tradition and its staples — the
  rendered text is supposed to move when a displayed label moves; the choice is
  not. Verified two-sided: against the unfixed scorer **10 of 12 sampled
  traditions drift**, including `historical_informed_performance` reaching for an
  AI-harmonizer vocal chain. Fault class `foreign-name-in-picks` flips the one
  word `false` → `true` and asserts the gate catches it.
- **Blast radius: 180 of 1171 pinned fixtures moved; 168 compiled recipes changed.**
  Every tradition has neighbours, so a change to how neighbours are read reaches
  much of the catalog.
- **What that bought, measured rather than asserted.** Counting picked variants
  whose descriptors name a decade outside the tradition's era window:
  **84 → 79** across the recipes that moved, 10 traditions improved against 5
  worsened. On the narrower 4-digit-year measure it is flat (88 → 87) — and that
  measure is precisely the one that cannot see this defect class, since "80s"
  contains no year. So: a modest accuracy gain, roughly two improvements per
  regression, and it would be overselling to call it more than that. The reason to
  make the change is not the five fewer anachronisms. It is that a tradition's
  output is now a function of its own record and its neighbours' *sound*, which
  means a rename is once again a rename and not a silent edit to someone else's
  recipe.

Measured and NOT changed: the rendering trust filter
(`translate.js buildTraditionContextTokens`) also harvests staple names. Holding a
config fixed and renaming its staples changes the rendered recipe **only** by
printing those staples' new names in sentence 1 — strip the injected tokens and
the string is byte-identical, so the filter admitted no additional descriptor
words. That coupling is display-only and self-evident: it shows you the label it
is showing you.

### Fixed — catalog naming and roster accuracy

A naming pass that started as cosmetic turned up a scoring defect underneath it.

- **Nine instruments printed their id where their name belongs.** The recipe
  renderer labels a card `inst.short || inst.name`, and nine `short` values had
  never been written as prose — `irish_bouzouki`, `tenor_banjo`, `slit_gong`,
  `native_american_flute`, `pat_waing`, `dan_nguyet`, `bombo_leguero`,
  `peyote_water_drum`, `border_pipes`. Every other display field in the catalog
  is clean: 0 underscores across tradition, room, tuning, preface, part and
  variant names. (Tradition `family` is a taxonomy key, not a label — the app
  renders it through `FamName()`, which already replaces underscores.)
- **Two instruments printed the same label as another instrument.** A recipe
  naming "marimba" or "smallpipes" gave the reader no way to tell which record
  had been chosen. Now `Guatemalan marimba` vs `marimba`, and `Scottish
  smallpipes` vs `Northumbrian smallpipes`. Short labels are unique catalog-wide.
- **27 superfluous parenthetical tags removed from tradition names** — bare
  decade and place tags that restated what the name already said (`Anti-folk
  (NYC)`, `Emo revival (2010s)`, `Britpop (90s)`). Precise year ranges are kept:
  `Classic R&B (1948-1962 era)`, `Early rock-and-roll (1954–1958)` and
  `Early Romantic (1800-1850)` narrow the name rather than repeat it. Kept for
  disambiguation: `(European)` on power and folk metal.
- **A tradition's decade tag was hijacking its SIBLINGS' gear.** This is the
  finding under the cosmetics, and the same class as the earlier up-tempo →
  carnival-tuning hijack. A tradition is scored against a stack that includes
  its crossRef siblings at half weight, and `buildContext` feeds the sibling's
  NAME into that stack as prose tokens. `Aussie pub rock (70s-80s)` therefore
  put `70s` and `80s` into `merseybeat`'s scoring context — and the Marshall
  JCM800 variant, described as a "British 80s rock amp", won on that token.
  A Liverpool tradition dated **1962-1968** was being recorded through a **1981
  amplifier**, with a 1970s hydraulic drumhead to match. Dropping the
  parenthetical drops the tokens: `merseybeat` and `mod_60s_british` now pick
  `amp_british_late_60s_marshall_plexi` and `single_clear`. Both traditions'
  own records are untouched — only a sibling's name changed. Note the corrected
  picks score *lower* (14.04 vs 14.56); the old winner was being subsidised.
- **`son huasteco` rostered the wrong regional instrument.** It listed
  `jarana_jarocha` — the Veracruz son-jarocho instrument — where the trío
  huasteco uses the jarana huasteca. The record's own lineage prose already said
  "jarana huasteca five-string rhythm-guitar"; only the roster was wrong. Added
  `jarana_huasteca` and repointed the pins.
- **Two panpipe traditions rostered no panpipe.** `solomon_islands_panpipe` and
  `papua_new_guinean_polyphony` both carried `['voice']` alone, because the only
  panpipes in the catalog were Andean (`siku_panpipes`) and ancient Greek
  (`syrinx_greek`). Substituting either would have misrepresented the tradition,
  so `melanesian_panpipes` was added (Are'are raft-panpipe, bundle panpipe,
  New Guinea Highlands pipes) and wired into both.
- **Barbershop carried vocal percussion.** SPEBSQSA barbershop is strictly
  unaccompanied four-part harmony; vocal percussion belongs to contemporary and
  collegiate a cappella. Removed from `barbershop_quartet` (retained on
  `doo_wop`, where the bass vamp earns it).

Not defects, checked and left alone: `string_quartet`'s three-instrument roster
is correct — a roster is a set of distinct instrument *cards*, and 0 of 1167
rosters list a duplicate id, so "two violins" is unrepresentable by design. The
vocal quartets (`barbershop_quartet`, `jubilee_quartet`,
`southern_gospel_quartet`) pair a solo-voice card with an ensemble card for the
same reason. Of the 203 traditions with a roster of one, all but the two panpipe
records are solo vocal or spoken traditions where `['voice']` is the whole
ensemble.

### Fixed — connector correctness

An adversarial deliberation on the connector's tool surface (should it be one
tool or nine?) concluded that the count was close to irrelevant and turned up
four defects instead. Fixed here; the surface stays at nine pending an eval that
can actually measure a routing change.

- **`format: "compact"` silently dropped the environment.** Its first tier
  repeats the room, tuning and every chain stage on EVERY line, so any roster
  past about four cards blew the character ceiling; the fallback then reduced to
  bare instrument labels and the environment vanished. Setting `carpeted_bedroom`
  and asking for compact returned 164 characters with no room in them, no error,
  and nothing to notice — while the connector's own instructions say to present
  that string verbatim. A middle tier now names the environment once, the way
  rich, tags and prose already did. Mirrored in `src/app.js`; parity holds at
  1167/1167 across all four formats.
- **`get_instrument` was a context trapdoor.** A few instruments inherit a
  655-entry materials table, so the honest return-the-whole-record shape made this
  the most expensive call in the connector by two orders of magnitude:
  `acoustic_guitar_dread` serialised to **208,883 bytes (~52k tokens, about fifty
  times the entire tool menu)** and **91 of 870 instruments cleared 100 KB**,
  against a median of 2,156. The server instructions route models straight at it
  ("specific gear/material/technique → get_instrument"). Wide parts are now
  sampled against a shared budget, each part reports `variant_count` and sets
  `truncated`, and `query` / `part` / `limit` narrow the request. The default
  variant always survives filtering — verified across all 870 instruments, 0
  dropped. Worst case is now **23,340 bytes**; mean 37,243 → 3,530.
- **Chain overrides were unvalidated.** `room` and `tuning` were both guarded;
  `chain` two lines below wrote anything. A bogus stage name was a silent no-op,
  and a bogus item id did not fail but DELETED: the renderer drops a stage it
  cannot resolve, so a typo'd mic id quietly removed the real mic from the recipe.
  Both now raise the same actionable error as room and tuning.
- **Search ranking was alphabetical, not ranked.** Every row scored one point per
  matched term regardless of where it hit, so single-term queries left everything
  tied and the codepoint tiebreak became the order: `country` returned all 37
  matching traditions alphabetically, putting the tradition named `country`
  **ninth**, behind `australian_didgeridoo_yidaki_extended`. Scoring is now
  field-weighted — exact id/name, then word-boundary, then descriptor prose — with
  a bonus when every term matches. `country` ranks first; `worn bitter struggling`
  puts all three prefaces above the tape and bamboo variants that used to outrank
  them.

### Changed — connector documentation

- `get_instrument` advertises `part` / `query` / `limit` and says wide parts are
  sampled, so the budget is visible rather than surprising.
- `search_catalog` no longer says "ALWAYS use this" for a request's words. It
  routes concrete nouns to itself and mood adjectives to `search_prefaces`, which
  returns the token profiles you need to choose between near-synonyms — the old
  wording sent mood words to a search that ranked a bamboo flute above `bitter`.
- `start_recipe` says "any number of traditions" rather than "one or more", and
  `traditions` now states what order MEANS — first is named first in the header
  and is last to lose material at the ceiling — instead of asserting an undefined
  "primary".
- `limit` is capped at 50 in the schema on both search tools, matching the cap the
  engine already applied silently.

### Known

- **The era-conflict guard reads years, not decades.** `_getEraYear` matches
  `/\d{4}/`, so a variant described as "British **80s** rock amp" or "**90s**
  digital" carries no era signal the guard can see and never draws the -2.0
  anachronism penalty — only a literal "1981" would. That is why the JCM800 could
  win a 1962-1968 tradition on a bonus with nothing pushing back. The name leak
  that supplied the bonus is fixed and gated; the guard's blind spot is not.
  Widening it to decade forms is a one-line regex change with a large and
  unmeasured blast radius across the catalog, so it wants its own diff and its own
  before/after — not a ride-along in a change about names.
- The tool count is unresolved on purpose. Three judges split 6/6/9, and the one
  who ruled for nine ruled on the state of the evidence rather than the merits:
  nobody has an eval that scores a final recipe against the words the user
  actually said, so no routing change can be shown to help or hurt. That eval is
  cheaper than any of the merges considered and would settle it.


### Fixed — stability audit

An audit of the repo's instability, architecture and dead code turned up eleven
findings. All eleven are addressed here; one, branch protection on `main`, is a
repository setting rather than code and is called out at the end because it is
the one that makes the rest enforceable.

**The rendered recipe depended on the machine that produced it.**
`localeCompare` with no locale argument collates by the runtime's ICU locale.
Hashing 4,668 renders (1,167 traditions × 4 formats) under five collations gave
`928c8664` on en-US and `1fc09d82` on da-DK — Danish reads "aa" as "å", which
sorts `maag` after `mid-emphasized` and reorders a shipped descriptor chunk. The
catalog carries 90 non-ASCII instrument names and 17 non-ASCII descriptors, so
the exposure was growing. A `_cmp` codepoint comparator now backs every ordering
that reaches the recipe, in `scripts/_recipe_stack.js` and a byte-identical copy
in `src/app.js`. All five collations now produce `928c8664` — identical to the
en-US baseline, so nothing moved; it only stopped depending on where it ran. Two
deliberate display sorts (instrument roster, tradition search) keep their
collation semantics with the locale pinned to `en`.

**The connector returned a different recipe than the app for three of its four
formats.** `render_recipe` advertises `rich | tags | prose | compact` and the
server card promises the result is identical to what a human sees, but
`check_app_parity.js` compared `rich` alone — so the other three drifted on
every tradition without a gate going red. The gate now compares all four
(1167/1167 byte-identical, 4,668 comparisons) and sixteen edits to
`scripts/_recipe_stack.js` close the gap; `src/app.js` is untouched, because the
app is what the promise is about.

  - `prose` had **two** independent causes. Node attached a full descriptor list
    to every chunk where the app carries only a preface, so `rasping voice` came
    out `belt-quality-high-larynx-thick-fold blues-shouter … voice` and the
    environment chunks dragged tuning/room/mic tokens in front of labels meant to
    read bare. Separately, node's Phase-1 trim chose its victim by descriptor
    tier and would strip a card to zero tokens, where the app chooses the part
    holding the most prefaces with `targetLen` starting at 1 — so each card's
    primary preface survives by construction. The second cause is **latent**:
    fixing only the first still scored 1167/1167 catalog-wide, because no seeded
    tradition exceeds the ceiling today (largest untrimmed prose body: 743 chars,
    `progressive_rock`). A ceiling sweep — 8 workspaces × 15 ceilings — scored
    33/120 with one fix and 120/120 with both. Breadth alone would have blessed a
    half-fix as complete.
  - `tags` was missing `_collapseSharedSuffixes` entirely and was not
    priority-sorting chunk descriptors before the trim cascade. Because the
    cascade drops from the end of a chunk, a different order meant a different
    **set** survived the ceiling — the two sides disagreed about which
    descriptors a card kept, not merely about their order.
  - `compact` omitted the `,` line tail on both reduction tiers.

**Descriptor order was a function of today's catalog, not of anything
committed.** `_sortDescriptorsByPriority` ranked tokens by a corpus document
frequency counted at runtime, so adding any instrument reordered descriptors on
cards nobody touched. Of 249,622 adjacent same-tier pairs, 38,831 sat at a DF
margin of exactly 1 and 81,478 were tied, with 6,806 of 9,044 distinct tokens at
DF 1; one added record moved 772 of 9,336 recipes. That is what forced a re-bless
of 1,171 fixtures on every catalog change — and a snapshot re-blessed as a matter
of routine cannot detect a regression. `scripts/build_descriptor_df.js` now
freezes the table into `references/_descriptor_df.json` and inlines the same data
into `src/app.js`. Three modes follow the `build_signatures.js` precedent:
default re-emits the app block from the JSON and can never move output,
`--freeze` re-counts from the live catalog and is the only command that can,
`--check` verifies. `--check` is two-sided on two independent modes — the app
block must equal the JSON, and the freeze must still know ≥97% of the catalog's
distinct tokens, so the lag is bounded rather than merely detected. Verified to
have moved nothing: 1171/1171 fixtures match the **committed** snapshot.

**`sitemap.xml` was a function of the wall clock.** Every build on a new UTC day
rewrote all 2,043 `<lastmod>` entries with no source change — churn that caused a
real merge conflict — while telling crawlers that 2,043 URLs had all changed
today. `lastmod` is optional; dropping it makes the file purely a function of the
URL set. `check_artifact_fresh.js` now regenerates and byte-compares
`sitemap.xml`, `llms.txt` and `robots.txt`, passing `--api` as well as `--out`
(without which the "fresh" sitemap would be derived from the committed catalog
and the gate would only ever agree with itself).

**`tests/regression_snapshot.json` was serialized in worker-completion order.**
`runFixturesParallel` merges worker messages as they arrive and `nWorkers` is
`os.cpus().length`, so a two-fixture re-bless produced a 3,590-line diff — noise
that hides real content changes and conflicts with any concurrent branch. Keys
are sorted before writing.

**`smoke.js` could validate the wrong file, or nothing.** It preferred
`../../codex.html` — a path outside the repository — over the build output, and
banked a pass when no artifact existed, and again for a blend pair naming an
unknown tradition. A rename that orphaned every pair in `BLEND_PAIRS` would have
scored perfect having exercised nothing. Both are counted skips now.

### Changed — gates and pipeline

- **`README.md` joined the docs-drift gate.** It was the only document excluded
  from `check_docs.js` and consequently the only one allowed to be wrong: it
  advertised 1,195 traditions and 651 instruments against a real 1,167 and 870.
  The obstacle was only thousands separators, so the count patterns accept them
  and strip them before comparing. `CHANGELOG.md` stays excluded on purpose —
  entries below this one are supposed to state the counts that were true when
  they were written.
- **New promise `connector-render-parity`**, binding `check_app_parity.js`.
  Because no promise bound that gate, nobody ever had to write down that its
  scope was one format out of four. Bijection is 12/12, 0 orphans.
- **`build.js` and `ci.yml` were two definitions of "the full pipeline"**, neither
  a superset. `smoke.js` — 5,879 assertions, the only catalog-wide breadth check —
  ran in `build.js` and nowhere automatic; it is now a third parallel CI job.
  `tandem.js` ran in neither and is now weekly, which is proportionate now that
  its textual app-vs-node checks are superseded by the widened
  `check_app_parity`, its HTML checks overlap `check_lazy_app`, and its zip
  round-trip guards an unpublished artifact; what remains unique is the 18
  `tests/*_audit.json` snapshots. `audit_coherence.js` stays in neither
  deliberately — it always exits 0 and is an authoring aid, and gating on it
  would only train people to ignore a green check.

### Removed

- Twelve exported symbols no other module imported, each used exactly once inside
  its own file, across five modules.
- The duplicate `process.argv` parse in `regression_recipes.js`. The first pass
  computed `a.slice(2 + eq + 1 - 2)` — which is `a.slice(eq + 1)`, the same value
  the second pass assigned under the comment "Re-parse to handle --key=value
  properly" — and set `flags.__parsed`, read nowhere.
- The unused `--fs-display` custom property (its six siblings are live).
- Hard-coded catalog counts in comments in `ci.yml`, `smoke.js` and `src/app.js`,
  de-numbered rather than re-pinned so they stop drifting.

### Known

- **`main` is unprotected.** `ci.yml` has always noted that "green before live"
  needs branch protection, which is a repository setting, not workflow config. It
  is still not set, so every gate above is advisory: a pull request can be merged
  red, and `main` accepts direct and force pushes.
- Freezing the descriptor table moved the largest `codex.html` script block from
  607 KiB to 851 KiB against a 1024 KiB ceiling. The ceiling gate will catch an
  overflow rather than ship one, but there is meaningfully less room. If it
  binds, the table can move to `api/` at the price of an async first render.


### Added
- **219 instrument records — the catalog grows 651 → 870 (+34%).** Drafted from
  two source lists (the Wikipedia drum "Types" section, and a ~350-entry list of
  horns, bowed strings, flutes, single reeds and double reeds), researched and
  authored by nine parallel workflows, then applied serially. **824 new parts,
  2,336 new variants**; the table now holds 3,227 parts across 870 instruments.

  | family | now |
  |---|---|
  | percussion | 220 |
  | wind | 198 |
  | bowed | 162 |
  | plucked_traditional | 116 |

  The largest coherent gaps closed: **Ghana/Akan** (atumpan, fontomfrom,
  aburukuwa, kpanlogo, plus the Ewe ensemble drums) — an entire regional
  tradition that had none of its drums while Senegal, Mali and Guinea were well
  covered; **Nepal/Himalaya** (madal, damphu, dhimay), previously absent
  entirely; **South India below the famous three** (tavil, parai, idakka); the
  **Chinese huqin long tail** (banhu, zhonghu, gehu, yehu, zhuihu, tuhu, huluhu,
  maguhu and others — of 80+ documented huqin types); **Arctic and First Nations
  bowed** (tautirut, the Inuit bowed box zither strung with whalebone rather
  than horsehair; qelutviaq; the Apache fiddle) — a cluster the source list
  scattered but which is organologically coherent, and which Baines links to the
  Icelandic fiðla and Shetland gue, both also added; and the **historical
  European bowed and reed families** (division viol, lyra viol, baryton,
  arpeggione, lira da braccio, lirone, tromba marina, octobass; chalumeau,
  basset clarinet, dulcian, rackett, cromorne, the capped renaissance reeds).

  **81 candidates were deliberately NOT added**, each with a recorded reason:
  55 duplicates or synonyms of records already present, 11 better expressed as a
  variant of an existing record than as a new one, 6 that no source could
  establish exist at all, 9 other. Pure size variants (contrabass flute,
  octocontra-alto clarinet, subcontrabass saxophone) were kept out on purpose —
  `Saxophone` and `Clarinet` are already modelled as single records with
  configurable size parts, and minting one record per size would fight that.

### Changed
- `bass_flute_contra_g` renamed from "Contrabass G" to the contra-alto in G. It
  is the contra-alto, not a contrabass, and the name became actively misleading
  the moment this batch's real `contrabass_flute` (in C) landed. Name only — the
  id is untouched, so no reference breaks.
- Native spelling restored on `latfiol`, `traskofiol` and `dubbeldackare`
  (Låtfiol, Träskofiol, Dubbeldäckare). The catalog already carries Tār,
  Kamāncheh, Sārangī, Cajón and Batá, so ASCII-folding was a drafting artefact
  rather than house style.
- `nepali_lok` gains `madal`, and `akan_kete_royal_praise` gains `atumpan`. Both
  were already described in their own lineage prose — `nepali_lok` reads
  "Standard instrumentation centers on madal two-headed barrel-drum" while madal
  was absent from its `instruments[]`, because no madal record existed until now.
- Two new `class` values, `bowed_box_zither` and `single_reed_cylindrical`. Both
  follow existing series exactly (`bowed_lute` / `bowed_lyre` / `bowed_tube_fiddle`;
  `single_reed_conical` / `_hornpipe` / `_droned_pipe` / `_double_clarinet`) and
  nothing already in the table fits. Note `validate.js` does not constrain
  `class`, so nothing would have caught these — they are a deliberate widening.
- Instrument counts corrected in AGENTS.md, SKILL.md, docs/connector.md,
  docs/connector-directory-submission.md, index.html and package.json (651 → 870).

### Fixed
- **`tests/regression_snapshot.json` is now written in a stable key order.**
  Re-blessing a two-fixture change produced a **3,590-line diff** — the writer's
  key order is not deterministic, so almost the entire file churned. Compared as
  sets, exactly 2 fixtures had changed content (`nepali_lok`,
  `akan_kete_royal_praise`), 0 added, 0 removed. Rewritten in the committed key
  order: the diff is now 2 insertions / 2 deletions and still passes 1171/1171.
  Left alone, that churn would have made review impossible and could hide a real
  regression behind noise.

### Known advisories (not gates, recorded honestly)
- `audit.js` warnings rise 1027 → 1307, all in three pre-existing advisory
  classes and roughly proportional to a catalog that grew 34%:
  `family_parts_coverage` +100 (204 records already carried it — no
  `percussion_technique` variant lists the new ids in `applies_to`),
  `dead_canonical` +112 (362 → 474; canonical_tags on new variants that no
  tradition references yet — the new instruments are reachable in the app, which
  lets any instrument join any tradition, but they are not yet wired into
  tradition records), and `description_instrument_mismatch` +61. That last one is
  a fuzzy substring matcher and the increase is almost entirely noise: only
  **3** genuinely new entries, all false positives (`celtic_irish_trad` mentions
  "wooden" → matches `irish_wooden_flute`; `gagaku` mentions "china" → matches
  `trompeta_china`). The hard gate, `check:dead-tokens`, is CLEAN.
- App recipe token ORDER is not fully stable across catalog growth. Six snapshot
  entries drifted for `mandolin` and `tanbur_persian` — instruments untouched by
  this change — as `ebony european-maple` → `european-maple ebony` and a rotation
  on tanbur. Verified as identical token multisets: no content changed, only a
  tie-break that shifted when the instrument table grew. Re-blessed, but the same
  catalog state should produce the same string, and it does not.

### Deferred (each edits an existing record; wrong to bundle into a 219-record insert)
- **Split the `kemence` record.** It fuses two organologically distinct
  instruments under one id — the Ottoman classical armudî kemençe (pear-shaped,
  fingernail-side stopping) and the Karadeniz box fiddle (one-block trough,
  fingertip stopping, parallel-fourth double stops). Independently confirmed by
  two separate batches, both of which correctly skipped their candidate rather
  than double-cover it.
- **Mint `nepali` / `tamang` / `newari` canonical tags and wire them to
  traditions.** The tag vocabulary has no Himalayan coverage beyond a single-use
  `himalayan`, so that regional detail currently survives only inside variant
  names. Minting them unwired would just create more dead tags.
- **Retire `ryuteki_nohkan` / `ryuteki_shinobue`** now that nohkan and shinobue
  are records. Kept for now on the catalog's own precedent — `alto_flute`,
  `bass_flute` and `piccolo` each exist both as records and as `flute_size`
  variants.
- **`sorna` as a record distinct from `zurna`.** Skipped because the live `zurna`
  record's own name claims "surnay", which would put the same word in the catalog
  twice. The `duduk`/`mey` split is precedent for the other reading.

### Fixed
- **CI was red for three commits: the mobile gate stopped failing for the right
  reason.** `scripts/faults.js` is the gate on the gates — it plants one defect
  per gate-class and asserts each gate catches *that* defect, not merely that it
  exits non-zero. Its `unfittable-header` class injects
  `.app-bar .actions { min-width: 720px }` into `codex.html` and matches the
  failure text against the measurement.

  When `check_mobile_layout.js` was rewritten it began *interacting* with the
  page — clicking a starter recipe, adding a genre, dragging — before probing.
  Under that planted defect the layout is broken enough that another element
  starts intercepting pointer events, so the click timed out, the exception hit
  the outer `.catch`, and the whole run collapsed to
  `MOBILE LAYOUT: FAIL — elementHandle.click: Timeout 30000ms exceeded`. The gate
  failed, but never printed the measurement explaining why — `WRONG-REASON`.

  Fixed on the merits rather than to satisfy the matcher: a layout too broken to
  click through is precisely what this gate exists to report, so **assertions A
  and B now run before the page is touched**, and again once a workspace loads. A
  failed starter click is reported on its own terms instead of as a bare timeout,
  and the drag check's clicks carry a short timeout so a already-failed run does
  not add four minutes of Playwright retries. Both files now carry a comment
  marking the shared phrases as a contract.
- The meta-gate's matcher said `is off-screen`, but the rewritten capability
  message reads `#btn-add off-screen (x …)` — no "is". Had the viewport-blowout
  path ever stopped firing, neither alternative would have matched and the escape
  would have been silent. Both sides now agree.

### Added
- **Drag and drop now works on touch — it never did before.** The tree's two drag
  interactions (drag an instrument row into a different genre; drag a genre header
  to reorder) were built on HTML5 drag-and-drop, and `dragstart` is a **mouse-only
  event in every mobile browser**. `draggable="true"` on a phone produces a text-
  selection callout, not a drag. So on any touch device, genre reorder was reachable
  only through the ↑/↓ buttons and **reparenting a card had no route at all** — there
  is no button equivalent for it. Nothing failed, because nothing tested it.

  Rewritten on **Pointer Events**, which are input-agnostic: one implementation now
  drives mouse, touch and pen instead of a mouse path plus a hole where the touch
  path should be. The interaction had to be designed around scrolling, since below
  900px the tree *is* the page and a finger moving up the screen usually means
  "scroll":
  - **Touch arms on a 350ms long press.** A stationary finger is unambiguous;
    moving more than 12px before the timer fires cancels the press and lets the
    scroll through untouched. A mouse still arms on 5px of movement, as before.
  - **A non-passive `touchmove` blocker** stops the page scrolling under a live
    drag. It is attached at arm time — safe precisely because the finger was
    stationary, so no scroll gesture is in flight (one already begun cannot be
    cancelled).
  - **Edge auto-scroll**: dragging within 72px of the top or bottom scrolls the
    page, so a drag can reach genres that were off screen when it started.
  - A drag preview follows the pointer while the source row stays dimmed in place
    (collapsing it would reflow every genre under the finger mid-gesture), the
    target genre takes an accent tint that stays readable *around* the preview,
    and a short `navigator.vibrate` marks the pick-up — the row being lifted is
    hidden under the user's own thumb.

  The two drop mutations are extracted as `dropCardOnTradition` and
  `dropTraditionOnTradition`, so the controller is only about input and a future
  keyboard or menu affordance can reuse the exact semantics. Drop behaviour is
  unchanged: group-target only, card lands after the target genre's last card,
  genre lands above or below the target depending on which half was released over.
- **`check_mobile_layout.js` assertion H — drag and drop under the viewport's real
  input.** A genuine touch gesture (CDP touch events, so `pointerType` is really
  `'touch'`) on the five phone viewports and a genuine mouse drag on the three
  desktop/tablet ones, asserting the card actually changed genre and that no ghost
  or highlight survived the drop. This is the assertion whose absence let a whole
  interaction be mouse-only indefinitely. **159 assertions → 175.** Verified by
  mutation: neutering the controller fails all 8 viewports, each naming its own
  input type.

### Removed
- **Repo hygiene sweep — dead code, no-op structure and stale prose.** A survey of
  every dimension (unreferenced scripts, unreferenced fixtures, dead CSS classes
  and custom properties, never-called functions, TODOs, stale doc claims) found
  the codebase already in good order; the real findings were concentrated in what
  the single-scroll rebuild had just orphaned, plus one long-standing token bug.
  - **The mobile drawer, in full.** `#btn-drawer-toggle`, `#sidebar-backdrop`,
    their CSS and the `DOMContentLoaded` block toggling `.is-open` on both. The
    tree is the page below 900px, so `.drawer-toggle` was `display: none` at
    *every* width and the `.is-open` rules that styled the backdrop had gone with
    the old block — the button could not render and the handler drove nothing.
    Also drops its `ui_capability_inventory.md` entry, which had been passing the
    reachability gate on the strength of `notes: selector resolves regardless`.
  - **The `.actions-scroll` wrapper.** Left over from the deleted horizontal
    scroll strip; `display: contents` at every width with no other reference, so
    it generated no box and grouped nothing. Its six children are now direct
    children of `.actions`.
  - **The "PART A" patch-application comment**, whose only concrete content was a
    self-referencing line number that had already drifted, and the superseded
    `.env-options-cluster-head` rule (`.label-micro-cap` has identical properties
    and is the live one).
  - Kept deliberately: the 10 unread CSS custom properties. They are the unused
    rungs of *documented, complete* scales — a semantic palette ("Yellow =
    warning / attention"), a shared motion vocabulary, a radius and shadow ramp.
    Deleting individual rungs would leave a gap-toothed vocabulary that reads
    worse than the dead weight.
  - Also kept: the 15 `tests/*_audit.json` fixtures, which look unreferenced to a
    filename grep but are read by `tandem.js` as `tests/${slotKey}_audit.json` —
    a template string, one per key in `pick_audit_classifications.json` (verified
    15/15, zero orphans either way), where a missing file is a fatal error.

### Fixed
- **`--accent` was never declared.** The editorial red used for preface italics,
  the active tab underline, the pinned marker and the drag indicators reached the
  page through ten copies of `var(--accent, #c8504a)` — a fallback for a variable
  that did not exist, so the fallback was the real value every time and the app's
  accent colour was absent from its own palette. Declared once in `:root` and all
  ten uses simplified; computed values verified unchanged (`rgb(200, 80, 74)`).
- **`data-tooltip-pos="left"` had no implementation.** Four controls request it;
  only the `bottom` variant existed, so they fell back to the centred-above
  default and were clipped by the sidebar's `overflow: hidden` on desktop. (Below
  900px this was also half of the layout-viewport blowout fixed above.) The left
  variant now exists.
- Simplified 16 further unreachable `var()` fallbacks whose variables are
  unconditionally declared in `:root` — several of which named *stale palette
  values* (`var(--color-blue, #4a7cb8)` against a real `--color-blue` of
  `#1a73e8`), so the dead text actively misdescribed the design system.
- `#workspace-sidebar`'s `overflow-x: clip` backstop moved into the same rule as
  its `overflow: visible`, so it no longer depends on the source order of two
  separate `max-width: 899px` blocks.

### Changed
- **The phone layout is now one scrolling page, not a desktop UI made to fit.**
  The previous pass made the app bar *fit* a 390px screen and stopped there. What
  it shipped was seven unlabelled icon squares in a horizontal scroll strip, the
  genre tree behind a hamburger, and the recipe stack at the bottom of that
  drawer — so the only route to "add a genre" was an unlabelled music-note glyph,
  and the thing you came to edit was never on screen with the thing you tapped.
  Below 900px the model is now: **the genre tree IS the page**, genres collapse
  inline (reusing the existing `collapsedTraditionGroups` machinery), and tapping
  an instrument mounts `#detail-view` directly beneath that row rather than
  repainting a pane you cannot see. The app bar carries the two authoring entry
  points with real words on them — **+ Genre** and **+ Instrument** — the recipe
  is a bar pinned to the bottom edge carrying **undo / redo / copy** and expanding
  to the full recipe on tap, and save / saved / credits sit behind an overflow
  sheet whose items forward their clicks to the real app-bar buttons, so there is
  still exactly one handler per action. Desktop (>= 900px) is untouched: same
  two-pane master/detail, same eight controls, every rule in a `max-width` query.
- **Touch sizing no longer depends on `pointer: coarse`.** It was gated on the
  emulation flag, so a narrow desktop *window* got the phone layout with 28px
  targets. Below 900px the layout is the phone layout, so it gets 44px targets
  unconditionally.
- **The stack-signature strip is dropped below 900px.** It reflowed to four
  stacked rows and cost ~40% of the panel's first screenful before a single
  editable control, and it is read-only context rather than an authoring surface.
  Authoring parity is unaffected; the nearest-traditions "Browse near" jump goes
  with it, and those traditions stay reachable through the Traditions browser.

### Fixed
- **The app bar scrolled off the top and never came back.** `html, body { height:
  100% }` is the desktop app-shell assumption — the page never scrolls there, the
  detail pane scrolls inside a viewport-tall frame. Once the phone layout made the
  *page* the scroller, that fixed-height body clamped the sticky bar to a
  viewport-tall containing block: past ~844px of scrolling the bar left the screen
  for good, taking both Add actions with it.
- **Hover tooltips were re-opening the layout viewport on phones.**
  `[data-tooltip]::after` is an always-rendered, `white-space: nowrap`,
  absolutely-positioned bubble held at opacity 0 until `:hover` — invisible on a
  touch device, but still laid out. `data-tooltip-pos="left"` (which the tradition
  mover and delete buttons ask for) has *no CSS implementation*, so those bubbles
  rendered centred-above and spilled past the right edge. The desktop sidebar is
  `overflow: hidden` and clipped them; the scrolling page did not, so a 133px
  bubble on a right-aligned 44px button pushed the document to 468px and Chrome
  scaled the whole app to 83% — the same failure class as the original collapse,
  from a new cause. Tooltips are now suppressed below 900px (every affected
  control already carries `aria-label`, so no accessible name is lost), with
  `overflow-x: clip` on the tree as a structural backstop.
- **`undo` / `redo` icon aliases existed only in the generated manifest.** They
  were added to `references/08_asset_manifest.js` directly, not to its generator,
  so the next `npm run assets:icons` would have silently returned both buttons to
  empty squares. Added to `scripts/build_assets.js`, and the CSS mask workaround
  that had been papering over the blank glyphs is deleted.
- `scripts/ui_reachability_check.js` now falls back to a preinstalled
  `chromium-<build>` when the pinned playwright's `chromium_headless_shell` is
  absent, matching `check_mobile_layout.js`. It was dying at launch.

### Added
- **`check_mobile_layout.js` now asserts the layout MODEL, not just that it fits.**
  v1 passed on the unusable icon-strip build, because it checked 2 of 8 controls
  and contained `if (c.hidden) continue;  // deliberately hidden at this width is
  fine` — which scored "solve the overflow by hiding the button" as a pass. It is
  now written against **capabilities** rather than button ids: nine capabilities
  (add instrument, add genre, undo, redo, copy recipe, recipe size, save, saved,
  credits), each satisfied only by a control that is on screen, hit-testable at
  its centre point, and >= 44px on phone widths. Moving a control into the
  overflow sheet is allowed — the gate opens the sheet and re-checks — but hiding
  it with no route at all now fails. Added alongside: pairwise overlap detection
  between painted controls, an empty-glyph check (`icon()` returns `''` for an
  unknown name, which is how `undo`/`redo` shipped blank), a sticky-app-bar check
  after scrolling to the bottom, and model assertions — the tree must be on screen
  with no interaction and the detail must mount *inside the tree* below 900px and
  *in the right-hand pane* above it. **21 assertions across 7 viewports → 159
  across 8.** Verified by mutation: hiding `#btn-traditions`, restoring `html,
  body { height: 100% }`, and restoring the tooltips each make it fail with the
  specific diagnosis.
- **Two traditions the catalog documented as missing, and every archetype now has
  an owner.** `arch_french_touch_filter_house` and `arch_ilaiyaraaja_kollywood`
  were authored but used by zero traditions. Git history confirmed neither was
  ever assigned to anything, so unlike the clobbered archetypes above this was a
  content gap, not data loss — and the catalog names the gap itself: the tree node
  `electronicDance.continental` mentions "French touch" with nothing hanging under
  it, and `hindi_filmi`'s own notes scope out the "Tamil, Telugu, Bengali,
  Malayalam parallel canons". Added `french_touch` (Motorbass, Bangalter/Daft
  Punk, Braxe, de Crécy, Cassius, Stardust, Modjo — sampled disco loops through
  resonant filter sweeps, cut to vinyl) and `tamil_filmi` (Ilaiyaraaja from
  Annakili 1976 across ~1000 scores, SPB and S. Janaki, the Prasad/AVM Madras
  scoring stages, through to Rahman's Roja 1992). Catalog: **1165 → 1167
  traditions; archetypes in active use 82 → 84 of 84, zero orphans.**

### Fixed
- **Duplicate `chain_archetype` keys were silently discarding purpose-built chains.**
  A tradition is a JS object literal, so writing a key twice keeps the *last* value
  and drops the first — invisible to every ref check, because both ids are valid.
  Nine records carried two `chain_archetype` keys, and in seven of them a
  purpose-built archetype had been clobbered by a later generic append. That is why
  four archetypes sat authored-but-unused: `northern_soul_motown` was losing
  **Motown Snakepit**, `philly_soul_intl` **Sigma Sound**, `disco` the **NYC disco
  12-inch** chain, `ecm_jazz_aesthetic` **ECM/Kongshaug**, `nashville_sound` the
  **Nashville A-Team**, `dub_techno` the **Berlin dub-techno** chain, and `mariachi`
  was rendering a *Havana* chain instead of Mexican Churubusco. Each record now
  carries exactly one key, restoring the authored chain.
- **The same bug was also discarding `production_aesthetic` — and had killed the
  array form outright.** A follow-up audit (AST sweep, cross-checked against an
  independent dependency-free scanner, exact agreement) found two more duplicate
  keys that the first, whitelist-based rule had missed: `hyperpop` and
  `hyperpop_rap` each silently dropped `maximalist_streaming_pop` to a later
  scalar. `hyperpop` had been authored as an **array** of two aesthetics — and
  arrays are supported end to end (`validate` iterates them; `search` unions them
  into the allowed set and takes `[0]` as primary) — yet **no tradition in the
  catalog was using one**, because the only one ever written had been clobbered.
  Both records now carry the union; recipes are unchanged (regression 1171/1171).
- **`validate`'s duplicate-key rule now scans every key in every `references/*.js`.**
  The first version whitelisted known single-valued tradition fields, which is
  precisely why it missed `production_aesthetic` — so the whitelist is gone. The
  scanner tracks strings and comments (prose containing a colon can't be mistaken
  for a key) and brace depth (nested objects get their own key scope, so a `parts`
  pin sharing a name with a top-level field — `tuning` is both — is not a false
  positive). It is hand-rolled rather than AST-based on purpose: `validate` must run
  from the extracted zip artifact, which ships without `node_modules`. Verified
  two-sided against an injected duplicate in all six populated reference files.
- **Ten instruments no longer show "Playing technique" twice.** Each carried a
  generic family-level technique part *and* an instrument-specific one — both
  rendering under the same "Playing technique" label — so a card listed two
  technique dropdowns and a recipe stamped two technique tokens. The generic
  family part was frequently *wrong* for the instrument (an upright bass offered
  guitar "flatpicked" / "chord-melody"; a banjo offered generic "strummed"). Each
  instrument now excludes the generic family technique part (`exclude_family_parts`,
  the same mechanism the drum kit uses) and keeps its idiomatic own part:
  `upright_bass`→`upright_play` (pizz/arco/slap), `electric_bass`→`bass_technique`,
  `archtop_jazz`→`archtop_technique`, `acoustic_guitar_om`→`acoustic_om_technique`,
  `banjo_5_string`→`banjo_play` (clawhammer/three-finger), `akonting`→`akonting_play`,
  `cuatro_venezolano`→`cuatro_venezolano_technique`, `gayageum`→`gayageum_technique`,
  `djembe`→`djembe_play`, `harmonica`→`harmonica_technique`. The instrument-specific
  part was already pinned in nearly every relevant tradition, so recipes just lose
  the spurious duplicate token (e.g. hard bop's "gut chord melody upright bass" →
  "growly gut upright bass"). 116 now-orphaned family-technique pins were removed
  from the traditions that only used them via one of these instruments; 67 fixtures
  re-blessed, 2 preface fixtures re-blessed, preface 79/79 otherwise unchanged.

### Changed
- **Broke up the catch-all recording chain (221 → 160 traditions).**
  `arch_modern_pro_daw_studio` ("2000–present") had become the fallback for anything
  modern-ish, and **104 of its 221 traditions are documented as pre-2000** — a plain
  era error. It also made the chain the least informative part of a recipe: across
  the catalog only **97 distinct chain tails** served 1,147 recipes, with **95% of
  recipes sharing a tail with at least one other**, and a single 202-recipe tail
  reading `tube condenser, 500-series boutique pre, brick-wall limiter, dynamic EQ`.
  59 traditions were reassigned to era-correct archetypes that already existed —
  90s club/rave scenes to the pre-DAW electronic-pioneer chain, 80s/90s metal and
  major-studio pop to the late-analog SSL chain, sample-era hip-hop and post-punk to
  the American indie-commercial chain, holy minimalism / free improvisation /
  European chamber-jazz to **ECM/Kongshaug**, historically-informed performance to
  the church-location chain, and the spoken-word forms out of a music-mastering
  chain entirely (radio-broadcast storytelling to the network-radio chain, audiobook
  / podcast / voiceover to the home-booth digital chain). Archetypes in active use
  rose from 78 to 82 of 84; no archetype was added or removed.

### Removed
- **Deduplicated 30 redundant tradition records (1195 → 1165).** A catalog-wide
  name-similarity scan (distinctive-token overlap, transliteration-folded) surfaced
  clusters of entries that were the *same* tradition under a rephrasing,
  transliteration, or minor scene/era/context sub-tag; a per-cluster classification
  pass (leaning "merge" for borderline, per catalog policy) confirmed 30 merge
  groups while keeping genuinely-distinct neighbors separate (early vs late
  Romantic, distinct Orthodox churches, distinct drill scenes, Thai field vs city
  song). Each removed record was folded into its canonical keeper — the keeper
  absorbs any instruments the duplicate carried that it lacked — so no roster
  coverage is lost. Examples: `mongolian_xoomii`→`mongolian_khoomei`,
  `jingju`→`beijing_opera`, `mariachi_traditional`→`mariachi`,
  `dixieland_traditional_jazz`→`new_orleans`, `shape_note`→`sacred_harp_singing`,
  `coptic_liturgical`→`coptic_orthodox_chant`. Regression fixtures and audit
  fixtures repointed to keepers; the 30 stale `api/traditions/*.json` files removed.

### Changed
- **Drum-kit recipes are now technique-first, not boilerplate-cluttered.** A kit
  carried 11+ parts, most of them fine-grained boilerplate stamped identically on
  all 257 drum traditions (shell ply, bearing edges, snare wires, cymbal lathing/
  finish/hammering — each only 2–3 distinct values catalog-wide, one dominating
  64–81%), which crowded the playing approach out of the recipe. Now:
  - **8 parts default to "not set"** (all variants `auto: false`, pins removed from
    the 257 traditions) so they contribute nothing unless a user selects them —
    shell_wood, shell_thickness, bearing_edges, snare_wires, cymbal_alloy,
    cymbal_hammering, cymbal_lathing, cymbal_finish. All stay fully selectable.
  - **`percussion_technique` dropped from the kit.** It's a generic percussion-
    family part and a strict subset of the kit's own `drum_technique` (Playing
    approach) — every drum tradition redundantly pinned both. A new
    `exclude_family_parts` mechanism on the instrument (single source in
    `_merge.js`, inlined into the HTML build) lets an instrument opt out of an
    inherited family part; `percussion_technique` stays intact on the other 13
    percussion instruments (congas, timpani, marimba…).
  - **`drum_technique` promoted to the top** of the kit's parts (Playing approach
    is the single most defining choice for a kit in a recording).
  - Net: a kit recipe now foregrounds **playing approach + batter head + kick
    pedal** (e.g. "pre-muffled edge-muffled sticks-backbeat drum kit") instead of
    "oak … machine-hammered symmetric-pattern drum kit". 278 fixtures re-blessed;
    preface 79/79 unchanged; congas/percussion unaffected.
  - The 8 detail parts also had `default: true` removed from their variants, so the
    interactive app (`defaultParts`, which keys off `default: true`, not the
    search-only `auto: false`) renders them as "—/not set" too — the two paths now
    agree. validate's missing-default rule exempts all-`auto:false` (explicit-only)
    parts, since search skips them and a canonical default is moot.

### Fixed
- **Mood prefaces no longer hijack tuning to Brazilian carnival.** Applying an
  energy preface (`up-tempo`, `exuberant`, `energetic`, `frantic`, `frenetic`)
  to any card in any genre flipped its tuning to `frevo_2_4_fast` ("carnival-
  march feel") — e.g. a doom-metal drum reshaped from `doom_sabbath_tritone_
  diminished` to frevo. Cause: those 5 prefaces carried the generic token
  `fast-tempo-110-160`, and frevo was the *only* tuning in the catalog carrying
  it (a tempo descriptor mis-used as a matchable token on a culturally-specific
  rhythm), so it was a unique magnet. Removed that token from the 5 prefaces
  (it matched zero instrument variants, so nothing else changed); frevo stays
  reachable via its frevo/carnival/pernambuco descriptors. Preface regression
  79/79 unchanged.
- **Double-pedal now reads as a double bass.** `bass_drum_double_pedal`
  rendered only its abstract descriptors `rapid`/`gallop`, which don't read as a
  pedal choice. Descriptors are now `double-bass` / `rapid-double-strokes`, so
  selecting it surfaces "double-bass" in the recipe.

### Added
- **Kick pedal part on the drum kit.** The `drum_kit` instrument had four cymbal
  parts (alloy, hammering, lathing, finish) but no foot/kick-pedal part at all —
  the pedal existed only on the separate `bass_drum` instrument. Added a
  `drum_kit_kick_pedal` part: single felt (default), single wood/plastic, and
  double pedal. The two non-default options are `auto: false` (explicit-only, so
  the reshape optimizer never spuriously auto-selects a double-bass pedal for a
  bossa-nova or modal-jazz kit) and the felt default carries no descriptors, so
  the addition is fully additive — recipe regression 1198/1198 unchanged, no
  re-bless.

- **Stereo/spatial imaging — auto-derived from intent (additive core).** Recipes
  rarely conveyed any sense of stereo/panorama. A fan-out audit (5 dimensions)
  found the cause and, critically, corrected a wrong premise: the reshape
  optimizer's axes are only `mic / pre / medium / console` (+ room / parts /
  tuning) — **fx / comp / eq / amp are NOT derivation axes** — so prefaces can
  auto-derive a stereo *capture mic* but never an fx. Shipped the additive,
  zero-churn core:
  - **Spatial prefaces now auto-derive a capture technique**: `panoramic` → A-B
    spaced pair, `stereophonic` → X-Y, `widescreen` → Blumlein, `spacious` →
    ORTF, `oceanic` → ambisonic, `cinematic`/`vast` → Decca tree (one verified
    real-descriptor token added per preface). This is the "recipes now read
    stereo" win, on the mic axis the earlier round stocked.
  - **10 imaging FX items** (fx 42 → 52): stereo widener (M/S), ping-pong delay,
    Haas doubler, auto-panner, mid-side processor, dimension chorus, rotary-speaker
    sim, mono-maker (bass-mono), pseudo-stereo, true-stereo reverb. Manually/
    connector-selectable (fx isn't a derivation axis).
  - **4 console/medium items**: wide stereo bus + mono summing bus (console 27 →
    29); mono master + stereo-spectacular master (medium 23 → 25).
  - **Dead-token audit** extended to pool chain-section item descriptors (mic/pre/
    medium/console are optimizer axes, so their item descriptors are live preface
    targets) — required for the capture-mic tokens to register as reachable.
  - **Room spatial descriptors** — 7 sacred/hall rooms now read wide (byzantine
    monastery, lalibela, Armenian/Coptic churches, tibetan gompa, wooden pagoda:
    `hall-like` / `expansive-reverb` / `cathedral-air` / `cavernous`) and
    `closet_booth` reads narrow (`dry` / `boxy` / `close` / `intimate` / `narrow`),
    so spatial prefaces retain/select the right room for those traditions.
  - **Archival → mono** — `reminiscing` / `sabi-patinated` / `tarnished` now derive
    the mono summing bus (verified). So a preface applied to a pre-war/shellac card
    reads mono, the correct image for the era.
  All additive/clean: recipe regression 1198/1198 and preface auto-suggestion 79/79
  both unchanged even with the room + archival edits; dead-tokens CLEAN. (The one
  remaining churny piece — ~34 capture-technique *defaults*, e.g. orchestral →
  Decca tree — is staged for the mic-default assignment task, since it re-blesses
  recipes and overlaps that work.)

### Added
- **Microphone taxonomy + exhaustive gap-fill (mic stage 40 → 53).** Organized
  every mic under a `family` field — Acoustic, Carbon, Dynamic, Ribbon,
  Condenser, Electret, Piezoelectric, MEMS, Optical, Capture technique — and the
  chain-stage picker now renders those as grouped headers (with the inline filter
  header-aware: typing "ribbon" collapses to just the Ribbon group). Auditing the
  families by transducer principle, form-factor, and capture technique surfaced 13
  gaps, now added: **large-diaphragm / variable-D dynamic** (RE20-class broadcast/
  kick); **shotgun** (interference-tube), **measurement/reference omni**, and
  **headset** condensers; **hydrophone** and **throat/laryngophone** piezos;
  **optical/laser** (a transducer principle the catalog was entirely missing); and
  six capture techniques — **X-Y**, **A-B spaced**, **NOS**, **binaural
  dummy-head**, **ambisonic soundfield**, and **parabolic** (the stereo palette
  had the esoteric Blumlein/Decca but was missing the two most common, X-Y and
  A-B). Added as selectable options only — no archetype defaults changed, so
  recipe snapshots are unchanged. Sets up character-appropriate mic-default
  assignment off a complete, organized palette.

### Changed
- **Wired the 50 new voice-production options into the preface intent path.** A
  usage audit found that the options added in the voice round were reachable only
  by manual `set_variant` — no preface's derivation ever selected one, because no
  preface carried a token matching their descriptors (applying `operatic` vs
  `snarling` vs `crooning` derived *identical* effort/estill/tract/vibrato). Added
  142 bridging tokens across 106 prefaces so mood/technique words now auto-derive
  the right option: `operatic` → messa-di-voce + singer's-formant ring;
  `snarling` → constricted-false-fold grit + cuivré edge; `crooning`/`smoky` →
  subtone; `liturgical` → just-intonation + countertenor + oktavist; `bellowing`
  → thick-fold + jaw-dropped; `ecstatic` → gospel-push + accelerating vibrato +
  ululation; `saudade` → sighed release; `baroque` → terraced dynamics + meantone;
  and so on across all seven enriched parts. The derivation scores a variant's
  descriptors against the target preface's tokens, so this is purely additive:
  **default recipes are unchanged** (recipe regression 1198/1198; 0 of 1195
  traditions changed auto-preface) — the tokens only steer the on-demand
  `set_preface` reshape. Preface auto-suggestion is untouched (79/79) after
  keeping voice tokens off the two non-vocal-primary prefaces (`raging`,
  `marching`) whose match scores they diluted.

### Fixed
- **Dead-token audit now counts derivation-reachable variants.** `audit_dead_tokens`
  only pooled descriptors from a card's *default/override* variants, so a preface
  token matching a non-default option read as "dead" even though the reshape
  optimizer (and manual `set_variant`) can select that option — making its
  descriptor a live, working token. Broadened the audit to also pool every
  selectable (non-`expanded`) variant's descriptors + match_tokens, matching its
  own stated intent ("tokens that exist anywhere in the authoring catalog
  associated with this card"). Still catches genuine typos/orphans (a token no
  variant anywhere carries). Audit is CLEAN with the new bridging tokens.

### Added
- **50 new options across the 7 thin voice-production parts.** The earlier voice
  round fattened the *contextual* parts (tradition 39, processing-chain 32,
  quality 27) but left the parts that describe how the voice physically makes
  sound woefully under-filled. Enriched each toward parity, all authored with
  real physiological/acoustic detail and added as `auto: false` manual palette
  options (selectable in the app picker and via the connector, but not
  auto-derived — so **zero recipe churn**): **voice_effort** / phonatory effort
  6 → 14 (subtone, messa di voce, decrescendo al niente, terraced dynamics,
  sforzando, gospel breath-pulse, edge-of-clean cuivré, marcato); **voice_microtone**
  / pitch flexibility 7 → 15 (just intonation, Pythagorean leading tones,
  meantone, Byzantine genera, pelog/slendro, gapped-pentatonic glide, untempered
  drift, siren glissando); **voice_estill_quality** 8 → 16 (the figure-level
  controls underlying the six qualities — glottal/aspirate/smooth onsets, thick/
  thin/stiff true-fold body-cover, retracted vs constricted false folds);
  **voice_vocal_tract** 9 → 17 (singer's-formant ring, jaw-dropped open call,
  raised velum, narrowed epilarynx, lengthened/lowered larynx, cupped-hand
  muffle, forward mask vs back-swallowed placement); **voice_vibrato** 9 → 16
  (bleat/caprino, narrow shimmer, pure-pitch vs amplitude-only, accelerating,
  decelerating-widening, asymmetric under-pitch scoop); **voice_register** 10 →
  15 (reinforced falsetto, countertenor, leggiero head, heavy-M1 belt, oktavist
  sub-bass); **voice_articulation** 10 → 16 (marcato, portato, glottal-stop
  punctuation, vocable syllable-drumming, ululation, sighed falling releases).
  Each renders its descriptors when picked (verified 7/7 in an isolated card,
  all ≤1000 chars); preface regression 79/79 and recipe regression 1198/1198
  both unchanged.
- **8 microphone transducer principles** the catalog was entirely missing (mic
  chain stage 32 → 40 items). The existing mic list had deep named-model coverage
  but spanned only four transduction principles — acoustic horn, ribbon, condenser,
  dynamic — with **zero** carbon, crystal, piezoelectric, ceramic, electret, MEMS,
  or contact transducers anywhere in the catalog. Added, as selectable override
  options: **carbon-button** single (`carbon_button_single`) and double/broadcast
  (`carbon_button_double`) — the 1920s electrical-transition telephone/early-radio
  lo-fi era between the horn and the ribbon generation; the **piezoelectric family**
  — Rochelle-salt **crystal** (`crystal_rochelle`), the **crystal bullet**
  (`crystal_bullet_harp`, the Astatic-JT-30 blues-harp tone the existing
  dynamic-modeled `bullet_mic` was missing), **ceramic** (`ceramic_piezo`), and the
  **contact/piezo pickup** (`contact_piezo_pickup`) for direct instrument-body
  amplification; and the **modern low-cost transducers** — **electret** condenser
  (`electret_condenser`, cassette/camcorder/consumer capture) and silicon **MEMS**
  (`mems_phone`, the phone/laptop voice-memo lo-fi sound). Each carries authored
  descriptors (e.g. `carbon-hiss`, `midrange-honk`, `breaks-up-when-cupped`,
  `agc-pumping`, `direct-body-transduction`) and canonical tags, is discoverable by
  its natural query word (carbon/crystal/piezo/ceramic/electret/mems/contact), and
  renders inside the 1000-char ceiling. Added as override options only — no archetype
  defaults changed, so recipe snapshots are unchanged (1198/1198 fixtures match).
- **`tagelharpa` instrument** (490 → 491): the horsehair-strung Nordic/Baltic
  bowed lyre was entirely missing — a catalog search returned zero hits, so the
  nearest name-match a browse could surface was a generic plucked harp
  (`celtic_harp` / `concert_harp`) standing in for a bowed instrument. Added to
  the `bowed` family (modeled on `gusle`'s regional-form pattern) as one
  instrument covering the **jouhikko** (Finnish/Karelian), **talharpa**
  (Estonian-Swedish four-string), and **moraharpa** forms, with horsehair
  ("tagel") strings as the canonical default, a drone-under-melody / ritual-
  ostinato / lament playing-context part, and membership in the shared
  `bowed_rough_drone` bow-technique pool. Used by no pre-existing tradition, so
  zero recipe churn from the add itself.
- **85 missing genre-iconic instruments** (491 → 576), found by a systematic
  region-by-region audit of all 1195 traditions against the catalog. Every
  addition is either an instrument that was entirely absent or one that a
  *generic* instrument had been standing in for. By family: **28 percussion,
  24 wind, 22 plucked-traditional, 7 bowed, 4 acoustic-strings**. Highlights:
  the **Sámi frame drum** (goavddis), **gadulka**, **dombyra**, **suona**,
  **dhol**, **davul**, **angklung**, **valiha**, **saung-gauk**, **ukulele**,
  **crwth**, **Northumbrian smallpipes**, **säckpipa**, **native American
  flute**, **bandura**, **khomus**, **taepyeongso**, and regional marimbas.
  Each carries hand-authored regional-form / playing-context / material parts
  and family-calibrated axes, following the `gusle` / `igil` template.
- **18 generic-stand-in fixes**: where a tradition's roster used a generic
  instrument in place of the specific one that defines its sound, the specific
  instrument now replaces it — e.g. the **Welsh triple harp** replaces
  `celtic_harp` in Welsh cerdd-dant/hymn-balladry, the **Azerbaijani tar**
  replaces `tar_persian` in mugham, **folk marimbas** replace
  `marimba_orchestral` in Maya/Pacific-coast traditions, **panduri** replaces
  `lute_renaissance` in the Georgian supra, **gaohu** replaces `erhu` in
  Cantonese opera, and **clapsticks** replace `claves` in Aboriginal
  songlines. Orphaned per-instrument `parts` overrides pinned to the replaced
  stand-ins were removed. Wired into 93 traditions; regression re-blessed
  (104 fixtures: the wired traditions plus blends that stack them).
- **75 more instruments, second-pass audit** (576 → 651): a second region- and
  family-lensed audit surfaced gaps the first pass missed, especially in
  families it never touched. By family: **18 plucked-traditional, 14 percussion,
  13 wind, 9 ensemble, 6 free-reed, 5 bowed, 5 keyboard, 2 electronic,
  2 electric-strings, 1 acoustic-strings**. Highlights: the **sanshin**
  (Okinawan — `shamisen` was standing in for it in the tradition literally named
  after it), the **steel band** ensemble (the Panorama tradition had a lone
  `steelpan` + orchestral cello), the **cencerro** salsa cowbell (absent from
  six salsa traditions), **phin**, **chenda**, **sape**, **fujara**,
  **simsimiyya**, **bayan**, **shruti box**, plus an early-music suite
  (**sackbut, crumhorn, vielle, rebec, viola d'amore, baroque guitar, vihuela de
  mano, portative organ, medieval psaltery**) and keyboard/electronic curios
  (**omnichord, stylophone, optigan, cristal Baschet, waterphone**).
- **10 more generic-stand-in fixes**: sanshin replaces `shamisen` in Okinawan
  eisa; the hsaing waing ensemble replaces the Balinese `gamelan_balinese_full`
  that round 1 left in the Burmese traditions; `choir_isicathamiya` /
  `choir_georgian_polyphonic` / `murga_uruguaya` replace the generic
  `choir_ensemble`; `bayan` replaces `accordion` in Russian traditions;
  `trikitixa` replaces `accordion` in Basque; `tambora_colombiana` replaces
  `surdo` in cumbia; and `vielle` / `portative_organ` replace `fiddle` /
  `pipe_organ` in early-music rosters. Wired into 78 traditions; orphaned parts
  overrides cleaned; regression re-blessed.
- **62 signal-chain archetypes + 608 tradition re-homings** (22 → 84 chain
  archetypes). An archetype is the render-visible production chain
  (mic+pre+console+comp+eq+medium+fx) describing how a tradition was canonically
  recorded. Only 22 existed for 1195 traditions: 662 sat on the generic
  `arch_modern_pro_daw_studio` and many others on cross-region proxies (bossa
  nova and French chanson both rendered through the *Havana* chain, spiritual
  jazz through *UK rock*, Nashville country through *80s SSL*). An era×region
  recording-culture audit added 62 documented archetypes — Van Gelder,
  Motown Snakepit (with James Jamerson's DI bass), Nashville A-Team, Sigma
  Sound, NYC disco 12-inch, Fania salsa, Odeon/Elenco bossa-MPB, Buenos Aires
  tango golden age, Churubusco ranchera, the "Decca Sound", ECM/Kongshaug,
  Cairo state-radio golden age, Bombay filmi playback, HMV Dum Dum classical,
  Gallo township-jive, Kinshasa rumba, Melodiya, K-pop idol complex, UK jungle
  dubplate, Berlin dub-techno — plus the field-recording archetypes the catalog
  entirely lacked (Nagra analog, 24-bit portable, wax cylinder) that now re-home
  ~380 ethnographically-recorded traditions off studio chains. Each archetype's
  components resolve against the existing chain-item inventory; all 608
  re-homings validated; regression re-blessed.
- **Voice option lists enriched across all 16 voice parts** (224 → 262
  variants; 38 re-described, 38 added, 18 proposals rejected by an
  orthogonality review). The 16-part decomposition is unchanged — this fixes
  the OPTIONS under it. All five decade-named `voice_multitrack_stack`
  options now describe the technique instead of the year (e.g. "Mid-1960s
  double-tracking era stack" → "ADT / tape-offset unison double (phasey
  detimed halo)"; eras moved to `canonical_tags`); ids unchanged, so the 1051
  traditions pinning voice variants are unaffected. Thin parts filled:
  `voice_effort` gains sustained-fortissimo and overdriven-scream pressure
  levels; `voice_processing_chain` gains slapback tape echo, dub spring-send,
  phrase-end delay throw, screwed pitch-down, megaphone/bullhorn,
  reverse-reverb pre-swell, and sidechain ducking; `voice_multitrack_stack`
  gains the hip-hop ad-lib/response lane, whisper-double, and the 10cc-style
  massed tape-loop choir wall; plus vocal-tract postures, strohbass register,
  toasting/deejay chat, gospel-runs and fado-voltinha ornament systems,
  Georgian non-tempered and Byzantine 72-moria pitch systems, and five new
  vocal-tradition schools. All additions are `auto: false` (explicit-only,
  picker/connector-facing) so default recipes stay stable.
- **The 1000-char recipe ceiling is now a HARD invariant on every render
  path.** The ceiling was threaded as a soft `|| 1000` default that any caller
  could raise: the MCP `max_chars` param advertised `maximum: 9007199254740991`
  and accepted 4000+; `recipe.js --max-chars` had no upper bound; and
  `translate()`, `renderWorkspace()`, `compileStack()`, and the browser
  `compileRecipeStack()` all honored whatever ceiling they were passed. Every
  one now clamps `Math.min(requested, 1000)` — a requested ceiling can only
  *lower* the cap, never raise it past the canonical Current-Recipe length. The
  MCP tool schema now advertises `maximum: 1000` (and rejects larger values at
  the boundary); `recipe.js --max-chars` clamps with a notice. Guard tests
  assert `MAX_SAFE_INTEGER` requests still yield ≤ 1000 across the connector,
  translate, and engine paths. No output changed (no recipe ever exceeded 1000
  under the build gate); this closes the override.

### Fixed
- **36 instruments had prose stuffed into their `short` field.** `short` is the
  instrument's concise label — and, critically, the string `_recipe_stack` kebab-
  cases into the recipe's instrument label. A minority of records had a full
  descriptive sentence there instead (lineage, technique, even artist names —
  "Tiny Moore, Johnny Gimble"), 104–329 chars long, so adding one to a workspace
  produced a garbage 180-char kebab label like
  `amplified-solid-body-mandolin-—-bright-cutting-pick-and-tremolo-lead-voice-of-western-swing-…`.
  All 36 normalized to the majority convention — `short` = the name with its
  parenthetical stripped, lowercased (`"Electric mandolin"` → `electric mandolin`,
  `"Tonkori (Ainu five-string plucked zither)"` → `tonkori`). The descriptive
  character of each instrument already lives in its parts, where it belongs.
  Longest `short` is now 38 chars (was 329); recipe regression 1198/1198 unchanged
  (none of the 36 were in a default recipe — the broken labels were purely latent).
- **Saving workspaces now works on the live site.** The Save / Load / Fork /
  Delete flow was written against an async `window.storage` host API
  (`get`/`set`/`delete`/`list`), but nothing ever provided that object outside
  the test harness — its own mock comment gave it away (*"Claude.ai provides
  window.storage as a host API at runtime; headless Chromium doesn't"*). The app
  ships as a standalone static site where no host injects it, so every Save hit
  the `!window.storage` guard and toasted "Save failed." It was never cut off —
  the logic was all real; the backing store was expected from outside and never
  arrived. `src/app.js` now installs a **guarded browser-backed store**:
  **IndexedDB** primary (async-native, large quota — a natural fit for the
  existing `{key,value,shared}` contract), **localStorage** fallback, in-memory
  Map last resort, with self-heal if IndexedDB opens but a first op fails
  (private-mode engines). It installs **only when no store exists**, so a
  host-provided `window.storage` (Claude.ai artifact) still wins, and it tags
  itself `_local_shim` so the reachability gate swaps in its deterministic mock
  for isolation (a real host store is never clobbered). Proven in real Chromium:
  raw round-trip and app-level `saveWS`/`listSaved`/`loadWS` both **survive a
  page reload**. No catalog or recipe output changed; `codex.html` rebuilt.

## [2.0.0] — 2026-06-27 — production hardening

### Added
- **Gate-lattice hardening: vacuous-pass guards + two-sided coverage of the full
  CI-blocking tail.** Four gates that could report green while checking nothing now
  refuse a vacuous pass — `check_app_parity.js` (an empty-catalog `mismatch===0 &&
  errored===0` result), `check_doc_commands.js` (the "PASS — all 0" path when the doc
  scan finds no commands), `regression_prefaces.js`, and `check_slot_picks.js` (a
  deleted fixture crashed via uncaught `readFileSync`; an emptied one passed "0/0").
  Exit-code convention unified: a missing input file exits 2 (matching the
  missing-snapshot discipline in `regression_recipes.js` / `app_recipe_regression.js`),
  data present-but-empty exits 1 (matching `check_prefaces.js`). `faults.js` now plants
  a defect across **19 gate-classes** (0 escapes, registry-completeness asserted) — new
  injections prove `check_app_parity`, `regression_prefaces`, `check_slot_picks`,
  `audit_dead_tokens`, and `check_workspace_ops` go red on planted drift, closing the
  "two-sided by inspection only" tail.
- **Connector rewrite: deterministic editable workspace (PR #49).** The MCP
  connector (`mcp/`) is now a headless driver of the same deterministic pipeline
  the browser app uses, not a hill-climb search. New tool surface: `start_recipe`
  (seed a tradition → the app's "Current Recipe"), `edit_recipe` (re-pick a
  preface — which deterministically re-derives that instrument's variants/tuning/
  room/chain via inverse-configure — swap variants, override room/chain/tuning,
  add/remove instruments and traditions), `render_recipe`, plus discovery
  (`search_catalog`, `search_prefaces`, `get_instrument`, `get_tradition`,
  `list_traditions`, `list_options`). State is passed in and out — no auto-staple.
  Retired the search-based tools (`generate_recipe`, `blend_traditions`,
  `recipe_from_axis`, `apply_preface`, `find_similar_traditions`,
  `list_instruments`) and the now-unused `mcp/corpus.js`. Connector output is
  **1119/1119 byte-identical** to the app's Current Recipe, gated in CI via
  `npm run test:connector` (incl. a headless app-vs-connector catalog-wide diff,
  `scripts/check_app_parity.js`). Shared SSOT renderer/seed/inverse-configure live
  in `scripts/_recipe_stack.js` / `_seed_workspace.js` / `_inverse_configure.js` /
  `_workspace_ops.js`.
- **Genre expansion (focused everynoise cut) completed: six new traditions**
  (1113 → 1119): `gengetone` (revived from the PR #33 revert), `manele`,
  `chalga`, `marrabenta`, `murga_uruguaya`, `shangaan_electro` — the full
  vetted-gap queue from the darkpsy pilot recon. Each modeled to full standard
  (catalog entry + extras with hand-authored axes/description/exemplars,
  era-correct rooms/chains, part-variant picks) and verified: validate clean,
  placement pre-flight, per-entry coherence audit, compiled recipes distinct
  and ≤1000 chars. One new tree node (`carnivalProcessional.riverPlate`, 311 →
  312) places Río de la Plata carnival; murga crossRefs candombe's
  `groovePercussion.latinAm` and `protestSong.iberianLatin`.
- **Placement policy decided (the PR #33 question): accuracy over strict
  additivity.** New genres are placed where they genuinely belong even when
  that updates relatives' genre-signature neighbor lists; the affected recipes
  are inspected diff-by-diff and re-blessed. Gengetone's accurate
  `mcRhythm.intlHipHop` placement updates 4 relatives (genge_kenyan,
  bongo_flava, mahraganat, algerian_rap): "korean rap" → "gengetone" in their
  neighbor lists — gengetone is genuinely the nearer neighbor — plus a
  one-descriptor budget ripple where the shorter name freed recipe chars.
- **`rompler_workstation` instrument** (418 → 419, the genre cut's
  instrument-add): the ROM-playback workstation / arranger keyboard the
  electronic family lacked — Korg M1 / Roland JV / Yamaha-PSR-Casio home /
  Korg Pa arranger lineages, preset-bank part (GM combo, MIDI-marimba, oriental
  arranger, dance stabs, piano/orchestral), use-context part, and membership in
  the shared `electronic_technique` applies_to pools. Carries shangaan
  electro's MIDI-marimba signature and manele/chalga's wedding-circuit arranger
  sound; used by no pre-existing tradition, so zero recipe churn from the add
  itself.
- **Two palette-gap variants, anchored by the proper-noun-stem discipline**
  (zero spurious cross-genre bleed, verified by sweeping the scorer over all
  1119): `southern_african_bantu_vocal_tradition` (voice_tradition #34 — Zulu/
  Xhosa/Tsonga choral chant; wins exactly kwaito, gqom, maskandi, isicathamiya,
  mbaqanga, south_african_kwaito, shangaan_electro, all previously stamped with
  the West-African `yoruba_tonal_vocal_tradition`) and
  `choir_regional_rioplatense_murga` (murga block-chorus; wins exactly
  murga_uruguaya — previously the tie-broken pick was Georgian
  `kakhetian_three_voice`). Both fix visibly wrong-region tokens in rendered
  recipes; the Bantu reassignments are accuracy improvements re-blessed under
  the placement policy above.
- **check_docs count-gate hardened against the forms that actually drifted.**
  The darkpsy artifact regen (1112 → 1113) left AGENTS.md, SKILL.md,
  index.html, and package.json stale because the gate only matched a bare
  "N traditions". Now gated: modifier forms ("N recorded-music traditions",
  line-wrapped counts), adjectival forms ("1119-tradition codex", "312-node
  genre tree", ≥3 digits so example builds don't false-positive), SKILL.md §1
  table rows, loader-output shorthand ("loaded: 419 insts, 1119 trads"), and
  the derived facts "global dominates at 678/1119" and "288 of 312 ids contain
  dots"; package.json joined the scanned surfaces. All doc counts trued up to
  1119/419/312 in the same pass.

- **Default build flipped to the lazy shell (phase 4 — the flip).** `npm run
  build:html` (and `node scripts/build_html.js` with no flags) now produces the
  lazy shell, and the committed `codex.html` is that shell (~2.5 MB vs ~6.3 MB
  embedded): it deploys beside the static `api/` and boots from
  `api/browse.json`. `--embedded` builds the historical fully-self-contained
  single-file variant; `--embedded` and `--lazy` are mutually exclusive. The
  gates that boot the page in a no-fetch sandbox were retooled to build the
  `--embedded` variant from the same source — `equivalence.js`,
  `app_recipe_regression.js`, `tandem.js` (its HTML-artifact + import-simulation
  checks), and `ui_reachability_check.js` (headless Chromium can't fetch `api/`
  over `file://`); each is sound because `check_lazy_app.js` proves the shipped
  shell is behaviorally identical to that embedded build. `tandem.js` also now
  asserts the *shipped* `codex.html` is a true shell (no embedded tradition
  tables; carries `CODEX_LAZY_API`). The freshness/reproducibility job rebuilds
  the lazy shell by default and byte-diffs it against the committed copy. The
  shell↔embedded parity is registered as the `lazy-shell-parity` promise
  (`check_lazy_app.js`), and `faults.js` plants a one-tradition `browse.json`
  desync to prove that gate is two-sided. *This is the GitHub Pages deployment
  model going forward: the lone-file / open-from-`file://` property is dropped
  in favor of one hosted app + static API.*
- **Lazy shell build + parity gate (phase 3 of the lazy-load migration).**
  `node scripts/build_html.js --lazy` (`npm run build:html:lazy`) assembles the
  thin-shell variant of the app: the two tradition tables (~3.7 MB, 66% of the
  embedded data) stay out of the page and a build-injected `CODEX_LAZY_API`
  const switches `src/app.js` onto its `CATALOG_READY` boot path — ONE fetch of
  `api/browse.json` before UI init, with a persistent, honest boot-error state
  (not a blank app) if that fetch fails. The embedded build's init stays fully
  synchronous and byte-identical in behavior. `scripts/check_lazy_app.js`
  (`npm run test:lazy`, in the `npm test` chain so CI runs it) boots BOTH
  builds in jsdom — the lazy one against the committed `api/` through a fetch
  shim — and asserts behavioral identity: the app-facing catalog projection
  deep-equal across all traditions, `renderTradPicker()` innerHTML
  string-identical for the tree and search queries, a six-tradition import
  producing identical cards and an identical `compressRichRecipe` string,
  exactly one (cached) fetch per imported tradition, plus both failure paths
  (browse index unreachable → boot-error state; tradition 404 → zero cards +
  error toast). `--check` on a lazy build also fails closed if the tradition
  tables ever leak back into the page. *(Phase 4 flipped the default build to
  this shell and made the committed `codex.html` the shell — see the entry
  above.)*
- **`Catalog` data layer in the app (phase 2 of the lazy-load migration).** Every
  tradition read in `src/app.js` now routes through one `Catalog` object — direct
  `TRADITIONS` / `TRADITION_EXTRAS` access survives only inside its boot function.
  Two boot modes: *embedded* (the tables are present as globals — today's
  single-file `codex.html` and every node/jsdom gate harness; behavior is
  byte-identical) and *lazy* (`Catalog.bootFromIndex(browse)` boots from
  `api/browse.json` and `Catalog.ensureFull(id)` fetches a tradition's import
  payload once, on demand). `importTradition` stays intentionally synchronous
  (tandem's sandbox checks call it directly), reading the Catalog cache; the
  UI entry points (`importTraditionWithFeedback`, the sidebar staple button)
  await `ensureFull` first — the ONE await on the import path, a few hundred
  bytes, cached per tradition.
- **`api/browse.json` — Tier-1 browse index (phase 1 of the lazy-load migration).**
  `build:api` emits a per-tradition index carrying everything the browse surfaces
  read — id, name, family, lineage, parent, a compact 13-axis array, instrument
  ids, full description, exemplars, crossRefs (~1 MB for 1112; gzips ~4:1) — and
  `check_api` validates it (complete count, ids match the catalog, 13-axis shape,
  app-facing fields present). Search, tree, find-similar, and fingerprints run
  locally off this ONE fetch with recall and display identical to the embedded
  build. The only fields excluded are what an *import* needs (tuning/room/parts/
  chain_*): those ship per tradition as a new `source` field in
  `traditions/{id}.json` (a verbatim projection of the catalog row, gated by
  `check_api` against drift), fetched only when a tradition is imported — lifting
  the single-file memory ceiling (~3–5k traditions) with no server and no
  per-action lag on browse interactions. *Index, `source`, gates, and the app's
  data layer landed; the build-shell flip is the next phase.*
- **22 canonical umbrella genres added as distinct top-level traditions** (1090 → 1112):
  `pop`, `rock`, `metal`, `country`, `lo_fi`, `jazz`, `blues`, `folk`, `soul`, `reggae`,
  `hip_hop`, `rnb`, `gospel`, `classical`, `electronic`, `house`, `techno`, `ska`, `trap`,
  `dubstep`, `kpop`, `afrobeats`. The catalog had 40+ `pop` and 30+ `metal`/`rock`
  sub-genres but no entry for the bare, most-queried terms — an agent fetching
  `…/api/traditions/pop.json`, or a user searching "Rock", got a 404 on the single most
  likely query. Each is a peer entry (like the existing `funk`/`punk`), modeled on its most
  canonical existing exemplar's config so every id resolves, with era-neutral lineages and
  hand-authored descriptions/exemplars.
- **`umbrella: true` extras flag + staple/neighbor exclusion** (`search.js` auto-staple,
  `score.js` neighbor-bias). Umbrella genres are query endpoints, not real recording
  lineages, so both pools now skip any tradition flagged `umbrella: true`. Without it, the
  axis-central umbrellas became high-scoring staple/neighbor candidates and perturbed 53
  existing sub-genre recipes (e.g. dragging `death_metal`'s Mesa Dual Rectifier to a
  Marshall). With it, every existing recipe is byte-identical (regression 1198/1198, zero
  churn) while the umbrellas stay fully queryable and compile sensible canonical recipes.
- Four new `voice_tradition` variants (32 total) for vocal lineages the palette
  lacked: `sami_joik_tradition` (Nordic Sápmi joik), `andean_quechua_tradition`
  (Quechua/Aymara wayno), `native_american_vocal_tradition` (Plains/Southwest
  powwow & ceremonial), `southeast_asian_folk_vocal_tradition` (lam/mor-lam,
  luk-thung). 20 traditions reassigned off the `modern_pop_vocal_training`
  default onto these. Variant descriptor tokens were tuned to distinctive
  proper-noun stems so the engine's scorer surfaces them only for their own
  region (Sámi/Andean/SE-Asian/Lakota traditions auto-select correctly; spurious
  cross-genre bleed eliminated — verified by sweeping the scorer over all 1090).
- `scripts/audit_coherence.js` (`npm run audit:coherence`): a substantive
  **coherence** auditor that complements `validate` (reference resolution) and
  `audit` (token/descriptor health) by checking that a tradition's fields are
  mutually consistent — the class of issue that passes every structural gate
  because a generic default was stamped early and never customized. Checks:
  archetype↔explicit-medium recording-era clash, voice-multitrack-stack era vs
  medium, stamped `voice_tradition: modern_pop_vocal_training` on traditional
  forms (with palette suggestions), precise non-12-TET tuning contradictions
  (pentatonic/modal correctly excluded), plus advisory environment-collapse and
  single-instrument reports. `--json` / `--full` / `--section=` / `--strict`.
- `scripts/_apply_trad_edits.js`: surgical, id-scoped field editor for
  `05_traditions.js` (one tradition per line). Asserts the prior value and a
  unique, delimiter-anchored match before writing, so an edit can never corrupt
  a neighbouring field (e.g. top-level `tuning` vs the `string_tuning` part).
- `scripts/check_doc_behaviors.js` (folded into `npm run check-docs`, so it runs in
  CI): a third doc gate that asserts the documented *behaviors and outputs* of the
  agent-facing docs, not merely that commands exit 0. `check_docs.js` gates the catalog
  counts and `check_doc_commands.js` gates that every documented command runs — neither
  caught SKILL.md §3f drifting, which kept warning (as "verified") that a bare
  `--diff <a> <b>` "dies" long after `recipe.js`'s `BOOLEAN_FLAGS` made every argument
  ordering work. Each assertion pins one documented behavior to the SKILL.md section that
  states it — the `--diff` arg-order/byte-identity contract, `--swap-variant` exit-2
  rejection, stapling order → lead tradition, the `nearest_neighbor` / `preface_configure`
  outputs cited as "Verified", and arrangement being CLI-only — and fails CI when reality
  diverges (proven against the historical `--diff` regression).
- `scripts/check_api.js` + `scripts/_api_contract.js` (`npm run check:api`, in CI; also
  run at the tail of `npm run build:api` and in the Pages publish): a contract gate over
  the **static API itself** — the agent-facing product (`api/*.json`) that AGENTS.md,
  `llms.txt`, and `index.html` point every external agent at, and which until now had **no**
  automated verification at all. `_api_contract.js` encodes the promises those docs make,
  asserted in two places. (1) `build_static_api.js` now **fails closed**: a tradition that
  won't compile, an incomplete count, an over-ceiling recipe, or an unresolvable `config`
  id makes the build exit non-zero instead of silently dropping the tradition — the old
  `fail++; continue` could quietly publish fewer than the promised 1090, and
  `build_discovery.js` would then propagate the short count into `llms.txt`. (2)
  `check_api.js` re-checks the on-disk artifact: completeness (the "all 1090 in one fetch"
  promise), the ≤1000-char recipe ceiling, `recipe_chars` accuracy, and that **every**
  `config` id (room, archetype, tuning, `inline_chain`, `fx_extras`, instruments + slot
  variants) resolves against the current catalog — which also catches the committed `api/`
  snapshot drifting from `references/`.
- `validate.js` now guards three previously-unchecked tradition fields: `chain_fx`
  (against the fx section) and `chain_amp_guitar` / `chain_amp_bass` (against the
  `amp_make` variant namespace they actually draw from). That gap is what let the
  `fx_`-prefix and wrong-namespace amp ids in the Fixed section below ride along unflagged.
- Two more `check_doc_behaviors.js` assertions: fx_extras render into the recipe (surf
  rock shows its spring reverb + tremolo — the regression guard for the fx fix below) and
  the §3d `belting` lexicon tokens match the doc verbatim.
- **Three standing gates that make the dogfooding self-enforcing** (a promise-coverage
  bijection, two-sided proofs, and artifact reproducibility):
  - `scripts/check_promises.js` + `scripts/_promises.js` (`npm run check:promises`, in
    CI): enforces a bijection across the promises the agent-facing docs make
    (`<!-- @promise: id -->` markers), a registry, and the gates that verify them
    (`// @covers: id` tags). A documented promise with no gate — or a gate covering an
    unregistered/undocumented promise — fails CI. 9 promises, 0 orphans on any side.
  - `scripts/faults.js` (`npm run faults`, new `freshness` CI job): fault injection that
    plants one known defect per gate-class (broken ref, >1000-char recipe, dropped
    tradition, app↔node desync, stale `api/`, silent blend-drop) into isolated temp
    copies and asserts each owning gate exits non-zero. A check you've never seen go red
    is worthless; this proves all 7 are two-sided (0 escapes).
  - `scripts/check_artifact_fresh.js` (`npm run check:fresh`, new `freshness` CI job):
    rebuilds `api/` + `codex.html` and byte-diffs against the committed copy (build
    timestamps normalized), so the published artifact is provably a function of the
    source — killing the committed-snapshot-drift class. Caught a stale committed
    `codex.html` on first run (the file predated the `chain_fx` fix's effect on the
    embedded data; `build:api` doesn't rebuild it); regenerated.
- `build_static_api.js --out` now uses `path.resolve` so an absolute output dir is
  honored (it was `path.join`-ed onto the repo root, silently relocating absolute paths),
  matching `build_html.js`.
- **Voice model expanded with two new articulatory dimensions + an `auto: false`
  explicit-only variant mechanism.** The `voice` instrument gains `voice_vocal_tract`
  (tongue-root / vowel posture: `tongue_root_retracted_dark`, `tongue_root_advanced_bright`,
  `pharyngeal_widened_yawned`, `nasalized_tract`) and `voice_effort` (phonatory effort /
  subglottal pressure: `effort_minimal_undersung`, `effort_projected`, `effort_pressed_maximal`),
  plus a `slow_wide_terminal_vibrato` vibrato variant and an `appalachian_outlaw_folk_tradition`
  vocal tradition. These give native slots to vocal techniques the model previously had to
  cram into `voice_quality` — e.g. "keep subglottal pressure minimal / sing at conversation
  volume or below" (effort) and "pull the tongue root back, target back vowels" (vocal tract),
  which can now coexist with a lowered larynx and fry instead of competing for one slot. To add
  them without perturbing a single existing recipe, every new non-default variant carries
  `auto: false`: `search.js` skips such variants in BOTH the seed pick (`seedFromTradition`) and
  the hill-climb (`variantSwapMoves`), so an optional dimension stays at its neutral
  (empty-descriptor, silently-dropped) default for every tradition unless a caller selects it
  explicitly via `--swap-variant` (which pins it past the search). Verified zero-blast — recipes
  1198/1198, prefaces 79/79, app 56/56, equivalence 8/8, all byte-identical.
- `voice_mechanism_compound` gains `voice_mechanism_supraglottal_rasp_pitch_stable` — a
  controlled supraglottal rasp that rides on a clean core without bending pitch
  (`supraglottal-rasp-clean-core, pitch-stable-distortion, controlled-ventricular-overlay,
  throat-clear-grain`). Every prior supraglottal-grit option baked pitch alteration into its
  descriptors (`subharmonic` / `octave-down-pitched` / `sub-fundamental-buzz` / `screamed`),
  so a deliberate pitch-decoupled growl had no native variant. `auto: false` (explicit-only),
  so zero recipe drift.
- **"Not set" for instrument parts in the composer UI.** The part-variant picker now offers a
  "Not set" chip (mirroring the existing null option on `signal chain` / `environment` stages),
  and the `setPart` handler does `variant || null` like `setTuning`/`setRoom`/`setChain`. An
  unset part contributes no descriptors — both descriptor builders already skip a falsy variant
  id (`app.js` `Variant()` → null guard; `scripts/_card_descriptors.js`), so no engine change was
  needed and browser↔node parity is unaffected (app 56/56, equivalence 8/8).

### Removed
- `scripts/_instrument_asset_map.json` — orphaned since the original import;
  nothing reads it (`fetch_commons.js` reads `_instrument_asset_map_full.json`).

### Changed
- **Founder personal names dropped from maker-lineage descriptors** (the recipe
  "no artist names" contract). The synth / drum-machine / theremin "maker lineage"
  variants in `references/02_instruments.js` embedded a founder's personal name beside
  the already-named brand — e.g. "Moog Robert Moog lineage" → "Moog lineage", and the
  theremin "Moog Music Etherwave … Robert Moog reissue" → "… reissue". Brand + model +
  year + place kept, personal name removed; variant ids unchanged (opaque keys). `api/`,
  `codex.html`, `sitemap.xml`, and the recipe snapshots regenerated from source.
- **`main` is now the canonical / default branch.** Reconciled history so there is one
  source of truth; CI
  and the `sync-pages` auto-publish target `main` (the live Pages / Render line).
- Tradition defaults refined (61 traditions; recipe outputs re-snapshotted, all
  regression/equivalence gates green, `codex.html` rebuilt):
  - **Recording-era coherence (21):** corrected anachronistic `chain_archetype`
    labels and the explicit medium/voice-multitrack stamps that contradicted
    them — e.g. modern digital genres (reggaeton, merengue urbano, bachata,
    cumbia electrónica, sertanejo universitário, reggae fusion) no longer carry
    1950s Kingston/Havana tape archetypes; vintage forms (Lebanese tarab-pop,
    Sahel praise) no longer carry a modern-DAW archetype over a researched tube
    chain; Minneapolis synth-funk moved off a 2010s Melodyne stack.
  - **Vocal-tradition defaults (43):** replaced the catalog default
    `modern_pop_vocal_training` with the accurate vocal lineage on clearly
    traditional forms — Sardinian/Corsican/Balkan polyphony → Mediterranean
    demotic, Irish/Breton lament → sean-nós, Scottish/Hebridean → Gaelic,
    Japanese/Korean folk → min'yō/minsogak, Maghrebi/Levantine art-song → maqām,
    Yoruba dirge → Yoruba tonal, sacred-steel/prison-song → gospel. Heritage-named
    but modern-pop-sung genres (baroque pop, mandopop, Greek rock) were left as-is.

- Project scaffold: `package.json` (declared dev dependencies, `npm run` command
  surface, `engines.node >= 22`), committed lockfile, ESLint flat config, Prettier,
  `.gitignore`, `.editorconfig`, `README.md`, this changelog, and `LICENSE`.
- `src/app.js` and `src/index.template.html`: the browser application is now
  first-class, lintable source. The build assembles `codex.html` by injecting the
  data block, the family-parts merge, and the app into a single `<!--@CODEX_BODY-->`
  marker.
- `scripts/_merge.js`: one source for the instrument family-parts merge, shared by
  the Node loader and the build (it had been written twice).
- `scripts/app_recipe_regression.js` + `tests/app_recipe_snapshot.json`: snapshot
  regression for the browser recipe path (`makeCard` → `compileStack` /
  `compileRecipeStack` across all four formats), wired into `npm test` and the build.
- `build_html --check` now asserts a hard per-`<script>` byte ceiling in addition to
  parsing the embedded data; documented exit codes.
- `.github/workflows/ci.yml`: lint, validate, audit, regressions, build (with byte
  check), and UI reachability on every push and pull request.

### Changed
- `tests/ui_capability_inventory.md` (relocated from `docs/`): it is reachability-test
  input, not documentation.
- `check_docs.js` scoped to the canonical manifest (`SKILL.md`); prose docs and test
  fixtures are excluded.
- Splitter budgeting renamed `maxChars` (it measures characters); the real byte limit
  is enforced by the `--check` assertion.
- `ui_reachability_check.js` uses Playwright's bundled Chromium — removed the hardcoded
  browser path and the absolute `require`.

### Removed
- About 45 dead or vestigial files (~830 KB): `scripts/_one_off/`, orphaned scripts,
  archived audit outputs, and the legacy `docs/plans/` planning tree.
- The `--extract` template-reconstruction bootstrap from `build_html.js`; templates are
  required source.
- Dead code: a duplicate object key, several unused locals and parameters, and a dead
  token-set chain in `build_variants.js`. `npm run lint` is clean.

### Fixed
- **Browse-traditions search now ranks by match locus, not catalog order.** Typing a
  genre returned every tradition whose name/lineage/description merely *contained* the
  term, rendered in raw catalog-array order — so the exact title (e.g. `Pop`) sat
  hundreds of rows below prose mentions ("…Selena-era pop-conjunto…"), and newly-appended
  umbrellas sorted dead last. Results are now tiered: exact name → name prefix → name
  substring → lineage/description only, with shortest name first within a tier. (`src/app.js`,
  browser-only; recipe output and the static API are unaffected.)
- Two false-positive `tandem` gates (flagging source untouched by data work):
  the card-descriptor-semantics gate now strips comments before scanning the
  HTML embed for `match_tokens` (the injected `harvestDescriptors` core carries
  a "NOT match_tokens" comment); and the inline-SVG gate now allowlists
  `glyphSvg()`, the tradition glyph/emoji renderer (a hand-rolled SVG renderer
  like the already-allowlisted viz functions, not an `icon()` bypass).
- Delete-workspace used native `confirm()` (which browsers can suppress in the embed) —
  it now uses the app's `confirmDialog`.
- `saveWS` and `delWS` now guard `window.storage` symmetrically (each early-returns on
  `!window.storage`; reads go through `safeGet`'s try/catch wrapper).
- `scripts/expand.js` truncated piped JSON at the OS pipe buffer (~64 KiB): each success
  path did `console.log(bigJSON); process.exit(0)`, and `process.exit()` tears the process
  down before a large async stdout write drains to a pipe — so `expand.js --tradition
  <id> | jq` lost everything past byte 65524 while still exiting 0 (a file redirect was
  unaffected). Success paths now set `process.exitCode` and let the event loop flush
  stdout; the flag dispatch is an `if/else-if/else` chain so they no longer fall through
  into the usage error. Exit codes unchanged (0 success / 2 error).
- Corrected two stale SKILL.md dogfooding notes the code had outrun: §3f no longer claims
  a bare `--diff <a> <b>` "dies" (every argument ordering is byte-identical, now gated by
  `check_doc_behaviors.js`), and §3h no longer says jsdom is "already installed" — the
  headless rich-recipe path needs `npm ci` first, and a fresh clone fails with "Cannot
  find module 'jsdom'" even from the repo root.
- **18 traditions silently dropped their intended fx.** Their `chain_fx` carried
  `fx_`-prefixed ids (`fx_spring_reverb`, `fx_chorus_pedal`, `fx_tape_echo`, …) that don't
  exist in the fx section — the real ids are unprefixed (`spring_reverb`, `chorus_pedal`,
  `tape_echo`). `translate` (and the browser `compileStack`) resolve fx by exact id and
  silently `continue` past a miss, so the period-correct fx never rendered: surf rock
  without its spring-reverb tank, dub without its plate reverb, honky-tonk/bakersfield
  without spring reverb + analog delay (27 occurrences across bakersfield,
  british_invasion_rb, city_pop, country_rock, detroit_techno, dream_pop, dub, honky_tonk,
  krautrock, madchester_baggy, merseybeat, midwest_emo, new_wave, post_punk, reggae_roots,
  space_rock, surf_rock, synthpop). Stripped the bogus prefix; those recipes now render
  their fx, and `validate.js` + `check_api.js` make this class of broken ref fatal.
- `modal_jazz.chain_amp_guitar` used a chain-`amp`-section id (`amp_fender_twin_blackface`)
  in a field that resolves against the `amp_make` variant namespace, so its guitar amp
  silently never applied; corrected to `amp_american_fender_blackface` (the same Fender
  Blackface Twin). Surfaced immediately by the new `validate.js` amp guard.
- `recipe.js` blends silently dropped unknown tradition ids. The primary id (and every
  `--exclude-instrument` / `--add-instrument` / `--swap-variant` id) was validated and
  rejected with exit 2, but staple ids in `--traditions a,b` and the secondary in
  `--diff a b` were passed straight to `seedFromTradition`, which skips an unknown
  staple — so `--traditions afrobeat,typo` or `--diff afrobeat wrongid` produced a
  plausible recipe that silently omitted the requested genre (exit 0), quietly breaking
  the blend promise. Now every tradition id is validated up front (exit 2, offending id
  named) and `--diff` rejects a stray third positional. Found by an alpha/beta CLI sweep.

## [1.0.0]

- First fully-verified cut: 1,090 traditions, 421 instruments, 256 rooms, 22 chain
  archetypes, 21 production aesthetics. Reference integrity clean, recipe and preface
  regression green, single-file `codex.html` reproducible from source.
