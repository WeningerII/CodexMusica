# Lyric Harness MVP

Declaration-driven rhyme engine. The model proposes; this grades. Nothing is
scored without an explicit declaration (dialect, anchor rule, channel weights,
band thresholds) — print it with `python3 lyric_harness.py declaration`.

## Setup
~~Python 3.8+, no dependencies. First run downloads CMUdict (~3.5 MB) and a 20k
frequency list beside the script.~~ STRUCK 2026-09-01 (`MISSING.md` M-188):
three readers of that day's audit were stopped at exit 1 by the dependency
this sentence said did not exist. There are two rosters, and which verb is on
which side is MEASURED by `quality/test_verbs.py` §47 with the resources
hidden, not declared here:

- **~~26 of the 32~~ ~~27 of the 34~~ 28 of the 35 dispatched verbs never reach
  the slop floor** (RE-COUNTED 2026-11-03: the dispatcher has 35 verbs;
  `normalize-numbering` joined on this side — `quality/test_verbs.py` §47
  measures it answering clean with the resources hidden. 2026-09-26: `recover`
  joined on this side and `tryline` on the other — with `--seed=` and the
  resources hidden it REFUSES at exit 2 for the tagger, measured) — `score`,
  `candidates`, `meter`, `scheme`, `chains`, `graph`, `plan` (and
  `plan --sweep`), `readability`, `relations`, `fit`, `grid`, `function`,
  `types`, `capacity` and the rest — and run on the standard library over
  CMUdict, ~~which the first run downloads (~3.5 MB;~~ which must be staged
  once beforehand with
  `python3 -c "import lyric_harness; lyric_harness.fetch_data()"` (~3.5 MB; a
  run never downloads it, and a missing copy is refused as
  `LEXICAL_ASSET_MISSING`, 2026-11-19; the frequency list ships in
  the repo as `data/opensubtitles_en_50k.tsv`).
- **The ~~six~~ seven GRADING verbs — `song`, `brief`, `verify`, `revise`,
  `screen`, `finish`, `tryline` — reach the floor**, which needs the `nltk`
  package and the current
  POS-tagger model. Stage the production resources once:

      python3 -m pip install nltk && python3 quality/fetch_data.py --runtime

  Full research features additionally need concreteness norms; opt in with
  `python3 quality/fetch_data.py --research`. Retired tagger/Punkt source records
  live in `quality/archive/retired-lexical-assets.json`; neither current profile
  installs those packages. Research norms are not part of normal setup or the
  production image. Missing requested resources
  produce exit 2 with the matching staging command.
  CI runs on Python 3.11 (`.github/workflows/ci.yml`).

## Commands
    python3 lyric_harness.py score fire -- desire          # graded pair, sub-scores
    python3 lyric_harness.py score "shoulder blades" -- "cold as Hades"
    python3 lyric_harness.py candidates obstacle 20        # ranked rhyme field
    python3 lyric_harness.py meter "./././." "Line one here" "Line two here"
    python3 lyric_harness.py scheme AABB "L1..." "L2..." "L3..." "L4..."

## What it implements
- transcribe: CMUdict lookup, multiword, OOV flagged (pi + rho)
- anchor: last primary stress to end, fallback chain (alpha)
- score: multi-channel comparator — nucleus / coda / interior-onset / stress,
  each sub-score exposed; band-passed: REPEAT and RIME_RICHE are relations,
  not high scores (d, band-pass)
- candidates: reverse index over ~~20k common words~~ the 50k-word
  `data/opensubtitles_en_50k.tsv` frequency table (the 20k list was refused
  2026-08-22; re-dated 2026-09-26), perfect/strong/slant tiers
- ~~check_meter~~ `meter`: syllable count + strong-position agreement vs template,
  each stated with its limits (#677): every word's reading source (dictionary,
  rule, guessed, declared or unknown), how far the comparison stays aligned
  after a word with no reading, strong slots matched/compared/total, and the
  basis line — first listed reading, function words demoted, primary and
  secondary stress merged, weak positions not checked, no named meter
- ~~check_scheme~~ `scheme`: full pairwise score matrix diffed against target letters —
  violations, cross-letter collisions, transitivity-defect triangle count
- value flags: shared_suffix (stem-checked), identical_word, semirhyme
  (~~cliche_pair~~, the 30-pair seed list, removed 2026-12-10)

## Known limits (deliberate MVP cuts)
- Weights are hand-set (`fitted: false` in the declaration). The fitting path
  is log-odds estimation from an annotated rhyme corpus, Hirjee-Brown style.
- Lexical stress is a proxy for scansion; monosyllable promotion/demotion is
  not modeled, so meter agreement is advisory.
- Cross-syllable coda redistribution (blades/Hades) scores conservatively.
- ~~No beat grid (time layer),~~ no perplexity strain check (doggerel signature),
  no performance vowel-deformation allowance. Inventoried, cut knowingly.
  (STRUCK 2026-09-26: the beat grid exists — the `grid` and `fit` verbs,
  `quality/grid.py`, `quality/fit.py` and `quality/time_layer.py`.)
- ~~OOV without G2P: coinages and slang (shiesty, blimini) transcribe empty
  and fragment chains; the g-dropping fallback (feelin' -> feeling, NG->N)
  covers the common case only. A real G2P model is the fix.~~ STRUCK
  2026-09-26: `quality/g2p.py` is that model, reached with `--fallback=`;
  without it an out-of-vocabulary word still transcribes empty and is
  refused rather than guessed.
- Liquid codas score as hard mismatches against open syllables
  (bankroll/go/snow/pole reads as broken); a fitted matrix softens this.
- Compound stress: "door hinge" anchors on hinge per citation form; the forced
  rhyme with orange requires declaring the compound-stress anchor — which is
  the point.

## Graph mode (the primary object)
`python3 lyric_harness.py graph FILE [theta]` — FILE a lyric draft; full pairwise score
matrix as a weighted graph, maximal cliques extracted (tolerance classes).
Cliques may OVERLAP; overlapping nodes are structures with no letter-scheme
representation (chained slant). Letter schemes, chains, and blueprints are
lossy projections of this graph. Calibrate on labeled forms; analyze on the
graph.

## Channel profiles (parts-of-word constraints)
`scheme AAAA --profile assonance` — nucleus-only agreement (Old French
laisse). `--profile rawi` — final-consonant identity, vowels free (Arabic
qafiya core). `prasa K line1 line2 ...` — identical consonant at syllable K
of every line (Indic positional constraint). Constraints bind channels and
positions, not just whole-anchor scalars; add profiles to PROFILES dict.

## Parts-of-word and positional systems
`internal "line"` — sliding detector: all rhyming position-pairs inside a
line (stressed-syllable anchors, windows 1-3, greedy non-overlap). `density
file` — fraction of syllables in any match, within-line plus adjacent-line.
`weight "line"` — guru/laghu pattern and matra count (Pingala; 'arud-ready).
`cynghanedd "line"` — croes/traws (consonant skeletons across the caesura),
sain (comma-split thirds), llusg (penult of final word vs earlier stress).
`qafiya L1 L2 ...` — group-level audit: establishes rawi/ridf/ta'sis/wasl
from the group, names defects per line (sinad, iqwa, ita; waw/ya interchange
licensed). Approximations: English vowel classes stand in for Arabic
letters; Welsh mutation and 'n' rules not modeled; weight is an English
mapping of guru/laghu.

## Discovery mode (through-composed verse)
`python3 lyric_harness.py chains lyric.txt` — no predeclared scheme. Detects
serial rhyme chains: a line joins by matching either of the chain's last two
rhyming members (interleave-safe for xAxA odd-rhyme structures); one
non-matching line is held as a filler if the next line rejoins. Reports
per-chain coherence and drift-floor — a floor below ~0.6 usually means two
sound families bridged by drift; the number is the diagnostic, read it.
Verification mode (scheme/song) is for declared forms; discovery is for rap
verse where chain lengths are improvised and the sound moves.

## Song structure layer
    python3 lyric_harness.py song quality/fixtures/song.blueprint.json \
        quality/fixtures/song.txt '--returns=6,14;7,15' --subdivision 2 \
        --input-format=source

(THIS COMMAND CANNOT RUN FROM A CLEAN CHECKOUT since 2026-12-10: the typed
`song.txt` and `song.blueprint.json` it names were deleted under the owner's
rule "seeds, not typed lines". The example song is now DRAWN, same structure,
new words each seed: `song()` and `write()` in `quality/fixtures/drawn_blueprints.py`
write the blueprint and the lyric sheet to a folder you name, as
`quality/test_verbs.py` does. The paragraph below is the record of the typed song.)

(REPAIRED 2026-09-26. The command read ~~`'--returns=6,13;7,14'`~~ with no
`--input-format`, and it had stopped running: since A-3 (2026-09-22; `python3
lyric_harness.py --help` documents the flag) a draft is read LITERALLY by default, so the
fixture's `[Section]` headers counted as lines and `song` REFUSED at exit 2 —
*blueprint declares 16 line(s), 23 were handed to the loop*. `--input-format=source`
is the declaration that the file carries source apparatus. And the fixture's
two chorus returns are lines 6/14 and 7/15, so the old `--returns=` charged
`RETURN_NOT_VERBATIM` twice against lines that were never the chorus. As
written now it grades all 16 lines and exits 2 with `EXIT 2 — required checks
remain unjudged`, because the density/prominence readers decline `every` and
`wire`; an unjudged check is reported, never passed (doctrine 20).)

checks a lyric sheet against a declared blueprint. A blueprint is BARS, not
stanzas: each section declares `bars`, `start_bar`, an optional `function` and
a `meter` OBJECT — `{"beats": 7, "unit": 8, "groups": [3, 2, 2]}` — and each
line declares the `bar`, `beat` and `duration` it is sung over. There is no
per-section line count and no per-section scheme; lines-per-section is
EMERGENT from where the lines fall on the grid. `song` cross-checks the
lyric's own `[Section]` markers against the blueprint's sections
(`STRUCTURE:`), then runs the same report `brief` runs, with meter
(`quality/fit.py`) and song function (`quality/grid.py`) joining the rhyme and
slop-floor findings.

Section function IDs and tradition-specific names are separate. Bare `bridge`
retains the harness's existing pop-bridge contract. For a tradition's name,
write a qualified declaration such as `"function": "popular_song::bridge"`
or `"function": "english_song::break"` (the instrumental interlude reading).
The same strings work in `--functions` and in `--function=SECTION:FUNCTION`.
`popular_song::middle-eight` still requires eight bars and is refused by the
planner, which cannot promise that specialisation's length.

`quality.grid.SECTION_FUNCTION_NAMES` is the enumerable name table;
`resolve_function_name(name, tradition)` returns its target or written refusal,
and `as_function(name, tradition=...)` requires a supported grading contract.
Unknown names or traditions never borrow another scope's meaning. In particular,
`sonata::bridge`, the two traditions' `exposition` readings, fugal `stretto`,
operatic `stretta`, and `haitian_drumming::break` have their own explicit refusal
records: the lyric vocabulary does not yet grade those functions. The sonata
transition's distinct role is described in [Open Music Theory's Sonata Form](https://viva.pressbooks.pub/openmusictheory/chapter/sonata-form/).
This adds no new generator functions or recipe dependencies. Blueprint loading
preserves resolved name records on sections, and function profiles disclose them
in `function_names`. A section's display `name` is never evidence for its function.

The MANDATE is required and is not optional politeness — with nothing declared
to check against, the verb REFUSES and exits 2 rather than passing vacuously
(doctrine 20). `--returns=` is the spelling for a VERBATIM chorus: identity is
the requirement there, where `--groups=` would charge the same repeat as a
violation. `--subdivision N` is likewise declared and has no default; without
it the slot questions refuse rather than assume a sixteenth-note grid.
[Section] headers, Suno-compatible.

**A `meter` written as a signature STRING is refused, not parsed.**
`"meter": "4/4"` names a duration and cannot name a grouping — 7/8 admits 64
of them — so `grid`, `fit`, `function` and `song` all answer the same
`REFUSED — section 'intro' declares "meter": "4/4", a string; ...` at exit 2
rather than guessing. `quality/fixtures/string_meter.blueprint.json` is the
specimen; it was this repo's own root `blueprint.json` until 2026-08-14, and
the command line above used to name it.

## ~~Next step~~ Shipped
~~Wrap these six functions as MCP tools (mcp-builder pattern) and point the
model at them: draft -> check_scheme + check_meter -> revise flagged lines
only -> re-check.~~ STRUCK 2026-09-26: the wrap shipped on 2026-08-18 as the
connector's lyric tools (`mcp/lyric_tools.js`; `HANDBOOK.md`, "The loop, and
the MCP wrap plan").

### Declared tempo and seconds

The `grid` verb reports elapsed time when the blueprint supplies tempo:

```json
{
  "tempo": {"bpm": 120, "beat_value": "1/4", "source": "writer declaration"},
  "tempo_changes": [
    {"at": "1/2", "bpm": 60, "beat_value": "1/4", "source": "writer declaration"}
  ]
}
```

Add these fields alongside the blueprint's sections and lines. `beat_value`
is the metronome beat in whole notes (`3/8` for a dotted quarter); `at` is the
whole-note offset from bar 1, beat 1. Changes are ordered, instantaneous steps.
The example takes three seconds per whole note across its first whole-note
span: one second before the change, two after it. The initial rate applies to
pickups before zero, and the final rate continues. No tempo means `NO_TEMPO`,
not a guessed BPM. Line durations consume local meter pulses across barlines;
timing refuses section gaps and lines extending beyond the declared bars.
Results describe the declaration, not a measured performance or singability.
