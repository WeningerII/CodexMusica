#!/usr/bin/env python3
"""Render a `Brief` into something a model can answer, and read the answer
back. The missing half of the write-check-fix loop.

WHAT THIS IS AND WHERE IT SITS. `quality/revise.py` grades a draft and hands
back a `Brief`; `quality/loop.py` drives brief -> propose -> verify to
convergence. The `propose` callable in the middle has always been the
caller's to supply, and the only one shipped (`loop.default_propose`) is a
MECHANICAL stub that substitutes one word off the offered field. Nothing has
ever turned a `Brief` into prose a writer — human or model — could act on.
That renderer is this file.

THE PROPOSER STAYS OUTSIDE THE HARNESS. "The model proposes, this grades"
(CLAUDE.md, first page) is not relaxed here: this module contains NO network
code, NO API client, NO key handling and no default `call`. It renders a
prompt, it parses a response, and `ModelProposer` glues the two to a
caller-supplied `callable(prompt: str) -> str`. That is what makes the whole
path testable with a stub and no API key, which is the point — the network
adapter is a separate file and is not imported from here.

PURE, STDLIB-ONLY, DETERMINISTIC. `render_line`/`render_group` read their
arguments and nothing else: no clock, no environment, no filesystem, no
randomness. The same inputs render byte-identically, across processes and
across `PYTHONHASHSEED` — anything that arrives as a `set` is sorted before
it is printed (doctrine 66: a tie broken by iterating a set does not
reproduce). No word list is printed at all (2026-10-27, D6 on #519): a
prompt states the rule and the findings, never which words to use or avoid.

DUCK-TYPED ON PURPOSE, IN BOTH DIRECTIONS. This module imports neither
`quality.revise` nor `quality.loop`. `loop.py` imports a proposer, so
importing it back would be a cycle; `revise.py` is a 121 KB grader that
loads a lexicon this file has no use for. A `Brief`, a `Finding` and a
`PairBrief` are read by attribute name with `getattr` defaults, so a
three-field stand-in renders and a real one renders the same way.

WHAT THE PROMPT PROMISES IS ONLY WHAT `verify()` ENFORCES. Everything under
"WHAT THE GRADER ENFORCES" below is a row of `VERIFY_REJECTIONS`, the table
`Reviser.verify` (quality/revise.py) writes its reasons from, in the order
it applies them. A prompt that promised more than that would be teaching a model
to satisfy a rubric nobody grades. Two things the prompt therefore says out
loud rather than implying:

  - the OFFERED field is offered, NOT required. `verify()` never checks
    where the end word came from; it re-grades the rhyme. Saying "pick from
    this list" would be a constraint this project does not enforce, and
    doctrine 7 (rejection, not selection) is exactly the reason it does not.
  - a new NOTE does not reject. `verify()` counts `new_flags` only, and
    MODAL_RHYME — the note a correct tier-2 fix routinely earns — is the
    case that proved a note may not block a fix.

WHAT IS NOT IN THE PROMPT BECAUSE THE BRIEF DOES NOT CARRY IT. A `Brief` is
per-LINE and knows nothing about whether meter or song-function were asked
(`blueprint=` lives on the loop call, and `Reviser.brief`'s own docstring
says it does not surface `blueprint_declared`). So this prompt never claims
meter was or was not graded. What it does carry, when the caller passes it,
is `whole` — the whole-draft findings — as constraints a permitted rewrite
may improve. `verify()` reads them, so a proposer must be able to see them.

PARSING REFUSES RATHER THAN GUESSES. A wrong parse writes a line the writer
never wrote into a draft nobody re-reads, so `parse_line`/`parse_group`
return `None` on anything ambiguous — two bare lines with no marker, two
`LINE:` markers, two fenced blocks, a fence and a marker that disagree, a
quote-wrapped line. Every one of those refusals is enumerated in
`quality/test_propose.py` section 5. The cost of that strictness is real and
it is paid in retries — but a retry is visible in the `LineAttempt` the loop
reports, and a corrupted line is not.
"""

import re

__all__ = ["render_line", "parse_line", "render_group", "parse_group",
           "ModelProposer", "UnreadReply"]

#: THE ONE LINE LIMIT: the longest line a writer's answer may carry, and the
#: longest sung line the connector admits (`mcp/lyric_tools.js`
#: MAX_LINE_CHARS). The brief states it where the writer reads it and
#: `ModelProposer` rejects a longer parse before it can enter the journal.
#: RAISED 200 -> 512 on 2026-11-12 (issue #851): the stored corpus has lines
#: of 417 characters and 80 words, and at 200 the program refused to read
#: them and could not have written one. It is one number on purpose: a line
#: the tools will read is a line the writer may write. The journal's room for
#: an answer did not grow with it (`lyric_harness.JOURNAL_LINE_CHARS`, and the
#: byte rule beside it), and neither did the planner's own range of line
#: lengths (`plan.PLANNED_LINE_CHARS`).
MAX_LINE_CHARS = 512

#: EVERY REJECTION `Reviser.verify` RETURNS, in the order it applies them
#: (#671 A10). ONE TABLE, READ TWICE: `verify` writes each reason with
#: `verify_reason`, and the "WHAT THE GRADER ENFORCES" block lists the same
#: rows with each `{field}` shown as `<field>`, so the writer's list and the
#: checks cannot drift. It lives here because this module imports nothing
#: from `quality.revise`; the grader imports it from here.
VERIFY_REJECTIONS = {
    "line_count": "line count changed {before} -> {after}; the loop revises "
                  "lines, it does not restructure the draft",
    "bad_targets": "explicit targets must be nonempty integer line numbers "
                   "within the normalized draft",
    "untargeted": "lines {lines} were changed but not targeted; revise "
                  "flagged lines only",
    "required_check_refused": "previously judged required check(s) became "
                              "refused: {checks}",
    "obligation_refused": "previously judged obligation(s) became refused: "
                          "{pairs}; unknown is neither a violation nor a "
                          "repaired obligation",
    "writing_ban": "introduced a prohibited writing rhyme pair: {pairs}; "
                   "HOMEOTELEUTON and MODAL_RHYME cannot be traded for a "
                   "repair",
    "nothing_fixed": "nothing was fixed",
    "new_flags": "introduced {n} new flagged finding(s) {flags} while fixing "
                 "{fixed}; a revision may not trade one defect for another",
}


def verify_reason(key, **fields):
    """-> the reason `Reviser.verify` returns for one `VERIFY_REJECTIONS` row."""
    return VERIFY_REJECTIONS[key].format(**fields)


def _in_a_row(items):
    """-> '3', '1 and 3', '2, 6 and 9'."""
    items = [str(x) for x in items]
    return items[0] if len(items) == 1 else (
        ", ".join(items[:-1]) + " and " + items[-1])


def findings_in_words(keys):
    """-> the findings a reason names, as a writer reads them:
    ``SCHEME_VIOLATION on lines 1 and 3, group A; HOOK_ABSENT on the whole
    draft``.

    `keys` are `Reviser.verify`'s finding identities: (line, code, severity,
    locations, groups, subject). ADDED 2026-11-23: the reasons printed those
    records as Python wrote them, and the next question quotes a reason, so a
    writer read ``[(3, 'SCHEME_VIOLATION', 'flag', (1, 3), ('A',), ())]``.
    A finding is named by its code, the lines it is about (the line it is
    filed under included, in order), the groups it names, and the requirement
    its record names when the lines do not say which (`_which_requirement`).
    The severity and the rest of the record stay in the structured rows
    (`new_findings`). Two findings these words cannot tell apart are counted,
    so two never read as one."""
    rows = {}
    for line, code, _severity, locations, groups, subject in sorted(keys):
        lines = sorted(set(locations) | ({line} if line else set()))
        where = ("the whole draft" if not lines else
                 f"line{'s' if len(lines) > 1 else ''} {_in_a_row(lines)}")
        named = [g for g in groups if g]
        which = _which_requirement(subject)
        row = (f"{code} on {where}"
               + (f", group{'s' if len(named) > 1 else ''} {_in_a_row(named)}"
                  if named else "")
               + (f", {which}" if which else ""))
        rows[row] = rows.get(row, 0) + 1
    return "; ".join(row if n == 1 else f"{row} ({n} findings)"
                     for row, n in rows.items())


def _which_requirement(subject):
    """-> the requirement a finding's record names, in words, or ''.

    Two shapes say something the finding's lines and groups do not: which
    declared hook (`quality/grid.py` writes ``("hook", index)``, counted from
    0), and which check of the chosen form (`Reviser.inspect` writes
    ``("catalog:<form>:<check>:<place>",)``, and words its own finding
    "<form>: <check> at <place>"). Every other record repeats the pair's words
    and slots, or lists lines a brief already names; `findings_in_words`
    counts those so none is lost."""
    if (len(subject) == 2 and subject[0] == "hook"
            and isinstance(subject[1], int)):
        return f"hook {subject[1] + 1}"
    if (len(subject) == 1 and isinstance(subject[0], str)
            and subject[0].startswith("catalog:")):
        return "form check " + subject[0][len("catalog:"):]
    return ""


def named_findings(keys):
    """-> `findings_in_words`, set off from the sentence a reason puts it in."""
    return f"({findings_in_words(keys)})"


#: What `Reviser.verify` adds to "nothing was fixed" when the only findings an
#: answer removed were ones that record a requirement or licence HOLDING.
NOTHING_FIXED_BUT_ENDED = (
    " — the only finding(s) removed were {broken}, which record a requirement "
    "or licence HOLDING, so ending one is a regression and not a repair")

#: What `Reviser.verify` adds to "nothing was fixed" when the findings that
#: went were cleared from a line that now holds a word the reader cannot
#: read (fix pass, 2026-12-07).
NOTHING_FIXED_BUT_UNREAD = (
    " — {cleared} went only while the new wording of line(s) {lines} "
    "holds a word the reader cannot read, and a finding it can no longer "
    "judge is not repaired")

#: THE REASONS THAT PRINTED PYTHON VALUES, as they were worded until
#: 2026-11-23. FROZEN: these are what a journal written before that day
#: hashed, so they do not follow `VERIFY_REJECTIONS` if a row there is
#: reworded later.
_REASONS_BEFORE_1123 = {
    "untargeted": "lines {lines} were changed but not targeted; revise "
                  "flagged lines only",
    "nothing_fixed": "nothing was fixed — the only finding(s) removed were "
                     "{broken}, which record a requirement or licence "
                     "HOLDING, so ending one is a regression and not a repair",
    "new_flags": "introduced {n} new flagged finding(s) {flags} while fixing "
                 "{fixed}; a revision may not trade one defect for another",
}


def reason_before_1123(key, **fields):
    """-> one of the three reasons as it read before 2026-11-23, its values
    printed the way Python prints them."""
    return _REASONS_BEFORE_1123[key].format(**fields)


#: WHAT A REASON SAID BEFORE, BY WHAT IT SAYS NOW (2026-11-23). The words
#: leave out part of the grader's record (`findings_in_words`), so the old
#: text cannot be worked out from the new one. `Reviser.verify` writes both
#: and keeps the old one here, and `lyric_harness._legacy_reason_lists` reads
#: it to find a journal written under the old text. A replay walks the journal
#: from the first question and grades every answer again in this process, so
#: each reason a replayed question quotes was written here first. `None` marks
#: a new text two different old texts share: neither is offered, and the held
#: run parks (QUESTION_CHANGED), as it does for any question that changed.
#: A plain dict, kept in the order its rows were last written: this module
#: imports `re` and nothing else (`test_propose.py` pins that).
LEGACY_REASONS = {}
#: A question quotes a reason written in its own round or the round before,
#: and the loop can refuse lines x attempts answers in between. 4096 is above
#: that for the longest song the journal admits a whole-song question on
#: (about 135 lines) at 30 tries a line; the default is 3. Past the cap the
#: oldest row leaves, and a question that quotes it parks as a changed
#: question does.
LEGACY_REASONS_CAP = 4096


def legacy_reason(new, old):
    """Keep `old`, what the reason `new` said before 2026-11-23."""
    if new == old:
        return
    if new in LEGACY_REASONS and LEGACY_REASONS[new] != old:
        old = None
    LEGACY_REASONS.pop(new, None)
    LEGACY_REASONS[new] = old
    while len(LEGACY_REASONS) > LEGACY_REASONS_CAP:
        del LEGACY_REASONS[next(iter(LEGACY_REASONS))]


class _Placeholders(dict):
    def __missing__(self, key):
        return f"<{key}>"


def _rejection_rows(indent="  "):
    """-> [str], the `VERIFY_REJECTIONS` rows as the writer reads them."""
    return [f"{indent}{i}. {text.format_map(_Placeholders())}"
            for i, text in enumerate(VERIFY_REJECTIONS.values(), start=1)]


#: The row a new FLAG rejects under, by number, for the sentences that cite it.
NEW_FLAGS_ROW = list(VERIFY_REJECTIONS).index("new_flags") + 1

#: The row the two writing bans reject under, by number.
WRITING_BAN_ROW = list(VERIFY_REJECTIONS).index("writing_ban") + 1

#: WHAT THE TWO WRITING BANS FORBID (bug hunt 2026-11-20, finding 3). The
#: writing-ban row names two codes and said nothing of what either forbids.
#: The planned song's brief defines both, but the website writer never sees
#: that brief and a pasted-song revise has none, so the most natural rhyme
#: fix was sent and rejected. These are the plan brief's own two sentences
#: (`plan._limit_same_spelled_ending`, `plan._limit_common_partner`) and
#: `revise.ReviseDeclaration.modal_exclusion`'s default. COPIES, because this
#: module imports nothing from the planner or the grader; `test_propose` §4d
#: holds each equal to its source. Each states a rule and names no word
#: (2026-10-27, D6 on #519).
#: REPINNED 2026-11-23 (owner's ruling of 22 Nov 2026): ~~6~~ 3, with the
#: grader's `modal_exclusion` and the planner's copy. It stays a copy rather
#: than reading the declaration: this module is stdlib-only and imports no
#: grader (the module docstring), and `test_propose` §4d fails if the three
#: differ.
#: REWORDED 2026-11-27 (bug hunt 2026-11-21, finding 17): the first
#: sentence says ~~"from the stressed vowel on"~~ "from the last stressed
#: vowel on, main stress or lighter", with the planner's copy. The change
#: moves every question's bytes, so it has its own frozen undo
#: (`lyric_harness._legacy_ban_ending`). The words in brackets were reworded
#: the same evening, before the change reached main, with the planner's copy
#: (what is never caught: `plan._limit_same_spelled_ending` says why); the
#: one undo covers both.
WRITING_BAN_PARTNERS = 3
WRITING_BAN_RULES = {
    "HOMEOTELEUTON": (
        "two different paired words whose endings sound alike are also "
        "spelled the same from the last stressed vowel on, main stress or "
        "lighter (never caught: the same word, two words that sound the "
        "same from the start of the syllable that vowel is in, or a pair "
        "with a word said letter by letter)"),
    "MODAL_RHYME": (
        f"two paired words whose endings sound alike, where one is among "
        f"the {WRITING_BAN_PARTNERS} or fewer differently spelled partners "
        f"most often paired with the other in songs"),
}


def _writing_ban_rows(indent="  "):
    """-> [str], what each ban the writing-ban row names forbids, printed
    under the rules in every question."""
    return [f"{indent}Rule {WRITING_BAN_ROW} names two bans. What each one "
            f"forbids:",
            *(f"{indent}  {code}: {text}."
              for code, text in WRITING_BAN_RULES.items())]

_FENCE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_LINE_MARK_RE = re.compile(r"^[ \t]*LINE[ \t]*:[ \t]*(.*)$",
                           re.IGNORECASE | re.MULTILINE)
#: THE TIER-2 MARKER SINCE 2026-08-24 — one per member, keyed on the LINE
#: NUMBER rather than on a role name. `PIVOT:`/`ANCHOR:` could address two
#: lines and a group can have nineteen; numbering the roles would put the
#: role-to-line mapping back in the reader's head, which is the guess
#: `parse_group` exists to refuse.
_MEMBER_MARK_RE = re.compile(r"^[ \t]*L[ \t]*(\d+)[ \t]*:[ \t]*(.*)$",
                             re.IGNORECASE | re.MULTILINE)
#: A model that was shown `L3: text` answers `L3: text` often enough that
#: leaving the label in would write "L3:" into the draft — a corruption
#: `verify()` cannot see, because a relabelled line is just a changed line.
#: Stripped rather than refused: a sung line that opens "L3:" does not exist,
#: so this is not a guess between two readings.
_ECHOED_LABEL_RE = re.compile(r"^[ \t]*L[ \t]*(\d+)[ \t]*[:.][ \t]*")
_HAS_LETTER_RE = re.compile(r"[^\W\d_]", re.UNICODE)
#: A line that both OPENS and CLOSES with one of these is refused: it is a
#: wrapper the model added or it is punctuation the writer meant, and there
#: is no reading that is right both times.
#:
#: THE SINGLE QUOTE IS DELIBERATELY NOT IN HERE, and neither is U+2019. In
#: this codebase U+2019 is an APOSTROPHE (doctrine 26 — it is normalised to
#: one anywhere a word is extracted), and a lyric line that opens and closes
#: on an apostrophe is not a hypothetical: "'Cause I'm goin'" is the shape,
#: and refusing it would throw away a legal line to catch a wrapper nobody
#: writes. The backtick IS in here — no sung line ends on one, and a model
#: that wrapped its answer in `...` would otherwise have the backticks
#: written into the draft.
_QUOTE_CHARS = "\"“”«»`"

#: The coordinates `_finding_lines` PRINTS, in the order it prints them.
#: Ordering on these makes the printed order a function of the printed
#: content and of nothing else — which is the property doctrine 66 asks for
#: and the property `key=str` only ever had by accident.
_ORDER_KEYS = ("code", "severity", "message", "evidence")


class UnorderableMember(TypeError):
    """A set member that can be put in no reproducible order."""


def _order_key(x):
    """-> a VALUE key for one un-orderable set member, or a REFUSAL.

    ~~`sorted(seq, key=str)`, which is still reproducible.~~ STRUCK
    2026-08-26: it is not, and the claim was false for exactly the objects
    the fallback exists to handle. `str(x)` on a class that inherits
    `object.__repr__` is `<quality.revise.Finding object at 0x7f3c...>` —
    THE MEMORY ADDRESS — so the fallback sorted a set of findings by where
    the allocator happened to put them. That order varies run to run and has
    nothing to do with `PYTHONHASHSEED`, so the check written to catch a
    hash-seed tie could not catch it and went red intermittently instead:
    `quality/test_propose.py` §1 disagreed on CI run #966 and passes four
    times running locally.

    IT SURVIVED IN PRODUCTION BY ACCIDENT. Every finding type this repo
    ships is a `@dataclass`, so each has a field-based `__repr__` and
    `key=str` happened to be a value key. Nothing anywhere asserted that,
    and a plain finding-shaped class — which is what the suite's own
    stand-in is — reintroduced the defect the moment it was written.

    So the key is read from the coordinates the prompt PRINTS, and a member
    exposing none of them and carrying no value `__repr__` is REFUSED rather
    than ordered by address: silence and a reproducible order must not look
    alike (doctrine 20).
    """
    printed = tuple(str(getattr(x, k, "")) for k in _ORDER_KEYS)
    if any(printed):
        locs = getattr(x, "locations", ()) or ()
        return printed + (",".join(str(v) for v in _ordered(locs)),)
    if type(x).__repr__ is object.__repr__:
        raise UnorderableMember(
            f"{type(x).__name__} carries none of {_ORDER_KEYS} and inherits "
            f"object.__repr__, so `str(x)` is its MEMORY ADDRESS and sorting "
            f"a set of these orders them by where the allocator put them — an "
            f"order that changes run to run. Give the type the coordinates "
            f"the prompt prints, or a value `__repr__`.")
    return ("",) * len(_ORDER_KEYS) + (repr(x),)


def _ordered(seq):
    """-> `list(seq)`, except that a `set` is SORTED first.

    Doctrine 66 in one function. A list arrives in an order somebody chose —
    `candidates` and `forbidden_modal` are RANKED, and sorting them
    alphabetically would throw the ranking away — so a list is printed as
    given. A set has no order at all, and iterating one is exactly the tie
    that does not reproduce across `PYTHONHASHSEED`, so it is sorted. A set
    of un-orderable objects (a set of `Finding`s) falls back to
    `_order_key`, which orders on printed VALUES and refuses what it cannot
    order — see that function for why `key=str` was not reproducible.
    """
    if isinstance(seq, (set, frozenset)):
        try:
            return sorted(seq)
        except TypeError:
            return sorted(seq, key=_order_key)
    return list(seq)


def _finding_lines(findings, indent="  "):
    """-> [str], one finding as two rows: the code and its EVIDENCE.

    The evidence is the half a writer can act on — a `SCHEME_VIOLATION` whose
    message is "L1 and L3 do not rhyme" carries the two words, the score and
    the reason in `evidence` and nowhere else — which is the same argument
    `Brief.__str__` makes for printing it (quality/revise.py). A finding with
    no evidence prints one row rather than an empty second one.
    """
    out = []
    for f in _ordered(findings):
        code = getattr(f, "code", "?")
        sev = getattr(f, "severity", "?")
        msg = getattr(f, "message", "")
        ev = getattr(f, "evidence", "")
        locs = _ordered(getattr(f, "locations", ()) or ())
        where = f" (lines {', '.join(str(x) for x in locs)})" if locs else ""
        out.append(f"{indent}[{sev}] {code}: {msg}{where}")
        if ev:
            out.append(f"{indent}    evidence: {ev}")
    return out


def _draft_block(lines, focus=(), indent="  "):
    """-> [str], the whole draft with line numbers, the focus line(s) marked.

    THE WHOLE DRAFT, NOT THE FLAGGED LINE ALONE. A replacement end word has
    to rhyme with a line the writer cannot see otherwise, and the rest of the
    draft is the only place the register, tense and person of the new line
    can come from. The loop is already holding it, so withholding it is a
    choice, and it is the wrong one.
    """
    lines = _ordered(lines)
    focus = set(_ordered(focus))
    width = len(str(len(lines))) if lines else 1
    out = []
    for i, text in enumerate(lines, start=1):
        mark = ">>" if i in focus else "  "
        out.append(f"{indent}{mark} L{str(i).rjust(width)}  {text}")
    return out


def _whole_block(whole, indent="  "):
    """Whole-draft measurements remain constraints on a permitted edit.

    Their measurement scope does not prove that a local edit cannot improve
    them: a hook title or lexical outlier can change when one line changes.
    The caller's declared target scope remains the permission boundary.
    """
    out = [
        f"{indent}These are measured over the WHOLE DRAFT. Preserve their "
        f"constraints while changing only the permitted lines.",
        f"{indent}A permitted rewrite may improve or clear a whole-draft "
        f"finding; it is not required to clear every one in this single edit.",
    ]
    out.extend(_finding_lines(whole, indent=indent))
    return out


#: What a line owes its group's other members, by how many rules the group
#: declares: none (the default obligation), one, or several.
DEFAULT_OBLIGATION = "stand in at least one relation with"
ONE_RULE_OBLIGATION = "satisfy the rule printed under this row with each of"
RULES_OBLIGATION = "satisfy every rule printed under this row with each of"
#: The same for the lines of a group asked for together.
COUPLED_DEFAULT = "stand in a relation with what"
COUPLED_RULE = "satisfy this group's rule, printed under this paragraph, with what"
COUPLED_RULES = "satisfy every rule printed under this paragraph with what"
#: The heading over every declared group's rule in the question that repairs
#: the declared requirements together.
DECLARED_RULES_HEADING = "THE RULE EACH GROUP THAT DECLARES ONE IS GRADED BY"


def _obligation(rules):
    return (DEFAULT_OBLIGATION if not rules else
            ONE_RULE_OBLIGATION if len(rules) == 1 else RULES_OBLIGATION)


def _mandate_block(brief, indent="  "):
    """-> [str]. Every group the line must answer and the words it must
    answer them with — plus the pivot and joint-conflict statements, which
    are `Brief`'s own (`must_answer`, `joint_conflict`, `field_declaration`)
    and are restated here in the same terms it uses."""
    out = []
    must_answer = _ordered(getattr(brief, "must_answer", ()) or ())
    rets = set(getattr(brief, "return_groups", ()) or ())
    return_members = set(getattr(brief, "return_members", ()) or ())
    if return_members:
        out.append(f"{indent}VERBATIM RETURN CLASS: " +
                   ", ".join(f"L{n}" for n in sorted(return_members)) +
                   ". The tool mirrors the one replacement to this exact class.")
    # WHERE EACH GROUP BINDS THIS LINE, AND WHETHER IT HOLDS (M-184). A
    # line in two groups at two places is asked for two words; a group
    # that already holds needs nothing and the writer is told to leave it.
    # Both are read through `getattr` so a stand-in without them renders
    # the sentence it always rendered.
    gslots = dict(getattr(brief, "group_slots", {}) or {})
    violated = set(getattr(brief, "violated_groups", ()) or ())
    unjudged = set(getattr(brief, "unjudged_groups", ()) or ())
    # A GROUP WHOSE PAIR HOLDS AND CARRIES A NOTE. Since 2026-10-27 (D6 on
    # #519) a note never asks for a word to change, so the group is not in
    # `violated`; it is reported as holding, with its note codes.
    # `quality/revise.held_note_standing` is the same sentence in the other
    # two renderers.
    noted = dict(getattr(brief, "noted_groups", {}) or {})
    for lab, mem, calls in must_answer:
        rhyme_calls = [(n, w) for n, w in calls if n not in return_members]
        shown = ", ".join(f"L{n} ({w!r})" for n, w in _ordered(
            calls if lab in rets else rhyme_calls))
        if lab not in rets and not rhyme_calls:
            continue
        place = ""
        if lab in gslots:
            place = (f" at its {_place_phrase(gslots[lab])}"
                     if gslots[lab] is not None else " at its end word")
        standing = ""
        if lab in unjudged:
            standing = (" — VIOLATED; also UNJUDGED"
                        if lab in violated and lab not in noted
                        else " — UNJUDGED")
            standing += "; unresolved readings are not evidence that this word holds"
        elif lab in noted:
            standing = (f" — HOLDS as written (NOTE "
                        f"{', '.join(tuple(noted[lab]))})")
        elif violated:
            standing = (" — VIOLATED, this is the word to change"
                        if lab in violated else
                        " — HOLDS as written")
        if lab in rets:
            # A DECLARED RETURN IS NOT A RHYME GROUP, and this said it was —
            # defect E, 2026-08-16. `Mandate.requirement` answers
            # REQUIRE_RETURN here: the two lines must be THE SAME LINE.
            # Printing "must rhyme with" hands the writer a strictly WEAKER
            # requirement, so a different line that rhymes reads as
            # compliance and silently breaks the return.
            out.append(f"{indent}group {lab} {list(_ordered(mem))} is a "
                       f"RETURN — this line must BE {shown}, the same line "
                       f"word for word.")
            out.append(f"{indent}  The tool mirrors your replacement to the "
                       f"exact declared return class; a rhyme alone is not enough.")
        else:
            # A GROUP THAT DECLARES A RULE IS GRADED BY IT (bug hunt
            # 2026-11-20, finding 2). "At least one relation" is the default
            # obligation and is true only of a group that declares nothing;
            # printed for a declared group it handed the writer a weaker
            # requirement than the one graded, the mistake the RETURN branch
            # above was written to stop. The rows are `Brief.group_rules`,
            # worded once by the grader.
            rules = tuple((getattr(brief, "group_rules", None) or {})
                          .get(lab, ()))
            out.append(f"{indent}group {lab} {list(_ordered(mem))}{place} — "
                       f"this line must {_obligation(rules)}: "
                       f"{shown}{standing}")
            out.extend(f"{indent}  {row}" for row in rules)
    if len(must_answer) > 1:
        places = {gslots.get(lab) for lab, _m, _c in must_answer
                  if lab in gslots}
        if len(places) > 1:
            # TWO PLACES ARE TWO WORDS, NOT ONE CONJUNCTION (M-184): the
            # groups at different places are answered independently, each
            # by its own word, and only the groups at ONE place conjoin.
            out.append(f"{indent}This line binds at {len(places)} "
                       f"PLACES, listed above: each place is its own word "
                       f"answering its own group(s), so fix the "
                       f"violated place.")
        else:
            out.append(f"{indent}This line is a PIVOT: it is in "
                       f"{len(must_answer)} groups and must answer EVERY "
                       f"one of them at once (conjunctive; doctrine 2). "
                       f"Answering one and breaking another is not a fix.")
    mrw = getattr(brief, "must_rhyme_with", None)
    if mrw and not must_answer:
        out.append(f"{indent}must stand in at least one relation with "
                   f"L{mrw[0]} ({mrw[1]!r})")
    if not out:
        out.append(f"{indent}(no rhyme group declared for this line)")
    return out


def _enforced_block(line_no, n_lines, indent="  ", word_name="end word",
                    targets=None):
    """-> [str]. This question's coordinates, then the rejection rules of
    `Reviser.verify` as `VERIFY_REJECTIONS` holds them, then what the two
    bans its writing-ban row names forbid (`_writing_ban_rows`), and NOTHING
    ELSE.

    `allow_net_new` is named rather than quoted as a number — it is a
    `ReviseDeclaration` coordinate and a `Brief` does not carry it, so this
    file cannot see the value the caller actually set. `word_name` is kept
    for the callers that pass it; no row reads it.
    """
    return [
        f"{indent}ONE line back, and it replaces L{line_no}. The draft stays "
        f"{n_lines} lines. ONLY "
        f"{', '.join('L%d' % n for n in (targets or (line_no,)))} changes "
        f"(declared returns are mirrored). allow_net_new: 0 by default.",
        f"{indent}Reviser.verify rejects an answer with the first of these "
        f"reasons that applies:",
        *_rejection_rows(indent),
        *_writing_ban_rows(indent),
    ]


def _attempt_block(attempt, reasons, indent="  ", prior=None,
                   what="line for this slot"):
    """-> [str]. Which try this is, and why the last one was thrown out.

    `prior` (M-236) is the LAST ROUND's rejection of this line, a dict
    `{"round": n, "text": ..., "reasons": [...]}`, shown when this is the
    line's first attempt of a new round: with one attempt per line there is
    no re-ask inside the round to carry the grader's reasons, and a writer
    asked the same question twice with no word on why the first answer was
    thrown out is asked to guess. Quoted verbatim, as `reasons` is.
    """
    try:
        n = int(attempt)
    except (TypeError, ValueError):
        n = 0
    out = [f"{indent}This is ATTEMPT {n + 1} of this line's retry budget."]
    # `verify()` hands back a LIST of reason strings; a caller holding one
    # reason often passes the bare string, and `list("...")` would render it
    # one character per bullet.
    if isinstance(reasons, str):
        reasons = [reasons]
    reasons = _ordered(reasons or ())
    # WHOSE REASONS THESE ARE (the review of the bug hunt's fixes,
    # 2026-11-23). The loop writes some itself, for a reply it passed over
    # before the grader read it, and marks each one where it is made
    # (`quality/loop.py:_NotGraded`). Read off the attribute before the
    # reasons are copied to plain text, and never worked out from their
    # wording. A caller that hands over plain text is quoting a rejection.
    not_graded = bool(reasons) and all(getattr(r, "not_graded", False)
                                       for r in reasons)
    reasons = [str(r) for r in reasons]
    if not_graded:
        out.append(f"{indent}{ATTEMPT_NOT_GRADED_ROW}")
        for r in reasons:
            out.append(f"{indent}  - {r}")
        out.append(f"{indent}{ATTEMPT_NOT_GRADED_CLOSE}")
    elif reasons:
        out.append(f"{indent}The PREVIOUS attempt was REJECTED. The grader's "
                   f"reasons, verbatim:")
        for r in reasons:
            out.append(f"{indent}  - {r}")
        out.append(f"{indent}Do not send back something the same reason "
                   f"would reject again.")
    elif prior and (prior.get("reasons") or prior.get("text")):
        _pr = prior.get("round")
        # `what` names the thing rejected: a line, or (M-253) a whole group
        # rewrite — one renderer for both, so the sentence cannot drift.
        # THE REJECTED TEXT IS NOT QUOTED (2026-10-27, D8 on #519): a
        # revision carries the current draft and the requirements, never a
        # rejected attempt. The grader's reasons name findings, not lyrics.
        # ONE EXCEPTION (2026-11-14, on the owner's instruction that the
        # rejection identify the pair): a writing-ban reason names the two
        # END WORDS of the pair it refused, because a ban the writer cannot
        # identify is re-made on the next answer. Nothing else of the
        # rejected line is quoted.
        out.append(f"{indent}Your {what} in ROUND "
                   f"{_pr if _pr is not None else '?'} was REJECTED. "
                   f"The grader's reasons, verbatim:")
        for r in [str(x) for x in _ordered(prior.get("reasons") or ())]:
            out.append(f"{indent}  - {r}")
        out.append(f"{indent}The draft has been re-read since; do not send "
                   f"back something the same reason would reject again.")
    else:
        out.append(f"{indent}{NO_REJECTION_ROW}")
    return out


#: What a first attempt's ATTEMPT block says, and the last row of the block
#: that takes its place when a group is asked for right after its pivot's own
#: line answer was rejected. `lyric_harness._legacy_pivot_rejection` finds
#: that block by its first and last rows and holds its own frozen copies.
NO_REJECTION_ROW = ("No previous attempt was rejected on this line in this "
                    "round.")
PIVOT_REJECTED_ROW = ("was asked first, and its answer was REJECTED. The "
                      "grader's reasons, verbatim:")
PIVOT_REJECTED_CLOSE = ("This question is asked because of that rejection; do "
                        "not send back something the same reason would reject "
                        "again.")
#: The rows over and under the reasons when the previous try on this line's
#: budget never reached the grader, in place of "The PREVIOUS attempt was
#: REJECTED. The grader's reasons, verbatim:" and "Do not send back something
#: the same reason would reject again." The reasons between them are the
#: loop's own. `lyric_harness._legacy_attempt_not_graded` holds frozen copies
#: of all four.
ATTEMPT_NOT_GRADED_ROW = ("The PREVIOUS attempt never reached the grader. "
                          "Why, verbatim:")
ATTEMPT_NOT_GRADED_CLOSE = ("Do not send back a reply the same reason would "
                            "stop again.")
#: The same two rows when the reply to the pivot's line question never
#: reached the grader (it could not be read, or was not one line). The rows
#: between them are then the reader's own notice, which says how to answer
#: THAT question, so the close says which question it is about.
#: `lyric_harness._legacy_pivot_unread` holds frozen copies of all four.
PIVOT_UNREAD_ROW = ("was asked first, and the reply to it never reached the "
                    "grader. Why, verbatim:")
PIVOT_UNREAD_CLOSE = ("This question is asked because that line still has no "
                      "accepted answer. The reason above is about the reply "
                      "to that earlier question; how to answer this one is "
                      "stated below.")


def _pivot_rejection_rows(group_brief, block, indent="  "):
    """-> the group question's ATTEMPT rows, with the rejected line answer.

    THE ESCALATED GROUP QUESTION FOLLOWS A REJECTION AND SAID THERE WAS NONE
    (bug hunt 2026-11-20, finding 5). The loop asks for a line, rejects the
    answer, and asks for that line's whole group in the same round. The group
    question's ATTEMPT block read "No previous attempt was rejected on this
    line in this round", and nowhere gave the grader's reason, so the rejected
    line could come straight back inside the group answer. The loop has built
    the words that cite the line question since S10
    (`GroupBrief.pivot_line_question`); nothing printed them.

    Only where the statement was false: when the group follows a line
    question (the loop fills `pivot_line_question` and `pivot_line_reasons`
    on that path alone) whose answer was rejected with reasons, and on the
    group's first try. A later try quotes the group's own rejection, which is
    the latest one. Last round's rejection of this group (`prior`) stays
    where it was, with this block after it. Both group questions print it:
    the coupled-lines one, and the one that asks for a group together with
    its word-for-word copies.

    A REPLY THAT WAS NEVER READ IS NOT A REJECTION (the review of the bug
    hunt's fixes, 2026-11-23). When the line reply could not be read, or was
    not one line, the grader judged nothing, and this block still said "its
    answer was REJECTED. The grader's reasons, verbatim:" over the reader's
    notice, then "do not send back something the same reason would reject
    again" under a notice that tells the writer to send one line alone, on a
    question that takes one row for each line. `pivot_line_unread` says which
    it was; the rows are the same and only the fixed words differ.
    """
    g = group_brief
    asked = str(getattr(g, "pivot_line_question", "") or "")
    why = [str(r) for r in _ordered(getattr(g, "pivot_line_reasons", ()) or ())]
    if not asked or not why or getattr(g, "reasons", None):
        return block
    head, close = ((PIVOT_UNREAD_ROW, PIVOT_UNREAD_CLOSE)
                   if getattr(g, "pivot_line_unread", False)
                   else (PIVOT_REJECTED_ROW, PIVOT_REJECTED_CLOSE))
    return ([row for row in block if row != f"{indent}{NO_REJECTION_ROW}"]
            + [f"{indent}{asked} {head}"]
            + [f"{indent}  - {r}" for r in why]
            + [f"{indent}{close}"])


def _place_phrase(slot_key):
    """-> the phrase for a `Brief.group_slots` value: `None` is the end word,
    a spelling is rendered by the one definition `slot_phrase` delegates to
    (M-184)."""
    if slot_key is None:
        return "end word"
    from quality import slots as _SL                   # noqa: PLC0415
    # A `group_slots` value is the slot's SPELLING (`str(slot)`, e.g.
    # `3.T4`), so it is parsed, never handed to `as_slot`, which reads a
    # bare line number and raised on every spelled key — so every tier-2
    # prompt of M-184's first day said "at its word at 3.T4", the fallback
    # wearing the gloss's clothes (found 2026-09-01 by reading one, M-192).
    try:
        slot = (_SL.parse_slot(slot_key) if isinstance(slot_key, str)
                else _SL.as_slot(slot_key))
        return _SL.word_phrase(slot)
    except Exception:                                  # noqa: BLE001
        return f"word at {slot_key}"


def _slot_key(slot):
    """-> a slot object as the key `_place_phrase` reads: None for the
    default place (the end word), its spelling otherwise."""
    if slot is None:
        return None
    try:
        from quality import slots as _SL               # noqa: PLC0415
        return None if _SL.is_default(slot) else str(slot)
    except Exception:                                  # noqa: BLE001
        return str(slot)


def slot_phrase(brief):
    """-> the WORD this brief asks the writer to change, in words.

    THE PROMPT SAID "END WORD" WHATEVER THE MANDATE BOUND — fixed 2026-08-24,
    and it had been false since `9ad2dad` put placement in the architecture.
    `Brief.slot` has carried the bound span since that commit (`MISSING.md`
    M-67: *"there's just no way that we can only be contemplating the last
    word of every line"*) and NOTHING in this module read it, so a mandate
    binding `1.T4` or `1.head` produced a prompt telling the writer to change
    the END word — the one word that mandate does not constrain. The grader
    then judged the word the writer was never asked about.

    IT WAS THE GUARD IN `test_propose.py` §7c THAT NAMED IT, exactly as that
    guard's own comment predicted: a stand-in that has not grown a field
    "renders the new rule as an EMPTY BLOCK, no error and no red". Here it was
    not even a block — `render_line` reads every field through `getattr`, so
    the two new fields were simply never asked for, and the prompt kept its
    old sentence with nothing to contradict it.

    THE DEFAULT SPELLING IS BYTE-IDENTICAL, which is why this is a repair and
    not a rewrite: `slots.is_default` is true of every bare-int member, i.e.
    of every mandate written before placement existed, and of every fixture in
    this repository. Those render "end word" as they always did.

    A LOCUS THAT RESOLVES TO NO SINGLE WORD IS NAMED, NOT DEFAULTED. Silently
    falling back to "end word" is the defect this function exists to end, so
    an unresolvable placement is spelled out in the mandate's own notation and
    the writer is told which span it is (doctrine 20).
    """
    slot = getattr(brief, "slot", None)
    if slot is None:
        return "end word"
    # DELEGATED, NOT RE-DERIVED. `slots.word_phrase` is the one definition —
    # see its docstring for why a renderer may not carry a second one. The
    # import is LAZY so this module's module-level import list stays `re` and
    # nothing else, which `test_propose.py` §7b pins for a different reason
    # (no network, no client, no key) and which this must not disturb.
    from quality import slots as _SL                   # noqa: PLC0415
    try:
        return _SL.word_phrase(slot)
    except Exception:                                  # noqa: BLE001
        return "end word"


def render_line(brief, lines, whole=(), attempt=0, reasons=None, prior=None,
                heading=True, shared=False, question=()):
    """-> str, the tier-1 prompt: rewrite ONE flagged line.

    `prior` (M-236) is the previous round's rejection of this line, rendered
    in the ATTEMPT block when `reasons` is empty; `heading=False` drops the
    three-line banner so `render_batch` can stack several lines' briefs
    under one banner of its own; `question` is every line the whole
    question may change (a batch's members), which the protected-lines
    block leaves out alongside this brief's own targets. `shared=True`
    drops the whole draft and the whole-draft findings, which
    `render_batch` prints ONCE above every member (2026-09-30: a 15-line
    batch on a 40-line song was 265 KB, because each member repeated
    both). All default to the prompt as it
    was.

    PURE and DETERMINISTIC — same inputs, byte-identical output, in any
    process (see `_ordered` for the set-iteration case doctrine 66 names).

    `brief` is duck-typed on `quality.revise.Brief`: `line_no`, `text`,
    `findings`, `keep`, `must_answer`,
    `must_rhyme_with`, `joint_conflict`, `field_declaration`. Every one is
    read with a `getattr` default, so a partial stand-in renders.

    `lines` is the WHOLE draft. `whole` is `inspect()`'s whole-draft finding
    list — rendered as constraints without demanding that one edit clear
    them all. `attempt`/`reasons` are the loop's retry state: `reasons`
    is `verify()`'s own rejection list for the previous attempt, quoted
    verbatim rather than summarised, because a paraphrase of "L1 took the
    modal candidate 'higher'" loses the word.
    """
    line_no = getattr(brief, "line_no", 0)
    text = getattr(brief, "text", "")
    lines = _ordered(lines)
    targets = tuple(getattr(brief, "return_members", ()) or (line_no,))
    # THE PROTECTED SET IS EVERY LINE OUTSIDE THE QUESTION (2026-10-18). It
    # was `brief.keep`, the lines the grader found NOTHING on, so a line
    # carrying only a note dropped out of the list while rule 2 below still
    # refused any change to it: an 8-line batch question for L5 and L7 told
    # the writer "L3" alone. Derived here from the draft and the question,
    # not from the stored field, so a held run's old `keep` renders right.
    # EVERY SENTENCE THAT WAS TRUE STAYS BYTE-IDENTICAL, because a
    # checkpoint stores the hash of the question it asked and refuses to
    # resume when the re-rendered question differs ("checkpoint replay
    # question differs"; `quality/test_reader.py`'s recorded replays hold
    # that). So: a list whose every line IS clean keeps "the grader found
    # nothing on them"; a question that printed no list keeps its
    # parenthetical. Only the FALSE case changes -- a list that left out a
    # protected line because it carried a note, and a batch told "this one".
    # The parenthetical's batch wording is a logged follow-up.
    asked = set(targets) | set(question or ())
    keep = [n for n in range(1, len(lines) + 1) if n not in asked]
    clean = [n for n in _ordered(getattr(brief, "keep", ()) or ())
             if n not in asked]
    findings = _ordered(getattr(brief, "findings", ()) or ())
    whole = _ordered(whole or ())
    #: WHICH WORD this brief is about. Read ONCE and threaded, never
    #: re-derived per block — see `slot_phrase`.
    word_name = slot_phrase(brief)

    out = []
    if heading:
        out.append(f"REVISE ONE LINE — L{line_no} of a {len(lines)}-line "
                   f"draft.")
        out.append("")
        out.append("You are given a draft, one line of it a grader has "
                   "flagged, everything that grader")
        out.append("measured, and the rules it will apply to what you send "
                   "back. Rewrite that ONE line.")
        out.append("")

    out.append("ATTEMPT")
    out.extend(_attempt_block(attempt, reasons, prior=prior))
    out.append("")

    out.append("THE LINE TO REVISE")
    out.append(f"  L{line_no}: {text}")
    # A NON-DEFAULT PLACEMENT IS STATED, NOT IMPLIED. Every sentence below
    # names the word through `word_name`, and a writer who has only ever seen
    # end-rhyme prompts would read "word 4" as a typo rather than as the
    # mandate. Silent on the default, so no existing prompt gains a line.
    if word_name != "end word":
        out.append(f"  THE BOUND WORD IS THE {word_name.upper()}, NOT THE "
                   f"END WORD — this mandate binds a placement")
        out.append(f"  other than the line end, and every rule below is "
                   f"about the {word_name}.")
    if getattr(brief, "slot_conflict", False):
        # ~~"AND TWO DECLARED GROUPS LAND ON THAT ONE WORD, so no single word
        # answers both: the mandate, not the line, is what needs revising."~~
        # STRUCK 2026-09-01 (`MISSING.md` M-184): that sentence fired
        # whenever the line bound at two DIFFERENT places, which is the case
        # where two words answer two groups and nothing about the mandate is
        # at fault. `slot_conflict` now means more than one of this line's
        # places is VIOLATED, which is what the sentence below says.
        # A place whose pair HOLDS with a pursued note is asked to change
        # but is not violated (2026-10-02), so the heading says which.
        out.append(f"  AND MORE THAN ONE PLACE ON THIS LINE IS "
                   + ("ASKED TO CHANGE (violated, or holding with a pursued "
                      "note) — "
                      if getattr(brief, "noted_groups", None) else
                      "VIOLATED — ")
                   +
                   f"the {word_name} is the first; the mandate block below "
                   f"names the rest, and a rewrite must answer each at its "
                   f"own word.")
    out.append("")

    if not shared:
        out.append(f"THE WHOLE DRAFT (context — only L{line_no} may change)")
        out.extend(_draft_block(lines, focus=(line_no,)))
        out.append("")

    out.append(f"WHAT THE GRADER FOUND ON L{line_no} ({len(findings)})")
    if any(f.code in {"SCHEME_UNREADABLE", "PROMINENCE_UNDECIDED"}
           for f in findings):
        out.append("  An unjudged required check is UNKNOWN, not a lyric violation. "
                   "A replacement can make the declared anchor or reading judgeable. "
                   "If the current reading is intentional, no rewrite fixes it: whatever "
                   "line comes back is graded as the replacement. The remedy is an explicit "
                   "reading declaration and a regrade, outside this question.")
    if findings:
        out.extend(_finding_lines(findings))
    else:
        out.append("  (none recorded on this line)")
    out.append("")

    if whole and not shared:
        out.append(f"WHOLE-DRAFT FINDINGS — PRESERVE THESE CONSTRAINTS ({len(whole)})")
        out.extend(_whole_block(whole))
        out.append("")

    out.append(f"THE RHYME MANDATE ON L{line_no}")
    out.extend(_mandate_block(brief))
    out.append("")

    # NO WORD LISTS (2026-10-27, D6 on #519). The OFFERED, FORBIDDEN and
    # "word already there" blocks are gone with the candidate field they
    # rendered: the writer is given the rule and the findings, never which
    # words to use or avoid.
    out.append("LINES THAT MUST NOT CHANGE")
    if keep and keep == clean:
        out.append("  " + ", ".join(f"L{n}" for n in keep)
                   + " — the grader found nothing on them.")
    elif keep and (clean or question):
        out.append("  " + ", ".join(f"L{n}" for n in keep)
                   + " — outside this question, whatever the grader found "
                   "on them.")
    else:
        out.append("  (the grader found something on every line; you are "
                   "still only asked for this one)")
    out.append(f"  The tool applies your one answer to "
               f"{', '.join('L%d' % n for n in targets)}. "
               f"Every other line stays byte-identical. Changing one is rejected")
    out.append("  outright even if the change is an improvement.")
    out.append("")

    out.append("WHAT THE GRADER ENFORCES ON YOUR ANSWER")
    out.extend(_enforced_block(line_no, len(lines),
                               word_name=word_name, targets=targets))
    out.append("")

    if shared:
        # A BATCH MEMBER IS ANSWERED IN THE BATCH'S OWN SHAPE — one
        # `L<n>: <line>` row per member, stated once above every brief. This
        # block's "no line number" contradicted that shape under every member
        # of every batch question until 2026-09-30.
        return "\n".join(out[:-1])

    out.append("HOW TO ANSWER")
    out.append("  Send the line and nothing else: one line, no quotation "
               "marks around it, no line")
    out.append("  number, no commentary, no code fence. If you must explain "
               "yourself first, put the")
    out.append("  line LAST, alone on its own line, beginning with `LINE: `. "
               "Anything ambiguous —")
    out.append("  two candidate lines, a quoted line, an explanation with no "
               "marker — is discarded")
    out.append("  unread and costs you this attempt.")
    out.append(f"  The line is at most {MAX_LINE_CHARS} characters; a longer "
               "one is not accepted.")
    return "\n".join(out)


def parse_line(text, *, line_no=None):
    """-> the proposed line as a `str`, or `None` when the response is not
    unambiguously one line.

    STRICT BY CONSTRUCTION. A wrong parse writes a line the model did not
    propose into a draft, and `verify()` cannot catch it: a mis-parsed line
    is just a changed line, which is exactly what was asked for. So every
    reading that has two answers returns `None` and costs a retry instead.

    ACCEPTED (each verified in `quality/test_propose.py` section 5):
      - a bare single line, alone in the response
      - one fenced block holding exactly one non-empty line
      - one `LINE: ...` marker, anywhere, with prose around it
      - an echoed `L3: ` label on the front of any of the above, provided
        it matches `line_no` when the caller supplies the pending target.
        ModelProposer and deferred interview supply that target. The optional
        form without it remains a context-free parser for external callers.

    REFUSED, returning `None`:
      - nothing, or nothing with a letter in it
      - two or more non-empty lines with no marker and no fence — which of
        them is the answer is a guess
      - two or more `LINE:` markers, or two or more fenced blocks
      - a fenced block holding zero or several non-empty lines
      - a fence and a `LINE:` marker outside it that DISAGREE
      - a line wrapped in quotation marks or backticks: one that both
        opens and closes on one. Stripping them
        corrupts a line of quoted speech and keeping them corrupts a line
        that was merely quoted for display; both are wrong on some real
        line, so neither is guessed at. The prompt asks for no quotation
        marks for this reason. A line with quoted speech at ONE end is a
        line and is accepted. An APOSTROPHE at both ends is not a wrapper
        and is accepted — see `_QUOTE_CHARS`.
    """
    if not isinstance(text, str):
        return None
    fences = _FENCE_RE.findall(text)
    if len(fences) > 1:
        return None
    marks = _LINE_MARK_RE.findall(text)
    if fences:
        body = _clean_single(fences[0], line_no=line_no)
        outside = _LINE_MARK_RE.findall(_FENCE_RE.sub("\n", text, count=1))
        if outside:
            if len(outside) > 1:
                return None
            other = _clean_single(outside[0], line_no=line_no)
            if other is None or body is None or other != body:
                return None
        return body
    if marks:
        if len(marks) > 1:
            return None
        return _clean_single(marks[0], line_no=line_no)
    return _clean_single(text, line_no=line_no)


def _clean_single(blob, *, line_no=None):
    """-> the ONE non-empty line in `blob`, cleaned, or `None`.

    Cleaning is exactly two moves, both of which have a single reading: strip
    surrounding whitespace, and strip a matching echoed line label. A label
    naming another pending target refuses. Everything else the model might
    have wrapped the line in is a refusal, not a fixup.
    """
    if blob is None:
        return None
    rows = [r.strip() for r in blob.splitlines()]
    rows = [r for r in rows if r]
    if len(rows) != 1:
        return None
    label = _ECHOED_LABEL_RE.match(rows[0])
    if label and line_no is not None and int(label.group(1)) != line_no:
        return None
    row = _ECHOED_LABEL_RE.sub("", rows[0]).strip()
    if not row:
        return None
    # BOTH ENDS, as `_QUOTE_CHARS` says. This read `or` until 2026-11-21
    # (bug hunt finding 26), so a line of dialogue that merely started or
    # ended on a quotation mark was discarded unread.
    if row[0] in _QUOTE_CHARS and row[-1] in _QUOTE_CHARS:
        return None
    if not _HAS_LETTER_RE.search(row):
        return None
    return row


def render_group(group_brief):
    """-> str, the tier-2 prompt: rewrite a PIVOT and its whole GROUP.

    TIER 2 IS A DIFFERENT REQUEST AND THE PROMPT SAYS SO. Tier 2 fires only
    where `joint_field` has ALREADY proved that no single word answers every
    group the pivot is in at once (`Brief.joint_conflict`) — so asking for a
    better word for the pivot is asking for a search that has come back
    empty to come back full. What is wrong is the MANDATE: the pivot is
    required to rhyme with lines that do not rhyme with each other. The move
    is to change the words of the lines the pivot has to match, which changes
    what the pivot must satisfy, and it needs EVERY member of that group back.

    ~~`render_pair`, and TWO lines.~~ **`render_group` SINCE 2026-08-24
    (`MISSING.md` M-105).** The two-line shape was the tier's bound, not the
    request's: 41.6% of the groups this planner draws have three or more
    members and none of them could be asked for. What is unchanged is every
    argument the pair prompt made — the situation block, the offered/required
    split, the four enforced rules — because a pair is a group of two and the
    request never differed (doctrine 1).

    `group_brief` is duck-typed on `quality.loop.GroupBrief`: `pivot_line_no`,
    `pivot_text`, `pivot_word`, `pivot_offered`, `anchors` (each with
    `line_no`, `text`, `word`, `offered`, `calls`), `label`, `members`,
    `brief`, `lines`, `attempt`, `reasons`, `whole`. Read by `getattr` with
    defaults, and `quality.loop` is NOT imported (it imports proposers; the
    dependency runs one way).

    `pivot_word` AND EACH ANCHOR'S `word` ARE THE PROPOSAL — the words the
    loop's own search is asking for on THIS attempt — and NOT what the lines
    currently end on. That is `GroupBrief`'s own declared reading and this
    function had the opposite one until 2026-08-14, which put a false
    statement about the draft into every tier-2 prompt a real run produced.
    Nothing here derives the CURRENT end word: it is `lyric_harness.`
    `raw_final_token`'s job, this module imports `re` and nothing else, and
    a second spelling of "the end word" would be the same defect one layer
    down. The line text is printed in full instead.
    """
    g = group_brief
    if getattr(g, "whole_repair", False):
        out = ["REPAIR THE DECLARED REQUIREMENTS", "",
               "Preserve the line count, placement and all declared relations.",
               "Clear the following whole-draft requirements."]
        out.extend(_finding_lines(g.whole))
        out.extend(["", "DECLARED MANDATE", g.mandate_description])
        # THE MANDATE ABOVE LISTS EACH GROUP'S LINES AND NOT ITS RULE (finding
        # 2). This question asks for the declared relations to be kept, so
        # every group that declares a rule has it stated here.
        rules = _ordered(getattr(g, "rule_rows", ()) or ())
        if rules:
            out.extend(["", DECLARED_RULES_HEADING])
            out.extend(f"  {row}" for row in rules)
        out.extend(["", "CURRENT DRAFT"])
        out.extend(_draft_block(g.lines))
        out.extend(_pivot_rejection_rows(g, _attempt_block(
            g.attempt, g.reasons, prior=getattr(g, "prior", None),
            what="rewrite of this group")))
        out.extend(["", "Return exactly these lines (include unchanged members): " +
                    ", ".join(f"L{n}" for n in g.members),
                    "One L<number>: <whole line> row each. No commentary or additional lines.",
                    "The complete replacement is regraded; new defects and lost judgment coverage reject it."])
        return "\n".join(out)
    p_no = getattr(g, "pivot_line_no", 0)
    p_text = getattr(g, "pivot_text", "")
    anchors = _ordered(getattr(g, "anchors", ()) or ())
    label = getattr(g, "label", "?")
    members = _ordered(getattr(g, "members", ()) or ())
    lines = _ordered(getattr(g, "lines", ()) or ())
    whole = _ordered(getattr(g, "whole", ()) or ())
    inner = getattr(g, "brief", None)
    findings = _ordered(getattr(inner, "findings", ()) or ())
    a_nos = [getattr(a, "line_no", 0) for a in anchors]
    a_list = ", ".join(f"L{n}" for n in a_nos) or "(none)"
    k = len(members)

    out = []
    out.append(f"REWRITE A WHOLE RHYME GROUP — {k} coupled line(s): pivot "
               f"L{p_no}, with {a_list}.")
    out.append("")
    out.append("THE REPAIR OPERATION")
    out.append(f"  Rewrite the coupled members of group {label} {list(members)}.")
    out.append("  The bounded candidate search did not close this repair one line at a time.")
    out.append("  Its finite menus do not prove the declaration impossible. The words may change;")
    out.append("  the declared relation, every overlapping obligation, and all other lines remain fixed.")
    out.append("")
    out.append("ATTEMPT")
    # THE LAST ROUND'S REJECTION OF THIS GROUP, QUOTED (M-253, 2026-09-06).
    # `reasons` is the rejection inside a round; `prior` is the previous
    # round's, and it is the only way a writer asked the same group question
    # a round later learns why the last answer was thrown out — the tier-1
    # prompt has carried this since M-236 and this one had not.
    out.extend(_pivot_rejection_rows(g, _attempt_block(
        getattr(g, "attempt", 0), getattr(g, "reasons", None),
        prior=getattr(g, "prior", None), what="rewrite of this group")))
    out.append("")

    out.append(f"THE {k} LINES")
    out.append(f"  PIVOT   L{p_no}: {p_text}")
    for a in anchors:
        out.append(f"  MEMBER  L{getattr(a, 'line_no', 0)}: "
                   f"{getattr(a, 'text', '')}")
    out.append("")

    # NO WORD LISTS IN THE GROUP QUESTION EITHER (2026-10-27, D6 on #519):
    # the search's proposed set, the pivot and member option menus and the
    # one-move menus are not shown. The writer gets the lines, the rules
    # each must keep and the findings.
    out.append(f"THE WHOLE DRAFT (context — only {', '.join(f'L{n}' for n in members)} may change)")
    out.extend(_draft_block(lines, focus=tuple(members)))
    out.append("")

    out.append(f"WHAT THE GRADER FOUND ON L{p_no} ({len(findings)})")
    if findings:
        out.extend(_finding_lines(findings))
    else:
        out.append("  (none recorded on the pivot)")
    out.append("")

    if whole:
        out.append(f"WHOLE-DRAFT FINDINGS — PRESERVE THESE CONSTRAINTS ({len(whole)})")
        out.extend(_whole_block(whole))
        out.append("")

    out.append("THE RHYME MANDATE ON THE PIVOT")
    out.extend(_mandate_block(inner) if inner is not None
               else ["  (not supplied)"])
    out.append("")

    # EACH MEMBER'S OWN MANDATE. This block did not exist until 2026-08-17
    # and its absence was defect F: the prompt printed THE RHYME MANDATE ON
    # THE PIVOT, told the writer to move the other line's bound word, and
    # never said what else that word had to answer. MEASURED — a writer that
    # took the only correct move available to it was rejected for a flag on a
    # line the prompt had not mentioned. It is per MEMBER now, because one
    # anchor was the tier's bound and not the shape of the question.
    for a in anchors:
        a_no = getattr(a, "line_no", 0)
        a_calls = list(getattr(a, "calls", ()) or ())
        if a_calls:
            shown = ", ".join(repr(w) for w in a_calls)
            out.append(f"AND L{a_no} HAS GROUPS OF ITS OWN — it is a pivot "
                       f"too")
            out.append(f"  Besides group {label} {list(members)}, L{a_no} "
                       f"must also answer: {shown}.")
            # THE RULE OF EACH OF THOSE GROUPS THAT DECLARES ONE (2026-11-22,
            # the block finding 2's fix did not reach). "Must also answer"
            # is the default obligation; a group that declares a type holds
            # the word to that type's rule, and this block gave the word
            # alone. Only the rows are added, so the undo that takes finding
            # 2's rows out (`lyric_harness._legacy_group_rules`) restores
            # this block as well.
            out.extend(f"    {row}" for row in
                       tuple(getattr(a, "call_rules", ()) or ()))
            out.append(f"  Those groups are NOT being rewritten, so they "
                       f"still hold: whatever L{a_no} moves")
            out.append(f"  to has to answer them as well, and a new bound "
                       f"word that breaks one of them is")
            out.append(f"  a new FLAG under rule {NEW_FLAGS_ROW} below.")
            out.append("")

    # THE GROUP'S OWN RULE, where it declares one (finding 2, as in
    # `_mandate_block`): "a relation" is the default obligation only.
    rules = tuple((getattr(inner, "group_rules", None) or {}).get(label, ()))
    coupled = (COUPLED_DEFAULT if not rules else
               COUPLED_RULE if len(rules) == 1 else COUPLED_RULES)
    out.append(f"  The {k} lines are COUPLED: whatever each binds on must "
               f"{coupled}")
    out.append(f"  every OTHER member binds on, because group {label} "
               f"{list(members)} still holds after the rewrite.")
    out.extend(f"    {row}" for row in rules)
    out.append("")

    out.append("WHAT THE GRADER ENFORCES ON YOUR ANSWER")
    out.append(f"  {k} line(s) back — one for each of "
               f"{', '.join(f'L{n}' for n in members)}. The draft stays "
               f"{len(lines)} lines. ONLY "
               f"{', '.join(f'L{n}' for n in members)} change. "
               f"allow_net_new: 0 by default.")
    out.append("  Reviser.verify rejects an answer with the first of these "
               "reasons that applies:")
    out.extend(_rejection_rows())
    out.extend(_writing_ban_rows())
    out.append("")

    out.append("HOW TO ANSWER")
    out.append(f"  Exactly {k} line(s), each with its own line-number "
               f"marker, and nothing else:")
    out.append("")
    for n in members:
        out.append(f"    L{n}: <the new L{n}>")
    out.append("")
    out.append("  Every marker is required and each may appear once. A "
               "response missing one, or")
    out.append("  repeating one, or carrying a marker for a line outside "
               "the group, is discarded")
    out.append("  unread — which line is which would be a guess, and "
               "guessing wrong writes each")
    out.append("  line into another's place. No quotation marks, no "
               "commentary.")
    out.append(f"  Each line is at most {MAX_LINE_CHARS} characters; a "
               "longer one is not accepted.")
    return "\n".join(out)


def parse_group(text, members):
    """-> one line per member, in `members` order, or `None`.

    EVERY MARKER IS REQUIRED AND IT IS KEYED ON THE LINE NUMBER.
    `parse_line` will read a bare line because there is only one slot to put
    it in; here there are k, and their order is not something a response
    format can be trusted to have got right. Writing one member into
    another's slot produces a draft that is plausible, wrong, and completely
    invisible to `verify()` — every targeted line changed, which is exactly
    what was asked for.

    ~~`PIVOT:`/`ANCHOR:`.~~ **`L<n>:` SINCE 2026-08-24 (`MISSING.md`
    M-105).** Two role names cannot address a group of nine, and numbering
    the roles (`ANCHOR1`, `ANCHOR2`) would put the mapping from role to line
    back in the reader's head — which is the guess this parser exists to
    refuse. The line number is the one label that is already unambiguous, and
    `members` is passed in so the parser knows what it is owed rather than
    accepting whatever arrived.

    Accepts the markers inside a single fenced block. Refuses: a missing
    marker, a repeated marker, a marker for a line outside the group, more
    than one fence, and — through `_clean_single` — a quote-wrapped or empty
    line anywhere in the set.
    """
    if not isinstance(text, str):
        return None
    members = tuple(members or ())
    if not members:
        return None
    fences = _FENCE_RE.findall(text)
    if len(fences) > 1:
        return None
    if fences and _FENCE_RE.sub("", text, count=1).strip():
        return None
    body = fences[0] if fences else text
    # Consume the whole answer, not just the substrings matching markers.
    if any(raw.strip() and not _MEMBER_MARK_RE.fullmatch(raw)
           for raw in body.splitlines()):
        return None
    got = {}
    for raw_no, payload in _MEMBER_MARK_RE.findall(body):
        n = int(raw_no)
        if n in got:
            # A REPEATED MARKER IS NOT A CORRECTION. Taking the last one
            # would be this parser deciding which of two answers the writer
            # meant, on a response format that already failed to follow the
            # one rule it was given.
            return None
        got[n] = payload
    if set(got) != set(members):
        return None
    out = []
    for n in members:
        cleaned = _clean_single(got[n])
        if cleaned is None:
            return None
        out.append(cleaned)
    return tuple(out)


def render_batch(briefs, lines, whole=(), priors=None):
    """-> str, the batched tier-1 prompt: rewrite SEVERAL flagged lines that
    cannot change each other's answer, in one message (M-236).

    THE LINES ARE INDEPENDENT BY CONSTRUCTION — the caller (`defer:`'s
    `prefetch`) admits a line to the batch only when it shares no rhyme
    group, return class or call word with any line already in it — so each
    member's brief is as fresh as it would be asked alone, and the M-210
    re-brief the single-line walk relies on loses nothing. What the writer
    is told is exactly that, then each line's own brief (`render_line`
    without its banner) under a rule stating the answer's shape: one
    `L<n>: <line>` row per member, every member required, nothing else.

    PURE and DETERMINISTIC, as `render_line` is. `priors` maps line number
    to the previous round's rejection for that line, or is None.
    """
    briefs = list(briefs or ())
    nos = [getattr(b, "line_no", 0) for b in briefs]
    priors = priors or {}
    out = []
    out.append(f"REVISE {len(briefs)} LINES AT ONCE — "
               f"{', '.join('L%d' % n for n in nos)} of a {len(lines)}-line "
               f"draft.")
    out.append("")
    out.append("Each of these lines was flagged by the grader, and none of "
               "them rhymes with, returns to, or")
    out.append("calls any of the others — so each can be rewritten on its "
               "own without moving the rest. Below is")
    out.append("one brief per line: everything the grader measured on it "
               "and the rules it will apply. The")
    out.append("whole draft and the whole-draft findings are printed ONCE, "
               "here, and hold for every line.")
    out.append("")
    out.append("ANSWER SHAPE — enforced, not advisory:")
    out.append(f"  one row per line, in this exact form, and NOTHING else "
               f"(no commentary, no fence, no blank rows):")
    for n in nos:
        out.append(f"  L{n}: <the whole new line {n}>")
    out.append(f"  every one of {', '.join('L%d' % n for n in nos)} is "
               f"required; a missing, repeated or extra marker REFUSES the "
               f"whole answer and asks again.")
    out.append("")
    out.append(f"THE WHOLE DRAFT (context — only "
               f"{', '.join('L%d' % n for n in nos)} may change)")
    out.extend(_draft_block(lines, focus=tuple(nos)))
    out.append("")
    whole = _ordered(whole or ())
    if whole:
        out.append(f"WHOLE-DRAFT FINDINGS — PRESERVE THESE CONSTRAINTS "
                   f"({len(whole)})")
        out.extend(_whole_block(whole))
        out.append("")
    for b in briefs:
        n = getattr(b, "line_no", 0)
        out.append("═" * 8 + f" L{n} " + "═" * 8)
        out.append(render_line(b, lines, whole=whole, attempt=0,
                               reasons=None, prior=priors.get(n),
                               heading=False, shared=True, question=nos))
        out.append("")
    return "\n".join(out)


def parse_batch(text, members):
    """-> `{line_no: cleaned line}` for EVERY member, or `None` (M-236).

    The same contract as `parse_group` — every `L<n>:` marker required,
    each once, none outside `members`, one fence at most, `_clean_single`
    on each payload — returned keyed on the line number rather than in
    order, because a batch's members are unrelated lines and the caller
    folds each into its own record.
    """
    got = parse_group(text, members)
    if got is None:
        return None
    return {int(n): t for n, t in zip(members, got)}


class ProposerUnavailable(RuntimeError):
    """THE SEAM'S ONE DECLARED FAILURE (2026-09-06, `MISSING.md` M-254).

    `ModelProposer` swallows nothing: a `call` that raises is a transport
    failure and not a model declining, and the loop must not read one as a
    dead end for the line. Until this class existed the only shape a far-side
    failure could take was an uncaught exception — Python's exit 1 and a
    traceback, which a connector reads as "subprocess failure" with no
    reason. A `call:` proposer that cannot reach its writer AT ALL (no
    credential, no model, transport exhausted after its bounded retries)
    raises THIS, and the verb turns it into `REFUSED …` at exit 2 naming the
    seam (doctrine 20: a refusal is not an absence, and it is not a crash).
    A malformed reply is NOT this — that parses to None and costs an attempt.
    """


class UnreadReply:
    """A reply that ARRIVED and could not be read as the answer.

    NOT A DECLINE, AND IT USED TO LOOK LIKE ONE (bug hunt 2026-11-20, finding
    25). `ModelProposer` returned `None` for a reply it could not parse, and
    the loop reads `None` as "this writer has nothing further to offer for
    this line": tier 1 stopped asking, the line was reported as declined at
    attempt 0, and where the attempt budget was above one that barren round
    ended the run. The question promises less: an ambiguous answer "is
    discarded unread and costs you this attempt". One formatting slip (a
    preamble with no `LINE:` marker) cost the line its whole budget.

    So an unread reply is its own value. The loop counts it as one attempt
    used, carries `unread_reason` into the next question's ATTEMPT block the
    way it carries a rejection, and asks again while the budget lasts
    (`quality/loop.py:_unread`, which reads the attribute and imports nothing
    from here). `None` keeps its one meaning: nothing came back.
    """
    __slots__ = ("unread_reason",)

    def __init__(self, reason):
        self.unread_reason = str(reason)

    def __repr__(self):
        return f"UnreadReply({self.unread_reason!r})"


#: Why a reply was not read, as the next question quotes it.
UNREAD_LINE = ("your reply was discarded unread: it was not one line and "
               "nothing else. Send the line alone, or put it last, on its "
               "own line, after LINE:")
UNREAD_GROUP = ("your reply was discarded unread: it was not one row for "
                "each line asked for, each starting with that line's own "
                "marker, and nothing else")
UNREAD_TOO_LONG = (f"your reply was discarded unread: a line in it is longer "
                   f"than {MAX_LINE_CHARS} characters")


class ModelProposer:
    """A `propose`/`propose_group` pair backed by one
    `callable(prompt) -> str`.

    NO NETWORK LIVES HERE. `call` is supplied by the caller and is the only
    thing in this path that can touch one — a stub that returns a canned
    string drives `revise_loop` end to end with no API key, which is how
    `quality/test_propose.py` tests the loop's whole write-check-fix cycle
    (section 6, including the case where the grader REJECTS what the stub
    sends back).

    `parse` overrides `parse_line` for tier 1 only. `propose_group` always
    uses `parse_group`: the two responses have different shapes — one bare
    line versus k line-number-labelled ones — and a single-line parser handed
    a group response would return the first of them as if it were the whole
    answer.

    A `call` that returns anything other than a `str` yields `None`, which
    the loop reads as "this proposer has nothing further to offer for this
    line" and moves on. A `str` nothing can be parsed out of, or whose line
    is past the limit, yields an `UnreadReply`: it uses one attempt and the
    loop asks again (~~`None` for both~~ until 2026-11-21; see `UnreadReply`).
    Exceptions from `call` are NOT swallowed: a transport failure is not the
    same as a model declining, and a loop that cannot tell them apart
    reports a dead end for an outage.
    """

    def __init__(self, call, *, parse=None):
        self.call = call
        self.parse = parse or parse_line

    # The connector's admitted artifact line bound. Reject before a parsed
    # provider answer can enter the journal or accepted draft.
    MAX_LINE_CHARS = MAX_LINE_CHARS

    def propose(self, brief, lines, attempt, reasons=None, whole=()):
        """-> a replacement line for `brief.line_no`; `None` when nothing
        came back; an `UnreadReply` when a reply came back unreadable."""
        prompt = render_line(brief, lines, whole=whole, attempt=attempt,
                             reasons=reasons)
        with_capacity = getattr(self.call, "with_capacity", None)
        raw = with_capacity(prompt, max_lines=1) if with_capacity else self.call(prompt)
        if not isinstance(raw, str):
            return None
        parsed = (parse_line(raw, line_no=brief.line_no) if self.parse is parse_line
                  else self.parse(raw))
        if parsed is None:
            return UnreadReply(UNREAD_LINE)
        if len(parsed) > self.MAX_LINE_CHARS:
            return UnreadReply(UNREAD_TOO_LONG)
        return parsed

    def propose_group(self, group_brief):
        """-> one new line per member in `members` order; `None` when
        nothing came back; an `UnreadReply` when the reply was unreadable.

        `members` is handed to the parser rather than re-derived from the
        response, so a reply that answers a DIFFERENT set of lines is refused
        instead of accepted as a group nobody declared (doctrine 20).
        """
        members = getattr(group_brief, "members", ())
        prompt = render_group(group_brief)
        with_capacity = getattr(self.call, "with_capacity", None)
        raw = (with_capacity(prompt, max_lines=len(members)) if with_capacity
               else self.call(prompt))
        if not isinstance(raw, str):
            return None
        parsed = parse_group(raw, members)
        if parsed is None:
            return UnreadReply(UNREAD_GROUP)
        if any(len(line) > self.MAX_LINE_CHARS for line in parsed):
            return UnreadReply(UNREAD_TOO_LONG)
        return parsed
