import os
# Finding: "chain rhyme (interlocking scheme)" returns verdict None (unreadable)
# for pairs that the dictionary and the plain rhyme schema both read as rhymes.
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lyric-harness"))
from quality import relations as R
from quality.phonology import get
ph = get("eng")
s = R.REGISTRY["chain rhyme (interlocking scheme)"]
pairs = [("bet", "get"), ("her", "fur"), ("han", "con"), ("bone", "own"),
         ("law", "raw"), ("jerk", "work"), ("cease", "peace"), ("sake", "make"),
         ("ache", "break"), ("fleece", "cease"), ("pie", "why"), ("whom", "gloom")]
for a, b in pairs:
    r = R.realise(s, R.build_stream([a, b], ph, stanzas=[0, 1]))
    print(f"{a}/{b}: verdict {[x.verdict for x in r]}")
