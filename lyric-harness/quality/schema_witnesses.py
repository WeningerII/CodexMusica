"""The witness tables of the schema census: exhibit, contrast and finding
lines, graded by `Reviser.grade` in `quality/schema_census.py` and in the
tests that check the census (`quality/test_capabilities.py`,
`quality/test_mandate_relation.py`, `quality/test_production_relations.py`).

WHY THEY ARE HERE. The owner ruled on 2026-12-01 that no typed writing,
human- or AI-written, belongs in the engine. Until 2026-12-02 these four
tables sat in `quality/relations.py`, which the song program loads; nothing
the song program runs ever read them. They moved here unchanged, outside
what `lyric_harness` can import (`quality/test_capabilities.py` section 11
checks that).

A ROW THAT IS A REAL LINE READS IT, NEVER QUOTES IT (2026-12-02). Each line
a row takes from this repository's corpus is `cite(file, line, digest)`: the
line is read from `corpus/<file>` when this module loads, and the digest
beside the citation fails loudly if the corpus line moves or changes
(`quality/test_capabilities.py` section 12 checks that no row quotes a
corpus line instead).

NO ROW IS TYPED (2026-12-11). Until then the constructed word pairs and the
lines of three works the corpus does not hold were typed here. Each is now
built where its row stands, by one of three routes, and the row's comment
says which: DRAWN by seed from the song collection (`_draw_endpoints`,
`_draw_repetition`, `_draw_epistrophe`), GENERATED from the pronouncing
dictionary (`_draw_oronym`), or READ from the registry's own cited source
(`_registry_example`). A draw is chosen by the shape the schema's registry
row states, read off the dictionary and the collection; no draw asks a
grade or a schema's judge, so a row the grade answers wrongly is a finding
and stays as drawn.

The comments on each table are the ones it carried in `relations.py`; a
section sign or an `M-` reference in them points where it did there.
"""

import functools
import os
import re

from quality import corpus_lines as CL

#: The seed every contrast word below was drawn with (`LYRIC_DRAW_SEED`,
#: else the draw tool's default).
SEED = CL.seed()

#: `cite` and `CitationMoved` live in `corpus_lines`, so a test can cite a
#: line without importing these tables; they are re-exported here for the
#: rows below and every existing caller.
from quality.corpus_lines import CitationMoved, cite  # noqa: E402,F401


def without_margin_number(text):
    """-> `text` without the line number an edition prints in its margin
    after every tenth line (`eng_british_john_keats.txt` does). The number
    is the edition's, not the poem's; read as the line's last word, the
    grade refuses it as a numeral."""
    return re.sub(r"\s{2,}\d+$", "", text)


#: A word as the draw tool counts words (`corpus_lines.words_of`).
_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")


@functools.lru_cache(maxsize=1)
def _readings():
    """-> {word: [phones, ...]}: EVERY reading of every word in the staged
    `cmudict.dict` (`corpus_lines.cmudict` keeps only the first)."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           []).append(tuple(parts[1:]))
    return out


def _bare(phone):
    return phone.rstrip("012")


@functools.lru_cache(maxsize=None)
def _sounds(word):
    """-> ((vowels, {first sound, last sound}), ...): one per reading the
    dictionary gives `word`, stress marks dropped."""
    return tuple(({_bare(x) for x in q if x[-1].isdigit()},
                  {_bare(q[0]), _bare(q[-1])})
                 for q in _readings().get(word, ()))


def apart(word, others):
    """True when `word` is a plain word with ONE reading in the pronouncing
    dictionary and shares with every word of `others`, under each reading
    the dictionary gives that word: no vowel, no first or last sound (either
    way round), and not its last two letters. Such a pair stands in no
    rhyme, assonance, consonance, alliteration, reversed or spelled relation
    at all, whichever reading a grade takes."""
    mine = _sounds(word)
    if not word.isalpha() or len(mine) != 1:
        return False
    vowels, ends = mine[0]
    for other in others:
        other = other.lower()
        if word == other or word[-2:] == other[-2:]:
            return False
        for v, e in _sounds(other):
            if vowels & v or ends & e:
                return False
    return True


def _slot(slot):
    """"2" -> (1, "end"); "2.head" -> (1, "head"); "2.T5" -> (1, 5)."""
    line, _, at = slot.partition(".")
    return int(line) - 1, ("end" if not at else "head" if at == "head"
                           else int(at[1:]))


def _span(text, at):
    spans = [m.span() for m in _WORD.finditer(text)]
    return spans[-1] if at == "end" else spans[0] if at == "head" \
        else spans[at - 1]


#: {tag: (drawn word, the file whose sung line ends on it)}, for the report.
DRAWN = {}


def drawn_contrast(tag, lines, slot, apart_from):
    """-> `lines` with the word at `slot` replaced by a word drawn by seed
    (`corpus_lines.draw_words`, tag `schema_witnesses/<tag>`) among the last
    words of sung lines that are `apart` from the words at the
    `apart_from` slots, capitalised as the word it replaces. The first
    word drawn is the contrast: the grade must say it stands in none of the
    schema, and a grade that says it does is a finding, never a reason to
    draw again."""
    others = []
    for s in apart_from:
        i, at = _slot(s)
        a, b = _span(lines[i], at)
        others.append(lines[i][a:b])
    unread = [w for w in others if w.lower() not in _readings()]
    if unread:
        raise ValueError(f"{tag}: the dictionary cannot read {unread}")
    got = CL.draw_words(1, "schema_witnesses/" + tag,
                        where=lambda w: apart(w, others))[0]
    DRAWN[tag] = (got["word"], got["file"])
    i, at = _slot(slot)
    a, b = _span(lines[i], at)
    word = got["word"]
    if lines[i][a].isupper():
        word = word[0].upper() + word[1:]
    out = list(lines)
    out[i] = lines[i][:a] + word + lines[i][b:]
    return tuple(out)


@functools.lru_cache(maxsize=1)
def _end_readings():
    """-> {word: phones}: every plain word that ends a sung line of the
    collection (`corpus_lines._end_words`) and has exactly ONE reading in
    the dictionary, with that reading. The population the endpoints below
    are drawn from: a word with two readings can be graded on the other
    one (the `linked rhyme` row says where that was met)."""
    return {w: _readings()[w][0]
            for ws in CL._end_words().values() for w in ws
            if w.isalpha() and len(_readings().get(w, ())) == 1}


def _vowels(phones):
    return [p for p in phones if p[-1].isdigit()]


#: The word-pair schemas whose contrast is the left endpoint against a
#: drawn rhyme of it (`_word_pair_rows`).
_RHYMING_CONTRAST = frozenset({"light rhyme", "pararhyme", "rime riche"})


def _draw_endpoints(name):
    """-> (left, right): the two end words of `name`'s exhibit, DRAWN by
    seed (tags `schema_witnesses/<name>/left` and `/right`) among
    `_end_readings` by the shape the schema's registry row states. The
    shape is read off the dictionary's phones (`corpus_lines.end_key`,
    `initial_onset`, `final_coda`), never off a grade:

      assonance          two one-syllable words on one vowel that do not
                         rhyme (`end_key` "rhyme")
      pararhyme          two one-syllable words with the same consonants
                         before the vowel and the same after it, neither
                         run empty, on different vowels
      rime riche         two different one-syllable words with one and the
                         same reading
      light rhyme        a one-syllable word whose vowel is marked stressed,
                         and a longer word whose last vowel is marked
                         unstressed, the two alike from that vowel on
      subtractive rhyme  two one-syllable words on one vowel, where the
                         consonants after the right word's vowel open those
                         after the left word's, which then go on

    ONE VOWEL is one `end_key` "assonance", in which a vowel before R is a
    vowel of its own, as the engine hears it. The subtractive draw first
    compared the bare vowel phone and at seeds 35 and 38 drew a word
    closing on R against an open word on the plain vowel: no instance of
    the schema, whose nucleus must agree, and the grade said so. That was
    this rule's error, not a finding; the rule now reads the same key as
    the assonance draw.

    ONE-SYLLABLE WORDS, where the consonants before and after the vowel are
    the word's own and no division into syllables has to be assumed (light
    rhyme's longer word is read only from its last vowel on). The left word
    is drawn first, file first (`corpus_lines.draw_words`), among the words
    that have a partner; the right word among its partners. For the three
    names in `_RHYMING_CONTRAST` the left word must also have the rhyme
    with another opening that their contrast draws."""
    tag = "schema_witnesses/" + name
    said = _end_readings()
    one = {w for w, p in said.items() if len(_vowels(p)) == 1}
    vowel = {w: _bare(_vowels(p)[-1]) for w, p in said.items()}
    coda = {w: CL.final_coda(w) for w in said}
    rime = {w: CL.end_key(w, "rhyme") for w in one}
    lefts = rights = one
    fits = None                       # what a partner must also be, if anything
    if name == "assonance":
        key = functools.partial(CL.end_key, relation="assonance")
        fits = lambda a, b: rime[a] != rime[b]                    # noqa: E731
    elif name == "pararhyme":
        key = lambda w: ((CL.initial_onset(w), coda[w])           # noqa: E731
                         if CL.initial_onset(w) and coda[w] else None)
        fits = lambda a, b: vowel[a] != vowel[b]                  # noqa: E731
    elif name == "rime riche":
        key = said.get
    elif name == "light rhyme":
        lefts = {w for w in one if _vowels(said[w])[0][-1] == "1"}
        rights = {w for w, p in said.items()
                  if len(_vowels(p)) > 1 and _vowels(p)[-1][-1] == "0"}
        key = lambda w: (vowel[w], coda[w])                       # noqa: E731
    elif name == "subtractive rhyme":
        key = functools.partial(CL.end_key, relation="assonance")
        fits = lambda a, b: (len(coda[b]) < len(coda[a])          # noqa: E731
                             and coda[a][:len(coda[b])] == coda[b])
    else:
        raise ValueError(f"{name}: no shape is stated here to draw it by")
    by = {}
    for w in rights:
        if key(w) is not None:
            by.setdefault(key(w), set()).add(w)
    openings = {}
    for w in one:
        openings.setdefault(rime[w], set()).add(CL.initial_onset(w))

    def partners(w):
        return (x for x in by.get(key(w), ())
                if x != w and (fits is None or fits(w, x)))
    eligible = {w for w in lefts
                if (name not in _RHYMING_CONTRAST or len(openings[rime[w]]) > 1)
                and any(partners(w))}
    left = CL.draw_words(1, tag + "/left",
                         where=eligible.__contains__)[0]["word"]
    right = CL.draw_words(1, tag + "/right", min_files=1,
                          where=set(partners(left)).__contains__)[0]["word"]
    return left, right


def _registry_example(name):
    """-> (left, right): the example pair the registry row of `name` holds,
    READ from the recorded source of its traditions
    (`relations.REGISTRY[name].traditions[...].why`, which quotes the
    source's definition with its two example words in one parenthesis).
    Refuses when the row holds no such pair, or more than one."""
    from quality import relations
    found = sorted({m.groups() for t in relations.REGISTRY[name].traditions
                    for m in re.finditer(r"\(([a-z]+), ([a-z]+)\)", t.why)})
    if len(found) != 1:
        raise ValueError(
            f"{name}: the registry's cited sources hold {len(found)} example "
            f"pairs, not one; this row reads exactly one")
    return found[0]


def _word_pair_rows(name, left, right, *, reverse=False):
    """-> the (exhibit, contrast) rows of a schema whose evidence is two
    end words: `left` and `right` each stand in place of the last word of
    a line drawn by seed (tag `schema_witnesses/<name>/carriers`: three
    words or more, each with one reading). The two words are never typed
    by a caller: `_draw_endpoints` draws them, or `_registry_example` reads
    them. The contrast is the pair the other way round (`reverse`), the
    left word against a drawn rhyme of it (`_RHYMING_CONTRAST`), or the
    left word against a word drawn `apart` from it (`drawn_contrast`)."""
    tag = "schema_witnesses/" + name
    words = (left, right)
    lines = tuple(" ".join([*CL.words_of(line)[:-1], word]) for line, word in zip(
        CL.lines(2, tag + "/carriers", where=lambda line: len(CL.words_of(line)) >= 3
                 and all(len(_readings().get(w, ())) == 1 for w in CL.words_of(line))), words))
    if reverse:
        contrast = lines[::-1]
    elif name in _RHYMING_CONTRAST:
        # The near miss still rhymes with the left endpoint. It loses the
        # stress contrast, changed vowel or identical onset the schema needs.
        rime = CL.end_key(left, "rhyme")
        mate = CL.draw_words(1, tag + "/rhyming-contrast", where=lambda w:
            len(_readings().get(w, ())) == 1 and CL.syllables(w) == 1 and
            CL.end_key(w, "rhyme") == rime and CL.initial_onset(w) != CL.initial_onset(left),
            min_files=1)[0]["word"]
        contrast = (lines[0], lines[1].rsplit(" ", 1)[0] + " " + mate)
    else:
        contrast = drawn_contrast(tag, lines, "2", ("1",))
    return ((*lines, "1", "2"), (*contrast, "1", "2"))


def _draw_bound_pair(name, slot):
    """Draw monosyllabic endpoints and keep the declared word position."""
    tag = "schema_witnesses/" + name
    def readable(w):
        return (w.isalpha() and len(_readings().get(w, ())) == 1
                and CL.syllables(w) == 1 and bool(CL.final_coda(w)))
    left, right = CL.draw_word_pairs(1, tag, where=readable)[0]
    carriers = CL.lines(2, tag + "/carriers", where=lambda line:
                        len(CL.words_of(line)) >= 4 and all(
                            len(_readings().get(w, ())) == 1 for w in CL.words_of(line)))
    slots = ("1" + slot, "2" + slot)
    lines = []
    for line, word, position in zip(carriers, (left, right), slots):
        a, b = _span(line, _slot(position)[1])
        lines.append(line[:a] + word + line[b:])
    if name == "anaphora":
        a, b = _span(lines[1], "head")
        lines[1] = lines[1][:a] + left + lines[1][b:]
    contrast = drawn_contrast(tag, lines, slots[1], slots[:1])
    return ((*lines, *slots), (*contrast, *slots))


def _draw_phrase_pair(name):
    """Two successive rhyme families put a matched syllable on either side of the word boundary."""
    tag = "schema_witnesses/" + name
    def mono(w):
        return (w.isalpha() and len(_readings().get(w, ())) == 1
                and CL.syllables(w) == 1 and bool(CL.final_coda(w)))
    first, second = CL.draw_word_pairs(2, tag + "/feet", where=mono)
    lines = tuple(" ".join(words) for words in zip(first, second))
    contrast = drawn_contrast(tag + "/end", lines, "2", ("1", "1.head"))
    contrast = drawn_contrast(tag + "/head", contrast, "2.head", ("1", "1.head"))
    return ((*lines, "1", "2"), (*contrast, "1", "2"))


def _draw_coda_exhibit(name):
    from quality.quotients import MANNER
    tag = "schema_witnesses/" + name
    cluster = name.startswith("cluster")
    scots = name.startswith("Scots")
    family = name == "family rhyme"
    words = {w for ws in CL._end_words().values() for w in ws}
    sounds = {w: (CL.end_key(w, "assonance"), CL.final_coda(w))
              for w in words if w.isalpha() and len(_readings().get(w, ())) == 1
              and CL.syllables(w) == 1 and CL.final_coda(w)}
    def key(vowel, coda):
        if scots:
            return vowel, coda
        if family:
            return vowel, MANNER.get(coda[-1])
        return coda
    groups = {}
    for w, (vowel, coda) in sounds.items():
        if (len(coda) >= 2 if cluster else len(coda) == 1) and coda[-1] in MANNER:
            groups.setdefault(key(vowel, coda), set()).add(w)
    def partners(w):
        v, c = sounds[w]
        return {x for x in groups.get(key(v,c), ()) if x != w and (
            (scots and CL.initial_onset(w) != CL.initial_onset(x)) or
            (family and c != sounds[x][1]) or (not scots and not family and v != sounds[x][0]))}
    eligible = {w for group in groups.values() for w in group if partners(w)}
    left = CL.draw_words(1, tag + "/left", where=eligible.__contains__)[0]["word"]
    right = CL.draw_words(1, tag + "/right", where=partners(left).__contains__, min_files=1)[0]["word"]
    v, c = sounds[left]
    def contrasting(w):
        if w not in sounds:
            return False
        other_v, other_c = sounds[w]
        return ((other_v == v if family or scots else other_v != v) and other_c != c
                and (not family or MANNER.get(other_c[-1]) != MANNER[c[-1]]))
    other = CL.draw_words(1, tag + "/contrast", where=contrasting, min_files=1)[0]["word"]
    return ((left, right, "1", "2"), (left, other, "1", "2"))


#: A sung line a grade can be handed whole (`corpus_lines.filter_from`):
#: plain punctuation, every word in the dictionary, and a last word that
#: is plain and has an end key.
_GRADABLE = CL.filter_from(plain=True, is_readable=True, keyed=True)


@functools.lru_cache(maxsize=None)
def _ending(line):
    """-> the last word of a `_GRADABLE` sung line when the dictionary gives
    that word exactly ONE reading, else None."""
    if not _GRADABLE(line):
        return None
    word = CL.words_of(line)[-1]
    return word if len(_readings().get(word, ())) == 1 else None


def _draw_repetition():
    """-> the `repetition` row, every line a real sung line: the exhibit is
    two neighbouring lines of ONE song that end on the same word, drawn by
    seed (`corpus_lines.run`, tag `schema_witnesses/repetition`); the
    contrast is a third sung line, drawn by seed among the lines of the
    whole collection that end on another word rhyming with that one
    (`end_key` "rhyme" alike, the consonant before the stressed vowel
    unlike), set before the exhibit's first line: a rhyme, and no
    repetition. All three have an `_ending`.

    THE CONTRAST'S OTHER LINE IS NOT A NEIGHBOUR. Runs of three lines of one
    song whose first two ends rhyme so and whose last two repeat span 13
    files (measured 2026-12-11), under the draw tool's floor of 50; the
    runs of two drawn from here span 171."""
    tag = "schema_witnesses/repetition"
    rhymed = {}
    for kept in CL.pool(_ending).values():
        for line in kept:
            rhymed.setdefault(CL.end_key(_ending(line), "rhyme"),
                              set()).add(CL.onset(_ending(line)))

    def repeats(pair):
        a, b = _ending(pair[0]), _ending(pair[1])
        return (a is not None and a == b
                and len(rhymed[CL.end_key(a, "rhyme")]) > 1)
    first, second = CL.run(2, tag, where=repeats)["lines"]
    word = _ending(first)

    def rhymes(line):
        w = _ending(line)
        return (w is not None and CL.onset(w) != CL.onset(word)
                and CL.end_key(w, "rhyme") == CL.end_key(word, "rhyme"))
    other = CL.lines(1, tag + "/contrast", where=rhymes, min_files=1)[0]
    return ((first, second, "1", "2"), (other, first, "1", "2"))


def _draw_epistrophe():
    """-> the `epistrophe / radif` row: three neighbouring sung lines of ONE
    song, drawn by seed (`corpus_lines.run`, tag `schema_witnesses/epistrophe
    / radif`), each with an `_ending`. The first two are different lines
    that end on the same word (the shared tail; one line said twice is a
    repeated line, not a tail two lines share) and the third ends on
    another word, so it breaks the run. Such runs span 84 files (measured
    2026-12-11)."""
    def tailed(lines):
        a, b, c = (_ending(line) for line in lines)
        return (None not in (a, b, c) and a == b != c
                and CL.words_of(lines[0]) != CL.words_of(lines[1]))
    run = CL.run(3, "schema_witnesses/epistrophe / radif", where=tailed)
    return tuple(run["lines"]), ("1", "2"), ("2", "3")


def _draw_oronym():
    """-> (line, line): two two-word lines that the dictionary reads as ONE
    string of sounds parted at a different place, GENERATED from
    `cmudict.dict`. Each of the four words is in `_end_readings` (it ends a
    sung line and has one reading), and the two readings of the first line
    set end to end are, phone for phone and stress mark for stress mark,
    the two readings of the second, whose first word is the longer one.

    Every such four is enumerated by rule; the grade is never asked which
    of them it accepts. One is then drawn by seed, a word at a time
    (`corpus_lines.draw_words`, tags `schema_witnesses/WITNESS_FINDINGS/
    holorhyme/first`, `/longer`, `/second`, `/last`): the first word among
    the words that begin any such four, then each next word among those
    that still complete one."""
    tag = "schema_witnesses/WITNESS_FINDINGS/holorhyme/"
    said = _end_readings()
    words = set(said.values())
    begun = {}
    for p in words:
        for i in range(1, len(p)):
            begun.setdefault(p[:i], []).append(p)

    def seconds(first, longer):
        # Readings that open with what `longer` adds to `first` and then go
        # on with a whole word's reading.
        rest = longer[len(first):]
        return {p for p in begun.get(rest, ()) if p[len(rest):] in words}
    longers = {}
    for p in words:
        for i in range(1, len(p)):
            if p[:i] in words and seconds(p[:i], p):
                longers.setdefault(p[:i], set()).add(p)

    def pick(part, readings, **floor):
        return CL.draw_words(1, tag + part, **floor,
                             where=lambda w: said.get(w) in readings)[0]["word"]
    first = pick("first", longers)
    longer = pick("longer", longers[said[first]], min_files=1)
    second = pick("second", seconds(said[first], said[longer]), min_files=1)
    last = pick("last", {said[second][len(said[longer]) - len(said[first]):]},
                min_files=1)
    return f"{first} {second}", f"{longer} {last}"


#: ONE EXHIBIT AND ONE CONTRAST PER NAME, judged on the route a mandate
#: declaring that schema takes (`Reviser.grade` on a two-line draft, one
#: group, `default_relation="schema:<name>"`) — `MISSING.md` M-245. Each row
#: is `(exhibit, contrast)`, each `(line_a, line_b, slot_a, slot_b)`. The
#: exhibit must SATISFY the schema; the contrast must stand in NONE of it —
#: never a pair that only fails because it also stands in a stronger
#: relation (a perfect rhyme is still assonance). The name is historical:
#: the planner draws nothing now; `schema_census` reads the rows as
#: evidence. ~~Where the registry states an example it is the exhibit~~
#: (2026-12-11): no registry row has a field for example words. Six rows
#: here ended on a typed pair taken from a registry note or comment; five
#: are now drawn by the shape the registry row states (`_draw_endpoints`),
#: and `semirhyme`, the one whose example the registry row itself holds as
#: data, reads it from there (`_registry_example`).
DRAWABLE_EXHIBITS = {
    "Scots vowel-length rhyme (Aitken's Law)": _draw_coda_exhibit("Scots vowel-length rhyme (Aitken's Law)"),
    "anaphora": _draw_bound_pair("anaphora", ".head"),
    # DRAWN 2026-12-11 (was a typed pair, the registry's stock example):
    # two one-syllable words on one vowel that do not rhyme.
    "assonance": _word_pair_rows("assonance", *_draw_endpoints("assonance")),
    # CONSTRUCTED (doctrine 94): no public-domain rap is quotable. The
    # pre-2026-09-08 witness sat in `WITNESS_FINDINGS` as
    # M-311 F3 while a declared pair was judged by the whole-song `forall`
    # figure, which never assembles. Judged at the declared pair since M-316.
    "chain rhyme (rap)": _draw_phrase_pair("chain rhyme (rap)"),
    "cluster consonance / skothending span": _draw_coda_exhibit("cluster consonance / skothending span"),
    "compound / phrasal rhyme": _draw_phrase_pair("compound / phrasal rhyme"),
    "consonance": _draw_coda_exhibit("consonance"),
    "family rhyme": _draw_coda_exhibit("family rhyme"),
    "head rhyme (positional)": _draw_bound_pair("head rhyme (positional)", ".head"),
    "interlaced rhyme": _draw_bound_pair("interlaced rhyme", ".T2"),
    "internal rhyme": _draw_bound_pair("internal rhyme", ".T2"),
    # DRAWN 2026-12-11 (was a typed pair): a stressed one-syllable word and
    # a longer word that ends unstressed, alike from the last vowel on.
    "light rhyme": _word_pair_rows("light rhyme",
                                   *_draw_endpoints("light rhyme")),
    "multisyllabic rhyme": _draw_phrase_pair("multisyllabic rhyme"),
    "pantun ABAB": _draw_bound_pair("pantun ABAB", ""),
    # DRAWN 2026-12-11 (was a typed pair): two one-syllable words with the
    # same consonants either side of different vowels.
    "pararhyme": _word_pair_rows("pararhyme", *_draw_endpoints("pararhyme")),
    "perfect rhyme": _draw_bound_pair("perfect rhyme", ""),
    # DRAWN 2026-12-11 (was a typed word against the first word of a cited
    # line that sounds the same): two different one-syllable words with one
    # and the same reading.
    "rime riche": _word_pair_rows("rime riche",
                                  *_draw_endpoints("rime riche")),
    # READ 2026-12-11 (was the same pair, typed): the two example words in
    # the definition the registry row quotes from its cited source. Not
    # drawn: `quality/test_mandate_relation.py` section 13 checks that this
    # exhibit ends on the words that source gives.
    "semirhyme": _word_pair_rows("semirhyme",
                                 *_registry_example("semirhyme")),
    # DRAWN 2026-12-11 (was a typed pair): two one-syllable words on one
    # vowel, the left word's closing consonants going on from the right
    # word's. The contrast is the same pair the other way round.
    "subtractive rhyme": _word_pair_rows(
        "subtractive rhyme", *_draw_endpoints("subtractive rhyme"),
        reverse=True),
    # ── ENGLISH END / PAIR RHYMES (2026-09-25, `MISSING.md` M-311) ─────────
    # One contiguous block so sibling blocks merge beside it. Every EXHIBIT
    # is a real line pair already in this repository's public-domain corpus,
    # read by `cite` from the file and line it names; every CONTRAST changes
    # the fewest words needed to remove the property the schema tests
    # (doctrine 94: it proves the judge can say no, never that a tradition
    # does). Since 2026-12-02 that word is not typed: `drawn_contrast` puts
    # in its place a word drawn by seed that is `apart` from the exhibit's
    # other slot word. A witness found by mining the corpus with the judge itself is
    # marked INCIDENTAL where the poem's own rhyme is elsewhere — it shows
    # the judge on real text, not the poet's intent. Rows the grader gets
    # WRONG are not here (§13 would go red); they are `WITNESS_FINDINGS`.
    "additive rhyme": (
        # Carroll, "Beautiful Soup" — eng_british_lewis_carroll.txt:129-130,
        # both lines verbatim from this repository's edition, which prints
        # "two / Pennyworth": two ~ Soup, the coda S added to open UW. No
        # claim is made about which words the author meant to rhyme.
        (cite("song/eng_british_lewis_carroll.txt", 129, "66d5d527ca"),
         cite("song/eng_british_lewis_carroll.txt", 130, "e14786520e"), "1", "2"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/additive rhyme", (
            cite("song/eng_british_lewis_carroll.txt", 129, "66d5d527ca"),
            cite("song/eng_british_lewis_carroll.txt", 130, "e14786520e")),
            "2", ("1",)),
         "1", "2")),
    "amphisbaenic rhyme": (
        # Lowell — eng_american_james_russell_lowell.txt:760-761; own ~
        # know is OW N ~ N OW. INCIDENTAL: the stanza rhymes own/alone.
        (cite("song/eng_american_james_russell_lowell.txt", 760, "89f5d691fb"),
         cite("song/eng_american_james_russell_lowell.txt", 761, "eebd7fe50a"),
         "1", "2"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/amphisbaenic rhyme", (
            cite("song/eng_american_james_russell_lowell.txt", 760, "89f5d691fb"),
            cite("song/eng_american_james_russell_lowell.txt", 761, "eebd7fe50a")),
            "2", ("1",)),
         "1", "2")),
    "apocopated rhyme": (
        # Marston — eng_hbv_philip_bourke_marston.txt:34-35, the poem's
        # own word-and-its-stem echo (scheming/schemes, saying/say). The
        # first member overhangs; the contrast is the same pair reversed,
        # which is semirhyme (the subtractive row's precedent).
        (cite("song/eng_hbv_philip_bourke_marston.txt", 34, "bd34d23b69"),
         cite("song/eng_hbv_philip_bourke_marston.txt", 35, "d15e2af364"),
         "1", "2"),
        (cite("song/eng_hbv_philip_bourke_marston.txt", 35, "d15e2af364"),
         cite("song/eng_hbv_philip_bourke_marston.txt", 34, "bd34d23b69"),
         "1", "2")),
    "cross rhyme": (
        # Poe, "The Raven" — eng_american_edgar_allan_poe.txt:24-25: the
        # line-end December against ember, the fifth word of the next.
        (cite("song/eng_american_edgar_allan_poe.txt", 24, "d99a82f898"),
         cite("song/eng_american_edgar_allan_poe.txt", 25, "8e76482dca"),
         "1", "2.T5"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/cross rhyme", (
            cite("song/eng_american_edgar_allan_poe.txt", 24, "d99a82f898"),
            cite("song/eng_american_edgar_allan_poe.txt", 25, "8e76482dca")),
            "2.T5", ("1",)),
         "1", "2.T5")),
    # `enjambed rhyme` WAS HERE on the linked-rhyme pair below and is not:
    # that pair is a linked rhyme, so it counted the schema validated on a
    # witness of a different figure. It is `WITNESS_FINDINGS` F7.
    "linked rhyme": (
        # Torry Anderson — eng_celtic_msm_rev_t_g_torry_anderson.txt:96-97,
        # lie ~ My, bound at the next line's HEAD. INCIDENTAL. `Our` was the
        # first contrast tried and REFUSES (CMUdict: AW1 ER0 / AA1 R), which
        # is why `apart` keeps only words with one dictionary reading.
        (cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 96, "7b8bb4868a"),
         cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 97, "5933d307e3"),
         "1", "2.head"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/linked rhyme", (
            cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 96, "7b8bb4868a"),
            cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 97, "5933d307e3")),
            "2.head", ("1",)),
         "1", "2.head")),
    "mosaic rhyme": (
        # REPAIRED 2026-10-31 (M-311 F1, R2's ruling #637 6545559338 /
        # 6545666653), moved here from `WITNESS_FINDINGS`. Gilbert, "The
        # Pirates of Penzance" (1879), the Major-General's song: strategy ~
        # sat a gee, the second member crossing two word boundaries, held
        # under the AH0 reading of `a`. Read from this repository's edition,
        # eng_hall_ws_gilbert.txt:98-99, which prints "elementary", "gee--"
        # and `_` around italic words; the grade reads the pair as it read
        # the row that quoted another edition until 2026-12-02 (satisfied).
        # Not mined. The contrast is a real couplet too, not constructed:
        # Shakespeare, Sonnet 18's couplet
        # (`corpus/sonnets.txt` :339-340), see ~ thee, a one-word rhyme with
        # no boundary in either member. It replaced Telfer's by ~ nigh
        # (eng_celtic_msm_james_telfer.txt:58-59), whose `cauld` is not in
        # the dictionary, so that pair correctly REFUSES (doctrine 79).
        (cite("song/eng_hall_ws_gilbert.txt", 98, "48e021fbcd"),
         cite("song/eng_hall_ws_gilbert.txt", 99, "5e5f6854bf"), "1", "2"),
        (cite("sonnets.txt", 339, "376427274b"),
         cite("sonnets.txt", 340, "c2d2f4a512"), "1", "2")),
    "reverse rhyme": (
        # Whittier, "The Ship-Builders" —
        # eng_american_john_greenleaf_whittier.txt:480-481: peel ~ peak,
        # onset and nucleus agreeing (the registry's bat/back shape).
        # INCIDENTAL across the stanza's beak/peak, peel/keel.
        (cite("song/eng_american_john_greenleaf_whittier.txt", 480, "767f75a837"),
         cite("song/eng_american_john_greenleaf_whittier.txt", 481, "4f644f613f"),
         "1", "2"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/reverse rhyme", (
            cite("song/eng_american_john_greenleaf_whittier.txt", 480, "767f75a837"),
            cite("song/eng_american_john_greenleaf_whittier.txt", 481, "4f644f613f")),
            "2", ("1",)),
         "1", "2")),
    "syllabic rhyme": (
        # R. E. White — eng_pah_richard_edward_white.txt:106,108, the two
        # A-position line ends: beauty ~ army agree only on the final
        # unstressed IY. INCIDENTAL: the stanza's rhyme is to-day ~ bay
        # (:109,111), and beauty returns as itself (:110).
        (cite("song/eng_pah_richard_edward_white.txt", 106, "5a396fefcb"),
         cite("song/eng_pah_richard_edward_white.txt", 108, "ed8a5fb3af"),
         "1", "2"),
        (*drawn_contrast("DRAWABLE_EXHIBITS/syllabic rhyme", (
            cite("song/eng_pah_richard_edward_white.txt", 106, "5a396fefcb"),
            cite("song/eng_pah_richard_edward_white.txt", 108, "ed8a5fb3af")),
            "2", ("1",)),
         "1", "2")),
    # ── end of the English end / pair rhymes block ────────────────────────
    # -- REPETITION AND RHETORICAL PAIR FIGURES (M-313, 2026-09-25) --------
    # Unlike the rows above, every line here is a real line of a
    # public-domain poem or song, witness and contrast alike, so the exhibit
    # is an instance of the tradition and not a constructed input (doctrine
    # 94). The contrast is the same poem's own neighbouring line or word,
    # chosen to stand in none of the figure at the declared slots (for
    # `repetition` it is a line of another song; `_draw_repetition` says
    # why). Sources:
    #   anadiplosis  Keats, "Ode to a Nightingale" (1819), the seam between
    #                stanzas 7 and 8 (eng_british_john_keats.txt:274,276,
    #                whose edition prints the line number 70 in the margin
    #                of :274; `without_margin_number` leaves it out);
    #                contrast = stanza 8, lines 1-2 (:276-277).
    #   polyptoton   Shakespeare, Sonnet 142 (1609), lines 1-2, sin~sinful
    #                (`corpus/sonnets.txt` :2435-2436); contrast = lines 1
    #                and 3 (:2435, :2437, where this edition prints "O!"),
    #                sin~state (onset agrees, root does not).
    #   repetition   DRAWN 2026-12-11 (was the last two lines of a 1923
    #                poem the corpus does not hold, typed, with the line
    #                before them as contrast): two neighbouring sung lines
    #                of one song that end on the same word; contrast = a
    #                sung line that ends on another word rhyming with it,
    #                then the first of the two (a rhyme, not a repetition).
    # `epistrophe / radif` is in `CONTEXT_CONTROLS` below and the forbidden
    # `homoioteleuton` in `WITNESS_FINDINGS` above (M-313 F8, on review);
    # M-313 says why neither can be a row here.
    "anadiplosis": (
        (without_margin_number(
            cite("song/eng_british_john_keats.txt", 274, "7ed5f5ed69")),
         cite("song/eng_british_john_keats.txt", 276, "d215df7895"), "1", "2"),
        (cite("song/eng_british_john_keats.txt", 276, "d215df7895"),
         cite("song/eng_british_john_keats.txt", 277, "ff88e52909"), "1", "2")),
    "polyptoton": (
        (cite("sonnets.txt", 2435, "87ca4259ce"),
         cite("sonnets.txt", 2436, "87d1e15680"), "1.T4", "2.T7"),
        (cite("sonnets.txt", 2435, "87ca4259ce"),
         cite("sonnets.txt", 2437, "fcf2802e72"), "1.T4", "2.T9")),
    "repetition": _draw_repetition(),
    # -- end of the M-313 block --------------------------------------------
}


#: SEMANTIC EVIDENCE THE DRAW POOL MAY NOT HOLD (`MISSING.md` M-311).
#: `DRAWABLE_EXHIBITS` is also the certified set (test_mandate_relation
#: §10/§12/§13 read it so), which bars two kinds of witness: a figure a
#: two-line, frame-less draft cannot carry, and a schema whose `normative`
#: status is forbidden or deprecated. `schema_census` grades each row here
#: exactly as it grades that table — one group, `default_relation=
#: "schema:<name>"`, `Reviser.grade` — but hands the grade the `sections`
#: a frame needs and as many lines as the figure quantifies over.
#: `monorhyme / leash` is `forall` over a STANZA, so a two-token mandate
#: cannot preserve its scope (`pair_scope_representable` says False and
#: the census would never ask); the interlocking chain rhyme needs two
#: stanzas; ~~`trite rhyme` is deprecated~~ (removed 2026-11-22). Each row
#: is `(lines, slots, sections)`; sections are the edition's own [VERSE] breaks, never
#: invented (the M-39(b) rule `Reviser.grade` states), or None.
CENSUS_EXHIBITS = {
    "chain rhyme (interlocking scheme)": (
        # Shelley, "Ode to the West Wind" —
        # eng_british_percy_bysshe_shelley.txt:2586,2589: dead ~ red, the
        # terza-rima link out of one tercet into the next ([VERSE 1]/[2]).
        # The contrast is the same two lines in ONE stanza: the rhyme
        # stands and the chain does not.
        ((cite("song/eng_british_percy_bysshe_shelley.txt", 2586, "1051a1da0b"),
          cite("song/eng_british_percy_bysshe_shelley.txt", 2589, "3154d73020")),
         ("1", "2"), ("1", "2")),
        ((cite("song/eng_british_percy_bysshe_shelley.txt", 2586, "1051a1da0b"),
          cite("song/eng_british_percy_bysshe_shelley.txt", 2589, "3154d73020")),
         ("1", "2"), ("1", "1"))),
    "monorhyme / leash": (
        # Tennyson, "The Eagle", second tercet —
        # eng_british_alfred_tennyson.txt:1234-1236: crawls/walls/falls.
        # The contrast is the tercet with its last word drawn by seed,
        # `apart` from crawls and walls (`drawn_contrast`, 2026-12-02).
        ((cite("song/eng_british_alfred_tennyson.txt", 1234, "fbc829d5f6"),
          cite("song/eng_british_alfred_tennyson.txt", 1235, "f28c4b1fcb"),
          cite("song/eng_british_alfred_tennyson.txt", 1236, "6996edee87")),
         ("1", "2", "3"), ("a", "a", "a")),
        (drawn_contrast("CENSUS_EXHIBITS/monorhyme / leash", (
            cite("song/eng_british_alfred_tennyson.txt", 1234, "fbc829d5f6"),
            cite("song/eng_british_alfred_tennyson.txt", 1235, "f28c4b1fcb"),
            cite("song/eng_british_alfred_tennyson.txt", 1236, "6996edee87")),
            "3", ("1", "2")),
         ("1", "2", "3"), ("a", "a", "a"))),
    # ~~"trite rhyme"~~ — its exhibit (a declared cliché pair against a
    # perfect rhyme not on the list) came out with the schema, 2026-11-22.
}


#: ROWS THE GRADER ANSWERS WRONGLY, KEPT AND RE-GRADED (`MISSING.md` M-311).
#: A wrong verdict is a finding, never a reason to swap the exhibit or move
#: a threshold (doctrine 58), so each row stays here with the verdict it
#: SHOULD get and `schema_census` re-derives what it DOES get on every run
#: (doctrine 48) — the day the judge is repaired, the row says so. Each row
#: is `(lines, slots, sections, expected)`. A name with no rows is blocked
#: before any row could be graded; `schema_census` names the capability
#: the grade route cannot be handed.
WITNESS_FINDINGS = {
    # ~~"chain rhyme (rap)": M-311 F3~~ — REPAIRED 2026-09-27 (`MISSING.md`
    # M-316): a DECLARED pair is judged at the pair (`DECLARED_PAIR_FIGURES`)
    # and the row answers [True, False] as it should, so it has moved to
    # `DRAWABLE_EXHIBITS` (doctrine 17: a repaired finding is not evidence).
    "enjambed rhyme": (
        "M-311 F7 (schema cannot distinguish enjambed from linked rhyme)", (
        # Torry Anderson — eng_celtic_msm_rev_t_g_torry_anderson.txt:96-97,
        # the `linked rhyme` exhibit: lie ~ My is bound at the next line's
        # HEAD word and borrows nothing across the break, so an enjambed
        # judge must say no; the pair spans (line end ~ a 1-3 syllable run
        # in the next line) take a one-word head as such a run and say yes.
        # There is no exhibit row: an enjambed rhyme's borrowed unit needs a
        # third member (E33) this pair model does not hold, so no real pair
        # could show it apart from linked rhyme. The second row is the
        # one-word contrast (doctrine 94), kept to show the schema CAN say
        # no — the defect is the linked reading, not a judge that answers
        # yes to everything. Since 2026-12-02 its head word is drawn by
        # seed, `apart` from lie (`drawn_contrast`), not typed.
        ((cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 96, "7b8bb4868a"),
          cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 97, "5933d307e3")),
         ("1", "2"), None, False),
        (drawn_contrast("WITNESS_FINDINGS/enjambed rhyme", (
            cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 96, "7b8bb4868a"),
            cite("song/eng_celtic_msm_rev_t_g_torry_anderson.txt", 97, "5933d307e3")),
            "2.head", ("1",)),
         ("1", "2"), None, False))),
    "eye rhyme": ("M-311 F5", (
        # Shakespeare, Sonnet 116 — corpus/sonnets.txt:1995,1997; the
        # contrast's last word is drawn by seed, `apart` from love.
        ((cite("sonnets.txt", 1995, "80ea59f7c1"),
          cite("sonnets.txt", 1997, "46d82c6055")), ("1", "2"), None, True),
        (drawn_contrast("WITNESS_FINDINGS/eye rhyme", (
            cite("sonnets.txt", 1995, "80ea59f7c1"),
            cite("sonnets.txt", 1997, "46d82c6055")), "2", ("1",)),
         ("1", "2"), None, False))),
    "holorhyme": ("M-311 F2", (
        # GENERATED 2026-12-11 (was the textbook oronym of E34, typed): an
        # oronym built from the dictionary and drawn by seed, two two-word
        # lines that are one string of sounds parted at different places
        # (`_draw_oronym`). And a real pair that is NOT one: a
        # line and its own tail — Lear, eng_british_edward_lear.txt:37-38.
        # 2026-11-21 (bug hunt F20): the tail half is repaired — the schema
        # forbids unmatched syllables, so the tail pair now reads False as it
        # should. The row stays a finding, answering ~~[False, True]~~
        # [False, False]: the oronym still fails on where each word's own
        # reading splits its syllables (F2's word-boundary half).
        (_draw_oronym(), ("1", "2"), None, True),
        ((cite("song/eng_british_edward_lear.txt", 37, "bec8fc2da3"),
          cite("song/eng_british_edward_lear.txt", 38, "45343ee25c")),
         ("1", "2"), None, False))),
    "monorhyme / leash": ("M-311 F6", (
        # The Eagle's FIRST tercet (:1230-1232); hands has a second
        # CMUdict reading (HH AE1 N Z), and perfect rhyme refuses it too.
        ((cite("song/eng_british_alfred_tennyson.txt", 1230, "708317a525"),
          cite("song/eng_british_alfred_tennyson.txt", 1231, "ec672cb32f"),
          cite("song/eng_british_alfred_tennyson.txt", 1232, "85b7dccdaf")),
         ("1", "2", "3"), ("a", "a", "a"), True),)),
    "offbeat internal rhyme": ("M-311 F5", ()),
    "parechesis / general consonance": ("M-311 F4", (
        # Kingsley, "The Sands of Dee" —
        # eng_british_charles_kingsley.txt:608-609; its one-word
        # contrast (the last word drawn by seed, `apart` from sand); and
        # Browning, eng_british_robert_browning.txt:85-86.
        ((cite("song/eng_british_charles_kingsley.txt", 608, "56aca588eb"),
          cite("song/eng_british_charles_kingsley.txt", 609, "57468430d2")),
         ("1", "2"), None, True),
        (drawn_contrast("WITNESS_FINDINGS/parechesis", (
            cite("song/eng_british_charles_kingsley.txt", 608, "56aca588eb"),
            cite("song/eng_british_charles_kingsley.txt", 609, "57468430d2")),
            "2", ("1",)),
         ("1", "2"), None, False),
        ((cite("song/eng_british_robert_browning.txt", 85, "bdd6a933de"),
          cite("song/eng_british_robert_browning.txt", 86, "d70ac70842")),
          ("1", "2"), None, False))),
    "sung-delivery rhyme": ("M-311 F5", ()),
    "transformative / bent rhyme": ("M-311 F5", ()),
    "wrenched rhyme": ("M-311 F5", ()),
    # -- HOMOIOTELEUTON (M-313 F8, 2026-09-25, on review) ------------------
    # Every line read from `corpus/sonnets.txt` (doctrine 94).
    # Sonnet 87, :1500-1502: possessing~releasing share `-ing` and no stem
    # (the witness), and possessing~estimate is the quatrain's other rhyme
    # (differs in affix and in rhyme, so it proves only that the judge can
    # say no). The two rows after it are what show the rule too generous:
    # Sonnet 87's own couplet, :1512-1513, flatter~matter — two
    # monomorphemic words that the segmenter reads as `flat`+`-er` and
    # `matt`+`-er` (the inflectional rows take no productivity test,
    # `quality/morphology.py`) — and Sonnet 18, :327,329, day~May, where
    # NEITHER word carries an affix and `morpheme_affix` AGREE still holds
    # ('' == ''). Both are rhymes, not homoioteleuton, and both grade True.
    # No morphology rule or threshold moved (doctrine 58).
    "homoioteleuton": (
        "M-313 F8 (morpheme_affix AGREE passes a plain rhyme)", (
        ((cite("sonnets.txt", 1500, "d7a6dd96e3"),
          cite("sonnets.txt", 1501, "52243a261a"),
          cite("sonnets.txt", 1502, "6f17a45ec5")),
         ("1", "3"), None, True),
        ((cite("sonnets.txt", 1500, "d7a6dd96e3"),
          cite("sonnets.txt", 1501, "52243a261a")),
         ("1", "2"), None, False),
        ((cite("sonnets.txt", 1512, "59d34676e1"),
          cite("sonnets.txt", 1513, "83940d7964")),
         ("1", "2"), None, False),
        ((cite("sonnets.txt", 327, "69245e0cf1"),
          cite("sonnets.txt", 328, "7cc787b771"),
          cite("sonnets.txt", 329, "f7af71d1df")),
         ("1", "3"), None, False))),
    # -- end of the M-313 block --------------------------------------------
}


#: WITNESS AND CONTRAST IN ONE DRAFT, for the schemas whose evidence cannot
#: be a bare two-line `DRAWABLE_EXHIBITS` row (`MISSING.md` M-313). Each row
#: is `(lines, witness_slots, contrast_slots)`; `schema_census` grades ONE
#: mandate carrying both groups over `lines` through `Reviser.grade` and
#: reads each group's own verdict. Three reasons a name is here and not
#: above, never "it passes here and not there":
#:   * its frame is the SONG's. `epistrophe / radif` reads
#:     `frames.refrain_tail`, which `grade()` computes over the union of the
#:     mandated lines with `mark_refrain_tail`'s declared defaults. Two lines
#:     that do not share a tail yield an EMPTY frame and the grade refuses
#:     (doctrine 20) — measured: the two-line contrast from this same speech
#:     answers REFUSED, not violated. A line that lacks the refrain is a
#:     negative only in a song that carries one, so the contrast is graded
#:     beside the witness. No default was moved to get here (doctrine 58).
#:   * it is `forbidden` or `deprecated`: `test_mandate_relation.py` keeps
#:     those out of the drawable table, and a semantic witness is still owed.
#:     (~~`homoioteleuton`~~ was the one such row; on review it is a grader
#:     finding in `WITNESS_FINDINGS`, M-313 F8, and no row here is now.)
#:   * the attempt FAILS today and the census must re-derive that, not a
#:     sentence (doctrine 48). Those rows stay `unvalidated` and
#:     `schema_census.SEMANTIC_BLOCKERS` names why.
#: Every line is from a public-domain source: read with `cite` from the
#: file and line the row names, or, for the epistrophe row since
#: 2026-12-11, drawn by seed from the song collection.
CONTEXT_CONTROLS = {
    # -- REPETITION AND RHETORICAL PAIR FIGURES (M-313, 2026-09-25) --------
    # DRAWN 2026-12-11 (was three typed lines of a 1590s play the corpus
    # does not hold: two that close on the same two words and the line that
    # breaks the run): three neighbouring sung lines of one song, the first
    # two different lines that end on the same word, the third ending on
    # another (`_draw_epistrophe`).
    "epistrophe / radif": _draw_epistrophe(),
    # `homoioteleuton` WAS HERE, counted validated on possessing~estimate
    # alone: a contrast that differs in affix AND rhyme cannot show the
    # rule is too generous. It is `WITNESS_FINDINGS` (M-313 F8) now.
    # FAILING, recorded (M-313). Shakespeare, Sonnet 135 (1609), lines 1-2
    # (`corpus/sonnets.txt` :2315-2316, which prints ‘Will’ in quotation
    # marks and "over-plus"; the grade refuses the cited lines as it refused
    # the row typed without them until 2026-12-02): `Will` the name against
    # `Will` the desire; contrast Will~hast.
    "antanaclasis": (
        (cite("sonnets.txt", 2315, "2dd762a960"),
         cite("sonnets.txt", 2316, "2d5b5978f0")),
        ("1.T8", "2.T2"), ("1.T6", "2.T2")),
    # STANDS since stage 4 (2026-11-16): the row is the one-word diff, so
    # the "FAILING, recorded" on the next line is history.
    # FAILING, recorded (M-313). Tennyson, "The Charge of the Light
    # Brigade" (1854), stanza 3 as staged in
    # `corpus/song/eng_british_alfred_tennyson.txt`: lines 1, 2 and 6 of the
    # stanza (the lines between hold words CMUdict cannot read).
    "incremental repetition": (
        (cite("song/eng_british_alfred_tennyson.txt", 388, "cf67dd62d2"),
         cite("song/eng_british_alfred_tennyson.txt", 389, "588567df77"),
         cite("song/eng_british_alfred_tennyson.txt", 393, "0befc1ba84")),
        ("1", "2"), ("1", "3")),
    # FAILING, recorded (M-313). Payne, "My Boyhood's Home", as staged in
    # `corpus/song/eng_parlour_john_howard_payne.txt` (Beadle's Dime Song
    # Book No. 4, 1860): the chorus pointer printed `&c.`, the line it
    # points at, and a verse line it does not.
    "refrain by reference": (
        (cite("song/eng_parlour_john_howard_payne.txt", 37, "6f9d1dcf92"),
         cite("song/eng_parlour_john_howard_payne.txt", 43, "faef698a36"),
         cite("song/eng_parlour_john_howard_payne.txt", 55, "0b4f0d20c9")),
        ("1", "3"), ("2", "3")),
    # -- end of the M-313 block --------------------------------------------
    # -- THE INTERIOR SOUND SCHEMAS (M-323, witnessed 2026-10-31) ----------
    # Shakespeare, Sonnet 18 (1609), lines 3-5, as `corpus/sonnets.txt`
    # prints them (:329-331). Slots are token-level and cross-line: the grade
    # route cannot bind two words of one line (`schemes.mandate`), and each
    # schema's placement needs only one member inside its line.
    # shake~date: EY~EY from the last stress, `shake` interior; contrast
    # darling~date, AA against EY.
    "internal assonance": (
        (cite("sonnets.txt", 329, "f7af71d1df"),
         cite("sonnets.txt", 330, "991fc44d95")),
        ("1.T4", "2.T9"), ("1.T6", "2.T9")),
    # date~hot: coda T~T, both present, `hot` interior and the vowels
    # differing (EY, AA), so it is consonance and not rhyme; contrast
    # date~Sometime, whose last stress (`time`, AY2) closes on M.
    "internal consonance": (
        (cite("sonnets.txt", 330, "991fc44d95"),
         cite("sonnets.txt", 331, "6534deaf01")),
        ("1.T9", "2.T3"), ("1.T9", "2.T1")),
}
