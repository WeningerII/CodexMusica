# Public-domain exemplar corpus (one per taxonomy cell)

LIVE (fetch/type and add to corpora):
- Perfect: Take Me Out to the Ball Game (1908)
- Oblique: Barbara Allen (traditional)
- Alliteration: She Sells Sea-Shells (1908)
- Identical/refrain: Tit-Willow (Mikado 1885)
- Forced + proparoxytonic + homeoteleuton + riche-boundary + mosaic:
  Major-General's Song (1879) — G2P canary: hypotenuse
- Internal: The Nightmare Song (Iolanthe 1882)
- Odd rhyme xAxA: The Streets of Laredo (traditional)
- Mind rhyme: Sweet Violets (1882 tease structure)
- Epiphora: He's Got the Whole World in His Hands (pub. 1927)
- Parallelism (negative space): Dem Dry Bones (verify specific text date)
- Qafiya+radif in song: When Johnny Comes Marching Home (1863)
- Qafiya monorhyme oracle: Browning, Through the Metidja (1842) [metidja.txt]
- AAB blues + variation problem: St. Louis Blues (Handy 1914)
- Doggerel floor: Yankee Doodle (traditional)
- Cliche chain: By the Light of the Silvery Moon (1909) — ~~add its end
  words to CLICHE_PAIRS~~: that list was removed 2026-12-10; a person
  declares their own (`FloorDeclaration.cliche_pairs`)
- Meter oracle: Amazing Grace (1779), common meter 8.6.8.6
- Sonnet oracle: Shakespeare 154 [sonnets.txt]
- Negative control: Whitman, Song of Myself [whitman.txt]
- Cynghanedd (English approximation): Hopkins — Windhover, The Sea and
  the Skylark ("Left hand, off land..." = detected sain)
- Consonance (poems): Wilfred Owen pararhyme, Strange Meeting

EMPTY CELLS (honest, waiting on infrastructure or history):
- Assonance song (Moncrieff Roland pending verification)
- Syllabic, holorime (Mairzy Doats PD in 2039), broken, split,
  semirhyme, off-centered (thin in PD song; rap owns it)
- Prasa (needs Indic G2P), skaldic hendings, rhyming simile (idiom not song)
  - *Welsh cynghanedd LEFT THIS LIST 2026-08-13, and was never in it for the
    stated reason.* It read "real Welsh cynghanedd (needs Welsh phonology)":
    the phonology was built 2026-08-11 (`quality/phonology/cym.py`, all four
    types — croes, traws, sain, llusg) and the TEXT was located 2026-08-10
    (~~`data/sources.tsv:56`~~ row `SEARCH:welsh-cynghanedd-corpus`, 2026-11-19; OVERTURNED via GITenberg). Seven Welsh files,
    8,758 lines, are on disk. Live exemplars: Gwaith Alun 1909,
    `corpus/cym_alun_strict.txt`, 1,558 strict-metre lines, 55.7% answered in
    search mode against a 200-shuffle null max of 21.3%, p at the floor
    (REPINNED 2026-09-23 after `7d1ded93`'s J-1 glide change; ~~57.1% against
    21.8%~~); and
    Llywelyn Goch's cywydd, `corpus/song/cym_cynghanedd_llywelyn_goch_cywydd.txt`.
