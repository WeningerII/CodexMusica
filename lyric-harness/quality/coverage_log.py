"""Session logger for the coverage experiment.

TWO DEFECTS FOUND BY THE RUNG-0 INSTRUMENT CHECK AND FIXED HERE:

1. CODES WERE MATCHED BY A REGEX OVER PROSE with a noise blocklist, so
   `readability` on one bad line reported ALREADY, CHARGE, EARLIER, REPLACED,
   SECOND, SILENTLY, UNKNOWN, WHICH alongside the two real codes. The
   vocabulary is now CLOSED and extracted from the SOURCE (every
   Finding/FitFinding/FitRefusal/GridFinding/Refusal construction), so a match
   is a real code or it is nothing. Extracted from source rather than from the
   pre-registered denominator ON PURPOSE: matching against the denominator
   could never reveal a code the denominator forgot.

2. A REFUSAL WAS INDISTINGUISHABLE FROM SILENCE. `brief one-line A` exits 2
   with a named cause in PROSE and no code at all, so the log recorded
   `codes=[]` -- identical to a layer that said nothing. That collapses the
   experiment's four states to three, in the instrument, on the exact
   distinction the experiment exists to measure. Exit 2 now captures the
   REFUSED line and its cause.
"""
import ast, json, re, subprocess, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#: Session artefacts live in the caller's scratch, never in the repo: a run
#: log is evidence of one session and doctrine 77 keeps those namespaced out.
OUT   = os.environ.get("COVERAGE_OUT") or os.path.join(ROOT, "..", "coverage-run")
LOG   = os.path.join(OUT, "session.jsonl")

def vocabulary():
    """The CLOSED set of finding codes, extracted from SOURCE on every call.

    Not read from the pre-registered denominator, and not cached: a vocabulary
    matched against the denominator could never reveal a code the denominator
    FORGOT, which is one of the two findings this experiment is looking for.
    That is not hypothetical -- the denominator DID forget one
    (`PHRASE_CLICHE_REFUSED`), found only because this list is built
    independently of it.

    THREE EXTRACTION DEFECTS, ALL FOUND BY RECONCILING TWO INDEPENDENT COUNTS
    THAT DISAGREED (95 by regex, 99 by an agent's reading, 101 by a naive AST
    pass -- none of them right):

      FALSE POSITIVES. `quality/audit_corpus.py` reuses `Finding()` with a
      CHECK LETTER as its first argument, so a bare AST pass collects `A`
      through `G` as finding codes. Excluded by MINIMUM LENGTH 4 and not by a
      name blocklist: `CROWDED`, `SPARSE` and `ANACRUSIS` carry no underscore,
      so an "underscore required" rule would delete three real codes.

      A CONDITIONAL FIRST ARGUMENT. `grid.ingest_mark` builds
      `Refusal("MARK_NOT_A_FUNCTION" if reason else "MARK_UNRECOGNISED", ...)`,
      an `ast.IfExp`, invisible to a pass that only reads `ast.Constant`. Both
      branches are walked now.

      A VARIABLE FIRST ARGUMENT, which no static pass can resolve.
      `Reviser._collision_code()` RETURNS the code and `revise.py:2025` passes
      it as `Finding(code, ...)`. The four are declared below with that reason
      attached, because a silent omission here would understate the
      denominator by four and the understatement would look like coverage.
    """
    pat_ctor = ("Finding", "FitFinding", "FitRefusal", "GridFinding", "Refusal")
    codes = set()

    def literals(node):
        """-> every string constant reachable as this argument's value."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.IfExp):
            return literals(node.body) + literals(node.orelse)
        return []

    for dirpath, _dirs, names in os.walk(ROOT):
        if any(x in dirpath for x in (".git", "__pycache__")):
            continue
        for name in sorted(names):
            if not name.endswith(".py") or name.startswith("test_"):
                continue
            try:
                tree = ast.parse(open(os.path.join(dirpath, name),
                                      encoding="utf-8").read())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = getattr(node.func, "id", None) or \
                    getattr(node.func, "attr", None)
                if fn not in pat_ctor:
                    continue
                cand = list(literals(node.args[0])) if node.args else []
                for kw in node.keywords:
                    if kw.arg == "code":
                        cand += literals(kw.value)
                for c in cand:
                    if len(c) >= 4 and c.replace("_", "").isalnum() \
                            and c.upper() == c:
                        codes.add(c)

    #: PASSED AS A VARIABLE, so no static pass can see them at the call site.
    #: `Reviser._collision_code()` returns one of these and `revise.py` builds
    #: `Finding(code, ...)` from it. Declared, with the reason, rather than
    #: silently absent (doctrine 1: the coordinate is stated where it is read).
    codes |= {"SCHEME_COLLISION", "NEAR_COLLISION", "REPEAT_ACROSS_GROUPS",
              "COLLISION_UNDECLARED"}
    return codes


VOCAB = vocabulary()
WORD = re.compile(r"\b([A-Z][A-Z0-9_]{3,})\b")

def run(*argv):
    p = subprocess.run([sys.executable, "lyric_harness.py", *argv],
                       cwd=ROOT, capture_output=True, text=True, timeout=1800)
    out = p.stdout + p.stderr
    codes = sorted({c for c in WORD.findall(out) if c in VOCAB})
    unknown = sorted({c for c in WORD.findall(out)
                      if c.isupper() and "_" in c and c not in VOCAB})
    refusal = None
    for i, ln in enumerate(out.splitlines()):
        if ln.strip().startswith("REFUSED"):
            tail = out.splitlines()[i + 1:i + 2]
            refusal = (ln.strip() + " || " + (tail[0].strip() if tail else ""))[:400]
            break
    fp = re.findall(r"md5 ([0-9a-f]{12})", out)
    rec = {"argv": list(argv), "rc": p.returncode, "codes": codes,
           "refusal": refusal, "fingerprints": fp,
           "unknown_shaped": unknown, "chars": len(out)}
    with open(LOG, "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec

def codes_for(lines, mandate, **kw):
    """-> frozenset of the codes that FIRED. The measurement, rebuilt.

    Reads `Reviser.inspect()`'s structured `per_line` and `whole` halves.
    Refusal codes are findings here and are counted as fired: `NO_SETTING`
    firing IS the layer refusing, which is a state the experiment must see,
    not a silence it must explain away.

    THE GREP PATH ABOVE IS NOT A COVERAGE MEASUREMENT and rung 1 proved it:
    on one two-line draft it reported 18 codes where the API reports 8. All
    ten extras were PROSE -- a report that explains which checks did NOT run
    necessarily names them, so grepping it counts the disclosure as the
    finding, in the OPTIMISTIC direction. Doctrine 91: a count is a
    coordinate of the RENDERING, so the rendering must not be the source of
    the count. (That argument lived on `inspect_codes()`, the per-line/whole
    split of this same call; nothing read the split, and it was DELETED
    2026-09-26 -- M-291's reason for keeping it cited a preregistration
    sentence that had already been struck, since the rebuild landed here.)
    """
    sys.path.insert(0, ROOT)
    from quality.revise import Reviser
    d = Reviser().inspect(lines, mandate, **kw)
    return frozenset({f.code for v in d["per_line"].values() for f in v}
                     | {f.code for f in d["whole"]})


def effect_of(lines, mandate, base, **delta):
    """-> (added, removed) when `delta` is applied to `base`.

    COORDINATES ARE MEASURED DIFFERENTIALLY AND THAT IS THE WHOLE POINT.
    Seeing `--isochronous` in an argv proves the flag was TYPED, never that it
    was READ -- and "declared, consumed, and dropped" is a defect shape this
    repo has shipped more than once. A coordinate whose finding set does not
    move on a draft that gives it something to say is UNREAD on that draft.
    Two inspects, one diff, no prose.
    """
    before = codes_for(lines, mandate, **base)
    after = codes_for(lines, mandate, **dict(base, **delta))
    return after - before, before - after


#: Known-answer cases. Each states what MUST fire and what MUST NOT, so the
#: instrument is exercised in both directions -- an instrument that can only
#: confirm firing cannot report silence, and silence is the finding.
def validate(tmp=None):
    """-> (passed, failures). Re-validation, two-sided, against known answers.

    Rungs 0 and 1 disqualified two earlier measurements. Both were caught by
    KNOWN-ANSWER cases rather than by inspection, so this function is the
    instrument's own gate and every case below names the defect it regresses.
    """
    import json as _json, tempfile
    tmp = tmp or tempfile.mkdtemp()
    bp = os.path.join(tmp, "v.json")
    sys.path.insert(0, ROOT)
    from quality import fit as FT
    from quality.fixtures import drawn_blueprints as DB
    from quality import corpus_lines as CL
    def mono(w):
        return w.isalpha() and DB.one_reading(w) and CL.syllables(w) == 1

    def phones(w):
        return {re.sub(r"[012]", "", p) for p in CL.cmudict()[w]}

    first, partner = CL.draw_word_pairs(1, "coverage/AA", where=mono)[0]
    other = CL.draw_words(1, "coverage/broken", where=lambda w:
        mono(w) and not phones(w) & phones(first) and
        w[-1] != first[-1])[0]["word"]
    # Eight words over the two lines is below the full lyric profile.
    # The first line divides evenly; the second has a fifth syllable.
    stem = DB.meter_words(5, "1", "coverage/stems")
    extra = DB.meter_words(1, "10", "coverage/disyllable")[0]
    first_line = " ".join(stem[:3] + [first])
    second = stem[3:] + [extra]
    fail = [first_line, " ".join(second + [other])]
    good = [first_line, " ".join(second + [partner])]
    with open(bp, "w") as blueprint:
        _json.dump({"sections": [{"name": "v1", "bars": 2,
                                 "meter": {"beats": 4, "unit": 4,
                                           "groups": [2, 2]}, "start_bar": 1}],
                    "lines": [{"text": line, "bar": i, "beat": 1, "duration": 4,
                               "section": "v1"} for i, line in enumerate(fail, 1)]},
                   blueprint)
    sub = {"blueprint": bp, "subdivision": FT.Subdivision(2, source="validate")}
    out, bad = [], []

    def check(name, cond, detail=""):
        out.append((name, bool(cond), detail))
        if not cond:
            bad.append(name)

    base = codes_for(fail, "AA")
    check("POSITIVE: a couplet that breaks its mandate fires SCHEME_VIOLATION",
          "SCHEME_VIOLATION" in base, sorted(base))
    # DEFECT 6's REGRESSION, and the reason this function exists. The old
    # grep counted `PREDICTABLE_RHYME` as fired because it is NAMED inside
    # `EXTRAPOLATED_LENGTH`'s prose about tolerance bands. It must not be here.
    check("NEGATIVE: a code merely NAMED in another finding's prose is NOT "
          "fired (PREDICTABLE_RHYME)",
          "PREDICTABLE_RHYME" not in base, sorted(base))
    check("NEGATIVE: nor RADIF_LICENSED, same prose route",
          "RADIF_LICENSED" not in base, sorted(base))
    clean = codes_for(good, "AA")
    check("NEGATIVE: a couplet that KEEPS its mandate does not fire "
          "SCHEME_VIOLATION", "SCHEME_VIOLATION" not in clean, sorted(clean))
    check("...and the instrument is not simply blind on that draft — it still "
          "reports the floor", bool(clean), sorted(clean))
    nosub = codes_for(fail, "AA", blueprint=bp)
    check("POSITIVE: no subdivision declared -> NO_SUBDIVISION and NO_SETTING",
          {"NO_SUBDIVISION", "NO_SETTING"} <= nosub, sorted(nosub))
    withsub = codes_for(fail, "AA", **sub)
    check("declaring a subdivision RETIRES NO_SUBDIVISION",
          "NO_SUBDIVISION" not in withsub and "NO_SETTING" in withsub,
          sorted(withsub))
    # DEFECT 5's REGRESSION, measured DIFFERENTIALLY. `fit` without `-v` hid
    # these; a presence check on argv would have proved nothing either way.
    added, removed = effect_of(fail, "AA", sub,
                               assume=FT.Isochrony(source="validate"))
    check("DIFFERENTIAL: --isochronous is READ — it retires NO_SETTING",
          "NO_SETTING" in removed, "removed=%s" % sorted(removed))
    check("...and adds the findings a declared even division earns",
          {"TUPLET_REQUIRED", "EVEN_DIVISION_LANDINGS"} <= added,
          "added=%s" % sorted(added))
    return out, bad


if __name__ == "__main__":
    if sys.argv[1:2] == ["--validate"]:
        rows, bad = validate()
        for name, ok, detail in rows:
            print("  %s  %s" % ("PASS" if ok else "FAIL", name))
            if not ok:
                print("        %s" % (detail,))
        print("\n%d checks, %d failing" % (len(rows), len(bad)))
        sys.exit(1 if bad else 0)
    print(json.dumps(run(*sys.argv[1:]), indent=1))
