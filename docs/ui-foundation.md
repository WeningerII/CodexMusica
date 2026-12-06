# UI foundation — shared shell, theme, recipe workspace and page boundaries

This is the contract between the shared foundation and the four page owners
(Genre, Instrument, Map, Lyrics) of the Codex Musica redesign. It records what
the foundation implements, the interfaces pages build on, which files each
owner may change, and what remains page work. ~~The four final page layouts are
**not** built yet;~~ The four page layouts are built (`src/pages/genre.js`,
`instrument.js`, `map.js`, `lyrics.js`; 2026-11-19); every capability the earlier pages had is still reachable.

**Cohesion.** The four page references are one product. Every page owner studies all
four (branch `claude/ui-design-refs`), not only its own. An element that appears on more
than one page — Your recipe and its rows, Listen, Add, Edit, Recording environment,
Recipe preview, panel headers, chips, list rows — is built the same way everywhere,
from the shared `.cm-*` components and `--cm-*` tokens. A page that needs such an
element to change asks the integration owner; it does not restyle it locally.

One integration owner holds the shared files below and merges page work.
Page owners do not redefine themes, navigation, the recipe engine or session
behaviour; they ask the integration owner for a shell change instead.

## Files and owners

| Owner | Files |
|---|---|
| Shell (integration owner) | `src/workbench.js`, `src/workbench.css`, `src/theme.css`, `src/theme.js`, `src/layout.js`, `src/layout.css`, `src/index.template.html`, `scripts/build_html.js`, `scripts/build_atlas_standalone.js`, `scripts/check_ui_foundation.js` and the other UI gates |
| Canonical engine (integration owner) | `src/app.js` — cards, parts, prefaces and cascades, rooms, tunings, chain, compilation, history, saves, dialogs, chat. Pages call it; they do not fork it. |
| Genre page | `src/pages/genre.js`, `src/pages/genre.css` |
| Instrument page | `src/pages/instrument.js`, `src/pages/instrument.css` |
| Map page | `src/pages/map.js`, `src/pages/map.css`, `atlas.html`, `src/atlas.js`, `src/atlas-tiles.js`, `src/map-ui.js`, `src/map.css` |
| Lyrics page | `src/pages/lyrics.js`, `src/pages/lyrics.css` — lyric workflows go through the existing chat contracts in `src/app.js`; `lyric-harness/` is not UI code |
| Shared, each owner adds its own entries | `tests/ui_capability_inventory.md` |

`codex.html` is generated (`CODEX_OUT_DIR="$(pwd)" npm run build:html`) and
byte-checked by `npm run check:fresh`; never edit it by hand.

Load order in the page: theme boot (in `<head>`) → template styles →
`src/theme.css` → `src/workbench.css` → `src/pages/*.css` (genre, instrument,
map, lyrics) → `src/layout.css`; scripts: catalog data → `src/layout.js` →
`src/app.js` → `src/workbench.js` → `src/pages/*.js`.

## Page interface

A page registers once, at load, from its own file:

```js
uiRegisterPage({
  id: 'genre', // one of genre | instrument | map | lyrics
  recipe: 'sidebar-right', // every page: Your recipe's one home ('sidebar' and 'dock' remain, unused)
  recipeFolded: false, // optional: true for a reading page (Lyrics, Library), whose fold starts folded
  mount(surface) {}, // build the page once inside <section id="surface-genre">
  render() {}, // show current state; called on every visit and refresh
  leave() {}, // optional: cancel page-owned pending work before switching to another page
  route(sub, { pop }) {}, // optional: show the sub-route after '#genre' ('/…' or '?…', '' for none)
  currentRoute() {}, // optional: the sub-route a nav click resumes at
  layout() {}, // page-specific UILayout panes, once, after the shell's
  resetLayout() {}, // extra work for Reset layout
  escape() {}, // close what this page opened (last in the Escape order)
  actions: { 'genre-branch': (id, button, event) => {} }, // data-ui="…" handlers
  imports: { library: (envelope) => {} }, // optional: what the page accepts from another page
  holdsEngine: false, // optional: true for a page that draws before the workspace (below)
});
```

The shell refuses an unknown route, a second registration, an unknown `recipe`
presentation (`UI_RECIPE_MODES`: `sidebar`, `sidebar-right`, `dock`), and an
action name the shell or another page already owns. Route order, labels, icons and colours
are the shell's (`UI_ROUTES`); deep links are `codex.html#genre|instrument|map|lyrics`
and `codex.html?trad=<id>` (opens that tradition's Genre detail once and leaves the
URL; adds nothing; an explicit `#section` wins).

A route hash is `#<view>` optionally followed by a sub-route that starts at the first
`/` or `?` (`uiRouteOf`). Only a page with `route()` has sub-routes: navigation hands
it the sub-route, a hashchange within the page calls `route(sub, { pop: true })`
without re-navigating, and a nav click resumes at `currentRoute()`. A page without
`route()` always shows a bare `#<view>`.

**Deferred workspace boot.** A build may defer the workspace on some routes
(`CODEX_DEFER_BOOT`, which only the flagged Library build declares, for `#library`).
On such a boot the page draws before the boot index and the instrument engine are
fetched. The workspace boot (the boot index, the engine only if a saved session has
cards, then the held boot steps in their original order) starts on the first
`uiEnsureWorkspace()`. Until it has finished:
- a page without `holdsEngine` shows its mounted skeleton and draws once the
  workspace is in;
- a workspace control (any button outside the nav, a `holdsEngine` page, the More
  menu and the theme) is held with `aria-busy` and clicked again once the workspace
  is ready;
- autosave writes nothing.

While a `holdsEngine` page is shown, the engine is not started; the first visit to
any other page starts it. Every other route boots exactly as before.

## Shell APIs pages may use

| API | Contract |
|---|---|
| `uiNavigate(view, { push, sub })` | Show a section. `push: true` for a user's own navigation, so Back/Forward step between sections. `sub` is the sub-route for a page with `route()`; left out, its `currentRoute()` is used. |
| `uiSubroute(sub, { push, state })` | A page records its own sub-route without a re-render: `push` for a step the user would go Back from, replace otherwise; `state` travels in `history.state`. |
| `uiRouteOf(hash)` | `{ view, sub }` of a route hash. |
| `uiOpenInLyrics(envelope)` | The Library's in-page handoff: awaits `uiEnsureWorkspace()`, then hands one `codex-musica.library-import` envelope to the importer Lyrics registered (`imports.library`). Lyrics validates it, commits a durable draft with its receipt and opens it, pushed so Back returns to the reading. Text only; nothing reads or writes the recipe. Rejects when the import fails, so the caller can offer the file download instead. |
| `uiEnsureWorkspace()` | Resolves once the workspace is booted, starting a deferred boot's workspace on first call (see "Deferred workspace boot"); a failure is forgotten, so the next call asks again. Resolves at once on any other boot. |
| `uiAddGenre(id)` | Add a genre's configured ensemble to the shared recipe through the canonical import. Resolves `{ added, expected }`; refuses a second concurrent addition; the toast offers Undo (refused if later changes followed) or Retry. |
| `uiAddInstrument(id, { configure, message, destination })` | Add one instrument through the canonical picker path, to `destination` (a genre id, or `''` for an independent instrument; left out, the Instrument page's "Add to"). Resolves to the added card, or `null` when nothing was added. `configure(card)` runs on the new card before its history entry (one Undo removes the configured addition); `message(card)` words the success toast. |
| `uiOpenEditor(cardId)` | Open the shared editor on a card. |
| `uiSaveLyrics()` | Commit `#lyrics-draft` to the session (`app.lyrics`) and autosave. |
| `uiNewTask(domain)`, `uiChatOpen()` | Start or open the one AI writer (`recipe`, `lyrics`, `lyrics-edit`). |
| `uiButton(action, label, icon, extra)` | A labelled button with an icon; `data-ui` routes the click. |
| `listenLink(name, instrument)` | The external YouTube search link ("Listen"). There is no native player. |
| `uiRecipeGenres()` | The genres in Your recipe, in first-card order. |
| `uiCount(n, one, many)` | A count and its noun (`1 genre`, `1,000 lines`). |
| `uiTabIndex(key, index, count)` | WAI-ARIA tab roving: the tab a Left/Right/Home/End key moves to, or `-1`. |
| `uiDownload(name, text, type)` | Save text as a downloaded file. |
| `uiEmptyState({ title, text, actions, tone })` | Empty, no-results and failure blocks (`tone: 'danger'`), with recovery actions. |
| `uiFocus(el)`, `uiFind(selector, key, value)` | Focus return helpers (match by `dataset`, no `CSS.escape`). |
| `showToast(message, kind, action)` | `kind` `success`/`error`; `action` `{ label, run }` adds one button. |
| `UITheme` | `preference()` (`system`/`light`/`dark`), `theme()` (resolved), `set(pref)`, `onChange(fn)`, `token(name, fallback)` for canvas drawing. |
| `UILayout` | `splitter({ side: 'left'|'right'|'top' })` (drag, arrows, Home, End, double-click), `floating`, `anchor`, `remember(key, initial)`, `refresh`, `reset`, `tooltips`. |
| `uiRowsHTML(prefix, groups, { tile, noun })`, `uiRowsJumpHTML(prefix, groups, { label, noun })`, `uiTile(card)` | Browse rows (Genre and Instrument's default layout): one horizontally scrolling row per `{ key, label, items }` group, headed by its label and count, with ‹ › on desktop; a row gets its cards (`tile(item)`, usually `uiTile`) only when near the screen, 30 at a time, more as it scrolls. `uiTile` is a photo (width from its proportions) with name, one line and ⋮; the photo and name run the page's `open` action, and Listen, genre Add, the in-recipe ✓ (which removes), and the photo credit show over the photo on hover, focus or touch. The labeled instrument Add is visible at rest. The jump bar scrolls a row under itself and marks the one in view. Bracket a repaint with `const keep = uiRowsKeep(host)` … `uiRowsRestore(host, keep)` so rows keep their place, length and focus. Styles: `.cm-rows-*`, `.cm-tile-*` in `src/workbench.css`. |
| `uiPhoto(img, { name, full, credit, href })` | A catalog photo that enlarges: wraps the page's own `<img>` in a button ("Enlarge photo of <name>", `data-ui="lightbox"`) that opens the shell's photo lightbox — the photo large over the dimmed page with `credit` linked to `href`; `full` is the full image, tried when no larger Commons rendition of the thumb loads. One click anywhere, Escape or Back closes it and focus returns to the photo. A row puts the photo beside its own button, never inside it. Styles: `.cm-photo`, `.cm-lightbox` in `src/workbench.css`. |

State: `app.*` (src/app.js) is the recipe and session — cards, selection,
history, `workspaceName`, `lyrics`. `UI.*` is shell state; `UI.genre`/`UI.genreNode`
belong to Genre, `UI.instrumentFamily`/`UI.instrumentClass`/`UI.instrumentPreview`
to Instrument. Pages keep any other state private to their file.

Session formats are unchanged and must stay so: autosave `codex-workbench-v1`
(version 1) plus the per-tab recovery copy `codex-workbench-recovery`; named
saves `codex:ws:*` indexed by `codex:list` (schema 2); export version 3; the
legacy keys still load. Layout preferences live under `codex-layout:*` and
never enter the session. The theme preference is `codex-theme`.

## One recipe workspace

`#workspace-sidebar` is the only recipe panel and `#workspace-detail` the only
editor, on every route. Nothing copies or snapshots them. The panel is headed
"Your recipe"; a tradition's stock recipe on the Map is labelled "Default
recipe" and is a different object (copying it never touches Your recipe).

- `recipe: 'sidebar-right'` (the default, and what every page uses) — a column
  on the right of the page: resizable from its left edge (its width is its own
  remembered preference), collapsible to a rail at the right edge. Moving
  between pages never moves it. The building pages (Genre, Instrument, Map)
  share one remembered fold; the reading pages (`recipeFolded: true`: Lyrics,
  Library) share a second that starts folded so the song and the text keep
  their width. The editor opens between the page and Your recipe; from 900 to
  1250 px it overlays the page instead. Folding and opening animate with
  Material 3's motion tokens (`--cm-motion-*` in `src/theme.css`, copied from
  `@material/web`): opening decelerates over 400 ms, folding accelerates over
  200 ms, and reduced motion keeps a short fade.
- `recipe: 'sidebar'` — the same column on the left. No page uses it.
- `recipe: 'dock'` — no page uses it — a compact strip under the page, 220 px by default so the page — the map — keeps the screen: the
  header row carries the session name, counts, Autosaved, AI recipe and Open
  full editor; below it the recipe rows | Recording environment and Suggestions
  | Recipe preview (one line) and Copy recipe, each column scrolling on its own.
  Resizable from its top edge (drag or Up/Down, 220 px to 70 % of the
  workspace), collapsible to its header. The editor opens beside the page.
- Below 900 px — the Recipe sheet (header button). Its toolbar carries AI
  recipe, Add genre, Add instrument and Close; the recipe bar (count, Undo,
  Redo, Copy recipe, expand) is pinned to its bottom. It is the same on every
  page: it rises from the bottom edge to three quarters of the space under the
  header, so the page above stays usable, and takes the whole height while the
  instrument editor is open in it or on a short landscape screen.

What the panel shows, in every presentation (page owners do not restyle it;
ask the integration owner):

- **Header** — "Your recipe", the Autosaved status (the header's `#ui-autosave`
  stays the live region and steps aside visually while the panel shows it),
  Filter instruments (reveals `#sidebar-filter-input`; closing it clears the
  filter), collapse.
- **Session** — the name with its rename pencil, and "n genres · m instruments".
- **Genres** — each genre a card: drag grip, glyphs, name (the collapse toggle),
  Primary on the first, and a … menu: Make primary genre, Move up, Move down,
  Remove genre. Each instrument row: icon, catalog name, its current character
  word, **Edit** (opens the editor on it) and a … menu: Duplicate, Pin to top,
  Move to genre…, Explore variations, Find similar instruments, Remove — each
  the editor's own command (`handleAction`). Rows still drag to another genre,
  and genres to a new order. "+ Add instrument" adds to that genre; below the
  genres, Add another genre (`#btn-traditions`) and Add independent instrument
  (`#btn-add`).
- **Suggestions for this recipe** — the existing suggestion (a genre close in
  sound to the primary, Try another, Add), closed until opened.
- **Recording environment** — Room, Tuning and a Signal chain summary of the
  card the recipe's environment is really rendered from (`envCardOf`, the rule
  every output format uses), labelled "From <instrument> · <genre>". Each row
  opens the editor on that card at Environment (Room and Tuning with their
  picker open) or Signal chain.
- **Recipe preview** — the format (Rich, Tags, Prose, Compact; the same
  `app.recipeStackFormat` the full-recipe dialog uses), the first lines with a
  control to show all, "n / 1,000 characters", Open full recipe, and Copy recipe
  (copies the format shown).
- **AI recipe** — opens the one AI writer; "Describe a change to this recipe…"
  sends the request with the current recipe attached (as Lyrics' "Use current
  recipe" does). The writer's reply is offered with its own "Use recipe", which
  Undo reverses.

Menus in the panel are `[data-menu-toggle]` buttons naming a hidden
`role="menu"` element through `aria-controls`; the shell opens one at a time
beside its trigger, moves between items with Up/Down/Home/End, and closes it on
an item, a click elsewhere or Escape (first in the Escape order, focus back to
the trigger). A page may use the same pattern for its own menus.

The editor's tabs are Character, Parts, Environment, Signal chain and Output
(ids `preface`, `parts`, `env`, `chain`, `stack`).

## Theme

`src/theme.js` resolves Light, Dark or System before the first paint (inlined
in `codex.html`, blocking in `atlas.html`), stores it, follows the system live,
and reaches the atlas in the Map through the storage event or a postMessage.
The setting is in More → Theme.

Use tokens, never literal colours: `--cm-canvas`, `--cm-surface`,
`--cm-surface-subtle`, `--cm-surface-sunken`, `--cm-surface-overlay`, `--cm-text`,
`--cm-text-secondary`, `--cm-text-muted`, `--cm-border(-subtle|-strong)`,
`--cm-accent(-soft|-text)`, `--cm-link`, `--cm-focus`, `--cm-emphasis`, status
tones `--cm-success|warning|danger|info` with `-soft` and `-text`, the palette
`--cm-red|orange|amber|green|teal|blue|indigo|violet|pink`, section colours
`--cm-route-*`, map colours `--cm-map-*`, shadows `--cm-shadow-1..3`, and the
type, radius and size tokens. Dark surfaces are neutral (equal R, G, B); the
gate fails on a hue. Colour never carries meaning alone: status is icon + word.

Shared components (in `src/theme.css`): `.cm-btn` (+ `-primary`, `-tonal`,
`-outline`, `-danger`, `-icon`), `.cm-input`, `.cm-select`, `.cm-search`,
`.cm-tab`, `.cm-chip` (`aria-pressed`), `.cm-menu`, `.cm-segmented`,
`.cm-accordion`, `.cm-status` (`data-tone`), `.cm-empty`, `.cm-panel`,
`.cm-scrim`. Page CSS scopes its rules to `#surface-<page>` or to its own
classes and does not restyle shell selectors (header, workspace grid, recipe
panel, editor, dialogs, AI writer).

## Layers, keyboard and focus

Escape closes the topmost layer only and returns focus to what opened it: an
enlarged photo (`uiPhoto`; it owns its Escape), a dialog (src/app.js), then an open … menu in Your recipe, then More, the AI writer, the Recipe sheet (below
900 px), the editor, then the page's own `escape()` (Genre: the inline tree,
then a genre's detail; Instrument: the preview). Back and Forward step between
sections. Dragging keeps working and every drag has a keyboard or button
alternative; splitters widen for touch.

## Lifecycle states the foundation provides

- Loading: the catalog boot shows "Loading the catalog…" instead of the
  unwired legacy header; the Map shows "Loading the map…" until the atlas loads.
- Failure and retry: a failed catalog boot shows its Reload; a failed genre
  fetch offers Retry; the AI service status keeps its Retry.
- Empty: a new session shows what to do in Your recipe; no-results says which
  constraints are in force and offers to clear each.
- Success and partial addition: the import toast names the count when only
  part of an ensemble arrives ("Imported n/m instruments from …"), and the
  Map's link reads "Added n of m instruments · Add again".
- Session: Save (a named copy), Saved sessions (load, independent copy, delete)
  and the Autosaved status are separate. The status says Autosaved only after a
  real write, "Not autosaved" when another tab owns the session (Keep this
  session / Export), "Autosave failed" when the browser refuses.
- Undo/Redo step through session changes (recipe, name, lyrics); text fields
  keep their own Ctrl/Cmd+Z.
- AI writer: Connecting / unavailable with Retry, running, a request running in
  the other writer, saved runs and recovery — unchanged from `src/app.js`.

## What remains page work

Nothing below is implemented by the foundation. Each item needs real wiring,
an entry in `tests/ui_capability_inventory.md`, and a gate where it is a claim.

- **Genre** — the reference layout (Browse column, full catalog,
  recipe sidebar on the right, as on every page); Rows/List; "Find a sound" with the 13
  characteristics as applied, clearable controls; Overview / Sound profile /
  Instruments / Similar sounds / Background tabs; recordings and references
  only from real sources; an explicit destination when adding one instrument
  from a genre's roster (today it follows the Instrument page's "Add to").
- **Instrument** — catalogue and full-settings inspector (the inspector takes
  its column only while an instrument is open); configure-before-add that carries the shown
  variants into the named destination; "Not set" and expanded materials in the
  inspector; the 15 sound-property filters as disclosures; Similar instruments
  in the inspector.
- **Map** — contextual Genres / Routes / Collections panel, the tradition
  inspector, location chooser polish, marker and legend colours that agree
  (the atlas reuses ten hues across its 26 root groups), Map information and
  provenance,
  and reflecting the current exclusivity rules (a route clears filters; a
  collection or search can replace other selections) without implying combined
  behaviour.
- **Lyrics** — the document with sections and outline, one active review
  decision with Check & apply against the current draft, pronunciation input,
  coverage, history and safe recovery, writing tools; all through the existing
  lyric contracts (see `docs/pronunciation-choices.md` and
  `docs/workflow-recovery.md`).

## Verification

```sh
npm run check:ui          # this contract, in Chromium (theme, one workspace, layers, states)
npm run check:mobile      # phone layout, touch targets, drag and drop
npm run reachability      # every inventory entry resolves
node scripts/check_layout_usability.js
node scripts/check_workbench.js
```

`npm run check:ui` is two-sided: `scripts/faults.js` plants a theme applied
after the first paint and a Map without Your recipe, and the gate must fail on
each.
