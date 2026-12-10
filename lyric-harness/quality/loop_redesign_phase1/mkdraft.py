# Build a fixture draft the way mcp/test.mjs's live block does.
import re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from quality import corpus_lines as CL


def main():
    seed, lines, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rep = subprocess.run([sys.executable, 'lyric_harness.py', 'plan', f'--seed={seed}', f'--lines={lines}'],
                         capture_output=True, text=True).stdout
    n = int(re.search(r'-> (\d+) line\(s\)', rep).group(1))
    m = re.search(r'RETURNS: (.*)', rep).group(1).strip()
    classes = [] if m == '(none)' else [[int(x) for x in g.split(',')] for g in m.split(';')]
    d = CL.lines(n, "loop-redesign/draft", seed_value=int(seed))
    for c in classes:
        for ln in c[1:]: d[ln-1] = d[c[0]-1]
    open(out, 'w').write('\n'.join(d) + '\n')
    print(n, 'lines; returns', classes)


if __name__ == "__main__":
    main()
