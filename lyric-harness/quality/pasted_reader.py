"""Rows of a lyric a PERSON PASTED, as distinct from a collection file.

Kept apart from `quality/lyric_reader.py` on purpose: that module's bytes are
part of `lyric_reader.population_fingerprint`, which binds every corpus
calibration, and the paste reading changes no collection reading, so it must
not move that fingerprint.
"""
from quality.lyric_reader import SourceRow


#: PASTED LYRICS (the owner's decision of 4 Dec 2026, #665 point 3;
#: fix-list item r12). A pasted lyric is not a collection file: a row that
#: opens on `#` or `[` is a line the writer typed, not an editor's note, so
#: it is KEPT and READ, with these exceptions:
#:
#:   * a row that is ONE WHOLE BRACKET is a section marker, structure and not
#:     a sung line, as the connector's catalog reading and `lyric_check`
#:     already treat it (`[Chorus]`, `[Verse 2]`, this project's own
#:     `[VERSE1 — 1 line — 4 bars of 4/4]`, a catalog form's `[Strophe 1]`);
#:     a `---` rule is set aside too;
#:   * a bracketed LABEL is not sung, wherever it stands, and the rest of its
#:     row is read. A label is a section name the planner declares
#:     (`grid.resolve_function_name`, popular-song tradition: verse, chorus,
#:     pre-chorus, ...), with a number, a repeat count or a colon tail
#:     (`[Chorus x2]`, `[Verse 1: ...]`), or one of the performance
#:     directions in PASTED_LABELS.
#:   * a row holding ONLY performance directions (`[Spoken] [Repeat]`) is a
#:     CUE: set aside like apparatus, but never a section boundary.
#:
#: Every other bracketed span INSIDE a row is read as sung. Whether a row
#: that is one whole bracket and names no section (a sung echo) is sung is
#: the owner's decision 5, fix-list item r16, and is not changed here. The
#: collection's own reader (`normalized_rows`, `is_apparatus_line`) is not
#: touched: there `#` and `[` rows are declared apparatus.
#:
#: PASTED_LABELS is the one list typed here, because no table in the repo
#: declares performance directions. It is deliberately short; the owner
#: amends it. A label may carry a repeat count (`[Repeat x3]`).
PASTED_LABELS = frozenset((
    "spoken", "spoken word", "whispered", "whisper", "ad-lib", "ad-libs",
    "ad lib", "ad libs", "adlib", "adlibs", "repeat",
))

_BRACKET = None


def _bracket_pattern():
    global _BRACKET
    if _BRACKET is None:
        import re
        _BRACKET = re.compile(r"\[([^\[\]]*)\]")
    return _BRACKET


#: The stamps this project's own verbs print under a rendered song
#: (`check_render_form.CONTROL_NAMES`): a pasted copy of one is not sung.
PRINTED_STAMPS = frozenset(("finished", "graded"))


def _bare_name(content):
    """`content` of a bracket, lowercased, with its colon tail (who sings),
    its em-dash tail (the details this project's own headers print, as in
    `[VERSE1 — 1 line — 4 bars of 4/4]`, `check_render_form.BRACKET`) and
    its repeat count taken off, in that order."""
    import re
    name = content.split(":", 1)[0]
    name = re.split(r"\s*\u2014", name, maxsplit=1)[0].strip().lower()
    name = re.sub(r"\s*[(]?\s*[x\u00d7]\s*\d+\s*[)]?$", "", name)
    return name


def _is_section_name(content):
    """True when the bracket names a section: a declared section function
    (popular-song tradition), with or without an instance number (`Verse 2`,
    this project's own `VERSE1`), its words joined by spaces or underscores
    (`FALSE_ENDING`), or one of the PRINTED_STAMPS."""
    from quality import grid as GR
    import re
    name = _bare_name(content)
    if name in PRINTED_STAMPS:
        return True
    bare = re.sub(r"\s*\d+$", "", name)
    for candidate in dict.fromkeys((name, bare, bare.replace("_", " "))):
        if not candidate:
            continue
        try:
            GR.resolve_function_name(candidate, "popular_song")
            return True
        except GR.UnknownFunction:
            continue
    return False


def _is_label(content):
    name = _bare_name(content)
    return not name or name in PASTED_LABELS or _is_section_name(content)


def _is_cue(content):
    """True when the bracket is a performance direction (PASTED_LABELS), not
    a section name: it says how a line is delivered, never where a section
    begins."""
    return _bare_name(content) in PASTED_LABELS and not _is_section_name(content)


def pasted_kind(text):
    """-> (kind, text) for one stripped pasted row: ("blank", ""),
    ("apparatus", row) for a whole-row bracket or a `---` rule, ("cue", row)
    for a row holding only performance directions (`[Spoken]`,
    `[Spoken] [Repeat]`), or ("lyric", the row with its labels taken out),
    which is "apparatus" when nothing but labels was on it and one of them
    names a section.

    A CUE IS NOT A SECTION BOUNDARY (3PO on #1072): it is set aside like
    apparatus, but no reader of sections (`pasted_sections`, recover's
    marks) splits on it, so a cue between two lines of a verse leaves one
    verse."""
    if not text:
        return "blank", ""
    if text.startswith("---"):
        return "apparatus", text
    whole = _bracket_pattern().fullmatch(text)
    if whole:
        return ("cue" if _is_cue(whole.group(1)) else "apparatus"), text
    kept = _bracket_pattern().sub(
        lambda m: " " if _is_label(m.group(1)) else m.group(0), text)
    if kept != text:
        # Only a row a label left: the gap it leaves closes up. A row with
        # no label is returned exactly as pasted.
        kept = " ".join(kept.split())
        # A label that leaves ONE whole bracket (`[Spoken] [words]`) leaves a
        # sung row, which is returned as its words: as `[words]` it would read
        # as a section marker to every tool the recovered lines are handed to
        # (`mcp/lyric_text.js`), which would drop it and shift every later
        # line's number (3PO on #1072).
        whole = _bracket_pattern().fullmatch(kept)
        if whole:
            kept = " ".join(whole.group(1).split())
    if kept:
        return "lyric", kept
    groups = _bracket_pattern().findall(text)
    return ("cue" if groups and all(_is_cue(g) for g in groups) else "apparatus"), text


def pasted_rows(path):
    """The rows of a PASTED lyric, by the rule above, as `SourceRow`s with
    their physical line numbers, like `normalized_rows`."""
    import lyric_harness as lh
    for i, original in enumerate(lh.read_lyric_text(path).splitlines()):
        kind, text = pasted_kind(original.strip())
        yield SourceRow(i + 1, lh.line_indent(original), kind, text)


def pasted_sections(path):
    """[(marker name, [sung row text, ...]), ...] of a pasted lyric, split
    on its whole-row brackets as `parse_lyric_sections` splits a sheet, with
    its rows read as `pasted_rows` reads them (labels out)."""
    sections, name, buf = [], None, []
    for row in pasted_rows(path):
        if row.kind == "apparatus" and row.text.startswith("["):
            if name is not None:
                sections.append((name, buf))
            name, buf = row.text[1:-1].strip(), []
        elif row.kind == "lyric":
            buf.append(row.text)
    if name is not None:
        sections.append((name, buf))
    return sections
