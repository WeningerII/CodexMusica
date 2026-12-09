# Session workflow: integration and verification scope

This document states the current contracts of the connector session workflow
(the native SDK client, the CLI, lyric grading and revision, and recipe rendering
and edits), its boundaries, and the scope of its verification. Local verification
is not a hosted deployment receipt or a successful paid forty-minute kitchen
qualification.

## Current contracts

* Native SDK client: new lyrics default to creation mode and use the same
  sweep → program plan → screen → exact-draft grade → revise receipt checks as
  the Gemini host. A model cannot replace the plan with a hand-authored mandate.
  Discovery is available, and an explicit host `phase: 'edit'` permits
  work on an existing song. In the maintained client only the host selects that
  phase; tool arguments cannot. On the shared `/mcp` endpoint a remote host has
  no other channel, so `begin_lyrics`'s `phase` argument selects it for the
  session, and the tool's description says edit is only for lyrics the user
  supplied. The server enforces the creation receipts for `create`; it cannot
  tell whether a host chose `edit` honestly.
* Native continuation: the host stores the exact returned state and run arguments,
  restores them on subsequent calls, rejects conflicting continuation fields,
  and serializes workflow calls. Public surface metadata cannot mutate authority.
* CLI: `--session-file=FILE` is required for creation calls and carries those
  executed receipts across reconnects. Session files contain private continuation
  capabilities; writes are atomic and mode 0600. One process owns a session file;
  concurrent processes writing the same file are not supported.
* Saved receipts and the planner: a session file is checked at load for its
  version, contract number, task and phase, not for the planner it was saved
  under. Beside a new song's `lyric_revise` the client therefore sends the hash
  of the plan its receipts record. The tool rebuilds the seed's plan before its
  loop starts; when the planner now builds another plan, nothing is run, the
  call returns the stale-plan refusal naming `lyric_plan`, and the receipts
  mark the plan stale, as a grade that finds the same thing does. The hash
  rides in the request's `_meta` under `codexmusica.com/expected-plan-sha256`,
  never in the arguments; a host that calls the raw tools itself may send it
  on `/mcp/lyrics` or on `/mcp` without a `session_id`. The tool compares it
  with the plan it builds from that call's own settings, so such a host sends
  the revise the settings its plan was made with; the tool's refusal names
  both ways the two can differ (the planner changed, or the settings are not
  the plan's). A plan step that gives no plan also stops a call that sent the
  key: when the planner refuses the settings, the refusal carries the same
  code and the planner's first line, and the receipts mark the plan stale and
  name `lyric_plan`; when the step ended any other way (it died, or it
  stopped for something that is not the planner's refusal), its own verdict
  is returned and no run is started.
* Declared-blueprint revision renders section/meter headers through the same
  header builder as generated plans. Repeated section names are matched by their
  start bar as well as name. Current revised words replace blueprint placeholder
  text. No meter is invented for a blueprint that omits one.
* Placement checking forwards the declared dictionary/G2P fallback into its
  English reader. The separately calibrated density/prominence bands keep their
  registered reader. Guessed pronunciation is still an assumption, not a verified
  pronunciation of a person's name.
* An authenticated partial grade is described as incomplete measurement, rather
  than as the harness not answering. Certification remains false.
* Rich compression retains explicitly pinned part descriptors before stock
  descriptors. Browser technique edits create pins too; a subsequent material
  edit cannot quietly discard that earlier choice. Other formats retain their
  own rendering policies.
* Recipe responses disclose explicit descriptors/prefaces absent literally from
  the output, and identify the shared environment card. These are text-presence
  checks, not proof of acoustic rendering or per-instrument attribution.
* `move_instrument` reorders existing cards without rebuilding them. Omit `before`
  to put the selected card first: its tradition leads the header, and the
  environment moves with it only if the card has one (the recipe renders the
  environment of the first card that has any).
* Final recipe renderers enforce even limits smaller than their genre header.
* Sweep predicates accept `sections.verse`, `min_lines.verse`, and
  `max_lines.verse`, and corresponding names for every declared section function.
  These filter generated plans; they do not rank them,
  privilege a meter, or derive lyrics from a recipe.
* The test corpus reader closes its input file explicitly.

## Native CLI usage

Use the same session file throughout a new song:

```sh
node scripts/connector_client.mjs --task=lyrics --session-file=/tmp/song-session.json --call=lyric_sweep --args-file=/tmp/sweep.json --out=/tmp/sweep-result.json
```

Continue with plan, screen, grade and revise using that file. For pasted-song
editing, explicitly choose `--phase=edit`. SDK users retain the connection, or
privately persist `connection.snapshot()` and supply it as `session` on reconnect.
This is trusted host state, not a tool argument to offer the model.

The raw MCP endpoints (`/mcp/recipe`, `/mcp/lyrics`, and `/mcp` called without a
`session_id`) still expose independent tools with caller-managed state and no
creation order. MCP cannot observe user intent or prevent a third-party host from
ignoring its instructions or printing text without calling it. Mechanically
enforced creation order comes from the maintained client, the Gemini host, or a
`/mcp` session opened with `begin_lyrics` in phase `create`. A local MCP replay
exercises real tools and graders but does not certify a particular external
host's integration.

## Boundaries that must not be disguised as fixes

* `class:ASSONANCE` is the harness's graded nucleus-agreement class. It is not
  exact vowel identity. Changing the class threshold without recalibration would
  be a different, unverified instrument. Full-line anchor-span searches can differ
  from standalone screening, which the tool itself states.
* Low fallback guesses at a name's pronunciation are not biographical evidence.
  If pronunciation uncertainty, such as an unresolved homograph, leaves a
  requested obligation unjudged, the grade remains uncertified and `blocking`
  names it. An explicit occurrence reading can resolve that uncertainty; the
  reported coverage and findings determine what remains. Guessed names are not added to the dictionary merely to get a green
  result.
* The legacy FINISHED stamp denotes a loop stop, and includes its exit and
  uncertainty. It is not certification. Consumers must use the authenticated
  `certified`, coverage, findings, and completion receipt rather than the word
  FINISHED alone.
* Room, chain, stereophonic/panoramic words and turntable descriptions are a text
  recipe. There is no rendered audio here from which to establish a perfect mix,
  performed meter, catchiness, or emotional impact.
* The 1000-character ceiling cannot preserve an unlimited number of instruments
  and explicit details. Missing literal descriptors are disclosed, not silently
  called successful customization. Catalog preface IDs retain their canonical
  spelling.

## Repeatable verification

`npm run test:session:repairs` exercises real MCP creation receipts/reconnection,
reordering, descriptor-loss disclosure, partial measurement status, blueprint
headers, function-specific predicates, and meter fallback.

The draft replay (`npm run qualify:session:workflow`) was removed on purpose in
#902, with its `moonshots-pronunciation-replay` evidence. It replayed a
checked-in draft written to a native-form plan. A new song's form is now a
catalog form, so the replay cannot run on the new-song path, and it was retired
as a qualification. The checked-in draft and an uncertified replay of it were
kept in `docs/session-repair-evidence/` as records; that folder was deleted
2026-12-09 and remains in git history.

See [pronunciation-choices.md](pronunciation-choices.md) for the occurrence-reading
implementation, regression evidence, and certification limits.
