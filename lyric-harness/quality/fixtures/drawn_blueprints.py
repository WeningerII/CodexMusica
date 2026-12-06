#!/usr/bin/env python3
"""Fixture blueprints whose words are drawn, never written.

The owner's ruling of 1 Dec 2026 covers the written fixture songs under this
directory: no writing in a test or its sample data, whoever wrote it. A test
that needs a bar-grid blueprint gets one here. The STRUCTURE is carried as
numbers (sections, meters, bars, where each line sits, how many syllables it
holds); every WORD is a seeded draw from the song corpus through
`quality/corpus_lines.py`, so no line here was written by anyone for this
project and a new seed gives a new song of the same shape.

What a drawn line is held to, so the numbers a test pins do not move:
  - its syllables, by the dictionary, equal the count the structure names;
  - every word of it has exactly ONE dictionary reading, so the count and the
    stresses are the same whether a reader takes the first reading or all;
  - it is printed as its words alone, lower case, with no punctuation.

Nothing here runs the code a test is testing: a line is chosen on the staged
dictionary alone.

Run: python3 -m quality.fixtures.drawn_blueprints [song|moonlight] [--seed N]
"""
import functools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from quality import corpus_lines as CL  # noqa: E402

_SEVEN_EIGHT = {"beats": 7, "unit": 8, "groups": [3, 2, 2]}
_FOUR_FOUR = {"beats": 4, "unit": 4, "groups": [2, 2]}

#: The bar-grid song: seven sections over sixteen bars, one line to a bar.
#: Each section is (name, meter, syllables of each line). A tuple of counts
#: is ONE line made of that many drawn lines set end to end: no corpus pool
#: of 16-syllable lines spans enough files to draw from, and two lines of 8
#: do. `UNREAD` is a line of six one-syllable words with a string no
#: dictionary reads set before its last word; `RETURN` repeats the named
#: section word for word.
UNREAD = "unread"
SONG = (
    ("verse1", _SEVEN_EIGHT, (9, 8, 8, 8)),
    ("pre", _FOUR_FOUR, (7,)),
    ("chorus", _FOUR_FOUR, ((8, 8), (8, 8))),
    ("verse2", _SEVEN_EIGHT, (8, 8, 8, 8)),
    ("bridge", _FOUR_FOUR, (UNREAD, 8)),
    ("chorus2", _FOUR_FOUR, ("chorus",)),
    ("outro", _FOUR_FOUR, (8,)),
)

#: The function song: three verses, a chorus that returns twice word for
#: word and holds the declared hook as its first line, and a bridge, all in
#: 4/4. Each section is (name, meter, syllables of each line, function). No
#: corpus pool of 12-syllable lines spans enough files either, so that line
#: is two of 6.
MOONLIGHT = (
    ("verse1", _FOUR_FOUR, (10, 10, (6, 6), 10), "verse"),
    ("chorus1", _FOUR_FOUR, ((8, 8), (8, 8)), "chorus"),
    ("verse2", _FOUR_FOUR, (10, 10, 10, 10), "verse"),
    ("chorus2", _FOUR_FOUR, ("chorus1",), "chorus"),
    ("bridge", _FOUR_FOUR, (8, 8), "bridge"),
    ("verse3", _FOUR_FOUR, (11, 10, 10, 10), "verse"),
    ("chorus3", _FOUR_FOUR, ("chorus1",), "chorus"),
)

#: The fewest primary stresses in a drawn line of eight syllables or more.
#: Two halves of a chorus line then carry four, more than the two heads a
#: 4/4 bar grouped (2, 2) has.
MIN_PRIMARY = 2


@functools.lru_cache(maxsize=1)
def _many_readings():
    """-> the words `cmudict.dict` lists more than one reading for."""
    out = set()
    with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) >= 2 and re.search(r"\(\d+\)$", parts[0]):
                out.add(re.sub(r"\(\d+\)$", "", parts[0]).lower())
    return frozenset(out)


def primary_stresses(line):
    """-> the primary-stressed syllables of a line the dictionary reads."""
    return sum(1 for w in CL.words_of(line)
               for p in CL.cmudict()[w] if p[-1] == "1")


def one_reading(line):
    """True when every word of the line has exactly one dictionary reading."""
    ws = CL.words_of(line)
    return bool(ws) and all(w in CL.cmudict() and w not in _many_readings()
                            for w in ws)


@functools.lru_cache(maxsize=None)
def _facts(line):
    """-> (syllables, words, primary stresses) of a plain line whose every
    word has one reading, or None for any other line."""
    if not CL.filter_from(plain=True)(line) or not one_reading(line):
        return None
    return (CL.syllables(line), len(CL.words_of(line)),
            primary_stresses(line))


def _where(syllables, words=None, primary=0):
    def keep(line):
        facts = _facts(line)
        return (facts is not None and facts[0] == syllables
                and (words is None or facts[1] == words)
                and facts[2] >= primary)
    return keep


def _bare(line):
    """A drawn line as its words alone: lower case, no punctuation."""
    return " ".join(CL.words_of(line))


def _counts(shape):
    """-> {syllables: how many drawn lines of that length the shape needs}."""
    need = {}
    for _name, _meter, lines, *_function in shape:
        for spec in lines:
            if isinstance(spec, int):
                need[spec] = need.get(spec, 0) + 1
            elif isinstance(spec, tuple):
                for k in spec:
                    need[k] = need.get(k, 0) + 1
    return need


def build(shape, tag, seed_value=None):
    """-> a blueprint dict of `shape`, its words drawn under `tag`.

    Lines of one length come from one draw, so no two of them share a
    source file while files last."""
    drawn = {}
    for k, n in sorted(_counts(shape).items()):
        drawn[k] = [_bare(l) for l in CL.lines(
            n, f"{tag}/{k}", where=_where(
                k, primary=MIN_PRIMARY if k >= 8 else 0),
            seed_value=seed_value)]
    sections, lines, texts, bar = [], [], {}, 1
    for name, meter, specs, *function in shape:
        sections.append({"name": name, "bars": len(specs),
                         "meter": dict(meter, groups=list(meter["groups"])),
                         "start_bar": bar})
        if function:
            sections[-1]["function"] = function[0]
        texts[name] = []
        for spec in specs:
            if spec == UNREAD:
                six = _bare(CL.lines(
                    1, f"{tag}/unread", where=_where(6, words=6),
                    seed_value=seed_value)[0]).split()
                text = " ".join(six[:-1] + [CL.nonword(
                    f"{tag}/unread", seed_value=seed_value, length=9)]
                    + six[-1:])
            elif isinstance(spec, int):
                text = drawn[spec].pop(0)
            elif isinstance(spec, tuple):
                text = " ".join(drawn[k].pop(0) for k in spec)
            else:
                text = None
            if text is None:
                # a section that returns another, word for word
                for back in texts[spec]:
                    texts[name].append(back)
                sections[-1]["bars"] = len(texts[spec])
                continue
            texts[name].append(text)
        for text in texts[name]:
            lines.append({"text": text, "bar": bar, "beat": 1,
                          "duration": meter["beats"], "section": name})
            bar += 1
    return {"_note": "Drawn fixture: the structure is declared in "
                     "quality/fixtures/drawn_blueprints.py and every word is "
                     "a seeded draw from the song corpus "
                     f"(LYRIC_DRAW_SEED={CL.seed() if seed_value is None else int(seed_value)}, "
                     f"tag {tag}). Not a song.",
            "sections": sections, "lines": lines}


def song(seed_value=None):
    """The bar-grid song: 4/4 bars that overflow at two slots a pulse, 7/8
    bars that do not, a chorus that returns word for word, and one string no
    dictionary reads in the bridge."""
    return build(SONG, "drawn-blueprint/song", seed_value)


def moonlight(seed_value=None):
    """The function song: declared verse, chorus and bridge sections, three
    chorus instances alike word for word, the chorus's first line declared
    as the hook and found nowhere else, and a title of two drawn words that
    the hook does not hold."""
    bp = build(MOONLIGHT, "drawn-blueprint/moonlight", seed_value)
    hook = next(l["text"] for l in bp["lines"] if l["section"] == "chorus1")
    need = hook.split()
    for line in bp["lines"]:
        have = line["text"].split()
        if not line["section"].startswith("chorus") and any(
                have[i:i + len(need)] == need
                for i in range(len(have) - len(need) + 1)):
            raise ValueError(
                f"the hook's words stand outside the chorus, in "
                f"{line['section']} (LYRIC_DRAW_SEED="
                f"{CL.seed() if seed_value is None else int(seed_value)})")
    used = {w for l in bp["lines"] for w in CL.words_of(l["text"])}
    title = [d["word"] for d in CL.draw_words(
        2, "drawn-blueprint/moonlight/title",
        where=lambda w: w not in used, seed_value=seed_value)]
    note = bp.pop("_note")
    return {"_note": note, "title": " ".join(title), "hooks": [hook], **bp}


def text_of(blueprint):
    """-> the blueprint as a draft: a `[section]` header, its lines, and a
    blank line between sections."""
    out, last = [], None
    for line in blueprint["lines"]:
        if line["section"] != last:
            if out:
                out.append("")
            out.append(f"[{line['section']}]")
            last = line["section"]
        out.append(line["text"])
    return "\n".join(out) + "\n"


def write(blueprint, directory, stem):
    """Write `<stem>.blueprint.json` and `<stem>.txt` in `directory`.
    -> (blueprint path, draft path)."""
    bp = os.path.join(directory, f"{stem}.blueprint.json")
    txt = os.path.join(directory, f"{stem}.txt")
    with open(bp, "w", encoding="utf-8") as f:
        json.dump(blueprint, f, indent=2)
        f.write("\n")
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text_of(blueprint))
    return bp, txt


BUILDERS = {"song": song, "moonlight": moonlight}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    seed_value = None
    if "--seed" in argv:
        at = argv.index("--seed")
        seed_value = int(argv[at + 1])
        del argv[at:at + 2]
    name = argv[0] if argv else "song"
    if name not in BUILDERS:
        print(f"unknown blueprint {name!r}; one of {sorted(BUILDERS)}",
              file=sys.stderr)
        return 2
    json.dump(BUILDERS[name](seed_value), sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
