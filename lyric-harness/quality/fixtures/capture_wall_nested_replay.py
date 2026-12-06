#!/usr/bin/env python3
"""Record the connector's replay fixture (`mcp/fixtures/wall_nested_replay.json`).

    cd lyric-harness
    python3 quality/fixtures/capture_wall_nested_replay.py [OUT]
    npx prettier --write ../mcp/fixtures/wall_nested_replay.json

It runs `nested_partial_replay` of `quality/test_production_journal.py` once
against this build's verifier and writes what each stage left in the journal:
the checkpoint after three accepted lines (`original`), the checkpoint after
a resume re-applied the first (`partial`), the record of a second resume that
restored all three and added the fourth (`final_record`), the writer's calls
after each stage, and the final lines. `mcp/test_battery_lifecycle.mjs` reads
the file as the native side of a nested replay: real checkpoint bytes, with
no model and no scoring stand-in.

No line is typed here. The lines are that test's own draw from the song
collection (`quality/corpus_lines.py`); the seed and the tags of the draw are
written into the file under `drawn`. A record made at another
LYRIC_DRAW_SEED holds other lines and serves as well. Record again when the
journal's format changes: the connector test compares the bytes of `partial`
with the checksum `final_record` carries, so a record cannot be edited by
hand. (The second command only lays the file out as the repository's
formatting check expects; it changes no value.)
"""
import hashlib
import json
from pathlib import Path
import sys

HARNESS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HARNESS))
from quality import corpus_lines as CL
from quality import test_production_journal as journal

SOURCES = ('lyric_harness.py', 'quality/loop.py', 'quality/revise.py')
KEPT = ('calls_after_original', 'calls_after_partial', 'calls_after_final',
        'partial', 'original', 'final_record', 'final_lines')


def record():
    run = journal.nested_partial_replay(journal._reviser())
    out = {
        'scope': 'Actual Reviser.verify through _try_tier1, persisted native '
                 'checkpoints, two finite resumes, no model or scoring mocks. '
                 'Recorded by lyric-harness/quality/fixtures/'
                 'capture_wall_nested_replay.py.',
        'drawn': {
            'tool': 'lyric-harness/quality/corpus_lines.py',
            'seed': CL.seed(),
            'tags': ['journal/nested'] + [f'journal/nested/{n}' for n in range(1, 5)],
        },
        'native_source_sha256': {
            f'lyric-harness/{name}':
                hashlib.sha256((HARNESS / name).read_bytes()).hexdigest()
            for name in SOURCES},
    }
    out.update((key, run[key]) for key in KEPT)
    return out


def main(argv):
    target = (Path(argv[1]) if len(argv) > 1
              else HARNESS.parent / 'mcp' / 'fixtures' / 'wall_nested_replay.json')
    target.write_text(json.dumps(record(), indent=2) + '\n')
    print(f'wrote {target}')


if __name__ == '__main__':
    main(sys.argv)
