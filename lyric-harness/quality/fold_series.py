"""Time successive `--propose=defer:` FOLDS on a FLAGGED draft — the
M-170 time audit's item 3, as an instrument rather than a scratch script
(standing rule 3: a measurement used twice is a defect report).

Recipe: `plan --seed=SEED` declares N lines; the draft is N sung lines
drawn by seed from the song collection, one per file; the command is
`finish DRAFT --seed=SEED --propose=defer:STATE` — the live path, the
blueprint and subdivision the plan's own. Each fold fills
`pending.answer` with a sung line from a pool drawn the same way (from
the lines the shipped answer parser reads back as themselves), re-runs
the IDENTICAL command in a fresh process, and prints the wall time beside
the load-independent quantity: the grading calls the run reports.

THE LINES ARE DRAWN, NOT TYPED (2026-12-02). The draft and the answer pool
were typed: N filler lines from one typed template over a bank of end words
(test_verbs §44's recipe) and eight typed one-liners. Under the
owner's ruling of 1 Dec 2026 (no typed lines) both are drawn by
`quality/corpus_lines.py`, keyed by `LYRIC_DRAW_SEED` (printed on the CMD
line), which is a different seed from the plan's `--seed`. Drawn lines are
not chosen to be flagged: what the plan's mandate makes of them is what the
series times. Series measured before this date used the typed draft and are
not comparable draft for draft.

Usage:  python3 quality/fold_series.py TAG [--seed=16] [--folds=6]
                [extra finish args...]      e.g.  a1 --attempts=1
Writes DRAFT and STATE under the scratch dir named by FOLD_SERIES_DIR
(default: a temp dir), never under the repo. Prints one line per fold;
it DECIDES nothing (doctrine 89: a series, not a number).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HARN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HARN not in sys.path:
    sys.path.insert(0, HARN)

from quality import corpus_lines  # noqa: E402
from quality.propose import parse_line  # noqa: E402

#: How many answers the pool holds; a fold answers line L with
#: `pool[(fold + L) % ANSWERS]`.
ANSWERS = 8


def filler(n, seed_value=None):
    """-> n sung lines drawn by seed, one per file while files last: the
    draft."""
    return corpus_lines.lines(n, "fold_series/filler", seed_value=seed_value)


def reads_back(line):
    """True when the shipped answer parser (`quality.propose.parse_line`)
    reads `line` back as itself. It refuses, on purpose, a line wrapped in
    quotation marks, and a refused answer stops the run, so an answer is
    drawn only from lines it reads back. Found 2026-12-02: draw seed 2 drew
    such a line and the density fixture stopped refused at its second
    call."""
    return parse_line(line) == line


def answer_pool(seed_value=None):
    """-> the `ANSWERS` sung lines a fold answers with, drawn by seed from
    the lines `reads_back` keeps."""
    return corpus_lines.lines(ANSWERS, "fold_series/answers", where=reads_back,
                              seed_value=seed_value)


def declared_lines(seed, extra=()):
    """-> the line count `plan --seed=SEED` declares, read off its report."""
    shape = [a for a in extra if a.startswith("--lines=")]
    p = subprocess.run([sys.executable, "lyric_harness.py", "plan", f"--seed={seed}", *shape],
                       cwd=HARN, capture_output=True, text=True)
    m = re.search(r"Write a song: (\d+) lines", p.stdout)
    if not m:
        sys.exit(f"REFUSED — plan --seed={seed} declared no line count "
                 f"(rc {p.returncode})")
    return int(m.group(1))


def answer_pending(pending, fold, answer_for_line=None):
    """Render every current deferred question; unknown kinds refuse explicitly."""
    if answer_for_line is None:
        pool = answer_pool()
        answer_for_line = lambda line: pool[(fold + line) % len(pool)]  # noqa: E731
    choose = answer_for_line
    kind, record = pending['kind'], pending['record']
    if kind == 'propose':
        return choose(record['line'])
    if kind == 'propose_group':
        members = record['members']
    elif kind == 'propose_batch':
        members = [row['line'] for row in record['records']]
    else:
        raise ValueError(f'unsupported pending kind: {kind}')
    return '\n'.join(f'L{line}: {choose(line)}' for line in members)


def main(argv):
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    tag, extra = argv[0], []
    seed, folds = 16, 6
    for a in argv[1:]:
        if a.startswith("--seed="):
            seed = int(a.split("=", 1)[1])
        elif a.startswith("--folds="):
            folds = int(a.split("=", 1)[1])
        else:
            extra.append(a)
    d = os.environ.get("FOLD_SERIES_DIR") or tempfile.mkdtemp(prefix="fold_series_")
    os.makedirs(d, exist_ok=True)
    n = declared_lines(seed, extra)
    draft = os.path.join(d, f"draft{seed}_{tag}.txt")
    state = os.path.join(d, f"state{seed}_{tag}.json")
    if os.path.exists(state) or os.path.exists(draft):
        sys.exit("REFUSED — draft/state already exists; use a new tag to preserve evidence")
    with open(draft, "w", encoding="utf-8") as f:
        f.write("".join(f"{line}\n" for line in filler(n)))
    cmd = [sys.executable, "lyric_harness.py", "finish", draft, f"--seed={seed}",
           f"--propose=defer:{state}"] + extra
    print(f"CMD: {' '.join(cmd)}   ({n} lines drawn by seed "
          f"{corpus_lines.seed()}; dir {d})", flush=True)
    for fold in range(folds + 1):
        on_record = 0
        if os.path.exists(state):
            st = json.load(open(state))
            on_record = (len(st["answered"]["propose"])
                         + len(st["answered"]["propose_group"]))
        t0 = time.time()
        p = subprocess.run(["timeout", "600"] + cmd, cwd=HARN,
                           capture_output=True, text=True)
        wall = time.time() - t0
        memo = [l.strip() for l in p.stdout.splitlines()
                if "REPLAY MEMO" in l or "revise_loop:" in l]
        q, pend, rec = "(none)", None, None
        if os.path.exists(state):
            st = json.load(open(state))
            pend = st.get("pending")
            if pend:
                rec = pend["record"]
                q = (f"{pend['kind']} L{rec.get('line')} "
                     f"attempt={rec.get('attempt')} members={rec.get('members')}")
        print(f"FOLD {fold}: rc={p.returncode} wall={wall:.1f}s "
              f"answers_on_record={on_record} Q={q}", flush=True)
        for l in memo:
            print("    |", l[:170], flush=True)
        if p.returncode != 4:
            print("STOP (not suspended)", flush=True)
            for l in p.stdout.splitlines():
                if re.search(r"revise_loop|round \d|unresolved|FINISHED|STOP", l):
                    print("    #", l[:220], flush=True)
            if p.returncode not in (0, 3):
                print(p.stdout, p.stderr, flush=True)
                return 2
            return 0
        st["pending"]["answer"] = answer_pending(pend, fold)
        json.dump(st, open(state, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
