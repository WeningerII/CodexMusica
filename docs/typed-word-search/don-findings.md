# Don's findings from the typed-word review (no typed pairs or titles)

Kept as short notes only. The folder of patches and outputs that had typed pairs and
titles is removed from the branch.

- F1 (test_interlocking_chain): the reader answers two-reading words "undecided"; the
  rebuilt test draws one-reading words under a stated premise (commit bbdbbfdfc).
- F2 (test_null_shapes, uncertain item): the premise is the program's per-reading verdicts
  (reading_combos, pinned_phonology, resolve_line_pair per reading).
- F3 (test_capacity_receipt): the drawn OW-N witness is refused by the grader's modal-rhyme
  ban; the witness needs a modal-partner exclusion. Not converted.
- F4 (fixtures/seeded_lines): the derived noun pool breaks the stacked-draft checks. Not converted.
- F5 (test_structure_census): the editorial set is derived from the apparatus records (joined
  by line) and from each item's raw text (one bracketed note); pinned at 25.
