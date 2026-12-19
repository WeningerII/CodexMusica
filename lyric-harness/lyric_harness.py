#!/usr/bin/env python3
"""
Lyric Harness MVP
Declaration-driven rhyme engine: transcribe, anchor, score, candidates,
check_meter, check_scheme, plus value-layer flags (repeat,
rime riche, shared suffix, semirhyme).

Every operation runs against an explicit DECLARATION. No hidden defaults:
the declaration prints with every report.

Data files expected beside this script:
  cmudict.dict - CMU Pronouncing Dictionary (General American citation
                 forms), auto-downloaded by fetch_data().
  data/opensubtitles_en_50k.tsv - 50k spoken-register word list, rank
                 order (candidate filtering; membership of the whole
                 candidate pool -- CandidateEngine skips any word with no
                 rank). Repo-committed and provenance-gated (data/sources.tsv,
                 doctrine 85), not fetched over the network. Doctrine 9's
                 modal exclusion in quality/revise.py additionally reads the
                 call-conditional table in data/song_*.tsv -- see
                 quality/frequency.py for why the two are different
                 instruments and quality/RESULTS_SONG_FREQUENCY.md for what
                 each buys.
"""

import json
import math
import os
import re
import unicodedata
import sys
import contextlib
import copy
import functools
from collections import ChainMap, namedtuple
import textwrap
import types
import http.client
import time
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict

_KNOWN_WORDS = set()   # populated by Lexicon; used by the suffix stem check

HERE = os.path.dirname(os.path.abspath(__file__))
CMUDICT_PATH = os.path.join(HERE, "cmudict.dict")
FREQ_PATH = os.path.join(HERE, "data", "opensubtitles_en_50k.tsv")

CMUDICT_URL = "https://raw.githubusercontent.com/cmusphinx/cmudict/74790861f652b15e4ac49015a90074ad62a27690/cmudict.dict"


#: HOW A STAGED DOWNLOAD IS RETRIED, DECLARED IN ONE PLACE — 2026-09-01.
#: Two fetchers stage resources over the network (`fetch_data` here and
#: `quality/fetch_data.py`) and they must not answer this differently
#: (doctrine 1), so the policy lives here and that module imports it.
#:
#: THE FAILURE THIS EXISTS FOR IS MEASURED, not anticipated: run #1195's
#: `verify` job died at "Stage the pronunciation dictionary" with
#: `ConnectionResetError: [Errno 104]` inside the TLS handshake — a whole CI
#: run lost to one reset, in a step that had not begun any test. The
#: `suites` shard matrix made that worse rather than better: the number of
#: jobs performing this unretried download per run went from 5 to 8, so the
#: sharding raised the odds of exactly this, and the cost is paid here.
#:
#: FOUR ATTEMPTS AND THREE WAITS, never summed into a "timeout": the waits
#: are what separates the attempts, and a caller reading one number cannot
#: tell how many chances it got from how long it waited.
DOWNLOAD_ATTEMPTS = 4
DOWNLOAD_BACKOFF_S = (2, 4, 8)
#: Per-attempt, so a stalled connection cannot hold a job to its own cap.
DOWNLOAD_TIMEOUT_S = 120


class DownloadFailed(Exception):
    """A staged resource could not be fetched after every declared attempt.

    Its own class rather than the last transport error re-raised, because
    "the network reset once" and "the network reset four times running" are
    different answers and only the second is this exception (doctrine 20).
    The final cause is chained, so nothing about the last failure is lost.
    """


def _download_retryable(err):
    """Is this failure TRANSPORT, or the server's considered answer?

    A 404 means the URL moved and no number of retries repairs it, so it is
    raised at once; 408/429 and the 5xx family are the server asking to be
    asked again. Everything else reaching here is a connection that did not
    complete, which is the case worth retrying.
    """
    if isinstance(err, urllib.error.HTTPError):
        return err.code in (408, 429, 500, 502, 503, 504)
    return True


def download_to(url, dest, attempts=DOWNLOAD_ATTEMPTS, sleep=time.sleep):
    """Fetch `url` to `dest`, retrying transport failures, atomically.

    ATOMIC IS NOT DECORATION. `urllib.request.urlretrieve` writes straight to
    the destination, so a transfer that dies part-way leaves a TRUNCATED file
    at the path every later run then tests with `os.path.exists` and trusts —
    a half-downloaded pronunciation dictionary silently becoming the lexicon.
    The body lands on `<dest>.part` and is renamed only after the transfer
    returns, so a failed attempt leaves the destination absent rather than
    wrong.

    `sleep` is a parameter so a test can prove the backoff without waiting
    for it; production never passes it.
    """
    dest = os.fspath(dest)
    tmp = dest + (b".part" if isinstance(dest, bytes) else ".part")
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as r, \
                    open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
            os.replace(tmp, dest)
            return
        except (urllib.error.URLError, http.client.HTTPException,
                ConnectionError, TimeoutError) as err:
            last = err
            try:
                os.remove(tmp)
            except OSError:
                pass
            if not _download_retryable(err) or attempt == attempts - 1:
                break
            wait = DOWNLOAD_BACKOFF_S[min(attempt, len(DOWNLOAD_BACKOFF_S) - 1)]
            print(f"  {os.path.basename(dest)}: {err} — retrying in {wait}s "
                  f"({attempt + 2} of {attempts})", file=sys.stderr)
            sleep(wait)
    raise DownloadFailed(
        f"{url} -> {os.path.basename(dest)} failed after "
        f"{attempt + 1} attempt(s): {last}") from last


class LexicalAssetUnavailable(Exception):
    """A required staged lexicon cannot be read; runtime must not download it."""


def fetch_data(download=True):
    if not os.path.exists(CMUDICT_PATH):
        if not download:
            raise LexicalAssetUnavailable(
                "LEXICAL_ASSET_MISSING: cmudict.dict is not staged; run the explicit "
                "fetch_data() setup step before grading. No runtime download was attempted.")
        print(f"downloading {os.path.basename(CMUDICT_PATH)} ...", file=sys.stderr)
        download_to(CMUDICT_URL, CMUDICT_PATH)
    from quality.release_assets import verify_asset
    try:
        verify_asset("cmudict", root=HERE)
    except (OSError, ValueError) as exc:
        raise LexicalAssetUnavailable(f"LEXICAL_ASSET_UNREADABLE: {exc}") from exc
    if not os.path.exists(FREQ_PATH):
        # Repo-committed and provenance-gated (data/sources.tsv), not a raw
        # upstream mirror -- the file adds a `#` header and a rank column
        # this repo generated, so re-fetching hermitdave/FrequencyWords over
        # the network would not reproduce it. Refuse loudly rather than
        # silently substituting a different file (doctrine 34).
        raise FileNotFoundError(
            f"{FREQ_PATH} is missing. It ships with the repo; if it is "
            f"absent, restore it from version control rather than "
            f"re-fetching -- see its row in data/sources.tsv.")


# ---------------------------------------------------------------------------
# Phoneme feature tables (exposed, editable: this IS part of the declaration)
# ---------------------------------------------------------------------------

# Vowels: (height 0=high..1=low, frontness 0=front..1=back, round, glide, rhotic)
# `glide` is the vowel's quality mark: "" none, "j"/"w" an off-glide, "@" a
# centring glide (NEAR, SQUARE, CURE, FORCE), ":" length (a long monophthong
# whose short twin shares its place), "~" nasality (loan vowels). Every row
# below is a distinct tuple, so no two symbols score vowel_sim 1.0.
VOWELS = {
    "IY": (0.00, 0.05, 0, "",  0), "IH": (0.15, 0.15, 0, "",  0),
    "EY": (0.30, 0.10, 0, "j", 0), "EH": (0.50, 0.20, 0, "",  0),
    "AE": (0.80, 0.25, 0, "",  0), "AA": (1.00, 0.85, 0, "",  0),
    "AO": (0.80, 0.95, 1, "",  0), "OW": (0.35, 0.90, 1, "w", 0),
    "UH": (0.20, 0.80, 1, "",  0), "UW": (0.05, 0.95, 1, "",  0),
    "AH": (0.55, 0.60, 0, "",  0), "ER": (0.45, 0.50, 0, "",  1),
    "AY": (1.00, 0.40, 0, "j", 0), "AW": (1.00, 0.50, 0, "w", 0),
    "OY": (0.60, 0.90, 1, "j", 0),
    # THE EXTENDED ENGLISH INVENTORY (owner, 2026-10-29: "cover every English
    # vowel", "add /x/ and the New York a too along with all of the rare
    # regional distinctions"). Wells's lexical sets, written as two vowel
    # letters so no name can be read as a vowel plus a consonant. Rule-derived
    # readings use them under every reader scheme but v1 (`derive_accent_readings`).
    "IA": (0.15, 0.30, 0, "@", 0),   # NEAR      here, near (ɪə)
    "EA": (0.50, 0.30, 0, "@", 0),   # SQUARE    there, hair (ɛə)
    "UA": (0.20, 0.70, 1, "@", 0),   # CURE      poor, tour (ʊə)
    "OA": (0.40, 0.85, 1, "@", 0),   # FORCE     hoarse, four, kept from NORTH (oə)
    "OO": (0.95, 0.95, 1, "",  0),   # LOT       bother, kept from PALM father (ɒ)
    "EU": (0.45, 0.50, 0, ":", 0),   # NURSE     bird, non-rhotic (ɜː)
    "OE": (0.35, 0.90, 1, ":", 0),   # GOAT      toe, nose, kept from tow (oː)
    "EE": (0.30, 0.10, 0, ":", 0),   # FACE      pane, made, kept from pain (eː)
    "IE": (0.25, 0.08, 0, ":", 0),   # MEAT      meat, kept from meet (eː)
    "IU": (0.10, 0.50, 0, "w", 0),   # DEW       blew, threw, kept from blue (ɪu)
    "UI": (0.60, 0.50, 0, "j", 0),   # PRICE     raised: writer, Scottish tide (ʌɪ)
    "OU": (0.60, 0.60, 0, "w", 0),   # MOUTH     raised: about (ʌʊ)
    "AI": (0.80, 0.25, 0, ":", 0),   # TRAP      long: Australian bad (æː)
    "EI": (0.55, 0.20, 0, "@", 0),   # TRAP      tense: New York can (tin) (eə)
    "UU": (0.05, 0.95, 1, ":", 0),   # GOOSE     long: Scottish brewed (uː)
    "EO": (0.50, 0.45, 0, "",  0),   # DRESS     Scottish centralised: never (ɛ̈)
    "AU": (1.00, 0.85, 0, "~", 0),   # loan      French nasal: en route (ɑ̃)
    "II": (0.50, 0.20, 0, "~", 0),   # loan      French nasal: vin (ɛ̃)
    "UO": (0.80, 0.95, 1, "~", 0),   # loan      French nasal: bon (ɔ̃)
    "IO": (0.50, 0.25, 1, "~", 0),   # loan      French nasal: un (œ̃)
    "UE": (0.00, 0.05, 1, "",  0),   # loan      front rounded: tu, déjà vu (y)
    "OI": (0.30, 0.10, 1, "",  0),   # loan      front rounded: deux (ø)
}

# Consonants: (voiced, place 0=labial..1=glottal, manner)
CONSONANTS = {
    "P": (0, 0.00, "stop"), "B": (1, 0.00, "stop"),
    "T": (0, 0.30, "stop"), "D": (1, 0.30, "stop"),
    "K": (0, 0.80, "stop"), "G": (1, 0.80, "stop"),
    "CH": (0, 0.45, "affricate"), "JH": (1, 0.45, "affricate"),
    "F": (0, 0.10, "fricative"), "V": (1, 0.10, "fricative"),
    "TH": (0, 0.20, "fricative"), "DH": (1, 0.20, "fricative"),
    "S": (0, 0.30, "fricative"), "Z": (1, 0.30, "fricative"),
    "SH": (0, 0.45, "fricative"), "ZH": (1, 0.45, "fricative"),
    "HH": (0, 1.00, "fricative"),
    "M": (1, 0.00, "nasal"), "N": (1, 0.30, "nasal"), "NG": (1, 0.80, "nasal"),
    "L": (1, 0.30, "liquid"), "R": (1, 0.35, "liquid"),
    "W": (1, 0.90, "glide"), "Y": (1, 0.60, "glide"),
    # The extended inventory (see VOWELS): /x/ loch, /ç/ (German ich), /ɬ/
    # Welsh Ll-, and the glottal stop. None is in CMUdict.
    "KH": (0, 0.85, "fricative"), "CX": (0, 0.62, "fricative"),
    "LH": (0, 0.30, "liquid"), "Q": (0, 1.00, "stop"),
}

# The English regular -s suffix (plural, 3sg, possessive) has ONE form whose
# realisation is fixed by the base's last phone. `transcribe_word`'s OOV
# fallback used to append a hard-coded Z to every base, which is right for the
# voiced class and impossible for the other two: it produced `wights` =
# W AY1 T Z, and English has no /tz/ coda.
#
# MEASURED AGAINST CMUDICT ITSELF, which is the only test that means anything
# here (doctrine 37 -- test a phonology against its tradition, not against its
# own rules). Over the 12,470 dictionary words ending in orthographic -s whose
# base is a true phonetic PREFIX of them, the rule below predicts the suffix
# for 96.61% against the append-Z fallback's 66.03%. By class:
#     class            n     rule    append-Z
#     voiceless     3,322   99.8%        0.2%
#     voiced/other  8,342   98.6%       98.6%
#     sibilant        806   62.8%        0.0%
# The sibilant residue is not a competing rule: CMUdict writes that syllable
# IH0 Z 506 times and AH0 Z 211 times, and AH~IH is precisely the pair
# `Declaration.nucleus_licence` already declares as one reduced vowel written
# two ways, so the remainder is absorbed one channel down rather than lost.
PLURAL_S_SIBILANT = ("S", "Z", "SH", "ZH", "CH", "JH")   # -> a syllable, IH0 Z
PLURAL_S_VOICELESS = ("P", "T", "K", "F", "TH",          # -> S
                      "KH", "CX", "LH", "Q")  # extended inventory
# everything else (voiced obstruents, nasals, liquids, glides, vowels) -> Z


def plural_s_tail(base):
    """The phones the regular -s suffix adds after `base`. -> list."""
    if not base:
        return ["Z"]
    if base[-1] in PLURAL_S_SIBILANT:
        return ["IH0", "Z"]
    if base[-1] in PLURAL_S_VOICELESS:
        return ["S"]
    return ["Z"]


MANNER_DIST = {
    ("stop", "stop"): 0.0, ("fricative", "fricative"): 0.0,
    ("affricate", "affricate"): 0.0, ("nasal", "nasal"): 0.0,
    ("liquid", "liquid"): 0.0, ("glide", "glide"): 0.0,
    ("stop", "affricate"): 0.30, ("fricative", "affricate"): 0.25,
    ("stop", "fricative"): 0.50, ("nasal", "stop"): 0.50,
    ("liquid", "glide"): 0.40, ("nasal", "liquid"): 0.60,
    ("nasal", "glide"): 0.70, ("nasal", "fricative"): 0.70,
    ("stop", "liquid"): 0.85, ("stop", "glide"): 0.90,
    ("fricative", "liquid"): 0.80, ("fricative", "glide"): 0.85,
    ("affricate", "nasal"): 0.70, ("affricate", "liquid"): 0.85,
    ("affricate", "glide"): 0.90,
}

# Legal onsets for syllabification (single consonants always legal)
LEGAL_ONSETS = {
    ("P", "R"), ("P", "L"), ("B", "R"), ("B", "L"), ("T", "R"), ("T", "W"),
    ("D", "R"), ("D", "W"), ("K", "R"), ("K", "L"), ("K", "W"), ("K", "Y"),
    ("G", "R"), ("G", "L"), ("G", "W"), ("F", "R"), ("F", "L"), ("F", "Y"),
    ("TH", "R"), ("SH", "R"), ("HH", "Y"), ("M", "Y"), ("N", "Y"),
    ("V", "Y"), ("B", "Y"), ("P", "Y"), ("S", "T"), ("S", "P"), ("S", "K"),
    ("S", "L"), ("S", "M"), ("S", "N"), ("S", "W"), ("S", "F"), ("S", "Y"),
    ("S", "T", "R"), ("S", "P", "R"), ("S", "K", "R"), ("S", "P", "L"),
    ("S", "K", "W"), ("S", "K", "Y"), ("S", "P", "Y"), ("S", "T", "Y"),
}

# pronouns/articles/copulas: weak everywhere, even phrase-final ("spit in it")
WEAK_ALWAYS = {
    "a", "an", "the", "it", "of", "and", "or", "'em", "i'm", "its",
}
# prepositions/particles: weak mid-phrase, STRESSED phrase-final ("lips off")
WEAK_NONFINAL = {
    "in", "on", "to", "at", "for", "with", "up", "off", "out", "down",
    "back", "by", "from", "is", "am", "are", "was", "be", "as", "so",
    "but", "if", "i", "this", "that", "my", "his", "her", "them", "your",
    "you", "he", "she", "we", "they", "me", "him", "us",
}
# PRONOUN + AUXILIARY CONTRACTIONS (bug-hunt finding 11, 2026-11-21), READER
# SCHEME v2 ONLY: a contraction is read as weak as its spelled-out form, so a
# line's stress no longer depends on whether the writer contracts. `it's`
# joins `its` and `i'm` (its pronoun is weak everywhere); every other one
# takes the weaker of its two halves' rules, which for a pronoun + auxiliary
# is mid-phrase. The two sets above are scheme v1's, frozen as they were
# (review of #913, 2026-11-26: adding to them reached v1's stress and end
# anchors on every line with a pronoun contraction); `weak_sets` picks.
WEAK_ALWAYS_V2 = WEAK_ALWAYS | {"it's"}
WEAK_NONFINAL_V2 = WEAK_NONFINAL | {
    p + "'" + aux
    for p in ("i", "you", "he", "she", "we", "they", "it")
    for aux in ("re", "s", "ll", "d", "ve")
    if not (p == "i" and aux in ("re", "s"))
    and not (p in ("he", "she", "it") and aux in ("re", "ve"))
    and not (p in ("you", "we", "they") and aux == "s")
} - WEAK_ALWAYS_V2


def weak_sets(reader):
    """-> (weak everywhere, weak mid-phrase) under `reader`'s scheme: v1's
    frozen sets, or v2's with the pronoun contractions."""
    if _scheme_of(reader) == "v1":
        return WEAK_ALWAYS, WEAK_NONFINAL
    return WEAK_ALWAYS_V2, WEAK_NONFINAL_V2


def weak_token(reader, word, phrase_final=False):
    """Default function-word demotion; an explicit occurrence reading wins.

    The supplied phones already declare stress. Applying a lexical default
    afterward silently changes that declaration in both meter and anchors.
    An unselected occurrence keeps the existing default, including repeats
    of the same word elsewhere in the line.
    """
    if getattr(reader, "_pronunciation_choice", None):
        return False
    word = word.lower()
    always, nonfinal = weak_sets(reader)
    return word in always or (word in nonfinal and not phrase_final)

def sung_stressed_at_line_end(reader, word):
    """-> True when `word`, a line's last token, may be HEARD STRESSED though
    its dictionary entry marks no stress (owner ruling 2026-11-23:
    `'cause`/`buzz` and `'em`/`hum` are full rhymes).

    THE CLASS: a word whose own entry has exactly one vowel and no stressed
    syllable in every reading, and every one of whose readings has exactly
    one vowel, so there is one vowel to stress and nothing is chosen. A word
    with no vowel (`hm`) or with two unstressed vowels stays out. Asked on
    the RAW token, because the edge mark is part of the spelling (`em` has a
    stressed entry of its own). Scheme v2 only; v1 is frozen.

    It ADDS a hearing and never replaces one: every reader that asks keeps
    the dictionary reading and offers the stressed one beside it, as the
    small end word does (owner ruling 2026-10-01; standing rule 5)."""
    if _scheme_of(reader) != "v2" or not hasattr(reader, "pronunciation_variants"):
        return False
    # A READING THE WRITER DECLARED IS NOT LIFTED (review of #913,
    # 2026-11-26): the hearing is added beside the dictionary's, so where the
    # writer declared the occurrence's reading there is nothing to add to. A
    # dictionary-basis pick of a class word keeps it: the class has no
    # stressed reading to pick against. And the class is asked of the
    # dictionary's own entries, not of a reader narrowed to the occurrence,
    # whose entry is the declaration itself (`buzz` declared B AH0 Z looked
    # like a class word there).
    choice = getattr(reader, "_pronunciation_choice", None)
    if choice and choice.get("basis") == "declared":
        return False
    entries = getattr(reader, "_dictionary_entries", None)
    if entries is None:
        entries = getattr(reader, "entries", {})
    own = entries.get(fold_apostrophes(word).lower(), ())
    if not own:
        return False
    vowels = lambda r: sum(1 for p in r if p[-1:].isdigit())
    if not all(vowels(r) == 1 and not any(p[-1] in "12" for p in r)
               for r in own):
        return False
    prons = reader.pronunciation_variants(word)
    return bool(prons) and all(vowels(r) == 1 for r in prons)


def stressed_hearing(phones):
    """-> `phones` with every vowel's stress written 1: the hearing
    `sung_stressed_at_line_end` adds (its words have one vowel)."""
    return [re.sub(r"[0-2]$", "1", ph) for ph in phones]


SUFFIXES = [
    "ation", "ition", "ology", "ability", "iness", "fully",
    "tion", "sion", "ment", "ness", "ing", "ity", "ous", "ily",
    "ed", "er", "es", "ly", "s",
]


# Channel profiles: a scheme constraint is not one scalar — it can bind
# individual channels. assonance = nucleus-only (Old French laisse);
# rawi = final consonant identity, vowels free (Arabic qafiya core).
class _DeclarationChannels:
    """What `PROFILES["full"]` holds: USE THE DECLARATION'S OWN WEIGHTS.

    IT USED TO HOLD `None`, AND THAT IS THE WHOLE DEFECT. Every reader
    reached the table through `PROFILES.get(profile)`, which returns `None`
    for `"full"` -- a legitimate, declared profile name -- and ALSO returns
    `None` for a name the table does not have. So by the time any weight was
    read, `profile="full"` and `profile="bogus"` were the SAME VALUE, and the
    second silently became the first. Measured at the CLI on one quatrain
    (`scheme ABAB dawn again silt rebuilt`): `--profile bogus` was
    BYTE-IDENTICAL to no flag at all and exited 0, while `--profile
    assonance` moved the violation count 2 -> 1 on the same four words. A
    coordinate that changes a measurement must not be reachable by typo.

    Falsy, and `.get` answers like an empty mapping, so every `if prof:` and
    `prof.get(...)` guard downstream reads exactly as it did when this was
    `None` -- the arithmetic is untouched. What changes is that the default is
    now DISTINGUISHABLE from an unrecognised name, which is what lets
    `channel_profile()` raise instead of guessing.
    """

    __slots__ = ()

    def __bool__(self):
        return False

    def get(self, key, default=None):
        return default

    def __repr__(self):
        return "<full: the Declaration's own channel weights>"


#: The explicit sentinel `PROFILES["full"]` holds. NOT `None` -- see above.
DECLARATION_CHANNELS = _DeclarationChannels()

PROFILES = {
    "full": DECLARATION_CHANNELS,
    "assonance": {"weights": {"nucleus": 0.85, "coda": 0.0, "stress": 0.15},
                  "interior": {"nucleus": 0.65, "coda": 0.0, "onset": 0.2,
                               "stress": 0.15}},
    "rawi": {"weights": {"nucleus": 0.30, "coda": 0.55, "stress": 0.15},
             "interior": {"nucleus": 0.25, "coda": 0.45, "onset": 0.15,
                          "stress": 0.15},
             "require_final_consonant": True},
}


class UnknownProfile(ValueError):
    """A channel-profile name `PROFILES` does not have.

    A `ValueError` on purpose: the CLI already has ONE refusal shape for a
    declared coordinate it cannot read (`_blueprint_or_refuse`), and this
    joins it rather than adding a second. A NAMED subclass so a caller that
    wants to tell "you typed a profile that does not exist" apart from "your
    blueprint's time signature is undeclared" can, without matching on
    message text.
    """


def channel_profile(profile):
    """`None` | a name | a pre-built dict -> the channel profile to score under.

    THE LOOKUP RAISES. `PROFILES.get(profile)` did not, and every caller of
    `score`/`best_score`/`check_scheme`/`rhyme_graph` inherited that: a
    library caller passing `profile="assonanace"` got the DEFAULT channel
    weights and no signal of any kind that the profile it declared had been
    dropped. The CLI's `--profile` was one surface of that hole; this is the
    hole.

    `None` means "not declared" and returns the same sentinel `"full"` names,
    because they are the same reading -- what neither of them is, any more, is
    the same as a name nobody declared.
    """
    if profile is None:
        return DECLARATION_CHANNELS
    if not isinstance(profile, str):
        # A pre-built weights dict, handed in directly. Unchanged: this path
        # never went through the table and was never ambiguous.
        return profile
    try:
        return PROFILES[profile]
    except KeyError:
        raise UnknownProfile(
            f"{profile!r} is not a declared channel profile; declared "
            f"profiles are {', '.join(sorted(PROFILES))}. The channel "
            f"weights are a coordinate of the declaration (doctrine 1), so "
            f"an unrecognised name is REFUSED rather than quietly scored "
            f"under the default weights -- which is what `PROFILES.get()` "
            f"did, and which made an unknown profile byte-identical to no "
            f"profile at all.") from None


# ---------------------------------------------------------------------------
# THE ADMITTABLE RELATION SETS. Defined HERE, above `Declaration`,
# because that class's `admit` field DERIVES its default from
# `ADMITTABLE_RELATIONS` — one definition, so the default and the
# validator cannot drift (doctrine 1). They lived 2,000 lines below
# the class until 2026-08-22, which is why the default was a
# hand-typed literal that could disagree with the validator.
#: PROMOTED_RHYME is rhyme on a PROMOTED final syllable — the bare
#: line-final syllable `Declaration.final_promotion` stresses because sung
#: verse does (argument/spent on -ment). It is its own relation, not RHYME:
#: the lexical stress is elsewhere. A pair may stand in it and in any other.
RHYME_RELATIONS = {"RHYME", "RIME_RICHE", "PROMOTED_RHYME"}
#: The near relations: nucleus agreement (ASSONANCE) and consonant agreement
#: (CONSONANCE). Each is an independent predicate — a perfect rhyme stands in
#: both as well as in RHYME. "Is this a rhyme?" is
#: `bool(relations & RHYME_RELATIONS)`, never "which box is it in".
NEAR_RELATIONS = {"ASSONANCE", "CONSONANCE"}

#: What a Declaration may ADMIT as satisfying a mandate (`Declaration.admit`);
#: a pair satisfies when ANY relation it stands in is admitted at its cut.
#: ~~The default is the historical pair~~; the near relations are LEGAL DECLARED
#: MOVES — the owner's 2026-08-18 finding: a 601-entry world survey
#: (quality/RHYME_CANON.md), ~116 canonical structures, 49 named engine
#: types, and the grader's door admitted two. ~~Widening is BY
#: DECLARATION, never by default: an undeclared assonance still
#: violates, because a mandate satisfied by any near-miss is the
#: sun/much leak wearing a liberty's name.~~ STRUCK BY THE OWNER
#: 2026-08-22. The sun/much leak was closed by the CONJUNCTIVE BAND,
#: under which the pair stands in ASSONANCE and not RHYME — it was never
#: this door that closed it, and citing the closed leak to keep the
#: door shut charged the same defect twice. `Declaration.admit` now
#: DEFAULTS to this whole set; narrowing stays available and is the
#: useful direction. REPEAT is deliberately absent — identity has its own
#: licence machinery (`repeat_licence`) and admitting it here would let a
#: copied word satisfy a rhyme.
ADMITTABLE_RELATIONS = frozenset(RHYME_RELATIONS | NEAR_RELATIONS)

#: What an empty/empty coda may be declared to be EVIDENCE of
#: (`Declaration.coda_empty_evidence`, `MISSING.md` E-5). Defined HERE, above
#: `Declaration`, for the same reason `ADMITTABLE_RELATIONS` is: the field's
#: validator and `score()`'s branch read ONE definition, so a fourth name
#: cannot be added to one and missed by the other (doctrine 1).
CODA_EMPTY_EVIDENCE = frozenset({"gift", "zero", "cannot_tell"})


def admit_is_default(decl):
    """True when the declaration's admit set is the derived default.

    Every mandated pair is judged against every relation — the coarse ones
    and every registry schema — and its schema names are recorded whatever
    the declaration says. What this gate decides is whether a SCHEMA counts
    toward satisfaction: a caller who NARROWED `Declaration.admit` has
    declared which relations satisfy ("a cell that genuinely wants perfect
    rhyme only says so"), and a schema overriding that narrowing would be a
    declared coordinate silently outranked (doctrine 1). One definition,
    read by `check_scheme` here and `quality.revise.grade`.
    """
    return frozenset(decl.admit) == ADMITTABLE_RELATIONS


# Declaration
# ---------------------------------------------------------------------------

@dataclass
class Declaration:
    dialect: str = "cmudict (General American citation forms)"
    anchor: str = "last primary stress to end of unit"
    # --- WHAT SATISFIES A MANDATE ------------------------------------------
    # THE DEFAULT IS EVERYTHING ADMITTABLE (owner's ruling, 2026-08-22).
    # ~~Default is the historical pair, so every undeclared run is
    # byte-identical to before the coordinate existed.~~ STRUCK: that
    # sentence describes a MIGRATION, and it was kept as a policy for four
    # days after the migration was over.
    #
    # THE CONTRADICTION IT WAS DEFENDING, stated plainly because this
    # session defended it more than once before the owner stopped it.
    # Doctrines 3 and 24 exist so the band RELABELS RATHER THAN REJECTS:
    # `sun`/`much` is ASSONANCE, and the taxonomy grew from three names to
    # five precisely so a near relation is a REAL SONIC EVENT with a name,
    # not a non-relation. Then this line turned around and told the mandate
    # layer that a real sonic event satisfies nothing. One repository, two
    # opposite answers about the same pair, twelve hundred lines apart.
    #
    # THE ARGUMENT FOR KEEPING IT AT TWO WAS THAT WIDENING IS "LOOSER", AND
    # LOOSER IS NOT THE SAME AS WRONG. It IS looser -- fewer mandated pairs
    # are charged -- and every pair it stops charging is one the band had
    # already typed as a named relation this project exists to represent.
    # Doctrine 7 is the same point in the floor's language: a floor may not
    # order the region it has already passed, and a typed near relation is
    # inside the region.
    #
    # NARROWING IS THE USEFUL DIRECTION AND IT IS STILL AVAILABLE, which is
    # why this stays a declared coordinate rather than being deleted: a
    # ghazal cell that genuinely wants perfect rhyme only declares
    # `admit=("RHYME", "RIME_RICHE")` and gets exactly the old behaviour by
    # SAYING SO. What is gone is that reading being the one nobody chose.
    #
    # PINNED BY A TEST, not by this comment (doctrine 48): a preference that
    # lives in prose is followed exactly as often as someone remembers it,
    # and this one was forgotten across at least four sittings. See
    # `quality/test_homoeoteleuton.py`'s default-admit pin.
    #
    # Validated in __post_init__ against ADMITTABLE_RELATIONS: an unknown
    # name refuses at declaration time, not silently at grade time
    # (doctrine 20).
    admit: tuple = tuple(sorted(ADMITTABLE_RELATIONS))

    def __post_init__(self):
        bad = [r for r in self.admit if r not in ADMITTABLE_RELATIONS]
        if bad:
            raise ValueError(
                f"admit={self.admit!r} names {bad} — not admittable. The "
                f"declared vocabulary is {sorted(ADMITTABLE_RELATIONS)} "
                f"(REPEAT is licensed by repeat_licence, never admitted "
                f"as rhyme).")
        if not any(r in RHYME_RELATIONS for r in self.admit):
            raise ValueError(
                f"admit={self.admit!r} contains no rhyme relation — a "
                f"mandate satisfiable ONLY by near relations is not a "
                f"rhyme mandate, and declaring one is more likely a typo "
                f"than a form. Include RHYME (or RIME_RICHE) alongside "
                f"the near relations.")
        # An undeclared value must be LOUD at declaration time, not silently
        # one of the three at grade time (doctrine 20) — the same contract
        # `admit` above and `scalar_alignment` in `score()` are held to.
        if self.coda_empty_evidence not in CODA_EMPTY_EVIDENCE:
            raise ValueError(
                f"coda_empty_evidence={self.coda_empty_evidence!r} is not "
                f"one of {sorted(CODA_EMPTY_EVIDENCE)}. It names what an "
                f"empty/empty coda is EVIDENCE of (MISSING.md E-5); an "
                f"unknown name would otherwise score as the default and be "
                f"indistinguishable from never having declared one.")
    channel_weights: dict = field(default_factory=lambda: {
        "nucleus": 0.50, "coda": 0.35, "stress": 0.15,
    })
    # syllables after the stressed one: medial onsets carry the rhyme too
    channel_weights_interior: dict = field(default_factory=lambda: {
        "nucleus": 0.40, "coda": 0.25, "onset": 0.20, "stress": 0.15,
    })
    trailing_syllable_penalty: float = 0.15   # semirhyme discount / extra syllable
    theta_rhyme: float = 0.75                 # lower edge of the match band
    # --- THE CUT, PER RELATION (`MISSING.md` M-138, PRICED 2026-09-02) -----
    # WHY THIS EXISTS. M-59 widened `admit` to all four relations on the
    # owner's ruling and MEASURED ONLY THE BENEFIT: 47 sonnet pairs stopped
    # violating, 0 newly violated, and no cost figure at all. What the
    # widening did NOT come with is a price — after it, `theta_rhyme` 0.75
    # was the SOLE NUMERIC GATE on ASSONANCE and CONSONANCE, and it had been
    # calibrated on neither. `RESULTS_REDTEAM.md` got `theta_coda`
    # recalibrated over a random-admission rate 1.5x the canon arm's; the
    # ASSONANCE arm measured 3.99x-4.92x.
    #
    # PRICED, PREREGISTERED, AND ADOPTED BY ITS OWN FALSIFIER:
    # `quality/NEAR_RELATION_PRICING_PREREGISTRATION.md` fixed the sweep
    # grid, the 2x target and the violation ceiling BEFORE the run;
    # `quality/RESULTS_NEAR_RELATION_PRICING.md` records what fired and what
    # did not. Re-derive both numbers with
    # `python3 quality/near_relation_pricing.py`.
    #
    #   ASSONANCE  0.82  the smallest cut on the declared grid under 2x the
    #                    canon arm in ALL FOUR `chance_rate.GRID` cells
    #                    (73..86 of ~4,000 = 1.54x..1.82x, from 189..233 =
    #                    3.99x..4.92x at 0.75). Sonnet cost: violations
    #                    12 -> 14 against a ceiling of 20.
    #   CONSONANCE 0.75  MEASURED AND UNMOVED, and it is written here rather
    #                    than omitted: at the shipped cut CONSONANCE already
    #                    reads 1.18x..1.48x, under the target on every cell.
    #                    An omitted entry and a measured-equal one look the
    #                    same in the code and are different claims
    #                    (doctrine 20); this one was measured.
    #
    # RHYME and RIME_RICHE are deliberately absent and fall back to
    # `theta_rhyme`: they are the relations 0.75 WAS calibrated on, and
    # re-cutting them is a different sitting with a different canon arm.
    # An empty dict restores the pre-pricing behaviour exactly, which is the
    # narrowing direction this file keeps available on every door.
    # ASSONANCE RE-ADOPTED 2026-09-23 at ~~0.82~~ -> 0.75: under the licensed
    # nucleus (identity + the unstressed AH~IH licence) a pair stands in
    # ASSONANCE only when its stressed vowels are identical, and
    # `quality/near_relation_pricing.py --check` re-derives the smallest cut
    # on the preregistered sweep under 2x the canon arm in all four cells as
    # 0.75 (the 0.82 cut read 0.76x..0.93x). Same rule, same target.
    theta_by_relation: dict = field(default_factory=lambda: {
        "ASSONANCE": 0.75, "CONSONANCE": 0.75,
    })
    # `theta_repeat_onset: float = 0.95` STOOD HERE UNTIL 2026-08-15, described
    # as "onset similarity above which full identity is REPEAT/rime riche
    # band". THERE IS NO SUCH BAND. `score()` decides REPEAT by `wa == wb` and
    # RIME_RICHE by every channel comparing EQUAL with no extra syllable --
    # exact identity, never a threshold. MEASURED before removal: the six-pair
    # relation/score/flag report is md5 c9b9e7bf4bd2 at 0.0, at 0.5 and at 1.0,
    # byte-identical, and 0.0 vs 1.0 are the two ends that would make
    # EVERYTHING or NOTHING a REPEAT if the band existed. A Declaration field
    # is where a disagreement is located (doctrine 1); this one could not hold
    # one, which is worse than a missing setting because it reads as a knob.
    # The exactness is deliberate -- "identity is not rhyme" is a band-PASS,
    # not a similarity call -- so the repair is to stop advertising a
    # threshold, not to introduce one.
    # --- the conjunctive band (quality/BAND_PREREGISTRATION.md) -------------
    # A scalar band lets a strong nucleus BUY a coda mismatch: sun/much has an
    # identical nucleus (AH) and reaches .772 against a .75 band. That is
    # channel compensation, a property of any additive rule, so no comparator
    # fixes it -- RESULTS_MATRIX.md fitted one and it still cleared.
    #
    # The rule TYPES the edge rather than rejecting it. A relation the coda
    # does not support is ASSONANCE, which is a named member of the taxonomy,
    # not a non-relation. Rejecting it outright would delete assonance,
    # consonance, oblique and slant rhyme from a harness built to represent
    # them, which would be a worse defect than the leak.
    conjunctive_band: bool = True
    # CALIBRATED 2026-08-10, was 0.60 and hand-set from the first commit.
    # 0.60 was never a decision, it was a guess, and quality/redteam_band.py
    # measured what it cost: on 3,000 random CMUdict word pairs the band
    # admitted 11.10% as RHYME while rejecting only 7.2% of Shakespeare's
    # mandated pairs -- so the harness was MORE likely to marry two random
    # dictionary words than to fail one of his. `independents`/`powersoft`
    # passed, because AH~AA scores 0.730 and NTS~FT scores exactly 0.600.
    # Held out on an untouched half of the sonnets and an untouched half of the
    # random pairs, 0.80 cuts the false-positive rate 11.93% -> 4.67% for 0.6pp
    # of true-positive cost (6.4% -> 7.0% violations), and the separation goes
    # from NEGATIVE (-5.5pp) to +2.4pp. Doctrine 5 says ship a fit only if it
    # beats the hand-set value held out; this one does, in both halves, in the
    # same direction. Doctrine 22: the number now carries a rate.
    theta_coda: float = 0.80      # coda AGREEMENT, not coda evidence
    # --- WHAT AN EMPTY/EMPTY CODA IS EVIDENCE OF (`MISSING.md` E-5) --------
    # THE COORDINATE THE GIFT NEVER HAD. `cluster_sim([], [])` is 1.0, so two
    # vowel-final words score a full 1.0 on a channel weighted 0.35 --
    # agreement by ABSENCE, weighted like a heard consonant. E-5's cheap half
    # (2026-09-02) made that share READABLE in `flags`; this field is what
    # makes the rule itself REACHABLE, so the expensive half can be MEASURED
    # instead of argued (standing rule 3: a claim about an alternative nobody
    # can run is a memory, not a measurement).
    #
    #   "gift"         the historical scalar: `cluster_sim` answers 1.0 and it is
    #                  weighted like evidence. Explicit replay, byte-identical to
    #                  every run before this field existed.
    #   "zero"         absence scored as DISAGREEMENT. `now`/`why` and
    #                  `see`/`free` both lose 0.35 of `total` outright.
    #   "cannot_tell"  absence scored as NOTHING: the coda channel is dropped
    #                  from that syllable's weighted mean and the remaining
    #                  weights are renormalised. The doctrine-20 shape, and the
    #                  same shape the cheap half's flag already prints. DEFAULT
    #                  since E5_CODA_ADOPTION.md (2026-09-15).
    #
    # THIS FIELD REACHES `total` AND NOTHING ELSE. `channel_agreement`'s own
    # `1.0 if (not ca and not cb)` branch and `coda_agrees` are the AGREEMENT
    # side, which E-5 records as CORRECT -- it is what keeps `see`/`free` a
    # rhyme -- and they are deliberately NOT parameterised here. Priced in
    # `quality/NEAR_RELATION_PRICING_PREREGISTRATION.md` (falsifier E2) and
    # answered in `quality/RESULTS_NEAR_RELATION_PRICING.md`.
    coda_empty_evidence: str = "cannot_tell"
    # --- THE SHAPE OF THE CODA QUESTION (doctrine 1, 84, 94) ----------------
    # DECLARED 2026-08-11. `theta_coda` above is a cut on `cluster_sim`, and
    # NO VALUE OF IT REACHES `wall`/`floor`: `cons_sim('R','L')` is 0.9875 and
    # is the ARGMAX of the entire 276-pair consonant matrix, so the only cuts
    # that refuse a lateral against a rhotic are the cuts that refuse every
    # non-identical pair in English. That is not a threshold problem, and two
    # cells found it from different directions on the same day -- `ear`/`will`
    # from the revision loop, `wall`/`floor`/`call`/`more` from a song.
    #
    # The construction is why, and it is general rather than a liquid quirk:
    #   d = 0.30*(voicing differs) + 0.25*|place difference| + 0.45*MANNER_DIST
    # Manner IDENTITY is worth 0.45 of a 1.0 budget while the whole place axis
    # can take away at most 0.25, so EVERY same-manner same-voicing pair scores
    # >= 0.75 whatever its place distance (measured floor 0.7750, F~HH). At
    # `theta_coda` 0.80 that admits 36 of 276 unordered non-identical pairs as
    # AGREEING codas -- 15 fricative, 6 stop, 3 nasal, 1 glide, 1 liquid and 10
    # affricate crossings. `S`~`TH` (0.975, miss/myth), `P`~`T` (0.925,
    # cap/cat), `M`~`N` (0.925), `B`~`D` (0.925, rob/rod), `K`~`T` (0.875,
    # back/bat). None of those is a General American rhyme. R~L is not one
    # defect; it is the top row of a class.
    #
    # THE SCALAR'S ADMITTED SET AND THE ATTESTED SET ARE ALMOST DISJOINT, which
    # is the finding that decides the shape rather than the cut. Over the 1003
    # readable mandated sonnet pairs, exactly 4 distinct non-identical coda
    # pairs clear 0.80 (5 observations: words/affords, deserts/parts,
    # costs/boast, remember'd/tender'd) while the ones the corpus actually
    # attests -- S~Z x8, D~RD x4, RT~T x3, RTH~TH x3 -- are all REFUSED by it.
    # In the fit half, of the 25 distinct non-identical coda pairs the scalar
    # admits anywhere, 4 occur at all in mandated positions; in the held-out
    # half, 1 of 26 does. Spearman(cluster_sim, lift) is +0.156 and +0.122
    # across the two halves -- the same "no ordering information" verdict
    # `vowel_sim` got at +0.02/-0.03, and read the same way (doctrine 57):
    # what reproduces is that it is small, not the digit.
    #
    #   "scalar"    min cluster_sim over the aligned syllables >= theta_coda.
    #               The incumbent from the first commit. REACHABLE, and kept
    #               reachable on purpose (doctrine 84) so the leak above stays
    #               demonstrable rather than optimised away.
    #   "identity"  the coda tuples must be equal. The redteam's REFERENCE LINE
    #               on this channel, promoted to a shape, and SHIPPED -- see the
    #               held-out table below.
    #   "licensed"  identity plus `coda_licence`, the two-tier rule the nucleus
    #               channel has. Reachable, and its licence is EMPTY by default,
    #               which is a measured result and not an oversight. See
    #               `coda_licence`.
    #
    # PRICED HELD-OUT, fit half 0 / held half 1, both arms, before shipping
    # (`quality/redteam_band.py` §7). FPR is against the strict-identity
    # reference on 4,000 random CMUdict pairs, seed 20260810; `refused` is the
    # share of the sonnets' readable mandated pairs the band declines:
    #        shape             FIT FPR  FIT refused   HELD FPR  HELD refused
    #        scalar 0.80         3.55%       12.28%      3.65%         9.44%
    #        scalar 0.90         2.55%       12.28%      2.60%         9.44%
    #        scalar 0.95         2.25%       12.48%      2.30%         9.44%
    #        identity            2.05%       12.48%      2.15%         9.44%
    # Identity cuts the false-positive rate by a third in BOTH halves and costs
    # +0.20pp of mandated pairs in the fit half and EXACTLY ZERO in the held-out
    # half. Doctrine 5's bar is that a change must beat the incumbent held out;
    # this does, in the same direction in both halves, which is the same
    # standard `theta_coda` 0.60 -> 0.80 was shipped on (doctrine 94).
    #
    # Note what the sweep rows show and the ratchet does not: `scalar 0.95`
    # already pays the full true-positive cost and still admits `wall`/`floor`.
    # There is no cut that buys the fix, which is why this is a SHAPE change.
    #
    # Doctrine 24 still governs the consequence: this decides whether the
    # pair stands in RHYME (and CONSONANCE), it does not reject. `wall`/`floor`
    # stands in ASSONANCE -- identical nucleus, differing coda -- not in
    # RHYME, and the graph keeps the edge and the name.
    coda_agreement: str = "identity"          # "scalar"|"identity"|"licensed"
    # Unordered consonant pairs that AGREE in a coda without being identical.
    #
    # EMPTY, AND THE EMPTINESS IS THE RESULT. The nucleus channel has exactly
    # one licensed pair (AH~IH) because CMUdict demonstrably writes one reduced
    # vowel two ways, checkable against the dictionary with no poem involved.
    # This cell went looking for the coda's equivalent and there is not one.
    #
    # S~Z was the candidate: 8 observations, the best-attested non-identical
    # coda pair in the mandated sonnet positions. Held out it is a real trade --
    # FPR 2.10%/2.40% against identity's 2.05%/2.15%, mandated refusals
    # 11.49%/8.84% against 12.48%/9.44% -- so it buys true positives and pays
    # false ones, and neither shape dominates. What decides it is WHAT THE EIGHT
    # OBSERVATIONS ARE, and every one is some other layer's defect wearing a
    # coda mismatch:
    #   * `wights`/`knights` is not CMUdict at all. `wights` is absent from the
    #     dictionary and reaches the comparator through `transcribe_word`'s OOV
    #     plural fallback, which appended a hard-coded Z after ANY base. English
    #     -s is /s/ after a voiceless obstruent, so `W AY1 T Z` is a phone
    #     sequence English does not have. That is the INGESTION layer and it is
    #     fixed there, in `PLURAL_S_VOICELESS` (515 distinct words across the
    #     corpora had the same impossible coda).
    #   * `muse`/`use` is a HOMOGRAPH: CMUdict lists `use` only as the noun
    #     Y UW1 S, and Shakespeare's is the verb /juːz/, which rhymes exactly.
    #   * `glass`/`was`, `pass`/`was`, `is`/`amiss`, `this`/`is` are Early
    #     Modern English, the same class as love/prove -- and doctrine 94's own
    #     warning says a threshold cannot be calibrated on a corpus whose
    #     dialect differs from the declared one on the channel the difference
    #     lives in.
    # So the licence would have been a comparator-shaped patch over an
    # ingestion bug, a homograph and a dialect gap: doctrine 79's triage error
    # made three times in one tuple. The MECHANISM ships and stays reachable
    # (doctrine 84) so a later cell with real evidence can fill it; the licence
    # does not, for the same reason the fitted matrix does not (known gap 2) --
    # nothing showed it helped.
    coda_licence: tuple = ()
    # ...and where a licence IS declared it applies only when the licensed pair
    # is the LAST phone of both codas. That is the restriction that keeps a
    # licence a claim about a word-final morpheme rather than a claim that two
    # phones are interchangeable everywhere. It moves NO number on either
    # corpus at the shipped empty licence, and it is declared rather than
    # assumed so that the claim a future licence makes is bounded in advance.
    coda_licence_final_only: bool = True
    # NOT CALIBRATED, and now DECLARED as uncalibrated rather than left
    # unexamined (BACKLOG 1.3). `five`/`of` passes at nucleus similarity 0.603
    # against this 0.600, which is a coin flip wearing a verdict; `bed`/`bead`
    # "agree" at 0.758. The cut admits 40 of the 105 unordered non-identical
    # CMU vowel pairs (38%) -- the whole space is enumerable, so what the
    # number means is a list rather than an intuition, and
    # `quality/test_nucleus.py` prints it.
    #
    # IT IS NOT RAISED, and the reason has changed from "a worse trade" to
    # something sharper that the trade table could not see. theta_coda was
    # priced against the sonnets' mandated pairs and that was sound: what
    # 0.60 -> 0.80 cost there is S~Z x8 (`glass`/`was`, `muse`/`use`) and
    # D~RD x2 -- the VOICING OF A FINAL OBSTRUENT, which English did not
    # change between 1609 and General American. The NUCLEUS is the channel
    # where four centuries of sound change live, and the same corpus prices it
    # completely differently. Measured, tightening 0.60 -> 0.70 costs 31 of
    # 1003 judged mandated pairs, and every one falls into one of three
    # categories with NO remainder -- `quality/test_nucleus.py` asserts the
    # absence of a fourth rather than trusting this list:
    #   * 25 are a VOWEL DIFFERENCE in the declared dialect -- gone/alone
    #     (AO~OW x10), tongue/song (AH~AO x7), have/grave (AE~EY x4),
    #     blood/good (AH~UH x2). 24 are stressed against stressed; the odd one
    #     is perpetual/thrall, an unstressed final promoted against a stressed
    #     syllable, which belongs to `final_promotion` and not here. In the
    #     DECLARED dialect these do not rhyme, which is the same sentence this
    #     project already accepts for love/prove, and refusing them is correct.
    #   * 6 are CMUdict spelling ONE reduced vowel two ways -- graces/faces,
    #     antiquity/iniquity, committed/fitted; the sub-0.70 mismatch is AH0
    #     against IH0 in every one, and it is doubly-UNSTRESSED in 6 of 6.
    #     That is an INGESTION fact, not a rhyme fact (see nucleus_licence).
    # Not one is a General American slant rhyme. So the sonnets cannot price
    # this threshold in either direction: the "true positives" a tightening
    # costs are dialect coverage and a dictionary artifact, and the 8.47% of
    # mandated pairs the channel ALREADY refuses at 0.60 (approve/love,
    # die/memory, give/live, are/care) are the same kind of object. A
    # threshold cannot be calibrated on a corpus whose dialect differs from
    # the declared one, on the channel the dialect difference lives in.
    theta_nucleus: float = 0.60
    # --- THE SHAPE OF THE NUCLEUS QUESTION (doctrine 1, 84) -----------------
    # A scalar cut on a graded similarity matrix is a SHAPE, and it was never
    # declared as one -- it was the function. Measured before being kept:
    # Spearman between `vowel_sim` and each non-identical vowel pair's LIFT
    # (its rate in mandated sonnet rhyme positions over its rate in a random
    # background) is +0.02 on a 3,000-pair background and -0.03 on a 6,000-pair
    # one: |rho| < 0.05 and THE SIGN IS NOT STABLE, which is the finding rather
    # than either number (doctrine 57 -- read what the statistic can resolve).
    # The matrix's ordering carries essentially no information about which
    # vowel pairs a form actually rhymes. The two extremes make it concrete:
    # `IH~IY` scores 0.902 and is ADMITTED, appearing once in the mandated
    # positions against 81 background occurrences (lift 0.24); `AY~IY` scores
    # 0.342 and is REFUSED, appearing 10 times against 20 (lift 6.55).
    #
    #   "scalar"    min vowel_sim over the aligned syllables >= theta_nucleus.
    #               SHIPPED, and shipped as the incumbent rather than as the
    #               winner: no alternative beat it on a metric this corpus can
    #               honestly supply (see theta_nucleus above).
    #   "identity"  the nuclei must be the same phoneme. This is the redteam's
    #               REFERENCE LINE promoted to a reachable shape. Held out it
    #               is 0.20% FPR against the scalar's 3.50% -- and 19.5% of
    #               mandated pairs against 9.4%, because it deletes every near
    #               rhyme, which is exactly what doctrine 94 warns a band tuned
    #               to agree with identity would do. Reachable so the claim is
    #               checkable, NOT proposed.
    #   "licensed"  identity plus `nucleus_licence`, the two-tier rule.
    #               THE DEFAULT SINCE THE N-RELATION MODEL. The objection
    #               above to identity was that it "deletes every near rhyme"
    #               — true only while a pair could hold ONE relation, so a
    #               near rhyme had to be typed RHYME or fail. A pair now
    #               stands in every relation it supports and is judged
    #               against every registry schema, so a near vowel is judged
    #               by the schemas that name it (family, slant...) and RHYME
    #               and ASSONANCE mean the vowel agrees: bread/lid, bud/red
    #               and black/thick no longer round up to RHYME.
    nucleus_agreement: str = "licensed"        # "scalar"|"identity"|"licensed"
    # Unordered vowel pairs that AGREE without being identical, for the
    # `licensed` shape. The default holds exactly one pair and it is not a
    # judgement about English: CMUdict writes ONE reduced vowel two ways, and
    # the dictionary says so itself -- of its 8,445 words with more than one
    # listed pronunciation, 1,046 (12.4%) collapse to a single pronunciation
    # the moment AH0 and IH0 are read as the same symbol. That is checkable
    # against the dictionary with no poem involved.
    nucleus_licence: tuple = (("AH", "IH"),)
    # ...and the licence applies only where BOTH aligned syllables are
    # unstressed, because that condition is what separates the ingestion fact
    # from a claim about vowels. In mandated sonnet positions AH~IH is
    # 100% doubly-unstressed (6 of 6); in a random background it is 72%
    # (394 of 545). Set False to license the pair everywhere and watch the
    # difference, which is the point of it being a coordinate.
    nucleus_licence_unstressed_only: bool = True
    # Unordered vowel pairs that AGREE only where BOTH aligned syllables have
    # a coda whose first phone is R, at any stress. ADDED 2026-10-11 on the
    # owner's ruling ("go with A, coda first", PR #527): CMUdict writes the
    # General American NEAR vowel two ways before a coda R -- `here`/`hear`
    # HH IY1 R against `fear`/`near` F/N IH1 R (113 IY1 against 550 IH1 in the
    # coda) -- so `here`/`fear` stood in no RHYME, and 1,127 line endings in
    # the song corpus (here 643, hear 358) could rhyme with none of the 4,565
    # IH-spelled ones (dear, fear, tears, near, years). An ingestion fact like
    # AH~IH above, and scoped the same way: the coda is `syllabify`'s, so an R
    # that begins the next syllable (weary, hearing, spirit) is NOT licensed --
    # merging there varies by dialect (mirror/nearer) and is a separate ruling.
    # Set () to restore the identity answer before R.
    nucleus_licence_before_r: tuple = (("IH", "IY"),)
    # --- WHICH END THE SCALAR ALIGNS FROM (doctrine 1, 84, 95) --------------
    # DECLARED 2026-08-11. It was not, and that is the whole point of this
    # coordinate existing: `channel_agreement` was fixed to align flush RIGHT
    # on 2026-08-11 (doctrine 95) and `score` fifty lines below it still read
    # `anc_a[i]` against `anc_b[i]` -- flush LEFT. So the two halves of ONE
    # comparison read the same two anchors differently: the band asks its
    # question tail-aligned and the scalar computes head-aligned. Nothing in
    # the repo said so, which means either reading could have arrived by
    # accident and no test would have noticed.
    #
    # It is NOT a defect, and that is measured rather than assumed. Held out
    # (quality/test_align.py, and the corpora it prints): on a random-pair FPR
    # corpus and on the sonnets' mandated pairs, split in half,
    #   * the sonnet oracle does not move at all -- 82/1014 either way, in both
    #     halves (43 and 39), because a mandated pair's best alignment is
    #     already the equal-length one (doctrine 95's own blind spot, from the
    #     other side). RE-MEASURED 2026-08-11 under `coda_agreement`
    #     "identity": the invariant survives the shape change and only the
    #     digit moved, 81 -> 82, which is the repin argued in `battery.py`;
    #   * the RELATION never flips, because the relation is decided by
    #     `channel_agreement`, which tail-aligns on its own regardless;
    #   * the scalar `total` moves on ~61% of random pairs, i.e. on essentially
    #     every unequal-length pair;
    #   * the admitted-false-positive rate moves by <0.1pp and in the direction
    #     that favours the SHIPPED head reading, which is inside anyone's noise.
    # Doctrine 5 forbids shipping a change that does not beat the incumbent
    # held out. This one does not beat it, so `head` STAYS -- and the
    # difference stays reachable, because a doctrine whose demonstration has
    # been optimised away is a sentence nobody can check (doctrine 84).
    #
    # The two readings are different QUESTIONS, not a right and a wrong answer:
    #   head  the anchor is a span STARTING at the last stress, so syllable 0
    #         is the stressed syllable on both sides and the comparison is
    #         "how alike are these two feet, read forwards from the stress".
    #         Trailing material the other side does not have is charged once,
    #         through `trailing_syllable_penalty`, rather than twice.
    #   tail  rhyme is a suffix relation, so the last syllables must face each
    #         other. This is what the BAND asks, and the band is what decides
    #         which of RHYME, ASSONANCE and CONSONANCE the pair stands in
    #         (any number of them, each its own predicate).
    # The scalar is a magnitude and the band is a verdict; they are allowed to
    # read the same anchors differently as long as which one does what is
    # DECLARED. Before this field it was not.
    scalar_alignment: str = "head"            # "head" | "tail"
    final_promotion: bool = True              # verse promotes unstressed finals:
                                              # argument/spent rhymes on -ment
    fitted: bool = False                      # weights hand-set, not corpus-fitted

    #: WHAT SEARCH THE MAXIMUM IS TAKEN OVER (`MISSING.md` M-135, doctrine 56).
    #: `best_score` maximises over every pair of pronunciation spans and has
    #: recorded `search_k` since it was written, under a comment calling that
    #: recording "the precondition for a null under the same search". NOTHING
    #: CONSUMED IT: the winner of a k-wide search faced a threshold calibrated
    #: without reference to k, so the search was an undeclared coordinate that
    #: decides an answer — doctrine 1's own shape, and the one it says to fix by
    #: putting the coordinate in the tuple rather than by arguing about it.
    #:
    #: THIS IS A DECLARATION AND NOT A BOUND, and the difference was MEASURED
    #: rather than chosen. The ruling that opened M-135 proposed refusing a
    #: realized k beyond a calibrated bound; re-running `quality/search_null.py`'s
    #: own sweep cut by the k each pair actually realized found that no such
    #: bound exists. The two populations INVERT — on the sonnets the bucket that
    #: fails is the LOW one, k=3-4, while on the song corpus every measurable
    #: bucket clears — so a bound honest on one refuses the other, and one drawn
    #: from the sonnet table alone would refuse 75.45% of sonnet pairs and
    #: 80.98% of song pairs. A coordinate that refuses the mode is a different
    #: instrument, not a declaration.
    #:
    #: SO IT STATES WHAT THE SEARCH IS AND GATES NOTHING. What it costs per
    #: bucket is `search_null.PER_K_CROSSOVER`, disclosed beside the adopted
    #: scalar because that scalar is a population MIXTURE: 74.3% of sonnet pairs
    #: sit at k=4, where the bucket crossover is 0.7591 — ABOVE the shipped
    #: `theta_rhyme` — and the search buys −0.16 pp. Changing this string moves
    #: `repr(Declaration())` and therefore the comparator fingerprint, which is
    #: correct: a run that declared a different search is not comparable to one
    #: that did not.
    search: str = (
        "max over every pronunciation span pair; k = candidates_a x "
        "candidates_b, recorded per pair as spans.search_k; uncorrected"
    )

    def show(self):
        return json.dumps(asdict(self), indent=2)


# ---------------------------------------------------------------------------
# Dictionary + transcription  (projection pi, prominence rho)
# ---------------------------------------------------------------------------

class _DictionaryOnlyLexicon:
    """`Fallback._dictionary`'s view of a `Lexicon`, with no fallback and none
    of `transcribe_word`'s own suffix/elision heuristics -- just the bare
    entries.

    `quality.g2p.Fallback.read` starts by trying `lex.transcribe_word(w)`, so
    handing it the REAL `Lexicon` whose `transcribe_word` is the one calling
    INTO the fallback would recurse: OOV -> ask the fallback -> the fallback
    asks `transcribe_word` -> still OOV -> ask the fallback again, forever.
    This is the non-recursive base case `Fallback` is built to wrap, standing
    in only for the one method it calls.
    """
    def __init__(self, entries, freq_rank):
        self.entries = entries
        self.freq_rank = freq_rank
        # Carried here too, because this view SHARES the real Lexicon's dict
        # by identity and a caller holding one must get the same sentinel.
        self.freq_rank_oov = len(freq_rank)

    def transcribe_word(self, word):
        w = fold_apostrophes(word).lower().strip("'\"“”‘’.,;:!?()[]")
        if w in self.entries:
            return list(self.entries[w][0]), False
        return [], True


#: Spellings the pinned CMUdict files under a different headword: alias ->
#: the headword whose readings it shares. `mic` is in the dictionary only as
#: M IH1 K ("mick"); its everyday reading is filed under `mike`.
SPELLING_ALIASES = {
    "mic": "mike",
}


# ---------------------------------------------------------------------------
# Accent readings: the extended English inventory, derived by rule
# ---------------------------------------------------------------------------
# THE OWNER'S RULINGS (2026-10-29): NEAR "is its own sound, so it echoes
# neither see nor his ... every check"; "cover every English vowel"; every
# pronunciation of a word ("poor ... has at least 2") counts under standing
# rule 5; no outside source, nothing hand-picked. So every rule below is
# written over CMUdict's own phones and the headword's spelling, and names no
# word. Two kinds of rule, kept apart:
#   RESPELLING rewrites a vowel CMUdict writes with a General American symbol
#     into its own set, IN EVERY READING (reading 0 included, so the routes
#     that read only reading 0 agree): NEAR, SQUARE, CURE before a coda R.
#   ALTERNATES are appended after the dictionary's readings: an accent's whole
#     reading of the same word, never stitched from two readings.
# A rule's reading keeps the source reading's syllable count, or it is not
# emitted. Where spelling decides and the vowel letters do not line up one
# to one with the vowels, the rule emits nothing (refuse, don't guess).
# Distinctions with no clean rule have symbols (VOWELS, CONSONANTS) but no
# derived readings yet: the Australian long TRAP (AI), the New York tense
# TRAP (EI), the Scottish long GOOSE (UU), the Scottish centralised vowel
# (EO), /x/ (KH), /ɬ/ (LH), the glottal stop (Q), /ç/ (CX) and the loan
# vowels. They reach a song through a declared reading.
# SMOOTHING (2026-11-21, bug-hunt finding 10) is the one rule that DROPS a
# syllable on purpose: a stressed PRICE or MOUTH vowel straight before an
# unstressed lettER at the end of the word (fire, tire, desire, hour, flower,
# tired, hours) is sung and scanned as one syllable, AY1 R / AW1 R, the
# reading CMUdict already lists for fire, hire, wire and sour and leaves out
# for tire, desire, power and the rest. It is appended after the word's own
# readings and is not an accent choice: one singer smooths fire and keeps
# fi-er in the next line, so no pairing is refused on it.
ACCENT_RULES = "accent-readings-2026-11-21"

_RESPELL_BEFORE_CODA_R = {"IH": "IA", "IY": "IA",              # NEAR
                          "EH": "EA", "AE": "EA", "EY": "EA",  # SQUARE
                          "UH": "UA", "UW": "UA"}              # CURE
_RESPELL_RULE = {"IA": "near", "EA": "square", "UA": "cure"}
_VOICELESS_AFTER_PRICE = frozenset("P T K F TH S SH CH".split())


# Fast phone helpers for the derivation, which runs over every CMUdict
# reading at load: a phone is BASE plus an optional stress digit.
def _base(ph):
    return ph[:-1] if ph[-1] in "012" else ph


def _is_vowel(ph):
    return _base(ph) in VOWELS


def _with_base(ph, base):
    return base + ph[-1] if ph[-1] in "012" else base


def _coda_r(phones, i):
    """phones[i] is an R closing the syllable of the vowel before it (not an
    R that opens the next syllable: carry, hearing)."""
    return (phones[i] == "R" and i > 0 and _is_vowel(phones[i - 1])
            and (i + 1 == len(phones) or not _is_vowel(phones[i + 1])))


def _respell(phones):
    """NEAR, SQUARE and CURE before a coda R: here HH IY1 R -> HH IA1 R."""
    if "R" not in phones:
        return list(phones)
    out = list(phones)
    for i in range(1, len(out)):
        if _coda_r(out, i):
            base = _base(out[i - 1])
            if base in _RESPELL_BEFORE_CODA_R:
                out[i - 1] = _with_base(out[i - 1], _RESPELL_BEFORE_CODA_R[base])
    return out


def _non_rhotic(phones):
    """An accent that drops a coda R: car -> K AA1, here -> HH IA1; stressed
    NURSE ER1 -> EU1, unstressed lettER ER0 -> AH0. An R before a vowel
    (carry) stays."""
    out = []
    for i, ph in enumerate(phones):
        if ph == "R" and _coda_r(phones, i):
            continue
        if ph[:2] == "ER" and len(ph) == 3:
            out.append("AH0" if ph[2] == "0" else "EU" + ph[2])
        else:
            out.append(ph)
    return out


def _cure_force(phones):
    """CURE said with the FORCE vowel (poor = pour, sure = shore, tour =
    tore); not after Y, where it holds (cure, pure)."""
    out = list(phones)
    for i, ph in enumerate(out):
        if ph[:2] == "UA" and (i == 0 or out[i - 1] != "Y"):
            out[i] = _with_base(ph, "AO")
    return out


_VOWEL_GROUPS = re.compile(r"[aeiouy]+")


def _vowel_letters(word, phones):
    """-> [(vowel index in phones, start, group)] when the word's vowel letter
    groups line up one to one with its vowels (a silent e at the end, or
    before a final s or d as in gates and named, is set aside), else None."""
    groups = [(m.start(), m.group()) for m in _VOWEL_GROUPS.finditer(word)]
    vidx = [i for i, ph in enumerate(phones) if _is_vowel(ph)]
    if (len(groups) == len(vidx) + 1 and groups[-1][1] == "e"
            and word[groups[-1][0] + 1:] in ("", "s", "d")):
        groups = groups[:-1]
    if len(groups) != len(vidx):
        return None
    return [(vi, start, g) for vi, (start, g) in zip(vidx, groups)]


def _spelled(word, phones, letters, vowel, test, new):
    """Rewrite `vowel` to `new` wherever its letters pass `test`."""
    if letters is None:
        return None
    out = list(phones)
    for vi, start, g in letters:
        if _base(out[vi]) == vowel and test(start, g, word, vi, out):
            out[vi] = _with_base(out[vi], new)
    return out


def _force(word, phones, letters):
    """FORCE kept from NORTH (hoarse not horse): an AO before a coda R in a
    word spelled oar, oor, our or ore -> OA. Only when the word has one such
    AO, so the letters cannot point at the wrong vowel."""
    if not any(t in word for t in ("oar", "oor", "our", "ore")):
        return None
    at = [i for i in range(1, len(phones))
          if phones[i] == "R" and _coda_r(phones, i) and _base(phones[i - 1]) == "AO"]
    if len(at) != 1:
        return None
    out = list(phones)
    out[at[0] - 1] = _with_base(out[at[0] - 1], "OA")
    return out


def _lot_test(start, g, w, vi, out):
    if vi + 1 < len(out) and out[vi + 1] == "R" and _coda_r(out, vi + 1):
        return False                      # car is START, not LOT
    return g == "o" or (g == "a" and (w[:start].endswith("w")
                                      or w[:start].endswith("qu")))


def _toe_test(start, g, w, vi, out):
    return g in ("o", "oa", "oe") and not w[start + len(g):].startswith("w")


def _dew_test(start, g, w, vi, out):
    return g == "eu" or (g == "e" and w[start + 1:].startswith("w"))


#: Spelling-decided alternates: (name, vowel, letter test, new vowel).
#:   lot   LOT kept from PALM (bother, watch; not father, car): AA -> OO
#:   toe   GOAT spelled o/oa/oe (toe, nose) kept from ow/ou (tow, soul): OW -> OE
#:   pane  FACE spelled a (pane, made) kept from ai/ay/ei/ey (pain): EY -> EE
#:   meat  FLEECE spelled ea (meat, sea) kept from ee/ie/e (meet): IY -> IE
#:   dew   GOOSE spelled ew/eu (dew, threw) kept from oo/ue/o (blue): UW -> IU
_SPELLED_ALTERNATES = (
    ("lot", "AA", _lot_test, "OO"),
    ("toe", "OW", _toe_test, "OE"),
    ("pane", "EY", lambda s, g, w, vi, o: g == "a", "EE"),
    ("meat", "IY", lambda s, g, w, vi, o: g == "ea", "IE"),
    ("dew", "UW", _dew_test, "IU"),
)


def _raising(phones):
    """PRICE and MOUTH raised before a voiceless consonant (writer, about):
    AY -> UI, AW -> OU."""
    out = list(phones)
    for i in range(len(out) - 1):
        base = _base(out[i])
        if base in ("AY", "AW") and out[i + 1] in _VOICELESS_AFTER_PRICE:
            out[i] = _with_base(out[i], "UI" if base == "AY" else "OU")
    return out


def derive_accent_readings(word, readings):
    """-> (readings, rules): the word's readings with NEAR/SQUARE/CURE
    respelled in place, then every alternate reading the rules give, in order
    and without duplicates; `rules` maps each reading (tuple) that is not one
    of CMUdict's own to the rule that wrote it. Alternates: non-rhotic,
    cure-force (+ non-rhotic), force (+ non-rhotic), the spelling-decided
    ones (`_SPELLED_ALTERNATES`), raising."""
    out, rules = [], {}
    word = word.lower()

    def add(phones, rule):
        if phones and phones not in out:
            out.append(phones)
            if rule:
                rules[tuple(phones)] = rule

    bases = []
    for phones in readings:
        respelled = _respell(phones)
        rule = None
        if respelled != list(phones):
            rule = "+".join(sorted({_RESPELL_RULE[_base(p)]
                                    for p, q in zip(respelled, phones) if p != q}))
        add(respelled, rule)
        bases.append(respelled)
    for phones in bases:
        syll = sum(1 for p in phones if _is_vowel(p))
        present = {_base(p) for p in phones}
        cands = []
        if "R" in present or "ER" in present:
            cands.append(("non-rhotic", _non_rhotic(phones)))
        if "UA" in present:
            cf = _cure_force(phones)
            cands += [("cure-force", cf), ("cure-force non-rhotic", _non_rhotic(cf))]
        if "AO" in present and "R" in present:
            f = _force(word, phones, None)
            if f:
                cands += [("force", f), ("force non-rhotic", _non_rhotic(f))]
        spelled = [a for a in _SPELLED_ALTERNATES if a[1] in present]
        if spelled:
            letters = _vowel_letters(word, phones)
            for name, vowel, test, new in spelled:
                cands.append((name, _spelled(word, phones, letters, vowel, test, new)))
        if "AY" in present or "AW" in present:
            cands.append(("raising", _raising(phones)))
        for name, alt in cands:
            if (alt and alt != phones
                    and sum(1 for p in alt if _is_vowel(p)) == syll):
                add(alt, name)
    for phones in bases:
        sm = _smoothed(phones)
        if sm:
            add(sm, "smoothing")
            # A non-rhotic singer smooths too (fire -> F AY1, as CMUdict's
            # own fire / hour readings already go): the same two rules the
            # rhotic route composes for cure-force and force.
            add(_non_rhotic(sm), "smoothing non-rhotic")
    return out, rules


def _smoothed(phones):
    """-> the one-syllable PRICE/MOUTH + R reading of a word that ends on a
    stressed AY or AW, an unstressed ER and only consonants after it (tire
    T AY1 ER0 -> T AY1 R, tired -> T AY1 R D, flower -> F L AW1 R), or None.
    A vowel after the ER (fiery, towering) leaves it alone: the smoothed
    syllable has to be the word's last."""
    for i in range(len(phones) - 1):
        if (_base(phones[i]) in ("AY", "AW") and phones[i][-1] in "12"
                and phones[i + 1] == "ER0"
                and not any(_is_vowel(p) for p in phones[i + 2:])):
            return list(phones[:i + 1]) + ["R"] + list(phones[i + 2:])
    return None


#: One derivation per process: CMUdict and SPELLING_ALIASES are the same for
#: every `Lexicon`, so the rules run once and each instance copies the result.
#: Keyed by the dictionary file and the rule version.
_DERIVED_ACCENT_ENTRIES = {}


def _derived_accent_entries(entries):
    """-> ({word: readings} for every word the accent rules change,
    {(word, phones tuple): rule} for every reading a rule wrote). Shared by
    every `Lexicon` in the process and never mutated."""
    key = (CMUDICT_PATH, ACCENT_RULES, tuple(sorted(SPELLING_ALIASES.items())))
    if key not in _DERIVED_ACCENT_ENTRIES:
        out, by_reading = {}, {}
        for word, prons in entries.items():
            new, rules = derive_accent_readings(word, prons)
            if new != prons:
                out[word] = new
            for phones, rule in rules.items():
                by_reading[(word, phones)] = rule
        _DERIVED_ACCENT_ENTRIES[key] = (out, by_reading)
    return _DERIVED_ACCENT_ENTRIES[key]


#: The accent rules that write ALTERNATE readings, as `reading_rules` names
#: them. The NEAR/SQUARE/CURE respellings apply in every reading and are not
#: an accent choice.
ACCENT_CHOICES = frozenset(("non-rhotic", "cure-force", "force", "lot", "toe",
                            "pane", "meat", "dew", "raising"))


def _reading_accent(lex, word, phones):
    rule = lex.reading_rules.get((word, tuple(phones))) or ""
    return {t for t in rule.replace("+", " ").split() if t in ACCENT_CHOICES}


_RULES_BY_WORD = {}


def _rules_bearing(lex, word):
    """-> the accent rules some reading of `word` carries, from the
    lexicon's whole `reading_rules` -- not from `entries`, which a pinned
    occurrence (`pronunciation.for_token`) narrows to the one chosen
    reading, hiding the alternatives it was chosen from."""
    rules = lex.reading_rules
    index = _RULES_BY_WORD.get(id(rules))
    if index is None or index[0] is not rules:
        by_word = {}
        for (w, _), rule in rules.items():
            by_word.setdefault(w, set()).update(
                t for t in rule.replace("+", " ").split() if t in ACCENT_CHOICES)
        index = _RULES_BY_WORD[id(rules)] = (rules, by_word)
    return index[1].get(word, set())


def accents_agree(readings):
    """True when the (lex, word, phones) readings could come from one
    speaker: no accent rule is used by one reading and refused by another.
    A rule bears on a word when some reading of the word carries it, so a
    word the rule never touches (`spa`, `tow`) agrees with either answer.
    Pairing each word's readings independently would let a collision escape
    through one rhotic and one non-rhotic reading that no singer produces
    together (car/far)."""
    seen = {}
    for lex, word, phones in readings:
        if lex is None or phones is None or not getattr(lex, "reading_rules", None):
            continue
        word = fold_apostrophes(str(word)).lower().strip("'\".,;:!?()[]")
        has = _reading_accent(lex, word, phones)
        for rule in _rules_bearing(lex, word):
            if seen.setdefault(rule, rule in has) != (rule in has):
                return False
    return True


def _last_rime(phones):
    """-> (stress digit, the last vowel without its mark, the sounds after
    it) of one reading, or None when it has no vowel."""
    idx = [i for i, ph in enumerate(phones) if ph[-1] in "012"]
    if not idx:
        return None
    i = idx[-1]
    return phones[i][-1], phones[i][:-1], tuple(phones[i + 1:])


def _join_keeps_end(last_piece, joined):
    """-> whether reading a hyphenated word whole keeps every line-end sound
    its last piece had (the coordinator's review of #913, 2026-11-23).

    `sea-men` read piece by piece ends M EH1 N; the dictionary's `seamen`
    ends M AH0 N, so joining took away the rhyme with `again`. A reading of
    the last piece whose last syllable is stressed (1 or 2) must keep that
    vowel and what follows it in some reading of the joined word; the stress
    mark itself may change (`new-born` B AO1 R N, `newborn` B AO0 R N)."""
    kept = {r[1:] for r in map(_last_rime, joined) if r}
    return all(r[1:] in kept for r in map(_last_rime, last_piece)
               if r and r[0] in "12")


class Lexicon:
    # Reached through the lexicon, so `quality/relations.py` checks one
    # speaker's readings without importing this module (P10).
    accents_agree = staticmethod(accents_agree)

    def __init__(self, fallback=None, strip_parens=True, pronunciations=None,
                 reader_scheme=None):
        """`fallback` is a DECLARED coordinate, `None` by default -- omitting
        it reproduces every transcription this class has ever returned,
        unchanged. Passing `"high"` or `"low"` (the same vocabulary
        `quality.g2p.Fallback.min_confidence` uses) builds one and consults
        it for a word the dictionary and this class's own suffix/elision
        heuristics both still refuse.

        THIS DOES NOT CLOSE KNOWN GAP 1. `Fallback` reads morphology
        (`viewest`, `savour`), elision (`o'er`, `groun'`) and compounds --
        every layer that is dictionary-derived. A genuine coinage
        (`hypotenuse`, `shiesty`) has no stem or elision pattern to derive
        from and still refuses at `min_confidence="high"`; only
        `min_confidence="low"` reaches the letter-to-sound layer, which
        `quality/test_g2p.py`'s `test_letter_layer_costs_more_than_it_buys`
        measures as net harmful and which this wiring does not change the
        default away from. `lex.g2p_fallback`,
        when set, is the `Fallback` instance itself, so a caller can read
        `.counts` afterward and see exactly how many words were read at
        which layer -- this class keeps no second, shadow tally.

        `strip_parens` -- see `line_tokens`, whose declaration this shares.
        `True` by default: `(...)` is read as a non-sung aside, same as
        every caller of this class before the coordinate existed. Every
        function in this file that reads a line's words through a `Lexicon`
        (`transcribe`, and everything `line_anchors`/`line_readability`/
        `word_syllable_map` do with one) consults `lex.strip_parens` rather
        than taking a parameter of its own, so this is the ONE place a
        caller declares which of the two traditions -- literary aside or
        voice attribution -- the text in front of it was written in.

        `reader_scheme` -- see `READER_SCHEMES`; None is this process's
        scheme (`v2` unless `--reader-scheme` declared otherwise). Read the
        same way as `strip_parens`: every function here that cuts a line
        through a lexicon cuts it under `lex.reader_scheme`, and declared
        readings are validated under it.
        """
        fetch_data(download=False)
        self.entries = {}          # word -> list of pronunciations (phone lists)
        self.freq_rank = {}
        self.strip_parens = strip_parens
        self.reader_scheme = resolve_reader_scheme(reader_scheme)
        self.g2p_fallback = None
        if fallback is not None:
            from quality.g2p import Fallback
            # `self.entries`/`self.freq_rank` are populated below, AFTER this
            # call -- but the shim holds the SAME dict objects, so it sees
            # every entry once the loops below finish. Order relative to
            # those loops does not matter; identity of the dict objects is
            # what makes this work.
            self.g2p_fallback = Fallback(
                _DictionaryOnlyLexicon(self.entries, self.freq_rank),
                min_confidence=fallback)
        with open(CMUDICT_PATH, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.split("#")[0].strip()
                if not line:
                    continue
                parts = line.split()
                word = re.sub(r"\(\d+\)$", "", parts[0]).lower()
                phones = parts[1:]
                self.entries.setdefault(word, []).append(phones)
        # SPELLING ALIASES (owner, 2026-10-01: "add mic"). A word CMUdict
        # files under another spelling gains that headword's own readings,
        # APPENDED, so its existing first reading -- and every number read
        # off it -- stays put. No phone is written by hand: the readings are
        # the dictionary's, copied from the headword named. An alias must
        # already be a CMUdict word: a NEW key would join the end of the
        # word list and move every draw taken from it (`chance_rate.py`).
        for alias, headword in SPELLING_ALIASES.items():
            have = self.entries[alias]
            for phones in self.entries.get(headword, ()):
                if phones not in have:
                    have.append(list(phones))
        # ACCENT READINGS (`derive_accent_readings`) under every scheme but
        # v1, which replays pre-batch runs byte for byte. Each word's list is
        # rewritten IN PLACE (the g2p shim above holds this dict), no key is
        # added, and CMUdict's own readings stay reachable for a declared
        # `basis: dictionary` choice through `cmu_raw_entries`.
        self._derive_cmu_readings()
        _KNOWN_WORDS.update(self.entries.keys())
        # data/opensubtitles_en_50k.tsv: `# ...` provenance comments, then a
        # literal `word\tcount\trank` header, then data rows in descending-
        # frequency order -- rank 0 is the first data row, not the header.
        if os.path.exists(FREQ_PATH):
            with open(FREQ_PATH, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("#") or line.startswith("word\t"):
                        continue
                    w = line.split("\t", 1)[0].strip().lower()
                    if w:
                        self.freq_rank.setdefault(w, len(self.freq_rank))
        # THE 'PAST THE END' SENTINEL IS THE LIST'S OWN PROPERTY, DERIVED.
        # `quality/features.py` typed it as `MAX_RANK = 20000` -- the size of
        # `wordfreq20k.txt`, the list this project read until the source was
        # swapped. The swap left the constant behind, and a sentinel that is
        # no longer past the end is not a sentinel: with 49,999 entries
        # ranked to 49,998, an OOV word scored 20,000 came out COMMONER than
        # 29,998 real English words -- 60% of the list, `thistle` among them.
        # Doctrine 58 on its own axis: the number was a coordinate of the
        # RESOURCE, and the resource moved. Read from the list so it cannot
        # be left behind again (doctrine 1, doctrine 14 -- a control may not
        # be defined in terms of the quantity it controls, and this one is
        # now defined by the list it must sit past).
        self.freq_rank_oov = len(self.freq_rank)
        self.pronunciations = []
        if pronunciations is not None:
            from quality.pronunciation import validate_choices
            self.pronunciations = validate_choices(pronunciations, self)

    def for_line(self, text):
        if not getattr(self, "pronunciations", ()):
            return self
        from quality.pronunciation import for_line
        return for_line(self, text)

    def for_token(self, index):
        if not getattr(self, "pronunciations", ()):
            return self
        from quality.pronunciation import for_token
        return for_token(self, index)

    def _derive_cmu_readings(self):
        """Write the accent readings over `self.entries` (CMUdict as shipped)
        for every scheme but v1; `cmu_raw_entries` keeps the shipped readings."""
        self.reading_rules = {}
        changed = {}
        if self.reader_scheme != "v1":
            derived, self.reading_rules = _derived_accent_entries(self.entries)
            for word, new in derived.items():
                prons = self.entries[word]
                changed[word] = list(prons)
                prons[:] = new          # phone lists are shared, read-only
        self.cmu_raw_entries = ChainMap(changed, self.entries)

    def _reread_accent_readings(self):
        """Rebuild `entries` from the shipped readings under this
        lexicon's scheme (a copy made by `with_reader_scheme`)."""
        self.entries = {w: list(p) for w, p in self.cmu_raw_entries.items()}
        self._derive_cmu_readings()

    def with_reader_scheme(self, scheme):
        """-> this lexicon read under `scheme`, its declared readings validated
        again under that scheme's token positions (raises ValueError when one
        does not bind there; `quality.pronunciation.rebind_occurrences` moves
        a declaration between schemes)."""
        scheme = resolve_reader_scheme(scheme)
        if scheme == self.reader_scheme:
            return self
        out = copy.copy(self)
        out.reader_scheme = scheme
        if (scheme == "v1") != (self.reader_scheme == "v1"):
            # v1 replays CMUdict as shipped; every other scheme reads the
            # accent readings, so crossing that line re-reads the dictionary.
            out._reread_accent_readings()
        if getattr(self, "pronunciations", ()):
            from quality.pronunciation import validate_choices
            out.pronunciations = validate_choices(self.pronunciations, out)
        return out

    def word_pieces(self, word):
        choice = getattr(self, '_pronunciation_choice', None)
        # A numeral token is never read piecewise: `Catch-22` must not read as
        # `Catch` (M1). It stays whole, and whole it is refused unless declared.
        # Scheme v1 keeps the pre-batch split.
        if (choice and choice['word'] == word) or (
                has_numeral(word) and _scheme_of(self) == "v2"):
            return [word]
        pieces = re.split(r"[-\u2011]", word)
        # A HYPHENATED WORD THE DICTIONARY HAS WHOLE IS READ WHOLE (bug-hunt
        # finding 12, 2026-11-21): `re-write` and `to-day` read their pieces
        # in citation form (R EY1, T UW1) where `rewrite` and `today` reduce
        # the prefix. The joined spelling wins only when every reading of it
        # has as many syllables as the pieces have together, so `co-op` (two
        # syllables) is never read as `coop` (one), and a one-letter piece
        # never joins: the dialect `a-` of `a-rid`, `a-blest` is not `arid`
        # or `ablest` (measured on corpus/ before this guard: 4,421 tokens
        # joined, 939 types,
        # and those two were the wrong joins in the top of the list). Scheme
        # v1 keeps the pre-batch split.
        if (len(pieces) > 1 and all(len(x.strip("'")) > 1 for x in pieces)
                and _scheme_of(self) == "v2"):
            joined = self.entries.get("".join(pieces).lower().strip("'"))
            if joined:
                counts = []
                for piece in pieces:
                    prons = self.entries.get(piece.lower().strip("'"))
                    if not prons:
                        counts = None
                        break
                    counts.append({sum(1 for ph in p if ph[-1] in "012")
                                   for p in prons})
                if counts and all(len(c) == 1 for c in counts):
                    total = sum(next(iter(c)) for c in counts)
                    if (all(sum(1 for ph in p if ph[-1] in "012") == total
                            for p in joined)
                            and _join_keeps_end(
                                self.entries[pieces[-1].lower().strip("'")],
                                joined)):
                        return ["".join(pieces)]
        return pieces


    def sung_stressed_at_line_end(self, word):
        """-> `sung_stressed_at_line_end(self, word)`, asked of the reader, so
        a module that imports nothing from this one (`quality.relations`)
        can ask the stream's own lexicon."""
        return sung_stressed_at_line_end(self, word)

    def pronunciation_variants(self, word):
        """Keep explicit -in' elision separate from a bare-name homograph.

        Bare spellings retain both readings where the dictionary and the
        existing -ing reduction disagree, so a grader can try each: under
        CLAUDE.md standing rule 5 a check passes when any one holds it.
        """
        raw = fold_apostrophes(word).lower().strip('"“”.,;:!?()[]')
        choice = getattr(self, "_pronunciation_choice", None)
        if choice and fold_apostrophes(choice["word"]).lower() == raw:
            return [list(choice["phones"])]
        # The dictionary is looked up under the reader's entry normalisation
        # for a bare word (`normalise_word`: NFC, U+2010/U+2011 folded, U+00AD
        # removed), as `transcribe_word` and every `reader_line` token are, so
        # `re\u00adad` has the readings `read` has. A declared reading is
        # matched on the spelling it names (above), unchanged. Scheme v1
        # looks the bare word up exactly as before the batch.
        if _scheme_of(self) == "v2":
            raw = fold_apostrophes(normalise_word(word)).lower().strip('"“”.,;:!?()[]')
        key = raw.strip("'")
        # A WORD SPELLED WITH AN APOSTROPHE AT ITS EDGE KEEPS ITS OWN ENTRY
        # (scheme v2, 2026-11-23; `quality/test_reader_quotes.py`,
        # `AWordSpelledWithAnEdgeApostropheKeepsItsOwnEntry`). Only the
        # letters without the mark were looked up, so `'cause` (K AH0 Z) was
        # heard only as `cause` and could not rhyme the way it is sung, and a
        # marked word whose letters are no dictionary word went to the
        # guesser. Its own entry now comes first; the bare spelling's
        # readings it lacks follow, so no pair that held stops holding
        # (owner rule 5). Scheme v1 is frozen and reads the bare spelling.
        # NOT A POSSESSIVE `s'` WITH A WORD UNDER IT (the coordinator's review
        # of #913, 2026-11-23): the dictionary's own entries for those words
        # are often machine guesses (`sons'` S AA1 N Z), so `sons'` rhymed
        # with `cons`; a word ending in `s'` whose bare letters are a word
        # reads the bare word, as before. A word marked at both edges tries
        # the spelling with its front mark, then the one with its end mark.
        # AN `-in'` SPELLING with a reduced `-ing` reading answers that
        # reduced reading first, as it always did, then the readings of its
        # own entry the reduced list lacks: five own entries (`goin'`
        # G OW1 AH0 N) are not the plain elision, and the first reading is
        # the one a line is heard by.
        own = []
        if key != raw and _scheme_of(self) == "v2":
            for spelling in dict.fromkeys((raw, raw.rstrip("'"),
                                           raw.lstrip("'"))):
                if spelling == key or spelling not in self.entries:
                    continue
                if spelling.endswith("s'") and key in self.entries:
                    continue
                own = [list(p) for p in self.entries[spelling]]
                break
        prons = [list(p) for p in self.entries.get(key, ())]
        reduced = []
        if key.endswith("in"):
            for phones in self.entries.get(key + "g", ()):
                if len(phones) >= 2 and phones[-2:] == ["IH0", "NG"]:
                    reduced.append(list(phones[:-1]) + ["N"])
        if reduced and raw.endswith("in'"):
            return reduced + [p for p in own if p not in reduced]
        for phones in reduced:
            if phones not in prons:
                prons.append(phones)
        out = own + [p for p in prons if p not in own]
        if not out:
            # Nothing under the spelling as written: a marked letter is read
            # through its plain spelling, where the marks allow (above
            # `normalise_word`). Scheme v1 answers nothing, as before.
            return Lexicon.marked_letter_readings(self, word)
        return out

    def marked_letter_readings(self, word):
        """-> the readings the marked-letter fold gives `word` (scheme v2): its
        plain spelling's entry, narrowed by the marks, or [] when the word
        carries no mark, the marks leave nothing, or the scheme is v1."""
        if _scheme_of(self) != "v2":
            return []
        key = fold_apostrophes(normalise_word(word)).lower()
        split = _mark_split(key.strip('"“”.,;:!?()[]').strip("'"))
        if split is None or not split[1]:
            return []
        plain, marks = split
        for suffix in ("'s", "s"):
            at = len(plain) - len(suffix) - 1
            if plain.endswith(suffix) and at >= 0 and any(i == at for i, _ in marks):
                return [p + plural_s_tail(p)
                        for p in _marked_stem_readings(self.entries, plain[:at + 1], marks)]
        return _marked_stem_readings(self.entries, plain, marks)

    def dictionary_readings(self, word):
        """-> the readings a `basis: dictionary` choice may name for `word`:
        this lexicon's own (accent readings included), then any CMUdict
        reading the respelling rewrote, so a choice saved before the accent
        readings still validates (`quality.pronunciation.dictionary_readings`)."""
        key = fold_apostrophes(word).lower()
        out = [list(p) for p in self.entries.get(key, [])]
        for p in self.cmu_raw_entries.get(key, ()):
            if list(p) not in out:
                out.append(list(p))
        return out or Lexicon.marked_letter_readings(self, word)

    def reading_source(self, word, phones):
        """-> 'cmudict' for one of CMUdict's own readings, 'rule:<name>' for a
        reading `derive_accent_readings` wrote, None otherwise. A derived
        reading is never credited to the dictionary."""
        key, phones = fold_apostrophes(word).lower(), tuple(phones)
        rule = self.reading_rules.get((key, phones))
        if rule:
            return f"rule:{rule}"
        if any(tuple(p) == phones for p in self.cmu_raw_entries.get(key, ())):
            return "cmudict"
        if list(phones) in Lexicon.marked_letter_readings(self, word):
            return f"rule:{MARKED_LETTER_RULE}"
        return None

    def transcribe_word(self, word):
        """Return (phones, oov_flag). Naive fallback for out-of-vocabulary."""
        # Reader-entry normalisation for a bare word, so a direct caller and a
        # `reader_line` token agree; the identity on every pre-batch token.
        # Scheme v1 reads a bare word exactly as before the batch.
        v2 = _scheme_of(self) == "v2"
        if v2:
            word = normalise_word(word)
        w = fold_apostrophes(word).lower().strip("'\"“”‘’.,;:!?()[]")
        if not w:
            return [], False
        variants = Lexicon.pronunciation_variants(self, word)
        if variants:
            return list(variants[0]), False
        # THE NUMERAL GUARD (M1). A token carrying a digit or any other
        # General_Category N character has no reading here unless a declared
        # reading named it (answered just above): no number expansion, and no
        # suffix, elision or g2p layer may read `4ever` as `ever` + a guess.
        if v2 and has_numeral(w):
            return [], True
        # OOV fallback: strip trailing s / 's and re-attach the suffix with
        # its VOICING, which is fixed by the base's last phone (see
        # PLURAL_S_SIBILANT / PLURAL_S_VOICELESS). This used to append a
        # hard-coded ["Z"], which produced phone sequences English does not
        # have -- `wights` came out W AY1 T Z, and /tz/ is not an English
        # coda. Found by cell BA from the comparator end: `wights`/`knights`
        # was the best-attested non-identical coda pair in the sonnets'
        # mandated positions and looked like evidence for licensing S~Z in the
        # band, when it was this line. That is doctrine 79's triage error
        # arriving at the comparator from the ingestion layer, and the fix
        # belongs here.
        for suffix in ("'s", "s"):
            if w.endswith(suffix) and w[: -len(suffix)] in self.entries:
                base = list(self.entries[w[: -len(suffix)]][0])
                return base + plural_s_tail(base), False
        # elision: crown'd -> crowned
        if w.endswith("'d"):
            for cand in (w[:-2] + "ed", w[:-2] + "d"):
                if cand in self.entries:
                    return list(self.entries[cand][0]), False
        # g-dropping: feelin' -> feeling, with NG realized as N
        if w.endswith("in") and (w + "g") in self.entries:
            p = list(self.entries[w + "g"][0])
            if p and p[-1] == "NG":
                p[-1] = "N"
            return p, False
        if self.g2p_fallback is not None:
            # `word`, not `w`: this method's own `.strip()` above removes a
            # BOUNDARY apostrophe (needed so dictionary lookups aren't keyed
            # on punctuation), but that is exactly the character
            # `Fallback._final_apostrophe` reads to find `groun'`/`thro'` --
            # `read()` does its own normalization, and its strip set omits
            # apostrophes for that reason. Passing the already-stripped `w`
            # here would silently disable that layer.
            r = self.g2p_fallback.read(word)
            if r is not None:
                return list(r.phones), False
        return [], True

    def transcribe(self, text, phrase_final=True):
        """Text -> (phones, words, oov_words). Multiword safe.
        Reads `self.strip_parens` (see `Lexicon.__init__`) to decide whether
        `(...)` is a non-sung aside (stripped, the default) or real words in
        a second voice (kept). Demotes function-word stress so the anchor
        reaches the content word (mosaic rhyme: "spit in it")."""
        self = self.for_line(text)
        if _scheme_of(self) == "v2":
            return self.transcribe_tokens(
                line_tokens(text, self.strip_parens, "v2"), phrase_final)
        # Scheme v1: the pre-batch cut, verbatim.
        # `line_tokens`'s reading, spaced enclitics joined (2026-09-26): the
        # token INDEX here keys `for_token`, so the two must cut alike.
        text = join_spaced_enclitics(text)
        if self.strip_parens:
            text = re.sub(r"\([^)]*\)", " ", text)
        phones, oov = [], []
        # ONE REPERTOIRE, NOT TWO. This was its own `[A-Za-z'’\-]+` until
        # 2026-08-21 and it has to move with `line_tokens` in the same edit:
        # widening one and not the other makes them DISAGREE ABOUT WHAT A WORD
        # IS, which is worse than both being wrong together. Measured while it
        # was half-fixed: `line_tokens` said `tân` was one word, this said it
        # was `t` and `n`, and `line_anchors` glued the two LETTER-NAME
        # syllables (T-IY, EH-N) onto the one word and reported the Welsh line
        # READABLE, anchored on a spelling-out of its own rhyme word.
        words = [t for t in _TOKEN_RUN.findall(text) if LATIN_SCRIPT.search(t)]
        for index, w in enumerate(words):
            reader = self.for_token(index)
            for piece in (reader.word_pieces(w) if hasattr(reader, "word_pieces") else re.split(r"[-\u2011]", w)):
                if not piece:
                    continue
                p, is_oov = reader.transcribe_word(piece)
                if is_oov:
                    oov.append(piece)
                lw = piece.lower()
                is_final = phrase_final and (index == len(words) - 1)
                if weak_token(reader, lw, phrase_final=is_final):
                    p = [re.sub(r"[12]$", "0", ph) for ph in p]
                phones.extend(p)
        return phones, words, oov

    def transcribe_tokens(self, words, phrase_final=True, start=0):
        """`transcribe` over tokens already cut -> (phones, words, oov).

        `words` are `line_tokens` texts of the line this lexicon is scoped to
        (`for_line`); `start` is the index of `words[0]` in that line, so a
        caller reading a slice (`line_anchors`' prefix, its end word) keys
        `for_token` on the line's own positions instead of re-cutting joined
        text -- which was not idempotent (`we go (oh) 's the night`
        re-cut as `go's`). A numeral token reads whole, through its declared
        reading or not at all (`word_pieces`, `transcribe_word`).
        """
        words = list(words)
        phones, oov = [], []
        for index, w in enumerate(words):
            reader = self.for_token(start + index)
            for piece in (reader.word_pieces(w) if hasattr(reader, "word_pieces") else re.split(r"[-\u2011]", w)):
                if not piece:
                    continue
                p, is_oov = reader.transcribe_word(piece)
                if is_oov:
                    oov.append(piece)
                lw = piece.lower()
                is_final = phrase_final and (index == len(words) - 1)
                if weak_token(reader, lw, phrase_final=is_final):
                    p = [re.sub(r"[12]$", "0", ph) for ph in p]
                phones.extend(p)
        return phones, words, oov


# ---------------------------------------------------------------------------
# Syllabification + anchoring  (segmentation, anchor alpha)
# ---------------------------------------------------------------------------

def split_phone(ph):
    m = re.match(r"([A-Z]+)(\d)?$", ph)
    return (m.group(1), int(m.group(2)) if m.group(2) else None)


def syllabify(phones):
    """List of syllables: dicts with onset, nucleus, stress, coda."""
    # locate nuclei
    nuclei = [i for i, ph in enumerate(phones) if split_phone(ph)[0] in VOWELS]
    if not nuclei:
        return []
    sylls = []
    prev_end = 0
    for k, ni in enumerate(nuclei):
        base, stress = split_phone(phones[ni])
        sylls.append({"onset": [], "nucleus": base, "stress": stress or 0,
                      "coda": []})
    # distribute consonants
    # consonants before first nucleus -> onset of first syllable
    sylls[0]["onset"] = [split_phone(p)[0] for p in phones[:nuclei[0]]]
    for k in range(len(nuclei)):
        start = nuclei[k] + 1
        end = nuclei[k + 1] if k + 1 < len(nuclei) else len(phones)
        cluster = [split_phone(p)[0] for p in phones[start:end]]
        if k + 1 == len(nuclei):
            sylls[k]["coda"] = cluster
        else:
            # maximize legal onset of NEXT syllable
            cut = len(cluster)  # default all to coda
            for j in range(len(cluster)):
                cand = tuple(cluster[j:])
                if len(cand) == 1 or cand in LEGAL_ONSETS:
                    cut = j
                    break
            sylls[k]["coda"] = cluster[:cut]
            sylls[k + 1]["onset"] = cluster[cut:]
    return sylls


def anchor(sylls, mode="last_stressed"):
    """Anchor slice: from the LATEST stressed syllable (primary or
    secondary) to end — rap anchors on late secondaries (applesauce).
    Falls back to last syllable."""
    if not sylls:
        return []
    idx = None
    for i in range(len(sylls) - 1, -1, -1):
        if sylls[i]["stress"] in (1, 2):
            idx = i
            break
    if idx is None:
        idx = len(sylls) - 1
    return sylls[idx:]


# ---------------------------------------------------------------------------
# Readability — the recorded refusal
#
# An unreadable word must produce a RECORDED REFUSAL, never a missing relation.
# The whole doctrine of this project is that unknown never produces an answer;
# on this path it was producing SILENCE, which is worse, because silence is
# indistinguishable from a measurement.
# ---------------------------------------------------------------------------

#: The relation `score()` already returns when either side has no anchor. It is
#: a REFUSAL, not a verdict: nothing was compared. Consumers must never fold it
#: into a "does not rhyme" count -- doing so attributes to the poet a failure
#: that belongs to the dictionary.
NO_ANCHOR = "NO_ANCHOR"


def is_apparatus_line(line):
    """True if `line` is apparatus (a section marker, source note, or

    comment) rather than sung text. Matches the convention already used
    throughout `quality/` (readability.py's `read_lines`, grid.py's
    `read_marked_songs`, fin_rhyme_rate.py, audit_register.py, etc.): a
    `[Section]` header, a `---` source note, or a `#` comment -- the last
    of which is the place a stage direction belongs, since unlike a bare
    `(...)` parenthetical it is unambiguously apparatus and never scored.

    `---`, WITH NO TRAILING SPACE, AND THAT IS THE WHOLE OF THE 2026-08-13
    CONVERGENCE. Two readers were still spelling this rule themselves after
    the 2026-08-12 centralization and both spelled it wrong, in opposite
    ways, and both now CALL this function:

      `quality/readability.py`'s `read_lines` tested `--- ` with a trailing
      space. A four-hyphen epigraph is not `--- `, so four Wordsworth
      epigraphs in `corpus/song/eng_british_felicia_hemans.txt` were verse to
      that one reader and apparatus to every other. `lines_countable`
      151,898 -> 151,894 -- which is the figure `quality/
      RESULTS_HYPHEN_REFUSAL.md` and `token_pieces` below had recorded all
      along, so the fix closed a self-contradicting record rather than moving
      an agreed number.

      `quality/grid.py`'s `read_marked_songs` never stripped before its test
      and routed `[` through `^\\[([^\\]]*)\\]`, so a bracket with NO CLOSING
      `]` matched nothing, opened no block, and was scored as a LYRIC: 133
      lines in 19 files across 130 blocks, 14 of which had a stage direction
      (`[Exeunt.`, `[Drinks.`, `[Music:`) as their entire content.

    STILL OUTSTANDING, and it is a different lot's to close: five more
    `startswith("--- ")` sites survive (`quality/negative_control.py`,
    `cym_rhyme_rate.py` x2, `test_cym.py`, `test_phonology.py`), all on the
    Welsh/negative-control path. They are not measured here because this cell
    does not own them; `grep -rn 'startswith("--- ")'` is the whole list.
    """
    s = line.strip()
    return (s.startswith("[") or s.startswith("---") or s.startswith("#")
            or bool(_CAPTION_TAIL.search(s)))


#: (M-47, 2026-08-28) THE TAIL OF A PROJECT GUTENBERG ILLUSTRATION CAPTION
#: whose opening `[Illustration: ...` was lost at staging. MEASURED over the
#: whole corpus: exactly 6 lines in 3 Welsh files match, every one a caption
#: fragment quoting the song's own couplet and ending in the image FILENAME —
#: `Un yn dwyn serchiadau 'nghalon.": alun105.jpg]` — whose tokens (`alun`,
#: `jpg`) then read as sung Welsh, `jpg` as an END WORD. No song prints
#: `.jpg]`. Only the measured extension is declared (doctrine 58): widen it
#: when a staged file measures another.
_CAPTION_TAIL = re.compile(r'\.jpg\]$')


# ---------------------------------------------------------------------------
# THE BRACKET-APPARATUS DECLARATIONS (M-47 / M-27, 2026-08-28)
#
# Two defects, one mechanism. M-47: `is_apparatus_line` drops a `[`-opening
# row and KEEPS its continuation, so a wrapped Gutenberg note leaks its tail
# into the sung stream (`1818.]` as the first kept line of Shelley). M-27: a
# bracketed token inside a sung line is a WORD to a letters-only tokeniser,
# and 68 of the 93 sized markers were the line's END WORD — Byron rhyming on
# footnote letters `a b c d`.
#
# THE DISCRIMINATOR IS DECLARED, NEVER GUESSED. M-27 tested the obvious
# positional rule and refuted it (`craving[me]` is an anchor glued to its
# word; `to[o]` is an editor's supplied letter in the same position), so the
# classes below are declared per CONTENT where the content is a printing
# convention, and per FILE (or file+content) where it is a staging fact.
# A file with no declaration reads exactly as before, and `audit_corpus`'s
# check L names what leaks there — the claim M-27's close says was owed.
#
# THE CLASSES, each with its measured population:
#   * `_BRACKET_DIACRITIC` — PG markup for a diacritic ASCII cannot print:
#     `[=e]` is e-macron, `[:y]` is y-diaeresis. Content-declared,
#     corpus-wide (38 spans, all Barnes, whose own header warns that
#     flattening the diacritic breaks letter-counted measures — so the span
#     becomes the REAL diacritic letter, `dr[=e]ve` -> `drēve`, one token).
#   * `BRACKET_LIGATURES` — the `œ` ligature set as `[oe]`: `Ph[oe]bus`.
#     Content-declared, corpus-wide (13 spans). Expands to the two letters.
#   * `BRACKET_SUPPLIED` — an editor supplying what the copy lacks:
#     `BARNE[S].`, `M[ontgomer]y`, `That['s]`, Shelley's `[Harriet]`.
#     Declared per (file, exact content); the span becomes its contents.
#   * `BRACKET_ANCHOR_FILES` — every OTHER bracketed span in a declared
#     file is a footnote anchor or editorial tag (`see,[a]`, `[FN#1]`,
#     `[_sic_]`, `[ASIDE]`) and is DROPPED with its brackets.
#
# A BRACKETED SPAN IS NOT A BRACKETED STANZA. Watts prints whole OPTIONAL
# HYMN STANZAS in brackets — sung text — and Drake and Carroll wrap real
# verse the same way; those are the OPPOSITE defect (verse read as
# apparatus) and are deliberately NOT declared here: they are the THIRD
# convention, `MISSING.md` M-152, declared below (`BRACKETED_VERSE_FILES`
# / `BRACKET_BLOCK_ROWS` / `BRACKET_LINE_EDITS`) and closed 2026-08-28.
# ---------------------------------------------------------------------------

_BRACKET_SPAN = re.compile(r"\[([^\[\]]+)\]")
_BRACKET_DIACRITIC = re.compile(r"^([=:])([A-Za-zÀ-ɏḀ-ỿ])$")
_DIACRITIC_COMBINER = {"=": "̄", ":": "̈"}   # macron, diaeresis

BRACKET_LIGATURES = frozenset({"oe"})

#: file -> the exact bracketed contents an EDITOR SUPPLIED (kept, unbracketed).
BRACKET_SUPPLIED = {
    "eng_british_richard_lovelace.txt": ("S", "o", "un", "s", "NNE",
                                         "OVELACE."),
    "eng_celtic_robert_burns.txt": ("ontgomer", "undas"),
    "eng_british_john_dowland.txt": ("e", "s"),
    "eng_british_john_wilbye.txt": ("s", "be"),
    "eng_british_thomas_campion.txt": ("d",),
    "eng_british_robert_herrick.txt": ("'s", "'d", "t"),
    "eng_british_percy_bysshe_shelley.txt": ("Harriet", "Percy"),
    "msa_skeat_pantun.txt": ("mulut", "kampong", "Si Anu"),
}

#: files whose remaining bracketed spans are footnote anchors / editorial
#: tags, dropped whole. Numeric spans (`[10]`, `[1816]`) were measured
#: harmless — a letters-only tokeniser reads nothing in them — so a file
#: carrying only those needs no row here.
BRACKET_ANCHOR_FILES = frozenset({
    "eng_british_lord_byron.txt",
    "eng_hall_william_barnes.txt",
    "eng_british_robert_herrick.txt",
    "eng_british_richard_lovelace.txt",
    "eng_british_percy_bysshe_shelley.txt",
    "eng_celtic_robert_burns.txt",
    "eng_american_maria_gowen_brooks.txt",
    "eng_british_orlando_gibbons.txt",
    "eng_celtic_thomas_moore.txt",
    "eng_american_joseph_rodman_drake.txt",
    "eng_british_thomas_campion.txt",
    "eng_british_john_dowland.txt",
    "eng_british_felicia_hemans.txt",
    "msa_skeat_pantun.txt",
})


def normalise_bracket_spans(line, name=""):
    """Resolve every `[...]` span in a sung line by its DECLARED class.

    `name` is the source file's path or basename; "" (a draft, a fixture, a
    caller with no file) reaches only the corpus-wide content classes, so a
    user's draft is never touched by another file's staging convention.
    An undeclared span is left byte-identical — the audit names it, this
    function never guesses (doctrine 20).
    """
    base = os.path.basename(name) if name else ""

    def _one(m):
        c = m.group(1)
        dm = _BRACKET_DIACRITIC.match(c)
        if dm:
            return unicodedata.normalize(
                "NFC", dm.group(2) + _DIACRITIC_COMBINER[dm.group(1)])
        if c in BRACKET_LIGATURES:
            return c
        if c in BRACKET_SUPPLIED.get(base, ()):
            return c
        if base in BRACKET_ANCHOR_FILES:
            return " "
        return m.group(0)

    return _BRACKET_SPAN.sub(_one, line)


#: files whose unclosed `[`-opening apparatus rows WRAP: the note runs on to
#: a later line carrying the `]`, and every line through the close is
#: apparatus. Declared per file because the same shape prints SUNG stanzas
#: elsewhere (Watts's bracketed optional hymn stanzas — M-152), so a global
#: rule would delete verse. Membership is by inspection of every unclosed
#: block in the file, not by the shape alone.
WRAPPED_APPARATUS_FOLLOW = frozenset({
    "eng_american_henry_wadsworth_longfellow.txt",
    "eng_american_john_greenleaf_whittier.txt",
    "eng_british_christina_rossetti.txt",
    "eng_british_edwin_arnold.txt",
    "eng_british_felicia_hemans.txt",
    "eng_british_jean_ingelow.txt",
    "eng_british_lord_byron.txt",
    "eng_british_percy_bysshe_shelley.txt",
    "eng_british_robert_herrick.txt",
    "eng_british_samuel_taylor_coleridge.txt",
    "eng_parlour_charles_carroll_sawyer.txt",
    "eng_parlour_henry_clay_work.txt",
    "fin_eino_leino.txt",
    "fin_paavo_cajander.txt",
    "fin_wahanen_laulukirja.txt",
    # NOT Durfey and NOT Gay, and the exclusions are the measured warning
    # for this whole table. `eng_hall_thomas_durfey.txt` carries unclosed
    # `[Music:` directions AND bracketed SUNG stanzas in the same file, so
    # the scan from a `[Music:` opener reached a bracketed stanza's own
    # `.]` and dropped thirteen lines of the song ("Let's sing of
    # Stage-Coaches...") before its row was struck. `eng_hall_john_gay.txt`
    # prints multi-line stage directions that NEVER close, so the scan ran
    # through real air text (`_Polly._ The Boy, thus...`) to a later
    # direction's `]`. A file declares this convention only when EVERY
    # unclosed block in it has been inspected and closes on apparatus
    # Both exclusions are DECLARED now instead of merely named:
    # M-152's bracketed-verse tables below carry Durfey's three block
    # kinds and Gay's follow-to-blank directions (closed 2026-08-28),
    # and the import check under them refuses a file that declares
    # both conventions. NOT the cym files either — their leak is the
    # orphan caption tail `_CAPTION_TAIL` owns, with no opener to follow.
})

#: How far a wrapped note may run to its close. MEASURED over every unclosed
#: block in the corpus: the histogram tops out at 17 lines and 0 blocks fail
#: to close, so 20 bounds every real block. A block with no `]` inside the
#: bound is treated as SELF-CONTAINED (only its opening row drops, exactly
#: as before this rule existed) — the bound is what stops a `[Exeunt.` that
#: never closes from swallowing the song after it.
WRAPPED_FOLLOW_MAX = 20


def wrapped_apparatus_drops(raw_lines, name):
    """-> set of 0-based indices: continuation lines of wrapped apparatus.

    Only the opening row's CONTINUATION is returned — the opening row is
    already apparatus by `is_apparatus_line`, and a file not declared in
    `WRAPPED_APPARATUS_FOLLOW` returns the empty set (today's behaviour,
    named by the audit rather than guessed at here).
    """
    base = os.path.basename(name) if name else ""
    if base not in WRAPPED_APPARATUS_FOLLOW:
        return set()
    drops = set()
    for i, l in enumerate(raw_lines):
        s = l.strip()
        if not (s.startswith("[") and s.count("[") > s.count("]")):
            continue
        for k in range(i + 1, min(i + 1 + WRAPPED_FOLLOW_MAX,
                                  len(raw_lines))):
            t = raw_lines[k].strip()
            # a `[VERSE n]` row INSIDE the note carries its own `]` and is
            # not the note's close — measured on Hemans, where 7 of 54
            # notes span a section marker and the first draft of this scan
            # stopped at it, leaving the note's tail leaking. An
            # intervening apparatus row needs no drop (its own rule drops
            # it), so it is simply not the close.
            if t.startswith("[") and t.count("[") >= t.count("]"):
                continue
            if t.count("]") > t.count("["):
                # THE CLOSE ROW'S `]` MUST OUTNUMBER ITS `[` — AMENDED
                # 2026-08-28 BY M-152's OWN MEASUREMENT, which swept the
                # kept stream for surviving orphan closes and found ONE:
                # Hemans's Chorley note carries a balanced footnote anchor
                # (`... monumental character,[399]`) three rows before its
                # real close, and the original `"]" in t` test stopped
                # there, leaking the note's last three lines as verse.
                # MEASURED over all fifteen declared files: this row is
                # the whole delta (drops 260 -> 263 on Hemans, every
                # other file byte-identical).
                #
                # Apparatus rows and blanks inside the span STAY OUT of the
                # drop set: a `[VERSE n]` marker interleaved into a note is
                # still the song's real section boundary to `grid`, and a
                # blank still grounds a stanza break — each is handled by
                # its own rule, and this one owns only the note's leaking
                # text.
                drops.update(k2 for k2 in range(i + 1, k + 1)
                             if raw_lines[k2].strip()
                             and not is_apparatus_line(raw_lines[k2]))
                break
    return drops


# ---------------------------------------------------------------------------
# THE BRACKETED-VERSE CONVENTION — KEEP THE BODY, STRIP THE BRACKETS
# (`MISSING.md` M-152, 2026-08-28)
#
# The THIRD declared bracket convention, beside the span classes (M-27) and
# the wrapped-note follow (M-47): a bracket that wraps SUNG TEXT. Watts
# prints whole optional hymn stanzas in brackets, Drake wraps a quatrain,
# Skeat's pantun edition brackets its own sung colophon, Durfey's `[Music:`
# cues enclose 9-38 sung lines, and Carroll's "[later editions continued"
# note opens a sung body. Under the two earlier rules the OPENING line was
# apparatus (`startswith("[")`) and the body leaked or the opener was lost —
# verse read as apparatus, the opposite defect from M-47's.
#
# EVERY BLOCK WAS READ BEFORE ITS FILE WAS DECLARED (the entry's own rule:
# the two rows M-47 struck are the measured price of declaring by shape
# alone). The census, per file: watts 14 blocks (all sung stanzas, one
# spanning two stanzas to its close at +8), drake 1, msa_skeat 1 (a sung
# colophon whose close sits 13 raw lines on, across a staged item
# boundary), gay 8 (stage directions that never close; two carry
# continuation lines of direction text), carroll 4 (two kinds), durfey 16
# (three kinds). Plus six ORPHAN lines in three files where the printed
# bracket has no folleable opener at all (`BRACKET_LINE_EDITS`).
#
# THE RULES ONLY EVER NAME WHAT WAS MEASURED. An unclosed opener in a
# declared file that matches no row reads exactly as before, and
# `audit_corpus` check L names it (doctrine 20).
# ---------------------------------------------------------------------------

#: file -> the file-wide reading of an UNCLOSED `[`-opening row.
#:   'verse_opener': the bracket wraps SUNG text and the opening row is the
#:       stanza's own first line — the `[` is stripped and the line KEPT;
#:       the block closes on a later verse row ending `]` (apparatus and
#:       blanks skipped, each handled by its own rule), whose close bracket
#:       is stripped.
#:   'direction_to_blank': the row opens a stage direction that never
#:       closes; its continuation lines, to the first blank or apparatus
#:       row, are direction text and DROP (Gay: measured, exactly three
#:       continuation lines across eight openers — the other six are
#:       followed directly by a blank).
BRACKETED_VERSE_FILES = {
    "eng_hymn_watts.txt": "verse_opener",
    "eng_american_joseph_rodman_drake.txt": "verse_opener",
    "msa_skeat_pantun.txt": "verse_opener",
    "eng_hall_john_gay.txt": "direction_to_blank",
}

#: per-block rows for files where two or more KINDS of bracketed block
#: share one file, keyed on the opener's own printed content — first row
#: to match wins, and an `exact` row is listed before the `prefix` row it
#: would otherwise shadow. Kinds:
#:   'wrapped_note'           — opener and every line through the close are
#:       apparatus (the opener already drops itself; the continuation
#:       drops here, close line included)
#:   'note_opener_verse_body' — the opener alone is apparatus; the body is
#:       SUNG, and the close row's trailing `]` is stripped
#:   'prefixed_verse_opener'  — the opener carries the first sung line
#:       after a `NAME: ` prefix; the prefix is stripped, the rest kept,
#:       the close as above (Durfey's one `[Music: The King is gone...`)
BRACKET_BLOCK_ROWS = {
    "eng_british_lewis_carroll.txt": (
        ("prefix", "[later editions continued", "note_opener_verse_body"),
        ("prefix", "[Sent to a friend", "wrapped_note"),
        ("prefix", "[Affectionately dedicated", "wrapped_note"),
    ),
    "eng_hall_thomas_durfey.txt": (
        ("exact", "[Music:", "note_opener_verse_body"),
        ("prefix", "[Music: ", "prefixed_verse_opener"),
        ("prefix", "[Sidenote:", "wrapped_note"),
    ),
}

#: (file, line) -> what to do with it. The ORPHAN brackets: a printed
#: bracket with no opener any scan could follow — declared per line
#: because there is nothing else to key on. A line is named by the first
#: twelve hex digits of the sha256 of the line as stripped, so this file
#: keeps no copy of it (item 5 of #1085, 2026-12-10) and the line is read
#: where it stands. "drop" drops the line (apparatus by content);
#: "unbracket" removes its bracket characters, keeping the sung words;
#: "cut" keeps what stands before its `[` (a gloss opening mid-line).
#: The population, adjudicated line by line in M-152's close: Emmett's
#: orphan `]` line is the tail of a wrapped note whose opener the staging
#: lost; Lovelace 1176 is a sung stanza's final line carrying the
#: printer's quoted-song-end mark; Lovelace 2779-80 is a mid-line-opening
#: wrapped editorial gloss over two lines; Freneau 677-8 is an authorial
#: parenthetical that is metrically part of the verse.
BRACKET_LINE_EDITS = {
    "eng_parlour_daniel_decatur_emmett.txt": {
        "ca009d8700e4": "drop",       # the tail of a wrapped note
    },
    "eng_british_richard_lovelace.txt": {
        "3e176d1cff6b": "unbracket",  # 1176, a stanza's final line
        "0f51ad85df5f": "cut",        # 2779, the gloss's opening line
        "56320df87a86": "drop",       # 2780, the gloss's close
    },
    "eng_american_philip_freneau.txt": {
        "f21a26f47a05": "unbracket",  # 677
        "24a6f7580dcc": "unbracket",  # 678
    },
}


def bracket_line_edit(stripped, op):
    """-> the replacement `BRACKET_LINE_EDITS` declares for a stripped
    line: "" for "drop", else the line with its brackets removed
    ("unbracket") or cut before its `[` ("cut")."""
    if op == "drop":
        return ""
    if op == "unbracket":
        return stripped.replace("[", "").replace("]", "")
    if op == "cut":
        return stripped[:stripped.index("[")].rstrip()
    raise ValueError(f"unknown BRACKET_LINE_EDITS operation: {op!r}")

#: How far a bracketed-verse block may run to its close. MEASURED over
#: every declared block: the histogram tops out at +38 raw lines (Durfey's
#: `[Music:` before "Fairings Pig, Pork, and a Clap"), so 40 bounds every
#: real block; a block with no close inside the bound keeps only its
#: opener edit. Deliberately its own constant: M-47's WRAPPED_FOLLOW_MAX
#: (20) bounds NOTES, whose measured maximum is 17, and widening that one
#: would loosen a different rule's own measurement (doctrine 58).
BRACKET_VERSE_FOLLOW_MAX = 40

# THE TWO FOLLOW CONVENTIONS ARE DISJOINT BY CONSTRUCTION — a file in both
# would have M-47's scan dropping lines M-152 declares as sung (the exact
# defect that struck Durfey's row from WRAPPED_APPARATUS_FOLLOW before
# M-152 existed), so the overlap is refused at import.
_M152_FILES = frozenset(BRACKETED_VERSE_FILES) | frozenset(BRACKET_BLOCK_ROWS)
if _M152_FILES & WRAPPED_APPARATUS_FOLLOW:
    raise AssertionError(
        "a file declares BOTH bracket-follow conventions: %r — M-47's scan "
        "would eat what M-152 declares as verse"
        % sorted(_M152_FILES & WRAPPED_APPARATUS_FOLLOW))


def _bracket_verse_close(raw_lines, i):
    """The close row of a bracketed-verse block opened at `i`: the first
    verse row within the bound whose text ends `]` unbalanced. Apparatus
    rows and blanks are skipped, never candidates — a `[VERSE n]` marker
    inside Watts's two-stanza bracketed passage is the song's real section
    boundary and is not the close (the same rule M-47's note scan holds).
    A balanced `[225]` page marker at a line end is not a close either:
    the close bracket must OUTNUMBER the opens on its own row."""
    for k in range(i + 1, min(i + 1 + BRACKET_VERSE_FOLLOW_MAX,
                              len(raw_lines))):
        t = raw_lines[k].strip()
        if not t or is_apparatus_line(t):
            continue
        if t.endswith("]") and t.count("]") > t.count("["):
            return k
    return None


def bracket_block_rule(name, stripped_line):
    """-> the declared M-152 rule for an unclosed `[`-opening row, or None.

    THE ONE MATCHER: `bracketed_verse_edits` below acts on it and
    `audit_corpus` check L asks it whether an unclosed block is covered,
    so the census and the reader cannot drift apart on which openers are
    declared (doctrine 1)."""
    base = os.path.basename(name) if name else ""
    s = stripped_line
    if not (s.startswith("[") and s.count("[") > s.count("]")):
        return None
    rule = BRACKETED_VERSE_FILES.get(base)
    if rule is not None:
        return rule
    for mk, pat, r in BRACKET_BLOCK_ROWS.get(base, ()):
        if (s == pat) if mk == "exact" else (s.startswith(pat) and s != pat):
            return r
    return None


def bracketed_verse_edits(raw_lines, name):
    """-> (drops, edits): the keep-the-body convention (M-152).

    `drops` is a set of 0-based indices (direction continuations, wrapped
    note bodies, orphan lines declared ""); `edits` maps 0-based index ->
    the line's REPLACEMENT text, already stripped — a declared verse
    opener with its `[` removed, a close row with its `]` removed, an
    orphan line with its bracket characters removed. Every reader applies
    the edit BEFORE its apparatus test, which is what turns a declared
    opener from apparatus into the sung line it prints.

    A file with no declaration returns `(set(), {})` and reads exactly as
    before; an unclosed opener matching no declared rule in a declared
    file is left alone and named by `audit_corpus` check L (doctrine 20).
    """
    base = os.path.basename(name) if name else ""
    drops, edits = set(), {}
    line_rows = BRACKET_LINE_EDITS.get(base)
    fkind = BRACKETED_VERSE_FILES.get(base)
    rows = BRACKET_BLOCK_ROWS.get(base, ())
    if not line_rows and not fkind and not rows:
        return drops, edits
    if line_rows:
        import hashlib
    for i, l in enumerate(raw_lines):
        s = l.strip()
        op = (line_rows.get(hashlib.sha256(s.encode("utf-8")).hexdigest()[:12])
              if line_rows else None)
        if op:
            r = bracket_line_edit(s, op)
            if r:
                edits[i] = r
            else:
                drops.add(i)
            continue
        rule = bracket_block_rule(base, s)
        if rule is None:
            continue
        if rule == "verse_opener":
            edits[i] = s[1:].strip()
            k = _bracket_verse_close(raw_lines, i)
            if k is not None:
                edits[k] = raw_lines[k].strip()[:-1].strip()
        elif rule == "direction_to_blank":
            for k in range(i + 1, len(raw_lines)):
                t = raw_lines[k].strip()
                if not t or is_apparatus_line(t):
                    break
                drops.add(k)
        elif rule == "wrapped_note":
            for k in range(i + 1, min(i + 1 + BRACKET_VERSE_FOLLOW_MAX,
                                      len(raw_lines))):
                t = raw_lines[k].strip()
                if t.startswith("[") and t.count("[") >= t.count("]"):
                    continue
                if not t or is_apparatus_line(t):
                    continue
                drops.add(k)
                if "]" in t:
                    break
        elif rule == "note_opener_verse_body":
            k = _bracket_verse_close(raw_lines, i)
            if k is not None:
                edits[k] = raw_lines[k].strip()[:-1].strip()
        elif rule == "prefixed_verse_opener":
            edits[i] = s.split(": ", 1)[1].strip()
            k = _bracket_verse_close(raw_lines, i)
            if k is not None:
                edits[k] = raw_lines[k].strip()[:-1].strip()
    return drops, edits


# ---------------------------------------------------------------------------
# THE PRINTED COORDINATES A LYRIC HANDS TO `relations.build_stream`
# (`MISSING.md` M-39, the half the stanza commit left open)
#
# `is_apparatus_line` above is a DROP rule, and for every verb but one that is
# what is wanted: apparatus is not sung, so it is not scored. The `relations`
# verb is the exception, and the asymmetry M-39 recorded is exactly this:
#
#   > The CLI grounds on BLANK LINES only -- `is_apparatus_line` has already
#   > dropped the `[VERSE n]` rows by the time `build_stream` is called, so a
#   > lyric that marks its sections and prints no blank line still refuses
#   > there. The panel reads both because its readers see the marks; the CLI
#   > does not.
#
# MEASURED 2026-08-22 on `corpus/song/eng_american_a_g_knight.txt` -- eight
# printed `[VERSE n]` / `[CHORUS]` marks, ONE blank line, and that one before
# the first stanza. The verb reported `Frames.stanza_source = 'blank_lines'`
# with ONE distinct stanza over 256 units, which is the collapse M-39 is
# about wearing the label of a source: the five `frame="stanza"` schemas ran
# and printed numbers over a frame the text had told nobody about, while the
# text's own eight boundaries sat in lines the reader had already deleted.
#
# TWO APPARATUS KINDS CARRY A COORDINATE AND ARE THEREFORE KEPT, with a
# DECLARED STATUS instead of a deletion:
#
#   * the `[MARK]` row -- `quality/grid.sections_from_marks` reads it as the
#     per-line SECTION identity and `grid.stanza_ground` reads it as a group
#     break, and `grid` owns that vocabulary (`MARK_FUNCTION`, `MARK_REFUSED`,
#     `MARK_OPENS_GROUP`) because `relations.py` serves nine languages and
#     ships none. The dependency runs one way and stays that way: this module
#     imports `grid`, `grid` imports this one for `line_indent`, and
#     `relations` imports neither.
#   * the `---` row -- the corpus's own SONG boundary, and
#     `grid.GROUP_BREAK_PREFIX` reads it as the third break kind. Dropping it
#     before asking for the ground would filter away one third of the evidence
#     the function documents itself as reading.
#
# Everything else `is_apparatus_line` catches -- a `#` comment, a bracket with
# no closing `]` -- is DROPPED as before. It carries no coordinate, and
# keeping it would be worse than cosmetic: `stanza_ground` reads any non-blank
# line it cannot classify as CONTENT, so nine lines of `# author:` header
# would become a stanza of the song.
#
# THE KEPT ROWS CONTRIBUTE NO WORDS. They leave the token stream through
# `build_stream(exclude_status=...)`, which is the machinery a chorus stub
# already uses (defect P10): the line keeps its index and its entry in
# `Stream.lines`, and the loss is recorded in `excluded_lines` rather than
# being silent. Deleting them instead would be the live half of M-39's other
# finding -- an unfiltered `[CHORUS]` tokenises to the WORD `CHORUS`, and two
# of them stand in a `repetition`.
# ---------------------------------------------------------------------------

#: The status this reader puts on a `---` row. `grid.SECTION_MARKER_STATUS` is
#: the other, and it is `grid`'s to name because `grid` is what produces it.
#: Both are excluded from the token stream and neither is deleted from the
#: line vector, which is the whole difference between a line that carries no
#: words and a line that was never there.
SONG_BREAK_STATUS = "song_break"


@dataclass
class RelationGround:
    """What a lyric's OWN PRINTING declares to `relations.build_stream`.

    Every field is a coordinate the text supplied, or the recorded absence of
    one. `stanza_source` is the field that makes the fallback visible: it says
    `printed_breaks` where the page's marks and breaks supplied the frame,
    `none` where they were refused, and `""` where this reader declared
    nothing and `build_stream` may name its own derivation (`blank_lines` or
    `none`).
    """
    lines: list              # the line vector `build_stream` is handed
    sections: list           # per line, from `grid.sections_from_marks`
    line_status: tuple       # per line: "", a section marker, a song break
    exclude_status: tuple    # the statuses that contribute NO units
    stanzas: object          # a per-line group index, or None -> derive
    stanza_source: str       # "" -> `build_stream` names its own
    refused_marks: tuple     # marks `grid.MARK_OPENS_GROUP` does not declare
    marks: int               # `[MARK]` rows kept
    breaks: int              # `---` rows kept
    dropped: int             # apparatus rows carrying no coordinate, deleted

    @property
    def verse_lines(self):
        """The SUNG lines -- what `lines N` has always counted."""
        return [l for l, st in zip(self.lines, self.line_status)
                if l.strip() and not st]


def relation_ground(text_lines, language=""):
    """-> `RelationGround` for `relations.build_stream`. M-39's second half.

    THE GROUND IS ASKED FOR ONCE, FROM THE PAGE, and the three answers are
    kept apart (doctrine 79):

      1. `grid.stanza_ground` returns a vector -- at least one of its three
         break kinds fired, and the source is `printed_breaks`. THIS IS THE
         BRANCH AN UNMARKED-BUT-STANZA'D LYRIC TAKES TOO: that function reads
         the blank line and the `---` row as well as the mark, so a text that
         prints its stanzas and no headings is GROUNDED here and never
         reaches the fallback below.
      2. It REFUSES, because the text printed a `[MARK]` that
         `grid.MARK_OPENS_GROUP` does not declare. The ground is then refused
         WHOLE and `stanza_source` is `none`: a vector built from the marks
         this table CAN read would silently merge the groups the undeclared
         one opens, and a frame that is right about four marks and silent
         about a fifth is not a partial answer but a wrong one. Falling back
         to the blank lines here would be working around a refusal that was
         made on purpose -- the blank lines are a DIFFERENT instrument and
         nothing has checked that they agree with the marks.
      3. It supplies nothing and refuses nothing, and the text printed no
         `[MARK]` at all -- so the page printed no break of ANY kind. THAT,
         and only that, is where the blank-line derivation is the fallback,
         and it is `build_stream`'s own: `stanzas=None` lets it record
         `blank_lines` where it had a blank line to read and `none` where it
         did not. The two rules differ on exactly one input -- a lyric whose
         only blank line is a leading or trailing one, which
         `grid.stanza_ground` calls no ground and `build_stream` calls
         `blank_lines` over an all-zero vector. That difference is
         `relations.build_stream`'s own documented rule, this reader does not
         overrule it from the caller, and `quality/test_grid.py` pins it by
         name so it is visible rather than surprising.

         A TEXT THAT DOES PRINT MARKS NEVER REACHES THIS BRANCH. For such a
         text "the marks supplied no break" is a fact about the marks, and
         answering it with the blank lines instead would be the silent
         coordinate-pick doctrine 45 forbids.

    `sections` is supplied on every path, marks or no marks. On a text with no
    marks it is all-`""`, which is byte-identical to the field's historical
    default -- so this argument reaching `build_stream` costs an unmarked
    lyric nothing and gives a marked one `Unit.section` for the first time.
    """
    from quality import grid as GR
    lines, dropped = [], 0
    for raw in text_lines:
        s = (raw or "").rstrip()
        t = s.strip()
        if GR.SECTION_MARK.match(s) or t.startswith(GR.GROUP_BREAK_PREFIX):
            lines.append(s)
        elif is_apparatus_line(s):
            dropped += 1
        else:
            lines.append(s)
    sections, status = GR.sections_from_marks(lines, language)
    # `sections_from_marks` labels the `[MARK]` rows; the `---` rows are this
    # reader's own and are labelled here rather than there, because `grid`
    # owns the mark vocabulary and this module owns the drop rule.
    status = tuple(
        st or (SONG_BREAK_STATUS
               if l.strip().startswith(GR.GROUP_BREAK_PREFIX) else "")
        for st, l in zip(status, lines))
    marks = sum(1 for st in status if st == GR.SECTION_MARKER_STATUS)
    breaks = sum(1 for st in status if st == SONG_BREAK_STATUS)
    ground, source, refused = GR.stanza_ground(lines, language)
    if ground is not None:
        stanzas, stanza_source = ground, source
    elif refused or marks:
        # THE REFUSAL, CARRIED THROUGH `stanza_source` AND NOT THROUGH THE
        # VECTOR. `build_stream` has no "refused" input: `stanzas=False` would
        # record `collapsed` and `stanzas=None` would let the blank lines
        # answer, and both of those are claims. Naming the source `none` is
        # the one spelling that makes `Stream.supply('stanza')` answer
        # `absent`, which is what a stanza-framed schema refuses on. The
        # all-zero vector below is inert: nothing reads `Unit.stanza` without
        # first passing that gate.
        stanzas, stanza_source = [0] * len(lines), "none"
    else:
        stanzas, stanza_source = None, ""
    return RelationGround(lines=lines, sections=sections, line_status=status,
                          exclude_status=(GR.SECTION_MARKER_STATUS,
                                          SONG_BREAK_STATUS),
                          stanzas=stanzas, stanza_source=stanza_source,
                          refused_marks=refused, marks=marks, breaks=breaks,
                          dropped=dropped)


class UndecodableLyricFile(Exception):
    """A file this harness was told to read as text is not valid UTF-8.

    NOT AN `OSError`, WHICH IS THE WHOLE REASON THIS CLASS EXISTS.
    `__main__`'s handler has caught `OSError` since 2026-08-15 and turns a
    missing file or a directory into `REFUSED ... ` at exit 2 -- and
    `UnicodeDecodeError` is a `ValueError`, so it sailed straight past that
    handler and out as Python's own uncaught exception at exit 1. MEASURED
    at `6d204a7`, on one undecodable file, over the verbs that read a lyric:

        chains graph density relations qafiya partition refrain -> exit 1
        brief verify revise song                                -> exit 2
        readability                                             -> exit 0

    Exit 1 is the code a caller reads as "the harness crashed" (doctrine 20),
    so seven verbs blamed themselves for the caller's file. `readability`
    is worse and is the entry below this one.

    AND THE FOUR AT **2** ARE NOT THE GOOD ROW. They refused in another
    layer's words: their `except ValueError` is the BLUEPRINT/DRAFT LENGTH
    MISMATCH handler, `UnicodeDecodeError` IS a `ValueError`, and the message
    that came out was `REFUSED — 'utf-8' codec can't decode byte 0xff in
    position 0` — right code, right shape, and on `verify BEFORE AFTER`,
    holding two files, naming NEITHER of them. Deriving from `Exception`
    rather than `ValueError` is what stops that clause catching this.

    AND THE EXCEPTION CARRIES NO FILENAME, which is why this is a class and
    not one more clause on `__main__`'s `except`. `UnicodeDecodeError` knows
    the byte, the offset and the codec and NOT the path -- so a handler at
    the top could say "not valid UTF-8" and could not say WHICH FILE, on a
    verb like `verify BEFORE AFTER` that is holding two. Raised where the
    path is in scope, it names both.
    """

    def __init__(self, path, err):
        self.path = path
        self.err = err
        byte = err.object[err.start]
        super().__init__(f"{path} — not valid UTF-8: byte 0x{byte:02x} at "
                         f"offset {err.start} ({err.reason})")


def read_lyric_text(path):
    """-> str. A lyric or corpus file's text, decoded STRICTLY.

    The one definition of "read this file as text" for every reader in this
    project that grades words: `load_lyric_lines` below and
    `quality/readability.py`'s `read_lines`, which had its own second
    spelling of it and got it wrong in the direction that is hardest to see.

    TEXT MODE, `f.read()`, ON PURPOSE -- not `open(path, "rb").decode()`.
    Universal-newline translation happens during the read, so a `\\r\\n` or
    lone-`\\r` file splits the same way it always has here; decoding bytes by
    hand would silently stop translating. And `.splitlines()` rather than
    `.split("\\n")` is what `load_lyric_lines` has always done, so `read_lines`
    adopting this function inherits `.splitlines()`'s extra separators (VT,
    FF, FS/GS/RS, NEL, U+2028, U+2029). MEASURED before the swap over all 279
    decodable files under `corpus/`, `quality/fixtures/` and `examples/`:
    **0 files** contain any of them, so the two readers split every file in
    this repository identically and no recorded line count moves (doctrine 58
    -- the equivalence is measured, not assumed from the shape of the code).
    """
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError as e:
        raise UndecodableLyricFile(path, e) from e


#: THE PRINTED INDENT OF A LINE, and it is a coordinate of the SOURCE rather
#: than whitespace to be tidied away.
#:
#: In printed English verse the compositor's indent ladder IS the rhyme scheme
#: set visibly -- the b-lines of a ballad stanza, the couplet of a sonnet, the
#: short line of a hymn metre. MEASURED over `corpus/song/`: 73,672 sung lines
#: (12.7%) across 872 files carry one, and the depths are a ladder rather than
#: a smear (2 spaces 46,732 - 4 spaces 15,783 - 6 spaces 4,298 - 8 spaces
#: 1,949). Over the 15,685 `eng_*` blocks of >=4 lines that carry two or more
#: depths, 528,370 end-word pairs with identical end words excluded (doctrine
#: 3): lines at the SAME depth share a `spelled_rime` 11.83% of the time
#: against 1.91% at different depths, **+9.92 pp, 6.19x** -- and the matched
#: null that permutes the depths WITHIN each block, 20 draws at seed
#: 20260821, has an excess of -2.71 to -2.49 pp, so the observation sits 12.6
#: points above the null's MAXIMUM and the null does not straddle zero.
#:
#: EVERY READER IN THIS REPO STRIPPED IT BEFORE ANYTHING SAW IT until
#: 2026-08-21 (`MISSING.md` M-28). That is doctrine 45's shape: a reader
#: silently choosing a coordinate. What this function does NOT do is infer a
#: mandate from whitespace -- a scheme derived from indentation is exactly as
#: DERIVED as `--cliques` and doctrine 14 governs it. It makes the printing's
#: own grouping SURVIVE INGESTION so a caller can ask.
#:
#: TABS ARE COUNTED AS ONE COLUMN AND THE POPULATION IS WHY: exactly ONE sung
#: line in the whole corpus carries a tab, so any expansion width would be a
#: threshold nobody wrote down (doctrine 58) fitted to a single line.
def line_indent(raw):
    """-> int, the number of leading whitespace columns of a raw source line.

    Takes the line BEFORE stripping; a line that is entirely whitespace has no
    indent and returns 0 rather than its own length.
    """
    if not raw or not raw.strip():
        return 0
    return len(raw) - len(raw.lstrip(" \t"))


def load_lyric_lines(path, with_indent=False):
    """-> list[str]. Non-empty, non-apparatus lines from a lyric file, in

    the same shape every CLI verb below expects: stripped, in order, blank
    and apparatus lines dropped. One definition so every verb agrees on
    what counts as sung text.

    `with_indent=True` returns `[(indent, text), ...]` instead -- the SAME
    walk and the same drop rule, so the text half is byte-identical to the
    default and the two can never select different lines. A second function
    walking the file again would be a second definition of what counts as
    sung text, which is the defect this one exists to prevent (doctrine 1).

    SINCE 2026-08-28 (M-47/M-27) the walk also applies the DECLARED
    bracket-apparatus rules: a wrapped Gutenberg note's continuation lines
    are dropped in the files that declare the convention
    (`wrapped_apparatus_drops`), and a bracketed span inside a kept line is
    resolved by its declared class (`normalise_bracket_spans` — footnote
    anchor, `[oe]` ligature, editor-supplied letter, PG diacritic markup).
    SINCE the same day (M-152) the third convention rides beside them:
    `bracketed_verse_edits` — a bracket that wraps SUNG text keeps the
    body and loses the brackets, with the per-line edit applied BEFORE
    the apparatus test so a declared verse opener is the sung line it
    prints rather than an apparatus row.
    A file with no declaration reads byte-identically to before.
    """
    from quality.lyric_reader import normalized_rows
    rows = [(row.indent, row.text) for row in normalized_rows(path)
            if row.kind == "lyric"]
    return rows if with_indent else [t for _i, t in rows]


def indent_agreement(groups, indents):
    """Does a line grouping reproduce the PRINTED indent ladder?

    -> (same_rate, diff_rate, n_same, n_diff), or None when the draft
    prints no ladder (fewer than two distinct indent depths), because a
    zero computed over no printing would read exactly like disagreement
    (doctrine 20).

    `groups` are 1-based line-number groups (a mandate's own coordinate —
    placement suffixes like `3.T2` are read for their line number);
    `indents` is `line_indent` per sung line, index-aligned, the
    `load_lyric_lines(with_indent=True)` shape. A pair of lines is SAME
    when some group holds both; the rates are the share of same-group and
    cross-group pairs whose printed depths agree.

    THE STATISTIC DISCLOSES AND NEVER DECIDES (M-28): the compositor's
    ladder predicts a shared spelled rime at 6.19x corpus-wide, so a
    DERIVED cover that reproduces the printing is a different claim from
    one that does not — but an indent can mark the rhyme GROUP or the
    rhyme BEARER (`eng_pah_francis_lieber.txt` prints ABCB indenting ONLY
    the rhyming fourth line, ratio 0.06 and not damaged), so a low
    same-rate is a fact about the typography, never a defect. Nothing here
    derives a mandate from whitespace: a cover derived from the printing
    would be exactly as DERIVED as `--cliques` (doctrine 14).
    """
    if len(set(indents)) < 2:
        return None
    n = len(indents)

    def _lineno(member):
        s = str(member)
        return int(s.split(".", 1)[0])

    same_pairs = set()
    for g in groups:
        nums = sorted({_lineno(m) for m in g})
        for a in range(len(nums)):
            for b in range(a + 1, len(nums)):
                if 1 <= nums[a] <= n and 1 <= nums[b] <= n:
                    same_pairs.add((nums[a], nums[b]))
    n_same = n_diff = agree_same = agree_diff = 0
    for i in range(1, n + 1):
        for j in range(i + 1, n + 1):
            agree = indents[i - 1] == indents[j - 1]
            if (i, j) in same_pairs:
                n_same += 1
                agree_same += agree
            else:
                n_diff += 1
                agree_diff += agree
    if not n_same or not n_diff:
        return None
    return (agree_same / n_same, agree_diff / n_diff, n_same, n_diff)


# A single `FILE|L...` token that is NOT on disk: is it a mistyped path, or a
# one-word lyric line? Both readings are real, the verb cannot tell, and it
# picked one silently -- so `qafiya nope.txt` GRADED THE PATH, reporting
# `L1 (txt)` with the extension as the rhyme word, at exit 0. A wrong answer
# at the success code, which is worse than the traceback the same typo earns
# on every sibling verb.
#
# IT REFUSES ONLY FOR A TOKEN CARRYING A PATH MARKER, because the genuinely
# ambiguous reading is narrower than the merely-absent one. `the cattle waded
# through the silt` has whitespace and no marker: a LINE, unambiguously, and
# `quality/test_verbs.py` has run exactly that. `silt` is a LINE too -- a bare
# word with no separator and no extension is likelier sung than typed at a
# shell. What refuses is a separator anywhere (`draft/verse.txt`, `../song`)
# or a filename extension at the end (`nope.txt`).
#
# MEASURED AS A FALSE-POSITIVE RATE, over the 450,271 sung lines of
# `corpus/song/` -- doctrine 22, state a threshold as an FPR and not as an
# argument about how paths tend to look. **29 lines match, 0.0064%**, and the
# split is the whole finding: **29 by the separator half, 0 by the extension
# half.** Not one of the 29 is sung -- `http://www.ccel.org/...`, four Finnish
# dates (`22/9 1879.`), Byron's transliterated Greek -- so they are apparatus
# the corpus filter did not catch, and the extension half, which is the half a
# mistyped path actually trips, has a measured zero.
_PATH_SHAPED = re.compile(r"[/\\]|\.[A-Za-z0-9]{1,5}$")


def printed_source_lines(path, rows):
    """Restore physical leading whitespace to the normalized sung coordinates."""
    physical = read_lyric_text(path).splitlines()
    printed = []
    for row in rows:
        if row.kind == "lyric":
            raw = physical[row.lineno - 1]
            printed.append(raw[:len(raw) - len(raw.lstrip())] + row.text)
    return printed


def load_draft_lines(path, with_indent=False, input_format="literal", preserve_indent=False):
    """Read caller-owned lines without interpreting lyric text as apparatus.

    Source normalization is an explicit opt-in; its line coordinates refer to
    the extracted lyrics. Library corpus readers retain load_lyric_lines.
    `pasted` reads a person's paste (`quality.pasted_reader.pasted_rows`): its
    coordinates refer to the sung rows, labels taken out.
    """
    if input_format == "pasted":
        from quality.pasted_reader import pasted_rows
        rows = list(pasted_rows(path))
        if preserve_indent and not with_indent:
            return printed_source_lines(path, rows)
        sung = [(row.indent, row.text) for row in rows if row.kind == "lyric"]
        return sung if with_indent else [text for _, text in sung]
    if input_format == "source":
        if preserve_indent and not with_indent:
            from quality.lyric_reader import normalized_rows
            return printed_source_lines(path, normalized_rows(path))
        return load_lyric_lines(path, with_indent=with_indent)
    if input_format != "literal":
        raise ValueError("input format must be literal, source or pasted")
    rows = [(line_indent(raw), raw.rstrip() if preserve_indent and not with_indent else raw.strip())
            for raw in read_lyric_text(path).splitlines() if raw.strip()]
    return rows if with_indent else [text for _, text in rows]


def _printed_paragraph_starts(path, input_format):
    """Locate blank-separated blocks in the submitted physical rows."""
    if input_format == "source":
        from quality.lyric_reader import normalized_rows
        kinds = [row.kind for row in normalized_rows(path)]
    elif input_format == "pasted":
        from quality.pasted_reader import pasted_rows
        kinds = [row.kind for row in pasted_rows(path)]
    else:
        kinds = ["lyric" if row.strip() else "blank" for row in read_lyric_text(path).splitlines()]
    starts = []
    boundary = True
    for kind in kinds:
        if kind == "lyric":
            starts.append(boundary)
            boundary = False
        elif kind == "blank":
            boundary = True
    return starts


def _lyric_source(src, verb, input_format="literal"):
    """-> list[str] | None. The `FILE|L...` argument shape, decided ONCE.

    `None` means "the arguments ARE the lines" and the caller applies its own
    normalization -- `qafiya` strips and drops blanks, `partition` does not,
    and this function does not quietly make them agree on a question it was
    not asked. What it decides is the READING, which they did agree on and
    both spelled themselves: `os.path.exists(src[0])`, with the else-branch
    taking a path-shaped token as a lyric.
    """
    if len(src) == 1 and os.path.exists(src[0]):
        return load_draft_lines(src[0], input_format=input_format)
    if len(src) == 1 and _PATH_SHAPED.search(src[0]):
        _refuse(f"{verb} — {src[0]!r} is not a file, and it is path-shaped",
                detail=[f"the argument is `{verb} FILE|L...`: one token that "
                        f"EXISTS on disk is read as a lyric FILE, anything "
                        f"else as the lyric LINES themselves. This token is "
                        f"on neither side — it is not on disk, and it carries "
                        f"a path separator or a filename extension.",
                        "Reading it as a one-word lyric would grade the PATH: "
                        "`qafiya nope.txt` reported `L1 (txt)`, the extension "
                        "scored as the rhyme word, at exit 0.",
                        "If you meant the FILE, the path is read relative to "
                        "the working directory. If you meant a LINE, pass it "
                        "alongside the others — one line establishes no "
                        "qafiya profile and partitions into one singleton."])
    return None


#: THE LETTER REPERTOIRE THIS HARNESS READS WORDS IN, and it is a DECLARED
#: coordinate rather than a property of the regex somebody first typed.
#:
#: It was ``A-Za-z`` from the first commit to 2026-08-21, and that is not a
#: narrower Latin -- it is a repertoire that CANNOT SPELL ENGLISH AS PRINTED.
#: Measured over `corpus/song/` before the change: `eng_hall_william_barnes.txt`
#: had **1,320 lines whose end word read as two characters or fewer**, because
#: Barnes's Dorset diaeresis is a separate character and `jaÿ` tokenised as
#: `ja`; that file's own header warns, in as many words, that a transcription
#: which flattens the diaeresis "must NOT be used for any letter- or
#: syllable-counted measure", and the harness was flattening it at read time.
#: Welsh printed inside `eng_`-prefixed files is the same shape: `lân` read
#: as `n`, `tân` as `n`, `Pîl` as `l` -- the RHYME WORD reduced to a bare
#: consonant. `MISSING.md` M-22 holds the measurement.
#:
#: THE RANGES ARE MEASURED, NOT GUESSED. Over every letter in `corpus/`:
#: 10,164,939 fall inside this class and **not one letter whose Unicode name
#: begins LATIN falls outside it**. What falls outside is ARABIC (3,411,079),
#: CJK (604,346) and GREEK (500) -- three scripts, none of which CMUdict can
#: read and each of which has, or is owed, its own phonology (doctrine 45).
#: `letters_outside_repertoire` is how a caller asks about them, because a
#: line that yields no tokens because of its SCRIPT and a line that yields no
#: tokens because it is blank are different facts (doctrine 20).
#:
#: WIDENING IT MOVES NOTHING THAT WAS ALREADY RIGHT, and that was measured
#: before it shipped rather than argued: `corpus/sonnets.txt` -- the battery's
#: oracle -- is **0 lines moved of 2,621**, and `corpus/whitman.txt` is 4 of
#: 14,467. The `eng_*` song corpus moves 6,872 lines of 283,506 (2.42%), of
#: which 5,926 are Barnes.
LATIN_SCRIPT = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ]")

#: A token run under scheme `v1`: letters of the declared repertoire, with `'`
#: and `-` free inside the run, so `word--word` is ONE token and `--and` is a
#: token beginning with two hyphens. Kept, unchanged, as the class the frozen
#: `v1` cutters below match; scheme `v2` (`reader_line`) reads an ASCII dash
#: run as punctuation. The 2026-08-21 note that changing the repertoire and
#: the joiner discipline in one edit would leave no way to say which moved a
#: number (917 battery lines under the joint change against 4 under the
#: repertoire alone) is why the dash run waited for its own measured batch.
_TOKEN_RUN = re.compile(r"(?:[A-Za-zÀ-ɏḀ-ỿ]|['\-])+")


#: THE READER SCHEME (the reader batch, owner-approved 2026-10-13; spec in
#: `quality/results/scope_2026-10-12/README.md`'s M1/M6/M7 context). `v1` is
#: the English reader as it shipped before the batch, kept verbatim as private
#: implementations so a run recorded under it replays byte for byte. `v2` is
#: `reader_line`: one cut of the line on every surface, raw-span pieces into
#: the original text, NFC at reader entry, U+2010/U+2011 folded to `-`, U+00AD
#: ignored in lookup, ASCII dash runs read as punctuation, and digit-bearing
#: runs kept as ONE numeral token that is refused visibly unless a declared
#: reading names it. New work reads `v2`; a recorded run that predates the
#: field is `v1` (`main`, `--reader-scheme`).
READER_SCHEMES = ("v1", "v2")
READER_SCHEME = "v2"
#: The scheme this process declared (`--reader-scheme`, or the one a resumed
#: deferred run recorded), set once by `main` like `_LEXICON_IDENTITY`. None
#: means `READER_SCHEME`. Read through `resolve_reader_scheme`, never directly.
_ACTIVE_READER_SCHEME = None
#: True when this process's scheme came from an explicit `--reader-scheme`
#: (not inherited from a recorded run, not the default); see `_defer_proposer`.
_READER_SCHEME_DECLARED = False


def resolve_reader_scheme(scheme=None):
    """-> the declared scheme: `scheme` when given, else this process's."""
    s = scheme if scheme is not None else (_ACTIVE_READER_SCHEME or READER_SCHEME)
    if s not in READER_SCHEMES:
        raise ValueError(f"reader scheme {s!r} is not declared; the schemes "
                         f"are {', '.join(READER_SCHEMES)}")
    return s


@contextlib.contextmanager
def reader_scheme_scope(scheme):
    """Run a block under `scheme` as this process's default (a research
    instrument pinned to the scheme its preregistration measured)."""
    global _ACTIVE_READER_SCHEME
    saved = _ACTIVE_READER_SCHEME
    _ACTIVE_READER_SCHEME = resolve_reader_scheme(scheme)
    try:
        yield
    finally:
        _ACTIVE_READER_SCHEME = saved


def _scheme_of(lex):
    """-> the scheme a lexicon (or a stand-in without one) reads under."""
    return resolve_reader_scheme(getattr(lex, "reader_scheme", None))


#: One token of `reader_line`. `text` is the lookup spelling (NFC, folded,
#: U+00AD removed, a spaced enclitic joined); `pieces` are half-open codepoint
#: ranges into the ORIGINAL line, disjoint and ascending -- more than one only
#: where an enclitic join removed whitespace; `numeral` is True when `text`
#: carries a General_Category N character; `aside` when it lies in `(...)`.
ReaderToken = namedtuple("ReaderToken", "text pieces numeral aside")
#: `tokens` is the `line_tokens` coordinate (repertoire letters or numerals);
#: `runs` is `raw_final_token`'s population (any letter or numeral).
ReaderLine = namedtuple("ReaderLine", "text tokens runs")

_SHY = "\u00ad"
_ASIDE = re.compile(r"\([^)]*\)")


def _is_hangul(ch):
    """Hangul jamo (conjoining and extended) and precomposed syllables: the
    characters NFC composes across starters."""
    o = ord(ch)
    return (0x1100 <= o <= 0x11FF or 0xA960 <= o <= 0xA97F
            or 0xD7B0 <= o <= 0xD7FF or 0xAC00 <= o <= 0xD7A3)


def _is_numeral(ch):
    return unicodedata.category(ch)[0] == "N"


def has_numeral(text):
    """-> True when `text` carries a General_Category N character."""
    return any(_is_numeral(c) for c in text)


def _reader_fold(ch):
    if ch in APOSTROPHES:
        return "'"
    if ch in "\u2010\u2011":
        return "-"
    return ch


# THE MARKED-LETTER FOLD (scheme v2, 2026-11-27). CMUdict spells every word
# in plain ASCII letters, so a word written with a mark on a letter (an
# acute, a grave, a diaeresis, a circumflex, a tilde, a cedilla, a ring) had
# no entry and was refused although its plain spelling is a dictionary word.
# `Lexicon.marked_letter_readings` reads such a word through its plain
# spelling: Unicode's canonical decomposition with its combining marks
# (General_Category Mn) removed. A letter NFD gives no mark to remove (a
# stroke, a barred or dotless letter, a sharp s) stays a letter of its own.
#
# THE FOLD CAN SAY NO. A mark is often there because the plain spelling is
# another word with another sound, and three rules about spelling turn those
# readings away:
#   * a marked vowel letter at the end of the word is sounded, so only a
#     reading that ends in a vowel is kept (the plain entry of a marked final
#     e is often a word whose e is silent);
#   * a marked e in a final -ed is sounded as a syllable of its own: a
#     reading that already sounds it (an unstressed vowel, then D) is kept,
#     and a reading that does not (vowed V AW1 D, blessed B L EH1 S T) gets
#     that syllable, IH0 D, in place of its final D or T (fix pass,
#     2026-12-07: the earlier rule kept any reading ending in a vowel and D,
#     so vowèd read V AW1 D, one syllable, the plain word's sound);
#   * an n carrying a tilde is sounded n-y, so only a reading with N then Y
#     is kept (the plain spelling is often an English word with a plain n);
#   * a grave mark anywhere else marks a letter sounded where the plain
#     spelling is silent, and the plain entry cannot say which reading that
#     is, so the word is refused.
# A mark on the letter before a final s or 's applies these rules to the stem
# and adds the regular -s; the plain plural, often a dictionary word of its
# own, never answers for the marked one. When no reading is left the word is
# refused, as it was before. Measured over the English song corpus and
# checked by seeded draws (`quality/test_reader.py`, `MarkedLetters`).
_GRAVE_MARK = "\u0300"
_TILDE_MARK = "\u0303"
_VOWEL_LETTERS = frozenset("aeiouy")
MARKED_LETTER_RULE = "marked_letter_fold"


def _mark_split(text):
    """-> (plain, [(i, mark)]): `text` under NFD with its combining marks
    removed, each mark named with the index of the plain letter it sat on; or
    None when a mark sits on no letter."""
    plain, marks = [], []
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.category(ch) == "Mn":
            if not plain or not plain[-1].isalpha():
                return None
            marks.append((len(plain) - 1, ch))
        else:
            plain.append(ch)
    return unicodedata.normalize("NFC", "".join(plain)), marks


def _sounded_final_vowel(phones):
    return bool(phones) and phones[-1][-1].isdigit()


#: The vowels a sounded -ed is written with in the dictionary (wanted
#: W AO1 N T IH0 D, naked N EY1 K AH0 D): unstressed, and not a vowel of the
#: stem (married ends IY0 D, followed OW0 D, and neither sounds its -ed).
_ED_VOWELS = frozenset(("IH0", "AH0", "EH0"))


def _sounded_ed(phones, stem=""):
    """True when `phones` sounds a final -ed as its own syllable.

    After a stem spelled with a final t or d (wanted, needed), or with a
    CONSONANT + r (sacred, hatred, hundred), English can only sound the -ed
    as a syllable, so any vowel just before the D is that syllable, an
    r-coloured one (ER0) or one with secondary stress included (3PO's
    review of #1071:
    sacred S EY1 K R AH0 D is already two syllables). After a stem spelled
    VOWEL + r (numbered, covered), AH0 D is the stem's own -er read without
    its r, which the lexicon adds as a reading, and ER0 D is that -er with
    its r; neither sounds the -ed."""
    if len(phones) < 2 or phones[-1] != "D":
        return False
    base = stem[:-2]
    if len(base) >= 2 and (base[-1] in "td" or (
            base[-1] == "r" and base[-2] not in _VOWEL_LETTERS)):
        return phones[-2][-1].isdigit()
    if phones[-2] not in _ED_VOWELS:
        return False
    return not (phones[-2] == "AH0" and base.endswith("r"))


def _sound_the_ed(readings, stem):
    """-> the readings of `stem`, a word whose final -ed carries a mark, each
    read with that -ed as a syllable of its own. A reading that already
    sounds it is kept; one that ends in D or T without sounding it ends in
    IH0 D instead; any other reading is dropped. Duplicates are removed,
    first kept."""
    out = []
    for p in readings:
        if _sounded_ed(p, stem):
            got = list(p)
        elif p and p[-1] in ("D", "T"):
            got = list(p[:-1]) + ["IH0", "D"]
        else:
            continue
        if got not in out:
            out.append(got)
    return out


def _sounded_ny(phones):
    return any(a == "N" and b == "Y" for a, b in zip(phones, phones[1:]))


def _marked_stem_readings(entries, stem, marks):
    """-> the readings of `stem`'s plain entry the marks on it allow."""
    readings = [list(p) for p in entries.get(stem, ())]
    last = len(stem) - 1
    for i, mark in marks:
        if i > last:
            continue
        if i == last and stem[i] in _VOWEL_LETTERS:
            keep = _sounded_final_vowel
        elif (i == last - 1 and stem.endswith("ed")
                and any(c in _VOWEL_LETTERS for c in stem[:-2])):
            readings = _sound_the_ed(readings, stem)
            continue
        elif i == last - 1 and stem.endswith("ed"):
            # A word with no vowel letter before its -ed (bed, shed): the e
            # is the word's own vowel, so a reading that ends in a vowel and
            # D is kept, as before.
            keep = lambda p: (len(p) >= 2 and p[-1] == "D"  # noqa: E731
                              and p[-2][-1].isdigit())
        elif mark == _TILDE_MARK and stem[i] == "n":
            keep = _sounded_ny
        elif mark == _GRAVE_MARK:
            return []
        else:
            continue
        readings = [p for p in readings if keep(p)]
    return readings


def normalise_word(word):
    """-> `word` under the reader's entry normalisation: NFC, the apostrophe
    and U+2010/U+2011 folds, U+00AD removed. U+2032 (prime) is NOT folded: it
    is a different character with its own uses, and stays a breaker."""
    word = unicodedata.normalize("NFC", str(word))
    # The reader's expansion too (ligature letters), so a
    # token's text is its raw pieces normalised, as `reader_line` promises.
    kept = [(_reader_fold(c), 0, 0) for c in word if c != _SHY]
    return "".join(c for c, _, _ in _reader_expand(kept))


def _reader_stream(text):
    """-> [(char, a, b)]: `text` in NFC with the reader's folds applied, each
    output character mapped to the raw codepoints [a, b) it came from.

    NFC runs per canonical segment (a starter and the marks after it), so an
    unchanged segment maps character for character and a recomposed one maps
    every output character to the whole segment (to the segment after its
    starter, when the starter's own normal form survives at its head) -- the many-codepoints-to-one
    map that keeps a raw span from ever losing a character. Hangul composes
    across starters (jamo into a syllable), so a run of Hangul characters and
    their marks is one segment. Any other composition across starters falls
    back to whitespace-delimited chunks, which NFC never composes across.
    """
    if unicodedata.is_normalized("NFC", text):
        out = [(ch, i, i + 1) for i, ch in enumerate(text)]
    else:
        out, start, n = [], 0, len(text)
        while start < n:
            end = start + 1
            hangul = _is_hangul(text[start])
            while end < n and (unicodedata.category(text[end])[0] == "M"
                               or (hangul and _is_hangul(text[end]))):
                end += 1
            seg = text[start:end]
            nfc = unicodedata.normalize("NFC", seg)
            if nfc == seg:
                out.extend((ch, start + k, start + k + 1) for k, ch in enumerate(seg))
            elif nfc.startswith(unicodedata.normalize("NFC", seg[0])):
                # The starter composed with nothing (a space before reordered
                # marks, or a singleton NFC replaces on its own: U+2000 EN QUAD
                # -> U+2002, U+037E -> ';'): its own normal form maps to its
                # own codepoint, so no piece built from the marks reaches
                # across a space or a punctuation mark.
                own = unicodedata.normalize("NFC", seg[0])
                out.extend((ch, start, start + 1) for ch in own)
                out.extend((ch, start + 1, end) for ch in nfc[len(own):])
            else:
                out.extend((ch, start, end) for ch in nfc)
            start = end
        if "".join(c for c, _, _ in out) != unicodedata.normalize("NFC", text):
            out = []
            for m in re.finditer(r"\S+|\s+", text):
                out.extend((ch, m.start(), m.end())
                           for ch in unicodedata.normalize("NFC", m.group()))
    return _reader_expand([(_reader_fold(c), a, b) for c, a, b in out])


#: THE LATIN LIGATURE LETTERS (bug-hunt finding 14, 2026-11-21): U+FB00-U+FB06
#: are one codepoint each for two or three letters, set by a typesetter and
#: carried into pasted text. They are letters, not separators, so `\ufb01re`
#: reads `fire`. Only these seven expand -- full compatibility folding would
#: also rewrite superscripts, fractions and full-width forms, which is a
#: separate decision. Each output letter maps to the ligature's own raw span.
_LIGATURES = {chr(0xFB00 + k): unicodedata.normalize("NFKC", chr(0xFB00 + k))
              for k in range(7)}


def expand_ligatures(word):
    """-> `word` with each Latin ligature letter written as its letters, as
    the reader reads it (`_reader_expand`, the same table). A word list that
    holds a typeset spelling beside the plain one (`find` set with the `fi`
    ligature letter, and `find`) reads them as one word through this
    (2026-11-24, `quality/capacity.population`)."""
    return "".join(_LIGATURES.get(c, c) for c in word)


def _reader_expand(stream):
    """The reader's expansion on the folded stream: a Latin ligature letter
    becomes its letters (bug-hunt finding 14). Nothing else is expanded: an
    `&` is left as written, standing alone or inside a run (`R&B`), and `+`
    likewise -- each is a symbol the reader does not voice.

    NOT IN THIS RELEASE (2026-11-26): reading a standalone `&` as the sung
    word `and` (bug-hunt finding 13). It adds a token, so every saved scheme-v2
    token number after a standalone `&` would name a different word under the
    same numbering mark. It returns in its own change, with its own mark."""
    out = []
    for c, a, b in stream:
        if c in _LIGATURES:
            out.extend((ch, a, b) for ch in _LIGATURES[c])
        else:
            out.append((c, a, b))
    return out


def printed_endpoint(rl):
    """-> the line's last raw run when it is NOT its last English token (a
    final `我`, a letter run with a mark NFC could not compose), else None.
    Compared by text and pieces: a line read in whitespace chunks (a Hangul
    composition) can give a token and a run the same chunk-wide piece.

    A run that ends BEFORE the last token is not the line's end: `I said ×`
    has no run after `said` (`×` is no letter, though the token repertoire
    reads it), and its endpoint is the token `×`, not a second `said`. A run
    reaching the last token's end may share characters with it (`go кот5`
    gives the token `5` and the run `кот5`); it is still the printed end
    word, so it is returned, and a consumer projecting source ranges must
    not claim both spans exact (`library.analysis`)."""
    if not rl.runs:
        return None
    last = rl.runs[-1]
    if rl.tokens:
        tok = rl.tokens[-1]
        if tok.pieces == last.pieces and tok.text == last.text:
            return None
        if last.pieces[-1][1] < tok.pieces[-1][1]:
            return None
    return last


def reader_line(text, strip_parens=True, scheme=None):
    """-> ReaderLine: the ONE reading of a line's words (scheme `v2`).

    `line_tokens`, `raw_final_token`, `Lexicon.transcribe`, `line_anchors`,
    `fit.read_line`, the relations stream's English tokens, the Library's raw
    spans, the reviser's word swaps and the website mirror
    (`src/lyric-tokens.js`) all read this cut, so a token index means the same
    word everywhere. `strip_parens` is `line_tokens`'s declaration: True drops
    `(...)` asides, False keeps them with `aside` set. Memoised per
    (text, strip_parens). Scheme `v1` has no raw-span coordinate; its
    callers keep the frozen pre-batch implementations.
    """
    if resolve_reader_scheme(scheme) != "v2":
        raise ValueError("reader_line reads scheme v2; scheme v1 is the frozen "
                         "pre-batch reader (line_tokens/raw_final_token with scheme='v1')")
    return _reader_line_v2(str(text), bool(strip_parens))


#: The raw characters that only ever OPEN a quotation. A printer sets an
#: elided letter as U+2019 (`\u2019Tis`, `o\u2019er`) and an opening quotation
#: as U+2018 (or its reversed form U+201B), so a word-initial U+2018/U+201B is
#: a quotation mark by the printer's own convention.
_OPENING_QUOTES = "\u2018\u201b"


def _opening_quotes(text, stream, groups):
    """-> the stream indices of the opening quotation marks among `groups`
    (the reader's token cuts, before any is dropped).

    The fold makes every apostrophe `'`, so a quoted `\u2018This` read as the
    word `'This`, a different word from `This`, and the two counted as an
    internal rhyme (2026-10-16, four sonnet pairs). A token's initial `'`
    leaves the word when its RAW character is U+2018 or U+201B and the word
    is not a listed leading elision (`LEADING_ELISIONS`, which keeps a
    mis-set `\u2018tis`). Nothing else is judged a quotation mark:
      - U+2019 and the modifier letters print elisions (`\u2019Tis`);
      - a straight `'`, a backtick, U+00B4 and U+FF07 print an elision, a
        name and a quotation alike (`'lasses`, `'Arry`, `'Our Father'`),
        and a dialect line closes elisions as often as quotations (`an'`,
        `goin'`), so no pairing tells them apart: they read as written;
      - a token-final mark prints a possessive (`hours'`) or an elision
        (`goin\u2019`) as often as a close, and is never dropped.
    A declared pronunciation still binds its word (`quality.pronunciation`
    `validate_choices` accepts the declared spelling with its mark)."""
    out = set()
    for g in groups:
        g = [i for i in g if stream[i][0] != _SHY]
        # ~~one mark~~ A RUN OF OPENING MARKS (2026-11-23): `\u2018\u2018This`
        # opens with two quotation marks by the same printer's rule, so every
        # mark of a leading run of U+2018/U+201B leaves the word. A run with
        # any other apostrophe in it keeps that apostrophe (`\u2018'cause`
        # is the word `'cause`; `make` cuts the run to that one mark).
        r = 0
        while r < len(g) and stream[g[r]][0] == "'":
            r += 1
        if (1 <= r < len(g)
                and all(text[stream[i][1]] in _OPENING_QUOTES for i in g[:r])
                and "".join(stream[i][0] for i in g[r - 1:]).lower()
                not in LEADING_ELISIONS):
            out.update(g[:r])
    return out


@functools.lru_cache(maxsize=1 << 16)
def _reader_line_v2(text, strip_parens):
    stream = _reader_stream(text)
    # The spaced enclitic joins on the normalised stream (`join_spaced_enclitics`'
    # own regex) with U+00AD left out, so a soft hyphen can neither make nor
    # break a join; the whitespace it removes splits the token into two pieces.
    visible = [i for i, (c, _, _) in enumerate(stream) if c != _SHY]
    norm = "".join(stream[i][0] for i in visible)
    removed = set()
    for m in _SPACED_ENCLITIC.finditer(norm):
        removed.update(visible[j] for j in range(m.end(1), m.start(2)))
    seq = [i for i in range(len(stream)) if i not in removed]
    joined = "".join(stream[i][0] for i in seq)
    aside = set()
    for m in _ASIDE.finditer(joined):
        aside.update(seq[m.start():m.end()])
    # A SYMBOL'S OWN NORMAL FORM IS NOT WORD MATERIAL. A few non-letter
    # starters normalise to a symbol plus a combining mark (U+2ADC FORKING,
    # the musical note symbols U+1D15E-U+1D164 and U+1D1BB-U+1D1C0); the
    # stream maps that whole form to the symbol's own codepoint. A mark is a
    # run member, so the mark began a raw run that reached into the next word
    # and started ON the symbol: the end word after `𝅘𝅥𝅮` read as a mark-led
    # run and was refused, where after `♪` it reads. Such a mark (one output
    # character of a single non-mark, non-letter, non-numeral codepoint)
    # closes a run, as the symbol does. A letter's own marks (U+0958 ->
    # U+0915 U+093C) stay with the letter.
    glued = {i for i, (c, a, b) in enumerate(stream)
             if b == a + 1 and unicodedata.category(c)[0] == "M"
             and unicodedata.category(text[a])[0] != "M"
             and not text[a].isalpha() and not _is_numeral(text[a])}

    def make(idx):
        while idx and stream[idx[0]][0] == _SHY:
            idx = idx[1:]
        while idx and stream[idx[-1]][0] == _SHY:
            idx = idx[:-1]
        # A mark `quote_marks` judged an opening quotation is not word
        # material: it leaves the token's text and its pieces.
        while idx and (idx[0] in drop or stream[idx[0]][0] == _SHY):
            idx = idx[1:]
        # A RUN OF APOSTROPHES AT EITHER EDGE OF A TOKEN IS ONE MARK
        # (2026-11-23). The fold makes every apostrophe `'`, so a word that
        # ends in its own apostrophe and is closed by a single quotation mark
        # (`nothin'\u2019`) read as `nothin''`, a word with no entry, and a
        # word that starts with its own apostrophe after an opening mark
        # (`\u2018'cause`) read as `''cause`. At the end the word's own mark is
        # the first of the run and the close follows it; at the start the
        # word's own mark is the last. The marks that leave also leave the
        # token's pieces. Scheme v2 only: v1 is the frozen pre-batch cut.
        vis = [k for k, i in enumerate(idx) if stream[i][0] != _SHY]
        while len(vis) >= 2 and stream[idx[vis[0]]][0] == "'" \
                and stream[idx[vis[1]]][0] == "'":
            idx = idx[vis[1]:]
            vis = [k for k, i in enumerate(idx) if stream[i][0] != _SHY]
        while len(vis) >= 2 and stream[idx[vis[-1]]][0] == "'" \
                and stream[idx[vis[-2]]][0] == "'":
            idx = idx[:vis[-2] + 1]
            vis = vis[:-1]
        if not idx:
            return None
        chars = "".join(stream[i][0] for i in idx if stream[i][0] != _SHY)
        pieces = []
        for i in idx:
            _, a, b = stream[i]
            if pieces and pieces[-1][1] >= a:
                pieces[-1][1] = max(pieces[-1][1], b)
            elif pieces and all(text[x] == _SHY for x in range(pieces[-1][1], a)):
                pieces[-1][1] = b
            else:
                pieces.append([a, b])
        return ReaderToken(chars, tuple((a, b) for a, b in pieces),
                           has_numeral(chars), any(i in aside for i in idx))

    drop = set()

    def cut(member, keep, groups=None):
        out, cur = [], []

        def close():
            if cur:
                if groups is not None:
                    groups.append(list(cur))
                tok = make(list(cur))
                if tok is not None and keep(tok):
                    out.append(tok)
                cur.clear()

        k = 0
        while k < len(seq):
            i = seq[k]
            ch = stream[i][0]
            if strip_parens and i in aside:
                close()
                k += 1
                continue
            if ch == "-":
                # A run of two or more hyphens (U+00AD between them ignored)
                # is punctuation; a single hyphen joins.
                j, dashes, last = k, 0, k
                while j < len(seq) and not (strip_parens and seq[j] in aside):
                    c = stream[seq[j]][0]
                    if c == "-":
                        dashes, last = dashes + 1, j
                    elif c != _SHY:
                        break
                    j += 1
                if dashes >= 2:
                    close()
                    k = last + 1
                    continue
                cur.append(i)
                k += 1
                continue
            if member(ch) and i not in glued:
                cur.append(i)
            else:
                close()
            k += 1
        close()
        return tuple(out)

    def token_member(c):
        return bool(LATIN_SCRIPT.match(c)) or c == "'" or c == _SHY or _is_numeral(c)

    def token_keep(t):
        return bool(LATIN_SCRIPT.search(t.text)) or t.numeral

    groups = []
    cut(token_member, token_keep, groups)
    drop.update(_opening_quotes(text, stream, groups))
    tokens = cut(token_member, token_keep)
    runs = cut(lambda c: c.isalpha() or c == "'" or c == _SHY
               or unicodedata.category(c)[0] in "MN",
               lambda t: any(c.isalpha() for c in t.text) or t.numeral)
    return ReaderLine(text, tokens, runs)


def letters_outside_repertoire(text):
    """-> {script_name: count} for every letter `LATIN_SCRIPT` cannot read.

    A line of Han or Arabic returns NO TOKENS from `line_tokens`, and that is
    correct -- this is the English path and CMUdict is its dictionary. What is
    NOT correct is for the caller to receive the same empty list a blank line
    returns. This names the difference so a reader can report a REFUSAL where
    it would otherwise report an absence (doctrine 20/79).
    """
    out = {}
    for c in text:
        if not c.isalpha() or LATIN_SCRIPT.match(c):
            continue
        try:
            nm = unicodedata.name(c).split()[0]
        except ValueError:
            nm = "UNNAMED"
        out[nm] = out.get(nm, 0) + 1
    return out


def line_tokens(text, strip_parens=True, scheme=None):
    """The line's word tokens, in order, before any dictionary filtering.

    Factored out of `line_anchors` and `word_syllable_map`, which carried the
    same three lines twice. This is the only definition of "the words of a
    line" the rhyme path may use; see `raw_final_token`.

    `strip_parens` is a DECLARED coordinate, True by default -- omitting it
    reproduces every tokenization this function has ever returned, unchanged.
    True erases `(...)` spans before tokenizing, on the assumption that
    parenthetical text is a stage direction, not sung. FOUND WRONG FOR ONE
    CALLER AND RIGHT FOR ANOTHER, IN THE SAME COMMIT that added this
    parameter: `corpus/song/` (196 files) uses `(...)` the traditional
    literary way -- an aside, as on line 153 of
    `corpus/song/eng_british_lewis_carroll.txt`, genuinely not sung -- and
    `data/song_endword_en.tsv`/`song_rhymepair_en.tsv` were built on that
    reading (doctrine 91: build the
    population the same way the grader reads). A caller writing in
    voice-attribution notation instead -- a whole line in parens as backup
    vocal, a trailing `(ad lib)` as a second voice cutting in -- means the
    OPPOSITE: real sung words, just not the lead's. The same character
    sequence is genuinely ambiguous between two traditions this harness reads
    text from, which is doctrine 1's case exactly: the reading is a
    declaration, not something the function may assume either way. Pass
    `False` to keep parenthetical (and `*asterisk*`-wrapped, never special
    here) text as real words; `quality/build_song_frequency.py` never passes
    it, so the shipped frequency tables are unaffected.

    A SPACED ENCLITIC IS PART OF ITS WORD (2026-09-26, `MISSING.md` F-5):
    `There 's high` is `['There's', 'high']`, not three tokens with `'s` read
    as the letter S -- the joiner was defined and called nowhere until this
    date. `for 't` stays two words (`ENCLITICS`). Every typographic apostrophe
    folds here too, as it already did in `raw_final_token`, so the two agree
    on Watts's `` `tis `` instead of disagreeing about its first character.

    `scheme` -- see `READER_SCHEMES`. Omitted, this process's scheme (`v2`
    unless `--reader-scheme` or a resumed run declared otherwise): the tokens
    of `reader_line`, where `4ever` and `1999` are numeral tokens, `thee--Arise`
    is two words and `cafe\u0301` reads `café`. `v1` is the pre-batch cut,
    verbatim (`_line_tokens_v1`).
    """
    if resolve_reader_scheme(scheme) == "v1":
        return _line_tokens_v1(text, strip_parens)
    return [t.text for t in reader_line(text, strip_parens, "v2").tokens]


def _line_tokens_v1(text, strip_parens=True):
    # The pre-batch body of `line_tokens`, kept verbatim for scheme v1.
    norm = join_spaced_enclitics(text)
    if strip_parens:
        norm = re.sub(r"\([^)]*\)", " ", norm)
    return [t for t in _TOKEN_RUN.findall(norm) if LATIN_SCRIPT.search(t)]


def end_index(seq):
    """-> the index, in `seq` (a `ReaderLine`'s `tokens` or `runs`), of the
    line's END word: the word an end rhyme is on.

    A SUNG AD-LIB IS NOT THE END WORD (the owner's decision 5 of 4 Dec 2026,
    #665, fix-list item r16: "ad libs are sung they just don't always count
    as the end rhyme"). Where a line's parentheses are read as sung
    (`strip_parens=False`, `--voices`), its words stay in the line, counted
    and scored like any other, but a parenthetical that CLOSES the line is a
    second voice cutting in after the line, so the end is the last word
    before it. A line that is nothing but a parenthetical keeps its own last
    word. Under `strip_parens=True` no token is an aside and this is the
    last index, as before."""
    if not seq:
        return None
    k = len(seq) - 1
    while k >= 0 and getattr(seq[k], "aside", False):
        k -= 1
    return k if k >= 0 else len(seq) - 1


def end_word_index(text, strip_parens=True, scheme=None):
    """-> the index, in `line_tokens(text, strip_parens, scheme)`, of the
    line's END word (`end_index`: the last token, or the last before a
    closing sung ad-lib), or None for a line with no token. Under `v1`, the
    pre-batch reading, the last token, as before. For a consumer that reads
    `line_tokens` and asked `[-1]` for the end word (fix-list r16)."""
    if resolve_reader_scheme(scheme) == "v1":
        toks = _line_tokens_v1(text, strip_parens)
        return len(toks) - 1 if toks else None
    toks = reader_line(text, strip_parens, "v2").tokens
    return end_index(toks) if toks else None


def printed_end_word_index(text, strip_parens=True, scheme=None):
    """-> the index, in `line_tokens(text, strip_parens, scheme)`, of the
    line's END word only when that word IS its printed end word, else None.

    `end_word_index` names the end word's position; this also asks
    `end_token_index`'s question -- is the printed end word (before a closing
    sung ad-lib, fix-list r16) one of the reader's tokens? -- and answers
    None where it is not (`cat 我`, `cat 我 (oh)`): a printed boundary no word
    is read at, so a consumer naming or binding an ending names none rather
    than the token before it. Under `v1`, the pre-batch reading, the last
    token, as before."""
    if resolve_reader_scheme(scheme) == "v1":
        toks = _line_tokens_v1(text, strip_parens)
        return len(toks) - 1 if toks else None
    rl = reader_line(text, strip_parens, "v2")
    if not rl.tokens:
        return None
    e = end_token_index(rl)
    return e if e is not None and e < len(rl.tokens) else None


def end_token_index(rl):
    """-> the index, in `rl.tokens` (a v2 `ReaderLine`), of the line's END
    word (`end_index`), or `len(rl.tokens)` when the printed end word is not
    one of its tokens, or None for a line with no word.

    ONE DEFINITION FOR EVERY END-WORD CONSUMER (fix-list r16). The end word
    is cut before a closing sung ad-lib, and the line is then asked the
    question `printed_endpoint` asks of a whole line: is the last raw run (the
    printed end word, `raw_final_token`) the last English token? Where it is
    not (`… GoжA (oh)`: the run `GoжA`, the tokens `Go` and `A`), the answer
    is `len(rl.tokens)`, the position `English.tokens_for_line` gives a whole
    line's appended printed endpoint: a boundary that is never a word read,
    so nothing judges `A` as the end word where `line_anchors` refuses the
    line. A line with no closing ad-lib gets exactly what it got before: its
    last token, or that appended boundary."""
    if not rl.tokens and not rl.runs:
        return None
    kt = end_index(rl.tokens) if rl.tokens else -1
    kr = end_index(rl.runs) if rl.runs else -1
    cut = types.SimpleNamespace(tokens=rl.tokens[:kt + 1], runs=rl.runs[:kr + 1])
    return len(rl.tokens) if printed_endpoint(cut) is not None else kt


def raw_final_token(text, strip_parens=True, scheme=None):
    """The line's ACTUAL last word, before any dictionary filtering.

    This is the token an end-rhyme is ON, and every rhyme-word lookup in this
    file has to agree with it. A path that instead takes the last word the
    DICTIONARY COULD READ substitutes an earlier word without saying so: on
    `i saw the cat zzzqx` it reports the rhyme word as `cat`, and on
    Shakespeare's `Thou dost beguile the world, unbless some mother. / ...
    grow'st` it reports `thou`. Measured in `_qafiya_parts` (which reads
    `word_syllable_map`, and that map emits nothing at all for an unreadable
    word) at 5.14% of corpus/song/ lines and 2.87% of sonnet lines before this
    was fixed. Compare against this function before trusting any end word.

    `strip_parens` and `scheme` -- see `line_tokens`, whose declarations
    this one shares. Under `v2` a trailing numeral run is the end word (a
    margin line number `heart.    10` ends on `10`, refused, rather than
    yielding `heart` in silence).
    """
    # Locate before English repertoire filtering: a printed final 我 is
    # still the endpoint and cannot silently turn the preceding cat into it.
    if resolve_reader_scheme(scheme) == "v1":
        return _raw_final_token_v1(text, strip_parens)
    runs = reader_line(text, strip_parens, "v2").runs
    return runs[end_index(runs)].text if runs else None


def _raw_final_token_v1(text, strip_parens=True):
    # The pre-batch body of `raw_final_token`, kept verbatim for scheme v1.
    # The enclitic join is `line_tokens`'s, so the two still agree on the
    # last word (`line_anchors` refuses a line where they do not).
    norm = join_spaced_enclitics(text)
    if strip_parens:
        norm = re.sub(r"\([^)]*\)", " ", norm)
    runs, current = [], []
    for ch in norm:
        if ch.isalpha() or unicodedata.category(ch).startswith("M") or ch in "'-":
            current.append(ch)
        else:
            if current and any(c.isalpha() for c in current):
                runs.append("".join(current))
            current = []
    if current and any(c.isalpha() for c in current):
        runs.append("".join(current))
    return runs[-1] if runs else None
def reader_token_spans(text, strip_parens=True, scheme=None):
    """-> [(token text, pieces)] for `line_tokens(text, strip_parens, scheme)`,
    each token's raw codepoint pieces in `text`, or None when the scheme's cut
    cannot be located in the raw line. What a declaration rebinds by
    (`quality.pronunciation.rebind_occurrences`)."""
    if resolve_reader_scheme(scheme) == "v2":
        return [(t.text, t.pieces) for t in reader_line(text, strip_parens, "v2").tokens]
    return _v1_token_spans(text, strip_parens)


def _v1_token_spans(text, strip_parens=True):
    # Scheme v1's tokens located in the raw line: the Library's pre-batch
    # projection (fold one character for one, drop the whitespace a spaced
    # enclitic join removes), with a stripped `(...)` blanked to the same
    # length instead of collapsed to one space, and refused (None) unless the
    # texts are exactly `_line_tokens_v1`'s.
    folded = fold_apostrophes(text)
    removed = {i for m in _SPACED_ENCLITIC.finditer(folded)
               for i in range(m.end(1), m.start(2))}
    mapping = [i for i in range(len(folded)) if i not in removed]
    normalized = "".join(folded[i] for i in mapping)
    if strip_parens:
        normalized = re.sub(r"\([^)]*\)", lambda m: " " * len(m.group()), normalized)
    spans = []
    for m in _TOKEN_RUN.finditer(normalized):
        if not LATIN_SCRIPT.search(m.group()):
            continue
        pieces = []
        for index in mapping[m.start():m.end()]:
            if pieces and pieces[-1][1] == index:
                pieces[-1][1] = index + 1
            else:
                pieces.append([index, index + 1])
        spans.append((m.group(), tuple((a, b) for a, b in pieces)))
    if len(folded) != len(text) or [t for t, _ in spans] != _line_tokens_v1(text, strip_parens):
        return None
    return spans




def line_readability(lex, text, anchors=None):
    """Per-line readability record -- the RECORDED REFUSAL.

    The rhyme path has exactly one way to fail on an unreadable word, and it is
    not an error: `line_anchors` returns no anchor, `score` returns relation
    NO_ANCHOR with total 0.0, and every band test then says "not a rhyme".
    That answer is wrong in kind. The harness did not judge the pair and find
    it wanting; it could not read one of the words. A caller must be able to
    tell those apart, so every entry point that reports relations now also
    reports these records.

    NO PRONUNCIATION IS GUESSED. CLAUDE.md known gap 1 proposes g2p-en as a
    transcribe fallback; that is a separate, declared decision and it is not
    taken here. Guessing a pronunciation for `zzzqx` would replace a silent
    deletion with a silent invention, which is the worse of the two. This
    refuses and records.

    -> dict:
      final_token          the raw last word (`raw_final_token`), or None
      readable             False iff the END RHYME cannot be read
      final_unreadable     the end word specifically produced no anchor
      final_unreadable_cause
                           `"token"` when NOTHING in the end word read,
                           `"piece"` when its LAST hyphen piece did not while
                           an earlier one did, else None. The two are
                           different defects with different remedies and a
                           single count over both sends them to one layer
                           (doctrine 44's separation, applied to a defect);
                           `"piece"` is also the coordinate that keeps the
                           corpus-wide unreadable-end-word rate comparable
                           across the rule change that introduced it
      final_unread_pieces  the pieces OF THE END TOKEN that did not read
      unreadable           every token in the line CMUdict could not read
      interior_unreadable  unreadable tokens STRICTLY BEFORE the last one
      reason               a sentence naming the instrument, or None

    `interior_unreadable` IS NOW DERIVED BY POSITION (2026-08-11). It was
    every unreadable string whose folded form differed from the WHOLE final
    token, and `transcribe` emits hyphen PIECES, so `zide` of `hill-zide` --
    part of the END word -- was filed as an INTERIOR unreadable and the reason
    string said "a multi-syllable anchor reaching back past one of them is
    reading a line with a hole in it". Measured over the 143 English song
    files, that misfiling was **328 of 328** cases (327 of 327 after cell AC's
    de-duplication). "Interior" and "inside the end word" mean opposite things
    to every consumer downstream -- one is a mosaic-reach warning about
    material the anchor may cross, the other is the rhyme word itself not
    being read -- and collapsing them is doctrine 28. Nothing is deleted:
    the pieces move to `final_unread_pieces` (doctrine 24 -- a rule that would
    delete a category RELABELS instead).
    """
    lex = lex.for_line(text) if hasattr(lex, "for_line") else lex
    scheme = _scheme_of(lex)
    toks = line_tokens(text, strip_parens=lex.strip_parens, scheme=scheme)
    final = raw_final_token(text, strip_parens=lex.strip_parens, scheme=scheme)
    _, _, oov = lex.transcribe(text)
    unreadable = list(dict.fromkeys(oov))
    if final is None:
        return {"text": text, "final_token": None, "readable": False,
                "final_unreadable": True, "final_unreadable_cause": "no_endpoint",
                "final_unread_pieces": [], "unreadable": unreadable,
                "interior_unreadable": unreadable,
                "reason": "no word tokens in the line: nothing to anchor on"}
    if anchors is None:
        anchors, _, _ = line_anchors(lex, text)
    # The refusal condition is defined by the shipped path itself: an end word
    # is unreadable exactly when `line_anchors` yields nothing for it. Deriving
    # it any other way would let the record and the behaviour drift apart.
    # That invariant is why the hyphen refusal was put in `line_anchors` and
    # only its CAUSE is re-derived here.
    final_unreadable = not anchors
    # Under v2 a token a declared reading binds is read whole by that reading
    # (`line_anchors`, `transcribe`), so none of its pieces is an unread piece
    # here either -- a declared `4ever` or `Catch-22` is not a label that
    # overstates. v1 keeps the pre-batch record, which read the pieces bare.
    def _pieces_of(index, token):
        if scheme == "v2" and index is not None and _declared_token(lex, index, token):
            return [token], []
        return token_pieces(lex, token)
    # The END word's token (`end_word_index`): the last token, or the last
    # before a closing sung ad-lib (fix-list r16).
    e = end_word_index(text, lex.strip_parens, scheme) if toks else None
    fin_read, fin_unread = _pieces_of(
        e if toks and toks[e] == final else None, final)
    # Interior means EVERY TOKEN BUT THE END WORD, by position -- not
    # "spelled differently from the last token". A sung ad-lib after the end
    # word is interior: it is sung and its unread words are reported.
    interior = []
    for k, t in enumerate(toks):
        if k != e:
            interior.extend(_pieces_of(k, t)[1])
    interior = list(dict.fromkeys(interior))
    cause = None
    # A NUMERAL END WORD (scheme v2, M1) is its own cause: the token is read
    # whole, and nothing here expands a number into words, so it reads only
    # through a declared reading for that occurrence.
    # The end word is a numeral either as the line's last English token
    # (declarable) or as a run that is not one whole token at all (`x ×2`,
    # whose last token is `×2` and whose end run is `2`): no G2P reads either.
    numeral_token_end = bool(toks) and toks[e] == final
    numeral_end = (scheme == "v2" and final_unreadable and has_numeral(final)
                   and not (numeral_token_end
                            and _declared_token(lex, e, final)))
    if numeral_end:
        cause = "numeral"
    elif final_unreadable:
        cause = ("piece" if unread_final_piece(lex, final)[0] is not None
                 else "token")
    reason = None
    if cause == "numeral" and numeral_token_end:
        reason = (f"the end word {final!r} is a numeral token; the reader does "
                  f"not expand numbers into words and CMUdict spells none, so "
                  f"it has no pronunciation unless a reading is declared for "
                  f"this occurrence. This line's end-rhyme is UNKNOWN, not "
                  f"absent.")
    elif cause == "numeral":
        reason = (f"the end word {final!r} carries a numeral and is not one "
                  f"whole English token of this line (its last is "
                  f"{toks[e] if toks else None!r}); the reader does not "
                  f"expand numbers into words and a declared reading binds "
                  f"only a whole token, so it has no pronunciation here. This "
                  f"line's end-rhyme is UNKNOWN, not absent.")
    elif cause == "piece":
        reason = (f"the end word {final!r} is a compound and CMUdict has no "
                  f"pronunciation for its LAST piece "
                  f"({', '.join(fin_unread)}); the pieces that DO read "
                  f"({' '.join(fin_read)}) are not the rhyme word, so the "
                  f"harness refuses rather than anchoring on them. This "
                  f"line's end-rhyme is UNKNOWN, not absent, and the gap is "
                  f"the lexicon's, not the poet's.")
    elif final_unreadable:
        reason = (f"CMUdict has no pronunciation for the end word {final!r}; "
                  f"the harness refuses rather than guessing one (no G2P "
                  f"fallback). This line's end-rhyme is UNKNOWN, not absent.")
    elif fin_unread:
        reason = (f"end word {final!r} reads on its LAST piece "
                  f"({fin_read[-1] if fin_read else '?'}), which is the rhyme "
                  f"word, but {len(fin_unread)} earlier piece(s) of the same "
                  f"token are not in the lexicon "
                  f"({', '.join(sorted(fin_unread))}); the anchor is right "
                  f"and the LABEL overstates what was read.")
    elif interior:
        reason = (f"end word {final!r} is readable, but "
                  f"{len(interior)} interior token(s) are not "
                  f"({', '.join(sorted(interior))}); a multi-syllable anchor "
                  f"reaching back past one of them is reading a line with a "
                  f"hole in it.")
    rec = {"text": text, "final_token": final,
           "readable": not final_unreadable,
           "final_unreadable": final_unreadable,
           "final_unreadable_cause": cause,
           "final_unread_pieces": fin_unread,
           "unreadable": unreadable, "interior_unreadable": interior,
           "reason": reason}
    if scheme == "v2":
        # Every numeral token the line could not read, end word or not; a
        # v1 record has no such tokens and keeps its pre-batch shape.
        rec["numeral_tokens"] = [t for k, t in enumerate(toks) if has_numeral(t)
                                 and not _declared_token(lex, k, t)]
    return rec


def _declared_token(lex, index, word):
    """-> True when a declared reading binds `word` at token `index` of the
    line `lex` is scoped to (`for_line`)."""
    reader = lex.for_token(index) if hasattr(lex, "for_token") else lex
    choice = getattr(reader, "_pronunciation_choice", None)
    return bool(choice) and choice["word"] == word


def readability_records(lex, lines, anchors=None):
    """`line_readability` over a list, with 1-based line numbers attached."""
    out = []
    for i, line in enumerate(lines):
        rec = line_readability(lex, line,
                               anchors[i] if anchors is not None else None)
        rec["line"] = i + 1
        out.append(rec)
    return out


def refusals_for_pairs(records, pairs):
    """Which of `pairs` (0-based `(i, j)`) cannot be judged, and why.

    A pair is REFUSED when either side's end word is unreadable. Refused pairs
    are not violations and must never be counted as any: the denominator of a
    violation rate is the pairs that were JUDGED.
    """
    out = []
    for i, j in pairs:
        bad = [r for r in (records[i], records[j]) if r["final_unreadable"]]
        if bad:
            out.append({
                "lines": (i + 1, j + 1),
                "endwords": (records[i]["final_token"],
                             records[j]["final_token"]),
                "unreadable": [r["final_token"] for r in bad],
                "reason": bad[0]["reason"],
            })
    return out


def _phone_owners(lex, words):
    """Which WORD each phone of `words` came from -> list of word indices.

    A mirror of `Lexicon.transcribe(..., phrase_final=False)` that keeps the
    provenance that method discards. It is a mirror rather than a rewrite of
    `transcribe` because `transcribe` is on the shipped path and the sonnet
    oracle is calibrated against it; the caller checks that this returns
    exactly as many owners as `transcribe` returned phones and DROPS the
    provenance if it does not, so a future divergence costs a report line
    rather than a mislabelled span.
    """
    owners = []
    weak_always, weak_nonfinal = weak_sets(lex)
    for k, w in enumerate(words):
        reader = lex.for_token(k) if hasattr(lex, "for_token") else lex
        for piece in (reader.word_pieces(w) if hasattr(reader, "word_pieces") else re.split(r"[-\u2011]", w)):
            if not piece:
                continue
            p, _ = reader.transcribe_word(piece)
            lw = piece.lower()
            if lw in weak_always or lw in weak_nonfinal:
                pass          # stress rewrite does not change the phone count
            owners.extend([k] * len(p))
    return owners


HYPHEN_SPLIT = re.compile(r"[-‑]")


def token_pieces(lex, token):
    """A hyphenated token -> (pieces READ, pieces NOT read).

    `Lexicon.transcribe` splits a token on its hyphens and looks each piece up
    on its own, so a compound whose pieces do not all read still yields
    phones -- from the pieces that do. Nothing downstream could see that:
    `line_anchors` found an anchor, `line_readability` set
    `final_unreadable = False`, and the span's own provenance recorded the
    WHOLE token as the word it covered.

    MEASURED at commit `2f2d26c` over the 143 `corpus/song/eng_*.txt` files,
    151,894 line ends taken as `line_tokens`-non-empty lines outside the
    `#`/`---`/`[` markers (189,261 counting every non-blank line; at the time
    this was measured, `quality.readability.read_lines` did NOT exclude those
    markers and returned 188,805 -- FIXED 2026-08-12, and `read_lines` now
    returns 151,894 on the current corpus, THE SAME FIGURE, because as of
    2026-08-13 it calls `is_apparatus_line` rather than spelling the rule a
    second time. It carried its own `--- ` WITH A TRAILING SPACE for a day and
    returned 151,898 on that spelling: the difference is four Wordsworth
    epigraphs in `eng_british_felicia_hemans.txt` that open on FOUR hyphens,
    which `--- ` cannot match and `---` does -- doctrine 91, the count is a
    coordinate of the rendering, and a corpus cell was de-duplicating this
    corpus in the same round so it is pinned to a COMMIT and not to a
    date): **323 line ends
    have an unread piece inside an end token that yields phones**, and the
    split by WHICH piece is the triage:

      174 the LAST piece is unread, so any anchor would be built from an
          earlier one and the verdict would be on a string that is not the
          rhyme word -- `hill-zide` anchored on `hill`, `a-vound` on the
          participial `a-` whose only phone is a schwa. ANCHOR layer, a wrong
          answer, **and REFUSED as of 2026-08-11** (`unread_final_piece`,
          `quality/RESULTS_HYPHEN_REFUSAL.md`);
      149 an earlier piece is unread and the last one reads, so the anchor is
          on the right piece and only the LABEL overstates -- `threshing-floor`
          scored on `floor`. REPORT layer, and NOT refused: `span_kind`
          returns `substituted` and `span_label` prints both pieces.

    Three earlier figures and why they differ, because a fourth would
    otherwise appear next round (METHOD's own rule at doctrine 70's
    amendment). Cell U measured the union at **293** on a 189,985-line
    denominator and triaged all of it as ingestion. Cell AB re-cut it at
    **328 = 179 + 149** on 153,115. Cell AC's de-duplication took that to
    327 = 178 + 149 on 151,894 -- the CORPUS moved, not the rule. And the
    letterless guard above takes it to 323 = 174 + 149: `pie--'` and three
    like it were counting a closing quote as an unread piece. Every step is a
    coordinate, and only the last one is a correction.

    A PIECE WITH NO LETTER IS NOT A WORD AND IS NOT COUNTED (added 2026-08-11).
    `line_tokens` already requires a Latin letter of every token it emits, and
    this function has to agree with it or the two disagree about what a word
    is. `--` is an em dash the token regex glued in, so `pie--'` splits to
    `pie` and `'` and the bare quote was being recorded as an unread PIECE:
    four line ends (three in `eng_british_lewis_carroll.txt`, one in
    `eng_british_percy_bysshe_shelley.txt`) were counted as substitutions with
    nothing substituted, and under the refusal rule below they would have had
    a correct verdict withdrawn on the strength of a typesetter's punctuation.
    Doctrine 55's shape one layer down: before treating a mark as structure,
    ask whether it is evidence of the form or an artifact of the edition.
    """
    read, unread = [], []
    for p in (lex.word_pieces(token) if hasattr(lex, "word_pieces") else token.split("-")):
        # A numeral piece is a word that did not read, never an invisible one
        # (M1): `token_pieces('1-2')` was `([], [])`.
        if not p or not (LATIN_SCRIPT.search(p)
                         or (has_numeral(p) and _scheme_of(lex) == "v2")):
            continue
        ph, is_oov = lex.transcribe_word(p)
        (unread if (is_oov or not ph) else read).append(p)
    return read, unread


def unread_final_piece(lex, token):
    """The ANCHOR-layer half of `token_pieces` -> `(read, unread)` or
    `(None, None)`.

    True exactly when the token's LAST letter-bearing hyphen piece is not in
    the lexicon while an earlier one is, which is the case where an anchor
    built from what DID read is an anchor on a string that is not the rhyme
    word: `hill-zide` anchored on `hill`, `a-vound` on the participial `a-`.

    ONE definition, read by `line_anchors` (which refuses) and by
    `line_readability` (which records the cause). Two derivations of the same
    predicate is how a record and a behaviour drift apart, and this module's
    own docstring for `line_readability` says the record must be derived from
    the shipped path rather than beside it.

    `(None, None)` covers three different negatives and they are not
    distinguished here because none of them is this defect: the token has no
    hyphen, the last piece reads (that is the REPORT-layer half —
    `threshing-floor` anchored on `floor`, where the anchor is right and only
    the label overstates), or NOTHING in the token reads (already a refusal
    under the older rule, since `transcribe` then yields no phones at all).
    """
    if not token or not HYPHEN_SPLIT.search(token):
        return None, None
    pieces = [p for p in HYPHEN_SPLIT.split(token)
              if p and (LATIN_SCRIPT.search(p)
                        or (has_numeral(p) and _scheme_of(lex) == "v2"))]
    if len(pieces) < 2:
        return None, None
    read, unread = token_pieces(lex, token)
    if read and unread and pieces[-1] in unread:
        return read, unread
    return None, None


def _tag_span_words(sylls, phones, owners, words, lex=None):
    """Tag each syllable with the word its NUCLEUS came from.

    The nucleus, not the onset: `syllabify` maximises the onset of the next
    syllable, so consonants cross word boundaries and the only phone whose
    word is never in doubt is the vowel. Tagging is best-effort -- if the
    phone list and the owner list have drifted apart, nothing is tagged and
    `span_provenance` then returns None rather than a guess.

    `word_unread` is the hyphen half of the same idea: a span may name a token
    that is only partly the string it was built from, and a provenance record
    that cannot say so is the defect it exists to fix, one level down. See
    `token_pieces`.
    """
    nuclei = [i for i, ph in enumerate(phones) if split_phone(ph)[0] in VOWELS]
    if len(nuclei) != len(sylls) or len(owners) != len(phones):
        return
    total = {}
    for ni in nuclei:
        total[owners[ni]] = total.get(owners[ni], 0) + 1
    pieces = {}
    if lex is not None:
        for w in set(owners[ni] for ni in nuclei):
            tok = words[w]
            if HYPHEN_SPLIT.search(tok):
                pieces[w] = token_pieces(lex.for_token(w) if hasattr(lex, "for_token") else lex, tok)
    seen = {}
    for k, ni in enumerate(nuclei):
        w = owners[ni]
        seen[w] = seen.get(w, 0) + 1
        sylls[k]["widx"] = w
        sylls[k]["word"] = words[w]
        sylls[k]["syl_in_word"] = seen[w]
        sylls[k]["word_syllables"] = total[w]
        rd, un = pieces.get(w, (None, None))
        sylls[k]["word_read"] = tuple(rd) if rd is not None else ()
        sylls[k]["word_unread"] = tuple(un) if un is not None else ()
        # THE WORD'S OWN ONSET (2026-09-21, `MISSING.md` M-306). `syllabify`
        # maximises the onset of the next syllable across the word boundary,
        # so `about rain` reads `abou-train` and the anchor on `rain` carries
        # the onset [T, R]. Every rhyme channel wants that reading; the one
        # question that does not is IDENTITY -- rime riche asks whether the
        # bound WORDS agree on onset, and `rain`/`reign` do whatever the word
        # before them ends in. Measured before this tag: `rain ~ reign` and
        # `rite ~ write` screened plain RHYME while `vain ~ vein` screened
        # RIME_RICHE, on the same carrier lines, because the second carrier
        # ends in `about` and /t/+/r/ is a legal onset while /t/+/v/ is not.
        # The onset phones of syllable k are the phones between the previous
        # nucleus's coda and this nucleus; keep the ones this word owns.
        onset = sylls[k].get("onset") or []
        sylls[k]["onset_own"] = tuple(
            ph for idx, ph in zip(range(ni - len(onset), ni), onset)
            if 0 <= idx < len(owners) and owners[idx] == w)


def line_anchors(lex, text, promote=False, endpoint_pronunciations=None,
                 small_end=None):
    """All anchor readings of a line: the last word cycles through its
    dictionary pronunciation variants (homographs: live, wind, read).
    promote=True adds the metrically-promoted bare-final-syllable variant —
    licensed only by a declared metrical template (verification mode) — for
    an UNSTRESSED final after a stressed syllable only (owner, 2026-12-11);
    a final with its own stress is already an anchor of its own.

    On an unreadable end word this returns NO anchors -- it does not fall back
    to the preceding word. That much was always right (measured). What was
    wrong is that every caller threw the third return value away; see
    `line_readability`.

    Each syllable now carries the WORD it came from (`word`, `widx`,
    `syl_in_word`, `word_syllables`). These candidates are the k hypotheses
    `best_score` maximises over, and until the tags existed the winner could
    not say which words it had read -- so a mosaic reach like `get to go` was
    reported under the end word `go`. See `span_provenance`.
    """
    lex = lex.for_line(text) if hasattr(lex, "for_line") else lex
    scheme = _scheme_of(lex)
    words = line_tokens(text, strip_parens=lex.strip_parens, scheme=scheme)
    if scheme == "v2" and words:
        # A closing sung ad-lib is not the end word (`end_index`): the anchor
        # is read on the words up to the end word, the ad-lib after it is not
        # part of the end rhyme.
        words = words[:end_index(reader_line(text, lex.strip_parens, "v2").tokens) + 1]
    actual_last = raw_final_token(text, strip_parens=lex.strip_parens, scheme=scheme)
    if not words or words[-1] != actual_last:
        return [], actual_last or "", [actual_last] if actual_last else []
    last = actual_last
    if scheme == "v2":
        # The prefix is the line's own tokens, keyed by their own positions:
        # re-cutting `" ".join(words[:-1])` was not idempotent.
        prefix = words[:-1]
        pre_phones, _, pre_oov = (lex.transcribe_tokens(prefix, phrase_final=False)
                                  if prefix else ([], [], []))
    else:
        prefix = " ".join(words[:-1])
        pre_phones, _, pre_oov = (lex.transcribe(prefix, phrase_final=False)
                                  if prefix else ([], [], []))
    pre_owners = _phone_owners(lex, words[:-1]) if prefix else []
    if len(pre_owners) != len(pre_phones):
        pre_owners = None            # cannot attribute: refuse to guess
    lw = fold_apostrophes(last).lower().strip("'\".,;:!?()[]")
    # The consensus bridge narrows only this endpoint. Replacing a lexicon
    # entry would also change earlier occurrences of the same homograph.
    end_reader = lex.for_token(len(words) - 1) if hasattr(lex, "for_token") else lex
    variants = ((end_reader.pronunciation_variants(last)
                 if hasattr(end_reader, "pronunciation_variants") else end_reader.entries.get(lw, []))
                if endpoint_pronunciations is None else endpoint_pronunciations)
    oov = list(pre_oov)
    if not variants:
        p, _, oo = (end_reader.transcribe_tokens([last], start=len(words) - 1)
                    if scheme == "v2" and hasattr(end_reader, "transcribe_tokens")
                    else end_reader.transcribe(last))   # handles hyphenated compounds
        oov.extend(oo)
        variants = [p] if p else []
        # THE HYPHEN REFUSAL, 2026-08-11. `transcribe` splits a compound on
        # its hyphens and looks each piece up alone, so a token whose LAST
        # piece is missing from the lexicon still yields phones -- from the
        # earlier pieces. Every anchor built from those is an anchor on a
        # string that is NOT the rhyme word, and until now the harness scored
        # it, passed the band on it, and reported the line READABLE:
        # `hill-zide` anchored on `hill`, `a-vound` on the participial `a-`
        # whose only phone is a schwa. Doctrine 79 -- the honest output is a
        # refusal, and a refusal is not a failure. The price is measured in
        # `quality/RESULTS_HYPHEN_REFUSAL.md` on BOTH populations: zero on the
        # sonnet battery (no mandated sonnet pair reads on anything but its
        # last piece) and 174 line ends on the 143-file English song corpus,
        # 84 of them in one Dorset file (doctrine 67 -- a refusal rate is not
        # a tax, measure WHERE it falls).
        if unread_final_piece(end_reader, last)[0] is not None:
            variants = []
    anchors = []
    # A SMALL END WORD MAY BE SUNG STRESSED (owner ruling 2026-10-01): its
    # demoted readings come first, so `anchors[0]` -- what the calibrated
    # measurements read -- does not move, and its dictionary-stressed
    # readings follow as further hypotheses for `best_score`.
    # `small_end` asks for ONE of the two ("weak" or "stressed") so a caller
    # enumerating ways of singing the line can treat them as separate
    # readings; None (the default) offers both.
    _demote = weak_token(end_reader, lw, phrase_final=True)
    # A WORD WITH NO STRESS IN ITS ENTRY MAY BE HEARD STRESSED at the line's
    # end (owner ruling 2026-11-23), the same two hearings the other way
    # round: its dictionary reading is the weak one and stays first, and its
    # own vowel heard stressed follows (`sung_stressed_at_line_end`).
    _lift = not _demote and sung_stressed_at_line_end(end_reader, last)
    if _demote and small_end == "stressed":
        readings = [(var, False) for var in variants]
    elif _demote and small_end == "weak":
        readings = [(var, True) for var in variants]
    elif _lift and small_end == "stressed":
        readings = [(stressed_hearing(var), False) for var in variants]
    elif _lift and small_end == "weak":
        readings = [(var, False) for var in variants]
    else:
        readings = [(var, _demote) for var in variants]
        if _demote:
            readings += [(var, False) for var in variants]
        if _lift:
            readings += [(stressed_hearing(var), False) for var in variants]
    for var, demote in readings:
        v = list(var)
        if not syllabify(v):
            continue  # a vowelless final token cannot borrow the prefix nucleus
        if demote:
            v = [re.sub(r"[12]$", "0", ph) for ph in v]
        full = pre_phones + v
        sylls = syllabify(full)
        if not sylls:
            # An all-consonant CMUdict entry (`sh` -> `SH`, the interjection,
            # is the corpus case that found this: a censored 18th-century
            # name, `_Sh----_`, tokenizes to `sh`) has phones but no vowel
            # nucleus, so `syllabify` finds no syllable to anchor on. Without
            # this guard `starts` fell through to `[len(sylls) - 1] = [-1]`
            # and `sylls[-1:]` on an empty list silently produced an EMPTY
            # anchor -- not a refusal, a hollow reading that crashed the
            # first caller to index into it (`RhymeField.field`). A variant
            # with no syllables is exactly the "unreadable" case this
            # function's own docstring says returns no anchor; skip it the
            # same way, rather than let a phone list stand in for one.
            continue
        if pre_owners is not None:
            _tag_span_words(sylls, full,
                            pre_owners + [len(words) - 1] * len(v), words,
                            lex=lex)
        stressed = [i for i, s in enumerate(sylls)
                    if s["stress"] in (1, 2)]
        starts = stressed[-2:] if stressed else [len(sylls) - 1]
        for st in starts:
            anchors.append(sylls[st:])
    if promote:
        # metrical promotion: bare final syllable, stress promoted. ONLY AN
        # UNSTRESSED FINAL IS PROMOTED (owner, 2026-12-11: "Fix the grader"):
        # the printed rule (`plan._CLASS_RULES["PROMOTED_RHYME"]`) is "an
        # unstressed syllable that counts as stressed because it ends the line
        # and follows a stressed one", and `relations._promotable_final` asks
        # the same. A final that carries its own stress (résumé's M EY2,
        # daylight's L AY2 T) is already an anchor of its own (`starts` takes
        # the last stressed syllable), read as stressed with no promotion;
        # promoting it as well stood the pair in PROMOTED_RHYME beside RHYME.
        promoted = []
        for a in anchors:
            if len(a) >= 2 and a[-1]["stress"] == 0:
                last_syl = dict(a[-1])
                last_syl["stress"] = 1
                last_syl["promoted"] = True
                promoted.append([last_syl])
        anchors.extend(promoted)
    # dedup identical anchors
    seen, uniq = set(), []
    for a in anchors:
        key = tuple((s["nucleus"], tuple(s["coda"]), tuple(s["onset"]),
                     s["stress"]) for s in a)
        if key not in seen:
            seen.add(key)
            uniq.append(a)
    return uniq, last, oov


#: EVERY TAG `span_provenance` READS, named once so the guard and the body
#: cannot disagree about the set. `_tag_span_words` and `word_syllable_map`
#: are the two taggers and both write all six; a reader that writes fewer
#: gets `None` from `span_provenance`, which is its documented answer.
_PROVENANCE_KEYS = ("widx", "word", "syl_in_word", "word_syllables",
                    "word_read", "word_unread")


def span_provenance(anc):
    """Which WORDS a scored span covers -> dict, or None when it cannot say.

    None is returned for an anchor built outside `line_anchors` (the matrix
    evaluator does this) rather than a plausible guess, because a provenance
    record that is sometimes invented is worse than one that is sometimes
    absent -- the whole point of it is that it can be trusted.
    """
    if not anc:
        return None
    # THE GUARD TESTS EVERY KEY THE BODY READS, since 2026-08-23. It tested
    # `widx` alone and the body reads six, so a span tagged by a reader that
    # supplies `widx` and not the rest passed the gate and raised `KeyError`
    # three frames down, inside `best_score`. "Cannot say" is this function's
    # documented answer for an untagged span and a traceback is not a way of
    # saying it (doctrine 20); the one-key guard made the difference between
    # those two outcomes depend on WHICH tagger had run.
    if any(any(k not in s for k in _PROVENANCE_KEYS) for s in anc):
        return None
    runs = []
    for s in anc:
        if not runs or runs[-1]["widx"] != s["widx"]:
            runs.append({"widx": s["widx"], "word": s["word"],
                         "first_syllable": s["syl_in_word"],
                         "word_syllables": s["word_syllables"],
                         "read": tuple(s.get("word_read") or ()),
                         "unread": tuple(s.get("word_unread") or ()),
                         "syllables": 0})
        runs[-1]["syllables"] += 1
    return {"words": [r["word"] for r in runs],
            "text": " ".join(r["word"] for r in runs),
            "widx": [r["widx"] for r in runs],
            "runs": runs,
            "syllables": len(anc),
            "partial_word": runs[0]["first_syllable"] > 1,
            # A token whose hyphen pieces did not all read: the span's own
            # label names more STRING than was ever transcribed, which is this
            # module's defect inside a single word. `token_pieces`.
            "substituted": any(r["unread"] for r in runs),
            "unread": tuple(p for r in runs for p in r["unread"]),
            "endword_only": len(runs) == 1}


def span_label(prov):
    """A span as a reader can check it: the words, and how much of the FIRST
    one the span actually reaches.

    `receipt` scored on its last syllable is not the same evidence as
    `receipt` scored whole, and printing the bare word for both is this
    file's own defect one level down. A leading `-` marks a span that starts
    inside its first word, and the bracket says which word and how much of it
    -- naming the word, because `-enjoys it (1 of 2)` is ambiguous about
    which of the two words the fraction describes.
    """
    if prov is None:
        return "?"
    if not prov["runs"]:
        return "?"
    words = list(prov["words"])
    if prov["partial_word"]:
        words[0] = "-" + words[0]
    lab = " ".join(words)
    if prov["partial_word"]:
        r = prov["runs"][0]
        lab += (f" [last {r['syllables']} of {r['word_syllables']} syllables"
                f" of {r['word']!r}]")
    # The hyphen case, printed at the SAME place, because a reader shown
    # `hill-zide` has no way to know the harness read `hill`. The word that
    # was actually transcribed is named; the pieces that were not are named
    # too, since which piece failed is the whole triage (`token_pieces`).
    for r in prov["runs"]:
        if r["unread"]:
            lab += (f" [read as {' '.join(r['read']) or 'nothing'!s}: "
                    f"{', '.join(r['unread'])} not in the lexicon, "
                    f"inside {r['word']!r}]")
    return lab


#: How a scored span stands to the END WORD a report prints beside it.
#: These FIVE names are the partition adversary 7 measures over; they are
#: exhaustive and disjoint by construction in `span_kind`. (~~four~~ — this
#: comment said four above five constants, under a function whose own
#: docstring says five, `MISSING.md` M-137; corrected 2026-09-06.)
SPAN_EXACT = "exact"          #: the span IS the end word, whole
SPAN_PART = "part"            #: the span is INSIDE the end word (anchor cut)
SPAN_REACH = "reach"          #: the span reaches back PAST the end word
SPAN_SUBSTITUTED = "substituted"     #: the token did not all read (hyphen)
SPAN_UNATTRIBUTED = "unattributed"   #: no provenance; nothing may be claimed

#: The order the kinds are checked in, worst first. Exhaustive and disjoint.
#: `span_kind` ITERATES THIS TUPLE (M-137, 2026-09-06): until then it
#: hard-coded the same order as a chain of `if`s and this constant had one
#: reference in the repository, its own definition — the precedence of a live
#: five-way decision, declared and consulted by nothing, free to drift from
#: the code that enforced it. The predicate for each kind sits beside its
#: name in `_SPAN_KIND_TESTS`; the tuple is the order they are asked in, and
#: the two are held equal at import.
SPAN_KINDS = (SPAN_UNATTRIBUTED, SPAN_SUBSTITUTED, SPAN_REACH, SPAN_PART,
              SPAN_EXACT)

#: kind -> does this provenance record fall in it, ASKED IN `SPAN_KINDS`
#: ORDER. Each test may assume every earlier kind answered no, which is why
#: only the first handles `None`. The last is the exhaustive remainder.
_SPAN_KIND_TESTS = {
    SPAN_UNATTRIBUTED: lambda p: p is None,
    SPAN_SUBSTITUTED: lambda p: bool(p.get("substituted")),
    SPAN_REACH: lambda p: not p["endword_only"],
    SPAN_PART: lambda p: bool(p["partial_word"]),
    SPAN_EXACT: lambda p: True,
}
if tuple(_SPAN_KIND_TESTS) != SPAN_KINDS:      # one order, stated once
    raise RuntimeError("SPAN_KINDS and _SPAN_KIND_TESTS disagree about the "
                       "kinds or their order: %r vs %r"
                       % (SPAN_KINDS, tuple(_SPAN_KIND_TESTS)))


def span_kind(prov):
    """-> which of the five SPAN_* names describes this span.

    The question is not "is this mosaic". It is the reporting question: **may
    a reader be shown the end word as the evidence for this number?** Four
    ways the answer is no, and they are different defects:

      `substituted` — a hyphenated token did not all read, so the label names
        a string the harness never transcribed: `hill-zide` is anchored on
        `hill`. Ranked worst because the other three name the right string
        and get its extent wrong, while this one names a different string.
        See `token_pieces` for the 328 measured instances and their split;
      `reach` — the span covers MORE than the end word (`get to go`), so the
        printed word is one member of the evidence and the number is not
        about it alone;
      `part`  — the span covers LESS (`-ceipt` of `receipt`), so the printed
        word claims evidence that was never compared;
      `unattributed` — the anchor was not built by `line_anchors`, so there is
        nothing to check the claim against and a guess would be worse than a
        refusal (`span_provenance`). Ranked first because it is the only one
        where the answer is "cannot tell" rather than a defect (doctrine 28).

    `part` is the common case and it is not a bug — it is the declared anchor
    rule, visible. It is still a case where the printed label and the compared
    span are different objects, and doctrine 45 is about saying so.
    """
    for kind in SPAN_KINDS:
        if _SPAN_KIND_TESTS[kind](prov):
            return kind
    raise AssertionError("SPAN_KINDS is not exhaustive")   # unreachable


def _norm_word(w):
    """A word as `line_tokens` would leave it, for comparing a printed label
    against a span's own record of what it covered."""
    return fold_apostrophes(w or "").lower().strip("'\".,;:!?()[]")


class Attribution(dict):
    """WHICH two spans produced a number — one immutable record.

    A dict subclass so every existing reader keeps working, and FROZEN after
    construction so the record cannot be edited into agreement with whatever
    a caller wished it said. `span_provenance` already refuses to invent a
    provenance; a mutable record would let one be invented a step later.

    Reachable as attributes rather than only as keys, because the two
    questions a report has to answer -- `exact` (may I print the end words as
    the evidence?) and `differs` (must I print the spans instead?) -- are
    derived, and a derived value stored as a bare key is a value someone
    recomputes differently. Doctrine 45.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._frozen = True

    # -- frozen -----------------------------------------------------------
    # `_frozen` is set at the END of __init__ and read with getattr(...,
    # False). ~~so copy/pickle -- which build the object without calling
    # __init__ and then fill it -- still work.~~ STRUCK 2026-09-06 (M-253):
    # that was true of pickle and FALSE of `copy.deepcopy`, whose
    # `_reconstruct` applies the instance state (`_frozen = True`) BEFORE it
    # re-inserts the items with `y[key] = value`, so the guard fired on the
    # copy. Nothing had ever deep-copied one: the first record to carry an
    # `Attribution` — the verdict dict, so a renderer could read the
    # judging spans off the verdict instead of the end-word matrix — met
    # `quality/replay_memo.py`'s memo, which deep-copies every result it
    # stores, and the whole `revise` verb died in `TypeError`. The three
    # methods below make the sentence true by construction: an immutable
    # record IS its own copy (what `deepcopy` already does for every atom),
    # and any reconstruction goes through `__init__`, so the freeze lands
    # last. The guard against a LATER caller rewriting the record — the
    # only way it could lie — is unchanged.
    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __reduce__(self):
        return (self.__class__, (dict(self),))

    def _locked(self):
        if getattr(self, "_frozen", False):
            raise TypeError(
                "Attribution is frozen: a provenance record that can be "
                "edited after the fact is a provenance record that can be "
                "invented. Build a new one.")

    def __setitem__(self, k, v):
        self._locked()
        super().__setitem__(k, v)

    def __delitem__(self, k):
        self._locked()
        super().__delitem__(k)

    def update(self, *a, **kw):
        self._locked()
        super().update(*a, **kw)

    def pop(self, *a):
        self._locked()
        return super().pop(*a)

    def popitem(self):
        self._locked()
        return super().popitem()

    def clear(self):
        self._locked()
        super().clear()

    def setdefault(self, *a):
        self._locked()
        return super().setdefault(*a)

    # -- the reporting questions ------------------------------------------
    @property
    def kinds(self):
        return (self["kind_a"], self["kind_b"])

    @property
    def exact(self):
        """-> True when BOTH spans are exactly their end word, whole, so a
        report may print the two end words as the evidence."""
        return self["kind_a"] == SPAN_EXACT and self["kind_b"] == SPAN_EXACT

    @property
    def differs(self):
        """-> True when the pair a report would print is NOT the pair that
        was compared. The measured quantity of adversary 7."""
        return not self.exact

    @property
    def mosaic(self):
        return self["mosaic"]

    @property
    def tied(self):
        """-> True when the named span is ONE OF SEVERAL at the maximum."""
        return self["tied_at_max"] > 1

    def claims(self, word_a, word_b):
        """-> True when `word_a`/`word_b` really are what was compared.

        The check a report line makes about itself. Two words and a number on
        one line is an assertion; this is the assertion, evaluated.
        """
        return (self._side(self["a"], word_a)
                and self._side(self["b"], word_b))

    @staticmethod
    def _side(prov, word):
        if prov is None or word is None:
            return False
        return (span_kind(prov) == SPAN_EXACT
                and _norm_word(prov["words"][0]) == _norm_word(word))

    def note(self):
        return spans_note({"spans": self})


class Scored(dict):
    """A score and the two spans that produced it, as ONE object.

    Adversary 7's floor was "every score carries the two spans that produced
    it". Carrying them as a KEY on a plain dict meets the words and not the
    point: a key is a flag, and this file's own history is a list of flags
    nobody read. `check_scheme` copied `s["total"]` into a field called
    `score` and left the provenance behind in a sibling field; the violation
    tuples carried the float alone; `battery.py` then printed `it / it` twice
    in its failing-pair table, and both were `enjoys it` ~ `destroys it`.

    So the TYPE is the marker, exactly as `Readings` is a frozenset rather
    than a list-with-a-flag and `FitRefusal.__bool__` RAISES rather than
    being quietly falsy. `best_score` returns a `Scored`; `score` returns a
    plain dict; the difference between "this number came out of a search over
    k hypotheses" and "this number is one comparison" is now visible to
    `isinstance` rather than to whoever remembers to look for a key.

    Two hostilities, both aimed at separation rather than at reading:

      - `spans` cannot be removed, and cannot be replaced by anything that is
        not an `Attribution`. A caller may not strip the provenance and hand
        on a number that looks the same;
      - `str()` renders the number WITH its provenance, so a consumer that
        formats the object rather than digging out `["total"]` cannot print a
        bare number by accident.

    Everything a reader did before still works: `s["total"]`, `s["relations"]`,
    `s["flags"]`, `s["spans"]["a"]`. Nothing about the verdict moves; this is
    a reporting change and `battery.py` is the pin on that (test 7 of
    `quality/test_spans.py`).
    """

    def __setitem__(self, k, v):
        if k == "spans" and not isinstance(v, Attribution):
            raise TypeError(
                "Scored['spans'] must be an Attribution: replacing it with a "
                "plain value is how a provenance record stops being one.")
        super().__setitem__(k, v)

    def __delitem__(self, k):
        if k == "spans":
            raise TypeError(
                "a Scored cannot be separated from its spans -- that "
                "separation IS the defect (BACKLOG 1.2, doctrine 45)")
        super().__delitem__(k)

    def pop(self, k, *a):
        if k == "spans":
            raise TypeError(
                "a Scored cannot be separated from its spans -- that "
                "separation IS the defect (BACKLOG 1.2, doctrine 45)")
        return super().pop(k, *a)

    @property
    def total(self):
        return self["total"]

    @property
    def relations(self):
        return self["relations"]

    @property
    def spans(self):
        """-> the `Attribution`. Never None on a `Scored`: an anchor with no
        word tags gives an Attribution whose sides are None, which is a
        REFUSAL to attribute and not an absent record."""
        return self["spans"]

    def claims(self, word_a, word_b):
        return self.spans.claims(word_a, word_b)

    def __str__(self):
        note = spans_note(self)
        head = f"{self['total']}  {relation_label(self)}"
        return f"{head}   {note}" if note else head


def spans_note(s):
    """The provenance of a `best_score` number, as one printable line.

    Doctrine 45: a checker that silently picks a coordinate is making a claim
    it never states. `best_score` picks ONE span pair out of k, and every
    consumer printed the resulting number beside the two END WORDS -- which
    are not in general what was compared. `go/receipt 0.579 RHYME` was
    `get to go` ~ the last syllable of `receipt`.

    Doctrine 56 is the other half: a max over k hypotheses needs a null under
    the same search, and k has to be recorded before that null can be built.
    Returns "" when there is nothing to report (no `spans` key).
    """
    sp = (s or {}).get("spans")
    if not sp:
        return ""
    note = (f"scored on: {span_label(sp['a'])}  ~  {span_label(sp['b'])}"
            f"   (best of k={sp['search_k']}")
    if sp["tied_at_max"] > 1:
        note += f", {sp['tied_at_max']} tied at the max"
    note += ")"
    if sp["mosaic"]:
        which = ("both sides" if sp["mosaic_a"] and sp["mosaic_b"]
                 else "left" if sp["mosaic_a"] else "right")
        note += (f"   MOSAIC ({which}): the winning span reaches back past "
                 f"the end word")
    if sp.get("substituted"):
        which = ("both sides"
                 if sp.get("substituted_a") and sp.get("substituted_b")
                 else "left" if sp.get("substituted_a") else "right")
        note += (f"   SUBSTITUTED ({which}): a hyphen piece of the token "
                 f"never reached the lexicon, so the label names a string "
                 f"the harness did not read")
    return note


def report_pair(s, word_a, word_b, indent="        "):
    """A score, the two words a caller wants to print beside it, and the
    CHECK that those two words are what produced it -> lines of text.

    The one sanctioned way to render a number next to a pair of words. It
    exists because the defect was never that the provenance was unavailable
    after `best_score` recorded it -- it was that a consumer holding both
    printed only one, and nothing in the shape of the data objected. Here the
    label and the evidence are rendered by the same call, and when they are
    not the same thing the line says which is which:

        (go/receipt): 0.579  RHYME
            NAMED PAIR IS NOT THE EVIDENCE: left reaches past `go`,
            right is part of `receipt`
            scored on: get to go  ~  -receipt [last 1 of 2 syllables ...]

    Returns a list of lines, first line unindented, so callers keep their own
    prefixes. Doctrine 24's shape: it RELABELS the line rather than
    suppressing the number, because the mosaic reach is correct behaviour and
    only the report was wrong.
    """
    head = f"({word_a}/{word_b}): {s['total']}  {relation_label(s)}"
    sp = (s or {}).get("spans")
    if not sp:
        return [head]
    out = [head]
    claimed = (sp.claims(word_a, word_b) if isinstance(sp, Attribution)
               else True)
    if not claimed:
        why, loud = [], False
        for which, prov, word in (("left", sp["a"], word_a),
                                  ("right", sp["b"], word_b)):
            k = span_kind(prov)
            if k == SPAN_SUBSTITUTED:
                why.append(f"{which} `{word}` was read as "
                           f"`{' '.join(prov['runs'][-1]['read'])}` "
                           f"({', '.join(prov['unread'])} unread)")
                loud = True
            elif k == SPAN_REACH:
                why.append(f"{which} reaches past `{word}`")
                loud = True
            elif k == SPAN_UNATTRIBUTED:
                why.append(f"{which} cannot be attributed")
                loud = True
            elif k == SPAN_PART:
                why.append(f"{which} is part of `{word}`")
            elif _norm_word(prov["words"][0]) != _norm_word(word):
                why.append(f"{which} is `{prov['words'][0]}`, not `{word}`")
                loud = True
        # THE BANNER IS GRADED AND THE MEASUREMENT IS NOT. `part` alone --
        # the declared anchor cut, `-again` of `again` -- is 380 of the
        # sonnets' 1014 judged pairs, so banging a NOT THE EVIDENCE drum on
        # every one of them would train a reader to skip the line that
        # matters. It is still counted as not-claimed by `spans_claim`, and
        # the anchor cut is still printed in the span label below. Doctrine
        # 91: the count is a coordinate of the RENDERING, so the rendering
        # says less than the count and the two are named separately rather
        # than reconciled by quietly dropping cases.
        if why and loud:
            out.append(f"{indent}NAMED PAIR IS NOT THE EVIDENCE: "
                       + ", ".join(why))
    note = spans_note(s)
    if note:
        out.append(f"{indent}{note}")
    return out


def best_score(ancs_a, ancs_b, decl, word_a=None, word_b=None, profile=None):
    """Max score over pronunciation variants of both sides — and a record of
    WHICH pair of spans produced the number, in the SAME object.

    The selection is unchanged (first strict maximum wins, so no verdict
    moves); what is added is that the return value is a `Scored` carrying an
    `Attribution`, naming the winning span pair, the words each covers, and
    the size of the search it won. Without it a consumer can only print the
    end words, and when the winner is an interior mosaic reach those name a
    pair that had nothing to do with the number. BACKLOG 1.2 / adversary 7.
    """
    cand_a = ancs_a or [[]]
    cand_b = ancs_b or [[]]
    best, won, ties, k = None, (None, None), 0, 0
    rel_totals = {}
    for aa in cand_a:
        for ab in cand_b:
            k += 1
            s = score(aa, ab, decl, word_a, word_b, profile=profile)
            # EVERY reading counts toward the relations the pair stands in:
            # a relation one pronunciation or span supports is not thrown
            # away because another comparison scored higher.
            for r in s["relations"]:
                if r not in rel_totals or s["total"] > rel_totals[r]:
                    rel_totals[r] = s["total"]
            if best is None or s["total"] > best["total"]:
                best, won, ties = s, (aa, ab), 1
            elif s["total"] == best["total"]:
                ties += 1
    if best is None:
        return best
    best = dict(best)
    if NO_ANCHOR in rel_totals and len(rel_totals) > 1:
        rel_totals.pop(NO_ANCHOR)
    best["relations"] = frozenset(rel_totals)
    best["relation_totals"] = rel_totals
    pa, pb = span_provenance(won[0]), span_provenance(won[1])
    mosaic_a = bool(pa and not pa["endword_only"])
    mosaic_b = bool(pb and not pb["endword_only"])
    out = Scored(best)
    dict.__setitem__(out, "spans", Attribution({
        "a": pa, "b": pb,
        "anchor_a": won[0], "anchor_b": won[1],
        # doctrine 56: k is the size of the search the max was taken over.
        # Recording it is the precondition for a null under the same search
        # (`quality/search_null.py` is that null, M-135), and `candidates_a`
        # / `candidates_b` are its two FACTORS — the side-searches whose
        # product k is — which `search_null.search_shape` reports apart.
        # ~~`beat` is how many candidates the winner beat~~ — struck 2026-09-06
        # (M-137): `k - 1` was stored as a bare key that no production path
        # read, a derived value banked beside its own derivation, which this
        # class's docstring names as the defect. Removed rather than kept.
        "search_k": k,
        "candidates_a": len(cand_a), "candidates_b": len(cand_b),
        # A tie means the named span is ONE of several that produce this
        # number, so the report has to say so rather than pick in silence.
        "tied_at_max": ties,
        "mosaic_a": mosaic_a, "mosaic_b": mosaic_b,
        "mosaic": mosaic_a or mosaic_b,
        # The hyphen half: the label names a string that was not all read.
        "substituted_a": bool(pa and pa["substituted"]),
        "substituted_b": bool(pb and pb["substituted"]),
        "substituted": bool((pa and pa["substituted"])
                            or (pb and pb["substituted"])),
        # The reporting verdict, computed HERE so every consumer reads the
        # same one. `kind_*` is the five-way partition adversary 7 sweeps.
        "kind_a": span_kind(pa), "kind_b": span_kind(pb),
    }))
    return out


# ---------------------------------------------------------------------------
# Comparator d — multi-channel, graded, band-passed
# ---------------------------------------------------------------------------

def vowel_sim(a, b):
    if a == b:
        return 1.0
    fa, fb = VOWELS[a], VOWELS[b]
    d = (0.35 * abs(fa[0] - fb[0]) + 0.45 * abs(fa[1] - fb[1])
         + 0.10 * (fa[2] != fb[2]) + 0.15 * (fa[3] != fb[3])
         + 0.10 * (fa[4] != fb[4]))
    return max(0.0, 1.0 - d)


def cons_sim(a, b):
    if a == b:
        return 1.0
    ca, cb = CONSONANTS[a], CONSONANTS[b]
    key = (ca[2], cb[2]) if (ca[2], cb[2]) in MANNER_DIST else (cb[2], ca[2])
    d = (0.30 * (ca[0] != cb[0]) + 0.25 * abs(ca[1] - cb[1])
         + 0.45 * MANNER_DIST.get(key, 1.0))
    return max(0.0, 1.0 - d)


def cluster_sim(a, b):
    """Align two consonant clusters, Needleman-Wunsch, similarity 0..1."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    n, m = len(a), len(b)
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            dp[i][j] = max(dp[i - 1][j - 1] + cons_sim(a[i - 1], b[j - 1]),
                           dp[i - 1][j], dp[i][j - 1])
    return 2.0 * dp[n][m] / (n + m)





def spelled_rime(word, stress_from_end=None):
    """-> the ORTHOGRAPHIC rime: the spelling from THE RHYMING SYLLABLE's
    vowel letters to the end. hair -> 'air', chair -> 'air', stove ->
    'ove', prayer -> 'ayer', sown -> 'own', bone -> 'one' — and with the
    stress anchor, silver -> 'ilver' against deliver -> 'iver'.

    THE HOMEOTELEUTON PREDICATE (owner's rule, 2026-08-18): two admitted
    rhyme partners whose spelled rimes are IDENTICAL found each other by
    pattern-matching the ending — the laziest class there is, ranked
    beneath every frequency judgment and banned outright, whatever the
    corpus says. This is a fact about SPELLING on purpose: same-sound
    different-spelling pairs (bone/sown, prayer/hair) are where a writer
    has actually reached, and they are judged by the frequency tier
    instead. y counts as a vowel letter (day/way share 'ay'); w does not
    (sown's rime is 'own'). Consulted on mandated pairs the grade found
    SATISFIED — standing in any admitted relation, coarse or schema — so an
    eye-rhyme (come/home) reaches it only when its sound stands in some
    relation, and is then banned by its spelling like any other.

    `stress_from_end` anchors the rime at the RHYMING syllable, counted in
    vowel groups from the end (1 = the last), exactly as the approved
    definition says — "the string from the rhyming syllable's vowel
    letters to the end". Without it the rime anchors at the last vowel
    group, WHICH OVER-REACHES on feminine rhymes: silver/deliver would
    share '-er' and the entire unstressed -er/-ing/-ed rhyme space would
    be one banned class — precisely the "closing rhyme classes" the owner
    ruled out. Callers with a lexicon derive it from the anchor rule the
    whole harness already uses (last primary stress; see
    `Reviser._spelled_rime`); the bare form is exact for every monosyllable
    and every word stressed on its last full vowel group, which is all 19
    cases the rule was argued on. Silent final -e never counts as a group
    of its own (stove/bone/make fold), so groups approximate SPOKEN
    syllables and the from-end count transfers.
    """
    w = fold_apostrophes(str(word)).lower().strip("'\"“”‘’.,;:!?()[]-")
    # a marked letter is its plain letter, as the reader's fold reads it
    # (MARKED_LETTER_RULE): tr\u00e8s ends as tres does.
    letters = [c for c in unicodedata.normalize("NFD", w)
               if c.isalpha() and unicodedata.category(c) != "Mn"]
    w = "".join(letters)
    if not w:
        return ""
    vowels = set("aeiouy")
    groups = []          # (start, end) of maximal vowel-letter runs
    i = 0
    while i < len(w):
        if w[i] in vowels:
            j = i
            while j < len(w) and w[j] in vowels:
                j += 1
            groups.append((i, j))
            i = j
        else:
            i += 1
    if not groups:
        return w
    # word-final silent -e: an 'e'-only final group at the very end, with a
    # consonant between it and an earlier vowel group (stove, bone, make) —
    # folded BEFORE the from-end count, so it is never a syllable.
    if (len(groups) >= 2 and groups[-1][1] == len(w)
            and set(w[groups[-1][0]:groups[-1][1]]) == {"e"}
            and groups[-2][1] < groups[-1][0]):
        groups = groups[:-1]
        groups[-1] = (groups[-1][0], len(w))  # extend through the folded e
    k = 1 if stress_from_end is None else max(1, int(stress_from_end))
    start = groups[-k][0] if k <= len(groups) else groups[0][0]
    return w[start:]


def admits(s, theta, relations=None, cuts=None):
    """Does this scored pair stand in ANY allowed relation at its cut?

    `bool(admitted_relations(...))`: the pair satisfies when at least one
    relation it stands in is allowed and its total clears that relation's
    cut (`cuts[rel]`, else `theta`). `relations` narrows which relations
    may count — `Declaration.admit` when a declaration is in play; None
    means every one of ADMITTABLE_RELATIONS. A declared set is validated
    by the Declaration, not re-checked here.
    """
    return bool(admitted_relations(s, theta, relations, cuts))


def relation_label(s_or_rels):
    """-> the relations a pair stands in, printable: `ASSONANCE+RHYME`, or
    `NO_RELATION` for none. A display of the SET, never a choice from it.

    A schema the registry DISOWNS (`relations.disowned`: `normative`
    forbidden or deprecated -- today homoioteleuton, trite rhyme, cynghanedd
    sain drosgl, fourth lift must not alliterate) is left out of the label
    (#671 row 7, under #627 D6). It still holds of the pair and the data
    still carries it; what changes is that no report writes a judgement the
    system has disowned onto the writer's two words. A pair whose ONLY
    relations are disowned prints `NO_ATTESTED_RELATION`, never
    `NO_RELATION`, which would say it stands in nothing."""
    rels = (s_or_rels.get("relations", ()) if isinstance(s_or_rels, dict)
            else (s_or_rels or ()))
    if not rels:
        return "NO_RELATION"
    from quality.relations import disowned as _disowned
    shown = [r for r in rels if not _disowned(r)]
    return "+".join(sorted(shown)) if shown else "NO_ATTESTED_RELATION"


def relation_totals(s):
    """-> {relation: scalar} — the best total at which the pair stands in
    each relation it stands in. A plain `score()` has one total for all of
    them; a `best_score()` search keeps, per relation, the best comparison
    that supports THAT relation."""
    if s is None:
        return {}
    rt = s.get("relation_totals")
    if rt is not None:
        return rt
    return {r: s["total"] for r in s.get("relations", ())}


def admitted_relations(s, theta, relations=None, cuts=None):
    """-> the set of relations this scored pair satisfies at the cuts.

    A pair is judged in EVERY relation it stands in, each at its own cut
    (`cuts[rel]`, else `theta`); the answer is the set, never one label.
    `relations` narrows which relations may count (None = every admittable
    relation)."""
    if s is None:
        return frozenset()
    allowed = ADMITTABLE_RELATIONS if relations is None else relations
    cuts = cuts or {}
    return frozenset(r for r, t in relation_totals(s).items()
                     if r in allowed and t >= cuts.get(r, theta))


#: The default-admit tail `unadmitted_reason` printed before 2026-10-27, and
#: the one it prints now. A held run's journal hashes the question it asked,
#: and that question quotes this tail (`LEGACY_QUESTION_RENDERINGS`).
_UNADMITTED_DEFAULT_TAIL = ("no registry type holds at its bound words, and "
                            "none of the relations it stands in is admitted")
_UNADMITTED_DEFAULT_TAIL_BEFORE = (
    "none of the relations it stands in is in the declared admit set "
    f"{sorted(ADMITTABLE_RELATIONS)}")


def unadmitted_reason(s, decl):
    """-> the sentence for a pair that stands in NO admitted relation at its
    cut, saying WHICH of the two it is: none of the relations the pair
    stands in is in `decl.admit`, or each admitted one it stands in is
    below its own cut (named, with the total that supports it)."""
    head = (f"{relation_label(s)}: no admitted relation at its cut "
            f"(theta_rhyme={decl.theta_rhyme}; per-relation cuts "
            f"{dict(decl.theta_by_relation)})")
    rt = relation_totals(s)
    adm = sorted(r for r in rt if r in decl.admit)
    if not adm and admit_is_default(decl):
        # 2026-10-27 (end-of-day plan, #519 6448819660): ~~"none of the
        # relations it stands in is in the declared admit set [the five
        # basic names]"~~ — under the default every registry type is asked
        # too, so the failure is stated over all of them, not as five names.
        return f"{head} — {_UNADMITTED_DEFAULT_TAIL}"
    if not adm:
        return (f"{head} — none of the relations it stands in is in the "
                f"declared admit set {sorted(decl.admit)}")
    return (f"{head} — below the cut of every admitted relation it stands "
            f"in: " + ", ".join(
                f"{r} {rt[r]} < "
                f"{decl.theta_by_relation.get(r, decl.theta_rhyme)}"
                for r in adm))


def admits_decl(s, decl, relations=None):
    """`admits` at a Declaration's own admit set and per-relation cuts."""
    return admits(s, decl.theta_rhyme,
                  relations=(frozenset(decl.admit) if relations is None
                             else relations),
                  cuts=decl.theta_by_relation)


def theta_for(s, decl):
    """-> the cut THIS pair is judged at. Given a relation NAME, that
    relation's cut (`decl.theta_by_relation`, else `decl.theta_rhyme`);
    given a scored pair, the LOWEST cut among the relations it stands in.

    A SEPARATE FUNCTION RATHER THAN A PARAMETER OF `admits()`, deliberately.
    `admits()` is ONE predicate with ONE definition and twenty callers, most
    of them asking a question that is not a mandate verdict — a candidate
    FIELD, a collision cut, a rhyme GRAPH, a negative control. Folding the
    per-relation cut into it would move all twenty at once, which is doctrine
    1 broken in the other direction: one name answering two questions.

    **AND THE HAZARD OF THE OTHER SHAPE IS ON THE RECORD RATHER THAN GUESSED
    AT.** `MISSING.md` M-139 is the entry for a door that moved and left 17 of
    19 sites behind, so a coordinate only some callers read is exactly the
    defect shape this repository has already paid for. It is answered by
    NAMING the readers instead of hoping: the sites that read this are the
    MANDATE VERDICT sites and no others —

      `check_scheme`'s violation chain and its transitivity closure (here),
      `quality.revise.Reviser.grade`'s violation chain,
      `quality.revise.Reviser._field_split` (the `field_band="grader"` arm), whose own
        docstring promises it asks the verdict's question (M-139 fixed the
        same site for the same class of miss once already), and
      `quality.recover.recover`'s edge admit, which is the FOURTH and
        joined 2026-09-02: every edge it lays down is a band-passing pair
        BY CONSTRUCTION, so the cover it hands to `--groups=` is graded by
        the sites above and a flat cut here would build covers the grader
        then charges (`MISSING.md` M-138's own tail). It reads this ONLY
        when its caller declared no `theta`; a declared flat cut still wins,
        because that is a caller stating the coordinate.

    (each reads the cut through `theta_for`, `admits_decl` or
    `decl.theta_by_relation`; `negative_control.py` joined them 2026-09-22,
    reading the declaration's own cuts through `admits_decl`), and the sites
    that DO NOT read it, each because it is asking something else, are
    `redteam_band.py` (adversary 3's subject is the band itself and it says
    so), `_derive_mandate`'s clique graph (it takes its own `theta` as an
    argument and answers "which lines already rhyme", not "is this mandate
    satisfied"), and the collision cuts, which are a scalar question at
    `THETA_COLLISION` and not a band question at all.

    `quality/test_band.py` pins that list, so a new reader is a test change
    and not a silent one.
    """
    if s is None:
        return decl.theta_rhyme
    if isinstance(s, str):
        return decl.theta_by_relation.get(s, decl.theta_rhyme)
    # A pair stands in several relations, each with its own cut; the cut a
    # pair is judged at is the LOWEST among the relations it stands in.
    return min((decl.theta_by_relation.get(r, decl.theta_rhyme)
                for r in s.get("relations", ()) if r in ADMITTABLE_RELATIONS),
               default=decl.theta_rhyme)

#: THE UNINTENDED-RHYME CUT, and it lives HERE because two modules apply it to
#: the same question and one definition is the only thing that keeps them
#: equal. `check_scheme` below and `quality/revise.py`'s collision scan report
#: the SAME SET — every pair at or above this scalar that shares no group —
#: and `revise.py`'s own `COLLISION_CUT_IS_SCALAR_ONLY` finding says in as many
#: words that "the two constants must not drift". UNTIL 2026-08-16 NOTHING
#: STOPPED THEM: this module spelled a bare literal and `revise.py` declared a
#: second constant of its own, so a lot moving either moved exactly one. `quality/mutate.py`
#: QR6 is the proof rather than the worry — it raises the threshold to 1.1 to
#: check the constant is load-bearing, and against the old spelling it moved
#: `revise.py` ALONE, leaving the two halves of the repo reporting different
#: collision sets while every suite stayed green.
#:
#: NOT UNIFIED WITH EVERY OTHER 0.9 IN THIS FILE, and that is a decision and
#: not an oversight: `check_cynghanedd`'s llusg test also reads `>= 0.9` and is
#: a DIFFERENT QUESTION — does a final penult rhyme an earlier syllable in the
#: same line — which happens to have been given the same number. Binding it to
#: this name would make a Welsh-imitation rule move whenever the English
#: collision report was retuned (doctrine 1: one coordinate, one question).
THETA_COLLISION = 0.9

# `admits()` is defined ABOVE, beside RHYME_RELATIONS / ADMITTABLE_RELATIONS
# — one definition, one predicate. A second copy stood here until 2026-08-18
# and, being later in the file, silently SHADOWED the parameterized one: the
# `relations=` keyword raised TypeError on the first call. One question, one
# name, ONE definition (doctrine 1).


def nucleus_agrees(ta, tb, decl):
    """The nucleus channel's PREDICATE shapes: `identity` and `licensed`.

    The scalar shape is not here — it is the `min(vowel_sim(...))` in
    `channel_agreement`, unchanged, and ~~still the default~~ NOT the default
    since commit fa80a8f7 (2026-09-22): `Declaration.nucleus_agreement`
    defaults to `"licensed"`, the second shape below, so identity plus the
    AH~IH unstressed licence is what every undeclared caller gets and
    `"scalar"` must be declared (corrected 2026-09-26). This function exists
    because "a cut on a graded similarity matrix" is a SHAPE and it was never
    declared as one; making the alternatives reachable is what keeps the
    difference measurable (doctrine 84).

    `licensed` is the two-tier rule: identity, plus `decl.nucleus_licence`.
    The default licence is one pair, AH~IH, and it is an INGESTION fact rather
    than a claim about vowels — CMUdict writes one reduced vowel two ways, and
    1,046 of its 8,445 multi-pronunciation words collapse to a single
    pronunciation once the two symbols are read as one. `graces`/`faces` and
    `committed`/`fitted` are perfect rhymes whose only difference in CMUdict is
    which of the two symbols it chose for the unstressed syllable, and charging
    the comparator for that is the ingestion/comparator triage error (doctrine
    79) one layer down. `nucleus_licence_unstressed_only` is what
    keeps it an ingestion fact: in mandated sonnet positions AH~IH is 100%
    doubly-unstressed, in a random background 72%.
    """
    if decl.nucleus_agreement not in ("scalar", "identity", "licensed"):
        # An undeclared shape must be loud. Falling through to `identity` would
        # be a coordinate quietly lying about its own range.
        raise ValueError(
            f"Declaration.nucleus_agreement must be 'scalar', 'identity' or "
            f"'licensed', got {decl.nucleus_agreement!r}")
    lic = {tuple(sorted(p)) for p in decl.nucleus_licence}
    lic_r = {tuple(sorted(p)) for p in decl.nucleus_licence_before_r}
    for x, y in zip(ta, tb):
        if x["nucleus"] == y["nucleus"]:
            continue
        if decl.nucleus_agreement != "licensed":
            return False
        pair = tuple(sorted((x["nucleus"], y["nucleus"])))
        # The before-R licence (the NEAR vowel, CMUdict's IY~IH before a coda
        # R): both codas must BEGIN with R, at any stress -- see the field.
        if (pair in lic_r and x["coda"][:1] == ["R"]
                and y["coda"][:1] == ["R"]):
            continue
        if pair not in lic:
            return False
        if decl.nucleus_licence_unstressed_only and not (
                x["stress"] == 0 and y["stress"] == 0):
            return False
    return True


def coda_agrees(ta, tb, decl):
    """The coda channel's PREDICATE shapes: `identity` and `licensed`.

    The exact mirror of `nucleus_agrees`, and it exists for the same reason:
    "a cut on a graded similarity matrix" is a SHAPE, and on this channel it
    was the function rather than a declared coordinate. The scalar shape is
    still the `min(cluster_sim(...))` in `channel_agreement`.

    THE CLUSTER RULE IS SAME-LENGTH, POSITION-WISE. Two codas agree if they
    have the same number of phones and each aligned phone is identical or an
    unordered member of `decl.coda_licence`. A licence is a claim about ONE
    segment, so extending it to a Needleman-Wunsch alignment over unequal
    lengths would let a licence buy a DELETION, which is a different claim
    entirely -- that is `nelms`/`seashells` (LMZ ~ LZ), admitted by the scalar
    at exactly 0.800, and it is not an English rhyme.

    Two ABSENT codas agree, here as in the scalar (doctrine 25): `see`/`free`.
    That falls out of `() == ()` and needs no special case.
    """
    if decl.coda_agreement not in ("scalar", "identity", "licensed"):
        # Same reason as nucleus_agrees: an undeclared shape must be loud.
        raise ValueError(
            f"Declaration.coda_agreement must be 'scalar', 'identity' or "
            f"'licensed', got {decl.coda_agreement!r}")
    lic = {tuple(sorted(p)) for p in decl.coda_licence}
    for x, y in zip(ta, tb):
        ca, cb = tuple(x["coda"]), tuple(y["coda"])
        if ca == cb:
            continue
        if decl.coda_agreement != "licensed":
            return False
        if len(ca) != len(cb):
            return False
        for k, (p, q) in enumerate(zip(ca, cb)):
            if p == q:
                continue
            if tuple(sorted((p, q))) not in lic:
                return False
            if decl.coda_licence_final_only and k != len(ca) - 1:
                return False
    return True


def channel_agreement(anc_a, anc_b, decl):
    """Does each channel AGREE across the whole anchor? -> (nucleus, coda).

    AGREEMENT IS NOT EVIDENCE, and conflating them breaks the language. Two
    ABSENT codas carry no evidence -- the fitted matrix correctly scored
    empty-vs-empty at 0.000 bits -- but they plainly agree, and see/free is a
    perfect rhyme. Reading both-empty as disagreement would silently delete
    every open-syllable rhyme in English, which is a quarter of the mandated
    pairs in the sonnets.

    Conjunctive across syllables as well as channels: the weakest aligned
    syllable decides, so a strong first syllable cannot buy a weak second.

    ALIGNED FLUSH RIGHT, and it was not until 2026-08-10.

    The line below used to read `for i in range(n)` over `anc_a[i]`/`anc_b[i]`,
    which aligns the two spans from the HEAD. Rhyme aligns from the TAIL. For
    two anchors of EQUAL length the two are the same computation, which is why
    every test in this repo passed for the life of the project and why the
    sonnet oracle never moved: a test author reaching for an example reaches
    for `nation`/`station`.

    It differs the moment the spans have different syllable counts -- which is
    the mosaic and multisyllabic reach, the thing `line_anchors` exists to
    produce. Measured on the 152 sonnets: 67.8% of candidate anchor-span pairs
    are unequal-length, and head vs tail alignment DISAGREE on 79.9% of those,
    54.1% of all pairs. The case that exposed it: `get to go` against `ceipt`
    compared `get`(EH,T) with `ceipt`(IY,T), found the T codas identical and
    the front vowels close, and returned (True, True) -- so a 0.579 pair was
    typed RHYME. Tail-aligned it is (False, False), nucleus similarity 0.245.

    This is doctrine 83's defect in the SHIPPED comparator rather than in the
    taxonomy: there, suffix alignment was the function instead of a parameter
    of it; here, head alignment was the function and nobody had written a pair
    whose lengths differ.
    """
    n = min(len(anc_a), len(anc_b))
    if not n:
        return False, False
    ta, tb = anc_a[-n:], anc_b[-n:]
    nuc = min(vowel_sim(ta[i]["nucleus"], tb[i]["nucleus"])
              for i in range(n))
    if decl.nucleus_agreement != "scalar":
        # A non-scalar SHAPE answers this channel with a predicate instead of
        # a magnitude, so its verdict is folded into the same `nuc` the return
        # line reads and `theta_nucleus` still names the cut. Infinities rather
        # than 1.0/0.0 so that no value of `theta_nucleus` can invert a shape's
        # answer: one coordinate silently overriding another would be doctrine
        # 1 broken inside the tuple.
        nuc = float("inf") if nucleus_agrees(ta, tb, decl) else float("-inf")
    codas = []
    for i in range(n):
        ca, cb = ta[i]["coda"], tb[i]["coda"]
        codas.append(1.0 if (not ca and not cb) else cluster_sim(ca, cb))
    if decl.coda_agreement != "scalar":
        # A non-scalar SHAPE answers this channel with a predicate instead of
        # a magnitude, exactly as the nucleus does above, and infinities keep
        # any value of `theta_coda` from inverting it.
        #
        # PER SYLLABLE, deliberately, even though `coda_agrees` would happily
        # take the whole span: the conjunction across syllables has to stay in
        # the `min(...)` below, where the band's other channel reads it and
        # where `quality/mutate.py` M3 and M5 test it. Hiding it inside the
        # predicate would leave two mutants with nothing to break and the
        # suite would report that as strength.
        codas = [float("inf") if coda_agrees([x], [y], decl)
                 else float("-inf") for x, y in zip(ta, tb)]
    # EVERY CONSONANT AFTER THE FIRST COMPARED NUCLEUS IS PART OF THE RHYME.
    # Syllabification hands an intervocalic consonant to the NEXT syllable's
    # onset (ki·tchen, li·sten), so reading codas alone let `kitchen`/`listen`
    # (CH against S) and `pepper`/`letter` pass as full agreement. Only the
    # onset of the first compared syllable is outside the rhyme; the onsets
    # of the syllables after it are compared under the same shape as codas.
    for i in range(1, n):
        oa, ob = list(ta[i].get("onset") or []), list(tb[i].get("onset") or [])
        if decl.coda_agreement == "scalar":
            codas.append(1.0 if (not oa and not ob) else cluster_sim(oa, ob))
        else:
            codas.append(float("inf") if coda_agrees(
                [{"coda": oa}], [{"coda": ob}], decl) else float("-inf"))
    return nuc >= decl.theta_nucleus, min(codas) >= decl.theta_coda


def _own_onset(syl):
    """The onset phones the syllable's own word contributes (M-306).

    `onset_own` is written by `_tag_span_words` beside the six provenance
    tags; an anchor that never passed through it (no owners to attribute,
    or a caller building anchors by hand) has no such key and the full
    onset stands in, which is the reading every caller had before the tag.
    Returned as a list so it compares like `onset` does.
    """
    own = syl.get("onset_own")
    return list(own) if own is not None else list(syl.get("onset") or [])


def score(anc_a, anc_b, decl, word_a=None, word_b=None, profile=None):
    """Score two anchors. Returns dict with total, per-channel sub-scores,
    `relations` (the FROZENSET of every coarse relation the pair stands in,
    each an independent predicate: RHYME, RIME_RICHE, PROMOTED_RHYME,
    ASSONANCE, CONSONANCE, REPEAT), and value flags."""
    out = {"total": 0.0, "syllables": [], "relations": frozenset(),
           "flags": []}
    if not anc_a or not anc_b:
        out["relations"] = frozenset({NO_ANCHOR})
        return out
    # WHICH END THE COMPARISON ALIGNS FROM IS A DECLARED COORDINATE, and it is
    # deliberately NOT the same as `channel_agreement`'s. See
    # `Declaration.scalar_alignment` for the held-out measurement that left the
    # default where it is, and `quality/test_align.py` for the pin. Trailing
    # extras are penalized once, through `trailing_syllable_penalty`.
    n = min(len(anc_a), len(anc_b))
    extra = abs(len(anc_a) - len(anc_b))
    if decl.scalar_alignment == "tail":
        # Flush RIGHT, the band's reading: slice both spans to their last n
        # syllables so the loop below compares last-against-last. Everything
        # downstream is safe under this rebinding and it is worth saying why
        # rather than leaving it to be rediscovered: `extra` is already taken
        # from the ORIGINAL lengths; `anc_a[-1]` (the rawi check) is the same
        # element either way; and `full_identity` is guarded by `extra == 0`,
        # which is exactly the case where the slice is the identity map.
        anc_a, anc_b = anc_a[-n:], anc_b[-n:]
    elif decl.scalar_alignment != "head":
        # An undeclared value must be loud, not silently one of the two.
        raise ValueError(
            f"Declaration.scalar_alignment must be 'head' or 'tail', "
            f"got {decl.scalar_alignment!r}")
    # `channel_profile`, NOT `PROFILES.get`: an unknown name RAISES here
    # rather than returning `None` and being scored under `decl`'s own
    # weights, which is what made an undeclared profile indistinguishable
    # from the declared `full` (see `_DeclarationChannels`). The sentinel is
    # falsy and answers `.get` like an empty mapping, so the three reads of
    # `prof` below are unchanged.
    prof = channel_profile(profile)
    if prof:
        w0 = prof["weights"]
        wi = prof.get("interior", prof["weights"])
    else:
        w0, wi = decl.channel_weights, decl.channel_weights_interior
    total = 0.0
    for i in range(n):
        sa, sb = anc_a[i], anc_b[i]
        ns = vowel_sim(sa["nucleus"], sb["nucleus"])
        cs = cluster_sim(sa["coda"], sb["coda"])
        os_ = cluster_sim(sa["onset"], sb["onset"])
        st = 1.0 if (sa["stress"] > 0) == (sb["stress"] > 0) else 0.0
        # THE EMPTY/EMPTY CODA, AS A DECLARED COORDINATE AND NOT A CONSTANT
        # (`Declaration.coda_empty_evidence`, `MISSING.md` E-5). The default
        # removes an absent coda from the evidence mean. Explicit "gift"
        # retains the historical scalar for reproducible comparisons.
        # It reaches `total` ONLY — `channel_agreement` keeps its own
        # empty/empty branch, because the AGREEMENT side is what carries
        # `see`/`free` and E-5 records it as correct.
        _drop = 0.0
        if decl.coda_empty_evidence != "gift" and \
                not sa["coda"] and not sb["coda"]:
            cs = 0.0
            if decl.coda_empty_evidence == "cannot_tell":
                _drop = (w0 if i == 0 else wi)["coda"]
        if i == 0:
            # first onset is the rhyme-defining exclusion: shown, not scored
            syl_total = (w0["nucleus"] * ns + w0["coda"] * cs
                         + w0["stress"] * st)
        else:
            syl_total = (wi["nucleus"] * ns + wi["coda"] * cs
                         + wi["onset"] * os_ + wi["stress"] * st)
        if _drop:
            # RENORMALISE OVER THE WEIGHTS THAT WERE ASKED, not over 1.0: a
            # profile's weights need not sum to one, and dividing by
            # `1 - coda` would silently rescale those that do not. The sum is
            # taken from the weights this syllable actually used.
            _wsum = sum((w0 if i == 0 else wi).values())
            if _wsum > _drop:
                syl_total *= _wsum / (_wsum - _drop)
        total += syl_total
        out["syllables"].append({
            "nucleus": round(ns, 3), "coda": round(cs, 3),
            "onset": round(os_, 3), "stress": st,
        })
    total /= n
    total -= decl.trailing_syllable_penalty * extra
    # E-5: disclose missing coda evidence under every rule. Agreement remains
    # untouched; only explicit historical `gift` adds absence to the scalar.
    _gift = sum((w0 if i == 0 else wi)["coda"]
                for i in range(n)
                if not anc_a[i]["coda"] and not anc_b[i]["coda"]) / n
    if _gift > 0:
        _k = sum(1 for i in range(n)
                 if not anc_a[i]["coda"] and not anc_b[i]["coda"])
        if decl.coda_empty_evidence == "gift":
            out["flags"].append(
                f"coda: no evidence (both codas empty on {_k} of {n} "
                f"syllable(s); {_gift:.3f} of the total is agreement by "
                f"absence, not by sound — E-5)")
        else:
            # THE SHARE IS NO LONGER IN `total`, AND THE FLAG SAYS WHICH
            # RULE TOOK IT OUT rather than repeating a sentence that is no
            # longer true. A disclosure that survives the fix it disclosed
            # is a stale claim (doctrine 17).
            out["flags"].append(
                f"coda: no evidence (both codas empty on {_k} of {n} "
                f"syllable(s); {_gift:.3f} of the historical gift total was "
                f"agreement by absence and is NOT scored here — "
                f"coda_empty_evidence={decl.coda_empty_evidence!r}, E-5)")
    if prof and prof.get("require_final_consonant"):
        ca = anc_a[-1]["coda"][-1:] if anc_a[-1]["coda"] else []
        cb = anc_b[-1]["coda"][-1:] if anc_b[-1]["coda"] else []
        if ca != cb or not ca:
            total = 0.0
            out["flags"].append("rawi mismatch: final consonant differs")
    out["total"] = round(max(0.0, total), 3)
    if extra == 1:
        out["flags"].append("semirhyme")
    # band-pass, typed: a relation the coda does not support is ASSONANCE, and
    # one the nucleus does not support is CONSONANCE. Both are named members of
    # the taxonomy, so this relabels rather than rejects.
    #
    # The `assonance` profile turns the rule OFF by declaring a coda WEIGHT of
    # 0.0 -- that profile exists precisely to score nucleus-only agreement, and
    # applying a coda requirement to it would be incoherent. `rawi` already
    # carries require_final_consonant, which is this rule's stricter special
    # case for a form that demands one.
    #
    # ~~by declaring theta_coda 0~~ -- STRUCK 2026-08-26. That named the wrong
    # coordinate: `PROFILES["assonance"]` carries NO `theta_coda` key, `score()`
    # reads no `theta_*` from a profile anywhere, and the line below tests
    # `weights.coda == 0.0`. The behaviour was always right; the sentence
    # described a mechanism that does not exist, so a caller who wrote a
    # profile declaring `theta_coda: 0` -- doing exactly what this comment
    # said -- would get the band left ON with no indication why. One question,
    # two spellings, and only one of them real (doctrine 1).
    conj = decl.conjunctive_band and not (prof and prof.get("weights", {})
                                          .get("coda", 1.0) == 0.0)
    if decl.conjunctive_band and not conj:
        # THE PROFILE SWITCHED THE BAND OFF, AND THE RECORD SAYS SO
        # (2026-09-02, `MISSING.md` M-136 (2), the disclosure half). Under a
        # zero coda weight every pair this scores is typed RHYME — the
        # profile named for the near relation is the one that can never
        # emit it. Whether it SHOULD emit ASSONANCE is the parked ruling and
        # moves verdicts; this flag moves none and lets a reader of RHYME
        # off an `assonance`-profile call see that the coda was never asked.
        out["flags"].append(
            "conjunctive band: off (profile coda weight 0.0 — RHYME here "
            "is not gated on channel agreement, M-136 (2))")
    # A PAIR STANDS IN EVERY RELATION ITS SOUND SUPPORTS, NOT IN ONE.
    # Each relation is its own predicate over the channels, computed
    # independently: a perfect rhyme is also assonance and consonance,
    # rime riche is also rhyme. Nothing here picks one label or lets one
    # relation overwrite another; which of them a mandate accepts is the
    # admit set's question (`admits`), and bans are the floor's.
    nuc_ok, coda_ok = channel_agreement(anc_a, anc_b, decl)
    _m = min(len(anc_a), len(anc_b))
    _ta, _tb = anc_a[-_m:], anc_b[-_m:]
    has_consonant = any(x["coda"] or y["coda"] for x, y in zip(_ta, _tb)) \
        or any((_ta[i].get("onset") or _tb[i].get("onset"))
               for i in range(1, _m))
    # THE COARSE RELATIONS START ON A STRESSED SYLLABLE IN BOTH MEMBERS.
    # A span whose first compared syllable is unstressed (`-chen`/`-sten`,
    # the last syllable of `kitchen`/`listen`) agrees only in weak
    # syllables: that is the registry's `syllabic rhyme`, judged there, not
    # RHYME, ASSONANCE or CONSONANCE here.
    # A syllable whose stress was PROMOTED (the bare line-final syllable
    # `Declaration.final_promotion` adds) is not a lexically stressed one:
    # agreement from it is the registry's syllabic/wrenched rhyme.
    stressed = bool(_m) and all(
        x.get("stress", 0) > 0 and not x.get("promoted")
        for x in (_ta[0], _tb[0]))
    if _m and (_ta[0].get("promoted") or _tb[0].get("promoted")):
        out["flags"].append("promoted final: agreement on a promoted "
                            "syllable is not a coarse relation")
    rels = set()
    if stressed and (not conj or (nuc_ok and coda_ok)):
        rels.add("RHYME")
    if (not stressed and _m
            and (_ta[0].get("promoted") or _tb[0].get("promoted"))
            and all(x.get("stress", 0) > 0 for x in (_ta[0], _tb[0]))
            and (not conj or (nuc_ok and coda_ok))):
        rels.add("PROMOTED_RHYME")
    if stressed and nuc_ok:
        rels.add("ASSONANCE")
    if stressed and coda_ok and has_consonant:
        rels.add("CONSONANCE")
    if not rels:
        out["flags"].append("conjunctive band: neither channel agrees")

    # band-pass: identity is not rhyme
    if not (word_a and word_b):
        # DOCTRINE 3 RIDES THE WORDS, AND A CALL WITHOUT THEM SAYS SO
        # (2026-09-01, `MISSING.md` M-136 (1), ruled under the owner's
        # delegation). `light`/`light` scored on anchors alone answers RHYME
        # because REPEAT and RIME_RICHE need the spellings; forty-eight
        # call sites pass anchors alone and most of them are asking a
        # question identity does not bear on (a syllable inside a line, a
        # cynghanedd half-line). The verdict is left where it is and the
        # omission is DISCLOSED on the record, so a caller reading RHYME off
        # a wordless call can see what was not asked (doctrine 20) — the
        # same shape as `SCHEME_UNREADABLE` on a pair the lexicon cannot
        # read. Sites that HAVE the words pass them (`cynghanedd`'s sain
        # test did not, and does now).
        out["flags"].append("identity: not asked (words omitted)")
    if word_a and word_b:
        wa, wb = word_a.lower().strip(), word_b.lower().strip()
        la, lb = wa.split()[-1], wb.split()[-1]
        # structural identity: same shape, every channel equal incl. onsets.
        # The onset compared is the WORD'S OWN (`onset_own`, written by
        # `_tag_span_words`; M-306) where the anchor carries one, so a
        # consonant the preceding word lent across the boundary cannot
        # make `rain`/`reign` a plain rhyme in one line and rime riche in
        # the next. An anchor without the tag (a wordless call, an anchor
        # built outside `line_anchors`) reads exactly as it did.
        full_identity = (extra == 0 and all(
            anc_a[i]["nucleus"] == anc_b[i]["nucleus"]
            and anc_a[i]["coda"] == anc_b[i]["coda"]
            and _own_onset(anc_a[i]) == _own_onset(anc_b[i])
            for i in range(n)))
        if wa == wb:
            rels.add("REPEAT")
            out["flags"].append("identical_word")
        elif full_identity and stressed:
            rels.add("RIME_RICHE")
            out["flags"].append("band_edge: identical sound, different word")
        # ONE DEFINITION, 2026-08-24 (`MISSING.md` M-90). This block was a
        # byte-identical second copy of `quality/floor.py`'s test. It stays an
        # ORTHOGRAPHIC observation here — a `flags` entry is a fact about the
        # spelling and gates nothing — while the graded finding asks the
        # stronger question `ending_carries_the_rhyme` answers.
        _suf = shared_ending(la, lb)
        if _suf:
            out["flags"].append(f"shared_suffix: -{_suf}")
    out["relations"] = frozenset(rels)
    return out


def shared_ending(word_a, word_b):
    """-> the shared grammatical ending of two words, or None.

    THE ONE DEFINITION. This test was spelled TWICE — here in `score`'s value
    flags and again in `quality/floor.py`'s `SHARED_SUFFIX` — byte-identical
    and drifting by nothing only because nobody had touched either. Doctrine 1:
    a second copy of a rule is how two layers start answering differently
    about one pair.

    THE STEM GUARD ON SHORT ENDINGS is the correctness engine's own and is
    kept verbatim: without it `-ed`/`-er`/`-es`/`-s` fire on words that merely
    END in those letters — `shed`/`bred` share no morpheme, and calling that
    homeoteleuton is a false accusation about craft.

    THIS ANSWERS ONLY *IS THERE A SHARED ENDING*. Whether that ending is the
    WHOLE of the rhyme is `ending_carries_the_rhyme`, and the two are separate
    functions because they are separate questions — see `MISSING.md` M-90.
    """
    if not word_a or not word_b:
        return None
    a = word_a.lower().strip().split()[-1] if word_a.strip() else ""
    b = word_b.lower().strip().split()[-1] if word_b.strip() else ""
    for suf in SUFFIXES:
        if (a.endswith(suf) and b.endswith(suf)
                and len(a) > len(suf) + 1 and len(b) > len(suf) + 1):
            if len(suf) <= 2 and not (a[: -len(suf)] in _KNOWN_WORDS
                                      and b[: -len(suf)] in _KNOWN_WORDS):
                continue
            return suf
    return None


#: The two answers `ending_carries_the_rhyme` can give.
ENDING_IS_THE_RHYME = "carries"
ENDING_IS_NOT_THE_RHYME = "survives"


#: WORKED PAIRS AND THEIR RULED VERDICTS — the gate, and it exists because
#: this rule was got wrong three times in one sitting by choosing example
#: pairs BY EYE. The owner's words: *"you keep screwing this up you need to
#: be gating this stuff instead of shooting from the hip"*. Every pair a test
#: or a document uses as a worked case is declared HERE with its verdict, and
#: `quality/test_floor.py` §5 drives the whole table, so a new example means
#: declaring what it should do and having the suite check it rather than
#: asserting it in prose. Each row is (a, b, verdict, why).
SHARED_ENDING_CASES = (
    # --- the ending IS the whole of the rhyme -------------------------------
    ("singing", "ringing", ENDING_IS_THE_RHYME,
     "sing/ring is `ing` against `ing` — the stems rhyme on nothing but an "
     "ending of their own (owner, 2026-08-24)"),
    ("burning", "turning", ENDING_IS_THE_RHYME,
     "burn/turn is `urn` against `urn` — same shape one layer down"),
    ("walking", "talking", ENDING_IS_THE_RHYME,
     "walk/talk is `alk` against `alk`; the owner refused this pair as a "
     "clean rhyme twice — *\"alk all my guy\"*"),
    ("affecting", "objecting", ENDING_IS_THE_RHYME,
     "affect/object share nothing at all, so `-ing` is plainly the whole"),
    ("nation", "station", ENDING_IS_THE_RHYME, "`ion` against `ion`"),
    ("admiration", "nation", ENDING_IS_THE_RHYME, "`ion` against `ion`"),
    # --- the rhyme SURVIVES the ending --------------------------------------
    ("glares", "stairs", ENDING_IS_NOT_THE_RHYME,
     "`es` against `airs` — the rhyme is carried by are/air and the plural "
     "`-s` is incidental agreement. `MISSING.md` M-90 opened on this pair"),
    ("cares", "affairs", ENDING_IS_NOT_THE_RHYME, "`es` against `airs`"),
    ("abhors", "doors", ENDING_IS_NOT_THE_RHYME, "`ors` against `oors`"),
    ("adores", "roars", ENDING_IS_NOT_THE_RHYME, "`es` against `oars`"),
    ("aches", "breaks", ENDING_IS_NOT_THE_RHYME, "`es` against `eaks`"),
    # --- no shared ending at all, which is a third thing and not a verdict
    #     about rhyme: the stem guard refuses `sh`/`br` as morphemes.
    ("shed", "bred", ENDING_IS_NOT_THE_RHYME,
     "no shared grammatical ending — neither `sh` nor `br` is a word, and "
     "calling that homeoteleuton is a false accusation about craft"),
)


def ending_carries_the_rhyme(word_a, word_b, lex=None, decl=None, suffix=None):
    """Is the shared ending the WHOLE of the rhyme? -> (verdict, ending, why).

    "The rhyme" here is the agreement at the pair's END — whatever relations
    the pair stands in there (RHYME, ASSONANCE, CONSONANCE alike); the
    question is whether that ending agreement is ONLY the shared grammatical
    ending. It is decided in the spelling, so it answers once for all of
    them.

    THE OWNER'S RULING, 2026-08-24 (`MISSING.md` M-90), verbatim: the finding
    should fire *"only when the ending is the whole of the rhyme"*.

    WHAT WAS WRONG. `SHARED_SUFFIX`'s message has always read *"rhyme ONLY on
    a shared grammatical ending"* and its test was `shared_ending` alone —
    nothing asked whether the pair still rhymes once the ending comes off,
    which is what the word ONLY claims. `glare`/`stair` rhyme perfectly, so on
    `glares`/`stairs` the `-s` carries nothing and the sentence was false.

    TWO CONDITIONS, AND NEITHER NEEDS A STEM: the pair shares a grammatical
    ending, AND their SPELLED RIMES are identical. The second is tier 1's own
    test (`spelled_rime`), which is the one definition in this repository of a
    shared spelled ending — so "the ending is the whole of the rhyme" is read
    as "the agreement adds nothing the ending did not already give".

    THE STEM ROUTE WAS BUILT FIRST AND IS REFUTED, recorded because the
    refutation is the reason this function is shaped the way it is. Stripping
    the ending and re-scoring the stems needs a stemmer, and every stemmer
    available here manufactures spellings CMUdict happens to list: measured,
    `g2p.stem_candidates` offers `ringe`, `burne`, `walke`, `porr`, `na` and
    `sta`, and **all six are in the lexicon and in `_KNOWN_WORDS`**, because
    CMUdict carries surnames. So no readability filter can tell a real stem
    from a surname, and a junk spelling defeats any guard placed after it —
    `sing`/`ringe` reads as a clean rhyme. `morphology.segment` fails the same
    way from the other side (`cares`->`car`, `fired`->`fir`, `boast`->`boa`).
    A test that cannot be made sound is not made sound by being conservative.

    `lex`/`decl` ARE ACCEPTED AND UNUSED, on purpose: the callers already hold
    them and a signature that drops them would have to be chased through
    `quality/floor.py` for no gain, while keeping them documents that this
    answer needs NO phonology — it is decided in the orthography, where the
    ending is declared.

    EVERY WORKED PAIR IS IN `SHARED_ENDING_CASES` AND THE SUITE DRIVES IT.
    That table is the gate: this rule was got wrong three times in one sitting
    by picking examples by eye, and a pair chosen by eye is exactly what it
    now forbids.
    """
    suf = suffix if suffix is not None else shared_ending(word_a, word_b)
    if not suf:
        return (ENDING_IS_NOT_THE_RHYME, None, "no shared grammatical ending")
    a = word_a.lower().strip().split()[-1]
    b = word_b.lower().strip().split()[-1]
    ra, rb = spelled_rime(a), spelled_rime(b)
    if ra == rb:
        return (ENDING_IS_THE_RHYME, suf,
                f"the spelled rime is {ra!r} on both sides, so the agreement "
                f"adds nothing the shared -{suf} did not already give")
    return (ENDING_IS_NOT_THE_RHYME, suf,
            f"the spelled rimes differ ({ra!r} against {rb!r}), so the rhyme "
            f"is carried by more than the shared -{suf}")


# ---------------------------------------------------------------------------
# Candidates — reverse index over the lexicon
# ---------------------------------------------------------------------------

def _line_end_stressed_anchor(lex, word, phones):
    """-> the anchor of `phones` with its last vowel heard stressed, when
    `word` ends them and is in `sung_stressed_at_line_end`'s class (one
    vowel, so the last vowel is the word's own); None otherwise."""
    if not phones or not sung_stressed_at_line_end(lex, word):
        return None
    last = max((i for i, ph in enumerate(phones) if ph[-1:].isdigit()),
               default=None)
    if last is None:
        return None
    lifted = list(phones)
    lifted[last] = stressed_hearing([lifted[last]])[0]
    return anchor(syllabify(lifted))


class CandidateEngine:
    def __init__(self, lex, decl):
        self.lex, self.decl = lex, decl
        self.index = []  # (word, anchor, rank)
        for word, prons in lex.entries.items():
            if not re.fullmatch(r"[a-z']+", word):
                continue
            rank = lex.freq_rank.get(word)
            if rank is None:
                continue  # MVP: only common words as candidates
            sylls = syllabify(prons[0])
            anc = anchor(sylls)
            if anc:
                self.index.append((word, anc, rank))
                # A candidate is offered as a line's end word, where a word
                # in `sung_stressed_at_line_end`'s class is heard stressed
                # too (owner ruling 2026-11-23): it is indexed both ways and
                # offered once, at its better score.
                lifted = _line_end_stressed_anchor(lex, word, prons[0])
                if lifted and lifted != anc:
                    self.index.append((word, lifted, rank))

    def candidates(self, text, n=20, include_perfect=True):
        """-> ONE dict shape, always, whether or not the query reads.

        The no-anchor return used to be `{"error", "oov"}` and nothing else,
        so a caller that read `res["anchor_syllables"]` or `res["candidates"]`
        -- the two keys the success return exists to carry -- raised KeyError
        on every unreadable query instead of seeing a refusal. The CLI's own
        `candidates` verb did exactly that and crashed on `hypotenuse`, this
        repo's OWN canary word (known gap 1); `quality/revise.py` escaped
        only because `_field` happens to read `res.get("candidates", [])`.
        A refusal is not a failure and it is not an empty field either
        (doctrine 79) -- `error` is set and the counts are honest zeroes, so
        no consumer can mistake "cannot tell" for "none" (doctrine 28).
        """
        phones, words, oov = self.lex.transcribe(text)
        anc_q = anchor(syllabify(phones))
        if not anc_q:
            return {"query": text, "anchor_syllables": 0, "oov": oov,
                    "candidates": [], "error": "no anchor"}
        query_word = words[-1].lower() if words else ""
        # The query is a line's end word too (owner ruling 2026-11-23).
        ancs_q = [anc_q]
        lifted_q = (_line_end_stressed_anchor(self.lex, words[-1], phones)
                    if words else None)
        if lifted_q and lifted_q != anc_q:
            ancs_q.append(lifted_q)
        best = {}
        for word, anc, rank in self.index:
            if word == query_word:
                continue
            for a_q in ancs_q:
                s = score(a_q, anc, self.decl, query_word, word)
                if "RIME_RICHE" in s["relations"] and not include_perfect:
                    continue
                if (s["total"] >= self.decl.theta_rhyme - 0.15
                        and (word not in best or s["total"] > best[word][0])):
                    best[word] = (s["total"], rank, word, s)
        scored = list(best.values())
        scored.sort(key=lambda t: (-t[0], t[1]))
        out = []
        for tot, rank, word, s in scored[:n]:
            # EVERY relation the candidate stands in with the query, each at
            # its own cut (a perfect rhyme is also assonance and
            # consonance); no scalar tier stands in for them.
            rels = set(admitted_relations(s, self.decl.theta_rhyme,
                                          cuts=self.decl.theta_by_relation))
            if "REPEAT" in s["relations"]:
                rels.add("REPEAT")
            out.append({"word": word, "score": tot,
                        "relations": sorted(rels),
                        "flags": s["flags"]})
        return {"query": text, "anchor_syllables": len(anc_q),
                "oov": oov, "candidates": out}


# ---------------------------------------------------------------------------
# Meter check
# ---------------------------------------------------------------------------

def stress_string(sylls):
    return "".join("/" if s["stress"] in (1, 2) else "." for s in sylls)


#: WHAT EVERY `check_meter` COMPARISON IS MADE ON (#677 b1), stated once and
#: carried on each line's report so no number travels without its basis.
METER_BASIS = {
    "stress": ("the first listed reading of each word (from the dictionary, "
               "a spelling rule, a guess or a declaration, as each word's "
               "source says), function words demoted, primary and "
               "secondary stress merged"),
    "weak_positions": "not_checked",
    "named_meter": "not_attempted",
    "template": ("legacy reading: '/' is a strong position and every other "
                 "character a weak one"),
}


def _stress_digits(phones):
    return "".join(ph[-1] for ph in phones if ph[-1:] in ("0", "1", "2"))


def _reading_provenance(reader, piece, phones, is_oov, *, alternative=False):
    """-> (source, detail) for the reading `reader.transcribe_word(piece)`
    returned (or another listed variant when requested).
    `source` is one of dictionary / rule / guessed / declared /
    unknown, or `unclassified` when the reader took a path this function
    cannot reproduce exactly -- every branch below re-derives the phones it
    attributes and claims nothing on a mismatch, EXCEPT `guessed`: that one
    is claimed whenever the reader has a g2p fallback and no rule above
    matched, without re-running the fallback (#677 6641363309 showed a
    drifted rule then reads as `guessed`, not `unclassified`)."""
    phones = list(phones)
    if is_oov:
        return "unknown", {}
    choice = getattr(reader, "_pronunciation_choice", None)
    if choice and list(choice.get("phones", ())) == phones:
        return "declared", {}
    variants = (reader.pronunciation_variants(piece)
                if hasattr(reader, "pronunciation_variants") else [])
    v2 = _scheme_of(reader) == "v2"
    w = fold_apostrophes(normalise_word(piece) if v2 else piece).lower()
    raw = w.strip('"“”.,;:!?()[]')
    w = raw.strip("'")
    entries = getattr(reader, "entries", {})
    if variants and (list(variants[0]) == phones or alternative and phones in variants):
        # Explicit -in' takes a CMU reduction before its own matching
        # entry, except when the supplement leads with an exact reading.
        reduced = w.endswith("in") and any(
            list(row[-2:]) == ["IH0", "NG"] and list(row[:-1]) + ["N"] == phones
            for row in getattr(reader, "cmu_entries", entries).get(w + "g", ()))
        if (reduced and raw.endswith("in'")
                and (raw, tuple(phones)) not in getattr(reader, "_reading_sources", {})):
            return "rule", {"rule": "dropped g (-in')", "from": w + "g"}
        # Mirror pronunciation_variants: the first eligible marked entry,
        # then the bare spelling. Never credit a spelling by letters alone.
        keys = [w]
        if v2 and raw != w:
            for key in (raw, raw.rstrip("'"), raw.lstrip("'")):
                if key != w and key in entries and not (key.endswith("s'") and w in entries):
                    keys.insert(0, key)
                    break
        for key in keys:
            rows = [list(r) for r in entries.get(key, ())]
            if phones not in rows:
                continue
            detail = {"index": rows.index(phones), "readings": len(variants)}
            if raw != w:
                detail["key"] = key
            src = (reader.reading_source(key, phones)
                   if hasattr(reader, "reading_source") else None)
            # "accent-derived" only for a reading `derive_accent_readings`
            # wrote (it is in `reading_rules` under that rule's name). A
            # supplement row whose SOURCE is spelled `rule:...` (the
            # number-compound rows) is rule-derived but not an accent
            # reading, so it is named by its source and not given a family
            # it does not belong to.
            accent = getattr(reader, "reading_rules", {}).get(
                (key, tuple(phones)))
            detail["reading"] = (
                "cmudict" if src == "cmudict" else
                f"accent-derived ({accent})"
                if accent and src == f"rule:{accent}" else
                f"rule-derived ({src[5:]})"
                if src and src.startswith("rule:") else
                "lexicon")
            return "dictionary", detail
        if v2 and phones in Lexicon.marked_letter_readings(reader, piece):
            plain, marks = _mark_split(w)
            for suffix in ("'s", "s"):
                at = len(plain) - len(suffix) - 1
                if plain.endswith(suffix) and any(i == at for i, _ in marks):
                    plain = plain[:at + 1]
                    break
            return "rule", {"rule": MARKED_LETTER_RULE, "from": plain}
        if reduced:
            return "rule", {"rule": "dropped g (-in')", "from": w + "g"}
        return "unclassified", {}
    if not variants:
        for suffix in ("'s", "s"):
            base = w[: -len(suffix)]
            if w.endswith(suffix) and base in entries:
                b = list(entries[base][0])
                if b + plural_s_tail(b) == phones:
                    return "rule", {"rule": "plural", "from": base}
        if w.endswith("'d"):
            for cand in (w[:-2] + "ed", w[:-2] + "d"):
                if cand in entries:
                    if list(entries[cand][0]) == phones:
                        return "rule", {"rule": "elision", "from": cand}
                    break
        if w.endswith("in") and (w + "g") in entries:
            q = list(entries[w + "g"][0])
            if q and q[-1] == "NG":
                q[-1] = "N"
            if q == phones:
                return "rule", {"rule": "dropped g (-in')", "from": w + "g"}
        if getattr(reader, "g2p_fallback", None) is not None:
            return "guessed", {}
    return "unclassified", {}


def _meter_words(lex, text):
    """-> one row per word piece of `text`, in reading order, or None when
    the detail cannot be read on this reader (scheme v1) or does not add up
    to exactly the stream `lex.transcribe` returns. Mirrors
    `Lexicon.transcribe_tokens` piece for piece."""
    scoped = lex.for_line(text) if hasattr(lex, "for_line") else lex
    if _scheme_of(scoped) != "v2" or not hasattr(scoped, "transcribe_word"):
        return None
    words = line_tokens(text, getattr(scoped, "strip_parens", True), "v2")
    rows, joined = [], []
    for index, w in enumerate(words):
        reader = scoped.for_token(index) if hasattr(scoped, "for_token") \
            else scoped
        pieces = (reader.word_pieces(w) if hasattr(reader, "word_pieces")
                  else re.split(r"[-‑]", w))
        for piece in pieces:
            if not piece:
                continue
            p, is_oov = reader.transcribe_word(piece)
            demoted = weak_token(reader, piece.lower(),
                                 phrase_final=(index == len(words) - 1))
            q = [re.sub(r"[12]$", "0", ph) for ph in p] if demoted else list(p)
            source, detail = _reading_provenance(reader, piece, p, is_oov)
            rows.append({"token": index + 1, "word": piece,
                         "syllables": len(_stress_digits(p)),
                         "lexical": _stress_digits(p),
                         "stream": _stress_digits(q),
                         "demoted": bool(demoted and _stress_digits(p)
                                         != _stress_digits(q)),
                         "source": source, **({"detail": detail}
                                               if detail else {})})
            joined.extend(q)
    phones, _, _ = scoped.transcribe(text)
    return rows if joined == list(phones) else None


def _form_word_tokens(lex, text):
    # The number of sung word tokens does not require a known pronunciation.
    # Meter rows are per word *piece*, so they cannot supply a compound's count.
    cut = reader_line(text, lex.strip_parens, "v2")
    scheme = _scheme_of(lex)
    incomplete = any(letters_outside_repertoire(run.text) or
                     (scheme == "v1" and run.numeral) for run in cut.runs)
    return None if incomplete else line_tokens(text, lex.strip_parens, scheme)


def _form_reading(lex, line, *, words=None, syllable_rimes=False):
    """Keep only coordinates that all reliable readings of this sung line share."""
    if words is None:
        words = _meter_words(lex, line)
    if not words:
        return {}
    scoped = lex.for_line(line)
    cut = reader_line(line, scoped.strip_parens, "v2")
    if any(letters_outside_repertoire(run.text) for run in cut.runs):
        return {}
    token_count = len(cut.tokens)
    streams_by_word = []
    rimes = [] if syllable_rimes else None
    for word in words:
        if word["source"] not in ("declared", "dictionary", "rule"):
            return {}
        reader = scoped.for_token(word["token"] - 1)
        readings = reader.pronunciation_variants(word["word"])
        if rimes is not None:
            # A position is stable only if every listed reading agrees on
            # syllable boundaries by count. Keep ambiguous sounds unknown.
            alternatives = [syllabify(phones) for phones in readings]
            if (word["source"] not in ("dictionary", "declared") or not alternatives
                    or not alternatives[0] or len({len(row) for row in alternatives}) != 1):
                rimes = None
            else:
                for position in zip(*alternatives):
                    keys = {" ".join([s["nucleus"], *s["coda"]]) for s in position}
                    rimes.append(keys.pop() if len(keys) == 1 else None)
        if readings:
            weak = weak_token(reader, word["word"],
                              phrase_final=word["token"] == token_count)
            streams = {"".join("." if weak or digit == "0" else "/"
                               for digit in _stress_digits(phones)) for phones in readings}
        else:
            # The reader can derive a word from a base without listing it.
            # A choice among competing base readings has no unique projection.
            base = word.get("detail", {}).get("from")
            if not base or len(reader.pronunciation_variants(base)) != 1:
                return {}
            streams = {"".join("." if digit == "0" else "/" for digit in word["stream"])}
        if not streams or "" in streams:
            return {}
        streams_by_word.append(streams)
    result = {"syllableRimes": rimes} if rimes is not None else {}
    if all(len(choices) == 1 for choices in streams_by_word):
        mask = "".join(next(iter(choices)) for choices in streams_by_word)
        return {**result, "syllables": len(mask), "stress": mask}
    for key, count_in_mask in (("syllables", len), ("stresses", lambda mask: mask.count("/"))):
        counts = [{count_in_mask(mask) for mask in choices} for choices in streams_by_word]
        if all(len(options) == 1 for options in counts):
            result[key] = sum(next(iter(options)) for options in counts)
    return result


def _meter_honesty(entry, words, template):
    """The additive, honest half of one `check_meter` line (#677 b1)."""
    entry["basis"] = dict(METER_BASIS)
    entry["words"] = words
    if words is None:
        entry["alignment"] = "unavailable"
        return
    unknown = [r for r in words if r["source"] == "unknown"]
    entry["syllable_count"] = "lower_bound" if unknown else "exact"
    if unknown:
        first = unknown[0]["token"]
        valid = sum(r["syllables"] for r in words if r["token"] < first)
        entry["alignment"] = {"valid_through_token": first - 1,
                              "valid_syllables": valid}
    else:
        valid = entry["syllables"]
        entry["alignment"] = "exact"
    if not template:
        return
    strong = [i for i, c in enumerate(template) if c == "/"]
    compared = [i for i in strong if i < valid]
    matched = [i for i in compared if entry["stress"][i] == "/"]
    entry["strong_slots"] = {"total": len(strong), "compared": len(compared),
                             "matched": len(matched)}
    entry["strong_position_agreement_basis"] = (
        "aligned" if not unknown else
        f"misaligned after token {first - 1}: positions past it are shifted "
        f"by the unread word, so the legacy value compares the wrong "
        f"syllables there")
    if not unknown:
        entry["overhang"] = max(0, valid - len(template))
        entry["missing_positions"] = max(0, len(template) - valid)
    odd = sorted(set(template) - {"/", "."})
    if odd:
        entry["template_symbols_read_as_weak"] = odd


def check_meter(lex, lines, template=None):
    """template: a string like './'*4 for iambic tetrameter ('.' weak,
    '/' strong; under the legacy reading any character but '/' is weak).

    WHAT IS COMPARED, said plainly (#677 b1). Each line is read as the stream
    of its words' FIRST listed readings, after function-word demotion, with
    primary and secondary stress merged; `syllable_match` compares its length
    and `strong_position_agreement` the template's strong positions only.
    Weak positions are never compared and no named meter is recognised. A
    word with no reading adds no syllables, so every later position shifts:
    `alignment` and `strong_slots` say how far the comparison is valid, and
    each word's `source` says where its reading came from. The legacy keys
    keep their values; the new ones state their limits."""
    report = []
    for i, line in enumerate(lines):
        phones, words, oov = lex.transcribe(line)
        sylls = syllabify(phones)
        ss = stress_string(sylls)
        entry = {"line": i + 1, "text": line, "syllables": len(sylls),
                 "stress": ss, "oov": oov}
        if template:
            entry["target_syllables"] = len(template)
            entry["syllable_match"] = (len(sylls) == len(template))
            # agreement over strong positions only (weak positions unchecked)
            agree = sum(1 for a, b in zip(ss, template) if b == "/" and a == "/")
            strongs = template.count("/")
            entry["strong_position_agreement"] = (
                round(agree / strongs, 2) if strongs else None)
        _meter_honesty(entry, _meter_words(lex, line), template)
        report.append(entry)
    return report


def meter_basis_line():
    """The one line that says what every `meter` comparison was made on."""
    return ("  basis: " + METER_BASIS["stress"] + "; weak positions not "
            "checked; named meter not attempted")


def meter_report_lines(e):
    """-> the human lines for one `check_meter` entry (#677 b1): what was
    compared, how much of it, and every reading that did not come straight
    from the dictionary. The legacy numbers are printed with their limits."""
    n, t = e["syllables"], e.get("target_syllables")
    if t is None:
        label = f"{n} syl, no template"
    elif e.get("syllable_count") == "lower_bound":
        label = f"syllables partial: {n} read, {t} expected"
    elif e.get("syllable_match"):
        label = f"syllables ok: {n}/{t}"
    else:
        label = f"syllables BAD: {n} read, {t} expected"
    align = e.get("alignment")
    cut = align.get("valid_through_token") if isinstance(align, dict) else None
    head = f"  L{e['line']} [{label}]  stress {e['stress']}"
    slots = e.get("strong_slots")
    if slots:
        head += (f"  strong {slots['matched']}/{slots['compared']} matched "
                 f"of {slots['total']}")
        if cut is not None:
            head += f" (compared through token {cut} only)"
    out = [head]
    if e.get("overhang"):
        out.append(f"     {e['overhang']} syllable(s) past the template, "
                   f"not compared")
    if e.get("missing_positions"):
        out.append(f"     {e['missing_positions']} template position(s) "
                   f"with no syllable, not compared")
    for w in e.get("words") or ():
        src = w["source"]
        d = w.get("detail", {})
        if src == "unknown":
            note = ("no reading; alignment stops before it"
                    if w["token"] == (cut or 0) + 1 else "no reading")
        elif src == "rule":
            note = (f"rule-derived ({d.get('rule')}"
                    + (f" of '{d['from']}'" if d.get("from") else "") + ")")
        elif src == "guessed":
            note = "guessed (no dictionary reading)"
        elif src == "declared":
            note = "declared reading"
        elif src == "unclassified":
            note = "reading source not classified"
        else:
            continue
        out.append(f"     T{w['token']} '{w['word']}': {note}")
    if e.get("words") is None:
        out.append("     per-word readings unavailable on this reader")
    if t is not None:
        if cut is None:
            out.append(f"     legacy strong-pos agreement "
                       f"{e.get('strong_position_agreement')}")
        else:
            # The legacy number compares shifted positions past the unread
            # word, so it is not printed here; it stays in the returned
            # entry (`strong_position_agreement`) for compatibility only.
            first = next((w for w in e.get("words") or ()
                          if w["source"] == "unknown"), {})
            out.append(f"     full-line strong-position agreement not "
                       f"computed: alignment stops before token {cut + 1} "
                       f"'{first.get('word', '?')}' (no reading)")
    if e.get("template_symbols_read_as_weak"):
        out.append("     template symbols read as weak positions: "
                   + " ".join(e["template_symbols_read_as_weak"]))
    return out


# ---------------------------------------------------------------------------
# Scheme check — the graph, diffed against the target letters
# ---------------------------------------------------------------------------


#: X / x / . mark an UNRHYMED SINGLETON, never a rhyme class. `quality/
#: schemes.py` has always said so ("an unrhymed line is a singleton BLOCK, not
#: a missing value"); the spine disagreed with it in THREE separate places --
#: the mandate list, the violation loop, and `revise._partner` -- so declaring
#: lines free mandated them all to rhyme with each other. One function now, so
#: the three cannot drift apart again (the shape of cell 3's _CAP_OF_LEVEL fix).
SCHEME_FREE = {"X", "."}


def scheme_class(ch):
    """-> the rhyme class of a scheme character, or None if it is free."""
    c = (ch or "").upper()
    return None if c in SCHEME_FREE else c


def same_scheme_class(a, b):
    """-> True only when both characters name the SAME, non-free class."""
    ca, cb = scheme_class(a), scheme_class(b)
    return ca is not None and ca == cb


def check_scheme(lex, lines, scheme, decl, profile=None):
    """Diff the graph against the declared letters.

    A mandated pair whose end word cannot be read is a REFUSAL, not a
    violation. It used to be reported as `below theta_rhyme`, which says
    "these lines do not rhyme" about a pair the harness never compared -- on
    the sonnet battery that misattribution was 50 of 123 violations (40.7%),
    and it named Shakespeare rather than CMUdict as the thing at fault. The
    refusals now leave `violations` and appear in `refusals`, and the counts
    that make a rate computable are returned explicitly: divide by
    `pairs_judged`, never by `pairs_mandated`.
    """
    # FAIL FAST ON THE PROFILE, before a single anchor is read. `score()`
    # would raise on it anyway, but it does so once per PAIR from four frames
    # down, and this function's whole contract is "the comparator these
    # counts were obtained under" -- an undeclared comparator is not a thing
    # to discover partway through a matrix.
    channel_profile(profile)
    from quality.rhyme_types import coarse_relation_consensus
    assert len(scheme) == len(lines), "scheme length must equal line count"
    anchors, endwords = [], []
    for line in lines:
        ancs, last, _ = line_anchors(lex, line,
                                     promote=decl.final_promotion)
        anchors.append(ancs)
        endwords.append(last)
    records = readability_records(lex, lines, anchors)
    n = len(lines)
    matrix = [[None] * n for _ in range(n)]
    violations, collisions = [], []
    # X / x / . are UNRHYMED SINGLETONS, never a rhyme class.
    #
    # This line used to read `scheme[i].upper() == scheme[j].upper()` with no
    # exclusion, so two lines both marked X compared equal and became a
    # MANDATED PAIR. Declaring 24 lines of a 41-line lyric free therefore
    # mandated all 276 of their pairs to rhyme with each other, and the brief
    # came back demanding that "does" rhyme with "heat".
    #
    # `quality/schemes.py` has always been right about this -- its `parse()`
    # docstring says an unrhymed line is a singleton BLOCK, not a missing
    # value, so ABXB and ABCB are the same partition. The spine disagreed with
    # it, silently, and nothing caught the disagreement because no song had
    # ever been run through both. Found 2026-08-10 by writing one.
    #
    # The sonnet oracle is unaffected: ABABCDCDEFEFGG contains no X, so the
    # battery's 1064 mandated pairs and its 73/1014 are unchanged.
    mandated = [(i, j) for i in range(n) for j in range(i + 1, n)
                if same_scheme_class(scheme[i], scheme[j])]
    refusals = refusals_for_pairs(records, mandated)
    refused = {r["lines"] for r in refusals}
    for i in range(n):
        for j in range(i + 1, n):
            s = best_score(anchors[i], anchors[j], decl,
                           endwords[i], endwords[j], profile=profile)
            matrix[i][j] = s
            same = same_scheme_class(scheme[i], scheme[j])
            reading_verdict = None
            if (not records[i]["final_unreadable"] and
                    not records[j]["final_unreadable"] and
                    (same or s["total"] >= THETA_COLLISION)):
                # A mandated pair is an OBLIGATION (any reading may hold
                # it); a collision is a PROHIBITION (charged only when every
                # reading collides). Owner ruling 2026-10-01.
                reading_verdict = coarse_relation_consensus(
                    lex, lines[i], lines[j], decl, profile=profile,
                    promote=decl.final_promotion,
                    relation=None if same else s["relations"],
                    min_score=None if same else THETA_COLLISION,
                    quantifier="any" if same else "all")
            s["reading_verdict"] = reading_verdict
            if same:
                if (i + 1, j + 1) in refused:
                    continue          # refused: recorded, never judged
                if reading_verdict is None:
                    refusals.append({"lines": (i + 1, j + 1),
                        "endwords": (endwords[i], endwords[j]), "unreadable": [],
                        "reason": "Permitted endpoint pronunciations disagree on "
                                  "the declared relation; the reading is unresolved."})
                    refused.add((i + 1, j + 1))
                    continue
                if reading_verdict is True:
                    # ~~"REPEAT" in relations -> "REPEAT not rhyme
                    # (identical word)"~~ -- RETIRED 2026-11-20, the owner's
                    # ruling: a word may rhyme with itself. An identical end
                    # word is judged under the declaration like any pair.
                    continue
                elif admits_decl(s, decl):
                    violations.append((i + 1, j + 1, s["total"],
                        "No permitted endpoint reading satisfies the declaration"))
                elif NO_ANCHOR in s["relations"]:
                    # Unreachable via an unreadable END word (those are already
                    # in `refusals`); reachable if a line has no word tokens.
                    violations.append(
                        (i + 1, j + 1, s["total"],
                         "NO_ANCHOR: nothing to compare (not a rhyme verdict)"))
                else:
                    # Charged here only on the coarse relations; the schema
                    # pass below judges every mandated pair against the
                    # whole vocabulary and clears any pair a schema holds.
                    violations.append(
                        (i + 1, j + 1, s["total"],
                         unadmitted_reason(s, decl)))
            else:
                if s["total"] >= THETA_COLLISION and reading_verdict is True:
                    # THE CUT IS THE NAMED CONSTANT SINCE 2026-08-16 —
                    # it was the literal `0.9` here and `THETA_COLLISION`
                    # in `quality/revise.py`, two spellings of one number
                    # that the collision finding itself says must not
                    # drift. One definition now, at the top of this file.
                    # RELATION IS CARRIED NOW (2026-08-11), not dropped. A
                    # scalar-only cut here reported correctly-typed ASSONANCE
                    # and CONSONANCE edges under the label "unintended
                    # rhyme" -- a report-layer defect distinct from the
                    # comparator (cell BA found it while investigating a
                    # false claim in this repo's own commit history: what
                    # looked like the coda channel admitting `will`/`gun` was
                    # actually this loop printing an ASSONANCE edge under a
                    # RHYME-shaped message). The caller filters on
                    # `s["relations"] & RHYME_RELATIONS` now instead of
                    # assuming every member is a rhyme; `quality/revise.py`'s collision partition
                    # already did this independently and this brings the raw
                    # `scheme`/`song` CLI print into agreement with it.
                    collisions.append(
                        (i + 1, j + 1, s["total"], relation_label(s),
                         "unintended rhyme across scheme letters"
                         if s["relations"] & RHYME_RELATIONS
                         else f"unintended {relation_label(s)} across "
                              f"scheme letters, NOT a rhyme"))
    # ALL ~~77~~ ~~78~~ ~~80~~ 79 SCHEMAS ARE IN THE DEFAULT (M-116), judged by
    # `relations.whole_vocabulary_pairs` — THE SAME CALL
    # `quality.revise.grade` makes, so the two readers consult one judge
    # (doctrine 1). REPEAT stays a violation — identity has its own licence
    # machinery (doctrine 3). A caller who NARROWED `decl.admit` has
    # declared which relations satisfy; `admit_is_default` is that gate,
    # shared with `quality.revise.grade`.
    # EVERY MANDATED PAIR IS JUDGED AGAINST THE WHOLE VOCABULARY, ALWAYS.
    # The schemas are not a rescue for pairs the coarse chain charged: each
    # mandated pair's relation set is the coarse relations it stands in PLUS
    # every schema its two END WORDS stand in (a letter scheme binds each
    # line's last word; M-317, owner ruling 2026-10-02), and the pair is
    # satisfied when
    # that set holds any relation the declaration admits. A declaration
    # that NARROWED `decl.admit` has said which coarse relations count; the
    # schema names are still recorded for every pair.
    schema_satisfied = []
    pair_schemas = {}
    _asked = {pr for pr in ((i + 1, j + 1) for i, j in mandated)
              if pr not in refused}
    if _asked:
        from quality.relations import whole_vocabulary_pairs as _WVP
        from quality.revise import _relation_phonology
        # A letter scheme binds each line's LAST word, and a pair stands in
        # a schema only through an instance covering both (owner ruling
        # 2026-10-02) -- the binding `quality.revise.grade` passes.
        # Read by the grade's reader (owner ruling 2026-12-07, any
        # pronunciation works): a word whose readings differ in syllable
        # count is read, not refused, here as in the grade.
        _wvp = _WVP(list(lines), _relation_phonology(),
                    bearing={x for pr in mandated for x in pr},
                    requested_pairs=_asked,
                    bound={pr: (-1, -1) for pr in _asked}).listed(_asked)
        # THE RULE-5 LISTING (M-322, 2026-10-30): every schema some whole
        # reading of the words holds is listed, with its readings, whether
        # or not a definite one already satisfies the pair.
        from quality.relations import REGISTRY as _REG
        for pr in sorted(_asked):
            if pr in _wvp:
                pair_schemas[pr] = sorted(_wvp[pr])
                # Every schema the pair stands in is recorded; a schema the
                # registry disowns (forbidden / deprecated — homoioteleuton
                # is the ban itself) is a relation, never a satisfaction.
                _sat = [n for n in pair_schemas[pr]
                        if _REG[n].normative not in ("forbidden",
                                                     "deprecated")]
                if _sat:
                    _rd = {n: w for n, w in _wvp.readings.get(pr, {}).items()
                           if n in _sat}
                    schema_satisfied.append(
                        {"lines": pr, "satisfied_by": _sat,
                         **({"readings": _rd} if _rd else {})})
        _kept = []
        _sat_pairs = {tuple(d["lines"]) for d in schema_satisfied}
        for v in violations:
            pr = (v[0], v[1])
            if pr in _sat_pairs and admit_is_default(decl):
                # Satisfied by a type — identical words included
                # (2026-10-27, end-of-day plan, #519 6448819660: identical
                # words that satisfy a type are not charged as REPEAT).
                continue
            elif admit_is_default(decl) and [
                    n for n in _wvp.undecided.get(pr, ())
                    if _REG[n].normative not in ("forbidden", "deprecated")]:
                # An undecided schema that could SATISFY the pair (the same
                # rule as `Reviser.grade`) is asked under the ANY-READING
                # RULE (owner, 2026-10-01): it holds if some whole reading of
                # the words involved holds it, and the readings are named.
                # Refused only where a reason other than a reading leaves it
                # open; failed where every reading fails it.
                names = [n for n in _wvp.undecided[pr]
                         if _REG[n].normative not in ("forbidden",
                                                      "deprecated")]
                _sat, names = _wvp.resolve_readings(pr, names)
                if _sat:
                    schema_satisfied.append({"lines": pr,
                                             "satisfied_by": sorted(_sat),
                                             "readings": _sat})
                    pair_schemas[pr] = sorted(set(pair_schemas.get(pr, ()))
                                              | set(_sat))
                    continue
                # An identical word no reading clears stays a REPEAT; it is
                # resolved first, as `Reviser.grade` does (her/her).
                if not names or v[3].startswith("REPEAT"):
                    _kept.append(v)
                    continue
                refusals.append({"lines": pr,
                    "endwords": (endwords[v[0]-1], endwords[v[1]-1]),
                    "unreadable": [], "schemas": sorted(names),
                    "reason": "Default relation remains unresolved in applicable schemas: "
                              + ", ".join(sorted(names))})
                refused.add(pr)
            else:
                _kept.append(v)
        violations = _kept
    # transitivity defect within letter groups: a~b, b~c, a!~c.
    # A triangle containing a refused edge is UNKNOWN, not defective: a missing
    # edge there is a missing measurement. Counting it would manufacture a
    # structural finding out of an unreadable word.
    #
    # AND IT MANUFACTURED ONE OUT OF A PAIR THIS FUNCTION HAD ALREADY PASSED,
    # UNTIL 2026-08-26 (`MISSING.md` M-139). `ok()` asked `admits()` at
    # `decl.admit` — the coarse relations — thirty lines under the block
    # that satisfies a pair on ANY of the 77 schemas (M-116). So a pair the
    # whole-vocabulary default satisfied was an ABSENT EDGE here, and a
    # triangle with two scalar edges and one schema edge was counted as a
    # transitivity defect: the same function reporting the pair satisfied and
    # the triangle broken, on one run. `_schema_ok` is the set of pairs
    # standing in a schema, read from `schema_satisfied` above rather than
    # re-derived, so the two
    # readings cannot drift (doctrine 1) and no second stream is built.
    _schema_ok = ({tuple(d["lines"]) for d in schema_satisfied}
                  if admit_is_default(decl) else set())
    defect = 0
    unknown_triangles = 0
    groups = {}
    for idx, letter in enumerate(scheme.upper()):
        groups.setdefault(letter, []).append(idx)
    for letter, members in groups.items():
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                for c in range(b + 1, len(members)):
                    i1, i2, i3 = members[a], members[b], members[c]
                    def ok(x, y):
                        s = matrix[min(x, y)][max(x, y)]
                        # `theta_for`, NOT `decl.theta_rhyme`: this closure is
                        # the SAME mandate question the chain above asks, and
                        # M-139 is the entry for what happens when a door
                        # moves and this closure does not move with it — a
                        # pair reported satisfied above and absent as an edge
                        # here, on one run.
                        return admits_decl(s, decl) \
                            or (min(x, y) + 1, max(x, y) + 1) in _schema_ok
                    if any((min(x, y) + 1, max(x, y) + 1) in refused
                           for x, y in ((i1, i2), (i2, i3), (i1, i3))):
                        unknown_triangles += 1
                        continue
                    edges = [ok(i1, i2), ok(i2, i3), ok(i1, i3)]
                    if sum(edges) == 2:
                        defect += 1
    return {"scheme": scheme, "endwords": endwords,
            "pair_scores": [
                {"lines": (i + 1, j + 1), "endwords": (endwords[i], endwords[j]),
                 "score": matrix[i][j]["total"],
                 "relations": sorted(
                     set(matrix[i][j]["relations"])
                     | set(pair_schemas.get((i + 1, j + 1), ()))),
                 "reading_verdict": matrix[i][j].get("reading_verdict"),
                 "flags": matrix[i][j]["flags"],
                 # The number's PROVENANCE, beside the number. `endwords` is
                 # the pair the scheme mandates; `spans` is the pair that was
                 # actually compared, and they differ whenever the winning
                 # anchor is a mosaic reach.
                 "spans": matrix[i][j].get("spans"),
                 "spans_note": spans_note(matrix[i][j]),
                 # The CLAIM the report line makes, evaluated. `endwords` and
                 # `score` on one row is an assertion that those two words
                 # produced that number; this is that assertion's verdict, so
                 # a consumer does not have to re-derive it and derive it
                 # differently. Adversary 7.
                 "spans_claim": matrix[i][j]["spans"].claims(
                     endwords[i], endwords[j]),
                 "spans_kinds": matrix[i][j]["spans"].kinds}
                for i in range(n) for j in range(i + 1, n)],
            "violations": violations,
            # Index-aligned with `violations`, exactly as `edge_spans` is with
            # `edges`, because the violation tuple's arity is what battery.py
            # and every triage script unpack and a fifth field would break
            # them. A violation whose number came from other spans is a
            # violation somebody will triage to the wrong layer.
            "violation_spans": [
                {"lines": (v[0], v[1]),
                 "endwords": (endwords[v[0] - 1], endwords[v[1] - 1]),
                 "spans": matrix[v[0] - 1][v[1] - 1]["spans"],
                 "claim": matrix[v[0] - 1][v[1] - 1]["spans"].claims(
                     endwords[v[0] - 1], endwords[v[1] - 1]),
                 "note": spans_note(matrix[v[0] - 1][v[1] - 1])}
                for v in violations],
            # THE WHOLE-VOCABULARY DEFAULT'S OWN COUNT (M-116): mandated
            # pairs the scalar chain charged and a schema satisfied, with
            # the names that answered. Never summed into `violations`
            # (doctrine 79) — this key is what keeps the two passes
            # tellable apart.
            "pairs_schema_satisfied": schema_satisfied,
            "collisions": collisions,
            "refusals": refusals,
            "readability": records,
            "pairs_mandated": len(mandated),
            "pairs_refused": len(refusals),
            "pairs_judged": len(mandated) - len(refusals),
            "transitivity_defect_triangles": defect,
            "transitivity_unknown_triangles": unknown_triangles}


# ---------------------------------------------------------------------------
# Graph mode — the primary object. Chains, partitions, and letter schemes
# are all lossy projections of this.
# ---------------------------------------------------------------------------

def bron_kerbosch(R, P, X, adj, out):
    if not P and not X:
        if len(R) >= 2:
            out.append(sorted(R))
        return
    pivot = max(P | X, key=lambda v: len(adj[v]), default=None)
    for v in list(P - (adj[pivot] if pivot is not None else set())):
        bron_kerbosch(R | {v}, P & adj[v], X & adj[v], adj, out)
        P.discard(v)
        X.add(v)


def rhyme_graph(lex, lines, decl, theta=None, profile=None):
    """Full pairwise score matrix -> weighted graph -> maximal cliques
    (tolerance classes). Cliques may OVERLAP: those structures have no
    letter-scheme representation. The graph is the answer; everything
    else is a view.

    An unreadable end word used to make a node vanish from the graph in
    complete silence: `line_anchors` gave nothing, `score` said NO_ANCHOR,
    `admits` said no, the node ended up isolated, and the `oov` this function
    already computed was DISCARDED from the return value. A reader then could
    not tell an isolated node from an unread one. Isolation is now typed:
    `unreadable_nodes` names the nodes nothing could be measured about, and
    `refused_edges` names the pairs that were never compared. An edge missing
    for a refused pair is a missing MEASUREMENT, not a measured non-relation.
    """
    # Same fail-fast as `check_scheme`, and for the same reason: the graph IS
    # the primary object (doctrine 2), so which comparator built it is not a
    # detail that may be silently substituted.
    channel_profile(profile)
    if theta is None:
        theta = decl.theta_rhyme
    data = []
    for line in lines:
        ancs, last, oov = line_anchors(lex, line)
        data.append({"anchor": ancs, "endword": last, "oov": oov})
    records = readability_records(lex, lines, [d["anchor"] for d in data])
    n = len(data)
    edges = []
    edge_spans = []
    refused = []
    adj = {i: set() for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            if records[i]["final_unreadable"] or records[j]["final_unreadable"]:
                refused.append((i, j))
                continue
            s = best_score(data[i]["anchor"], data[j]["anchor"], decl,
                           data[i]["endword"], data[j]["endword"],
                           profile=profile)
            if admits(s, theta) or "REPEAT" in s["relations"]:
                edges.append((i, j, s["total"], relation_label(s)))
                # A parallel list, index-aligned with `edges`, because the
                # edge tuple's arity is pinned by a regression test and an
                # edge weight that quietly grew a fifth field would break a
                # reader who unpacks it. See `spans_note`.
                edge_spans.append({"nodes": (i, j),
                                   "spans": s.get("spans"),
                                   "note": spans_note(s)})
                adj[i].add(j)
                adj[j].add(i)
    cliques = []
    bron_kerbosch(set(), set(range(n)), set(), adj, cliques)
    membership = {}
    for ci, cl in enumerate(cliques):
        for v in cl:
            membership.setdefault(v, []).append(ci)
    overlapping = {v: cs for v, cs in membership.items() if len(cs) > 1}
    return {"endwords": [d["endword"] for d in data],
            "edges": edges, "edge_spans": edge_spans, "cliques": cliques,
            "overlapping_nodes": overlapping,
            "letter_representable": not overlapping,
            "readability": records,
            "unreadable_nodes": [
                {"node": r["line"] - 1, "line": r["line"],
                 "endword": r["final_token"], "reason": r["reason"]}
                for r in records if r["final_unreadable"]],
            "refused_edges": refusals_for_pairs(records, refused),
            "pairs_total": n * (n - 1) // 2,
            "pairs_refused": len(refused),
            "pairs_judged": n * (n - 1) // 2 - len(refused)}


# ---------------------------------------------------------------------------
# Chain inference — discovery mode for through-composed verse
# ---------------------------------------------------------------------------

def infer_chains(lex, lines, decl, theta_chain=None, comparator=None):
    """Discovery mode: no predeclared scheme. A line joins the open chain by
    matching either of the chain's last TWO rhyming members (interleave-safe:
    xAxA odd-rhyme structures). One consecutive non-matching line is held as
    a filler if the following line rejoins; two consecutive misses close the
    chain. Chains may drift (neighbor coherence, not global): the tolerance
    structure.

    The per-chain `oov` field used to be collected over MEMBERS only. An
    unreadable line cannot match anything, so it is exactly the line that ends
    up a FILLER -- which means the one field that recorded unreadability
    systematically dropped it in the only case where it mattered. Measured on
    the constructed case: a chain whose filler is `zzzqx` reported `oov: []`.
    `oov` now covers fillers too, and `unreadable` names, per chain, which of
    its lines the harness could not read and why.
    """
    if not lines:
        return []
    if theta_chain is None:
        theta_chain = decl.theta_rhyme
    data = []
    for line in lines:
        ancs, last, oov = line_anchors(lex, line)
        data.append({"anchor": ancs, "endword": last, "oov": oov})
    records = readability_records(lex, lines, [d["anchor"] for d in data])

    def match(i, j):
        s = best_score(data[i]["anchor"], data[j]["anchor"], decl,
                       data[i]["endword"], data[j]["endword"])
        if comparator is not None:
            # Fitted log-odds. theta_chain is then a calibrated
            # false-positive rate, not a point on a [0,1] similarity.
            best = None
            for aa in (data[i]["anchor"] or [[]]):
                for ab in (data[j]["anchor"] or [[]]):
                    t, _ = comparator.score(aa, ab)
                    if t is not None and (best is None or t > best):
                        best = t
            # The conjunctive band is ORTHOGONAL to the comparator and must
            # apply to both, or the two are not comparable. Without this the
            # fitted path was measured band-off against a band-on hand-set
            # baseline, which conflates two separate changes.
            ok = (best is not None and best >= theta_chain
                  and bool(s["relations"] & ADMITTABLE_RELATIONS))
            return ok or "REPEAT" in s["relations"]
        return admits(s, theta_chain) or "REPEAT" in s["relations"]

    chains = []
    members, fillers, pending = [0], [], None
    for i in range(1, len(data)):
        tail = members[-2:]
        if any(match(i, t) for t in reversed(tail)):
            if pending is not None:
                fillers.append(pending)
                pending = None
            members.append(i)
        elif pending is None:
            pending = i
        else:
            chains.append((members, fillers))
            members, fillers = [pending], []
            pending = None
            tail = members[-2:]
            if any(match(i, t) for t in reversed(tail)):
                members.append(i)
            else:
                chains.append((members, []))
                members = [i]
    if pending is not None:
        chains.append((members, fillers))
        members, fillers = [pending], []
    chains.append((members, fillers))

    out = []
    for members, fillers in chains:
        pairs = []
        span_pairs = []
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                s = best_score(data[members[a]]["anchor"],
                               data[members[b]]["anchor"], decl,
                               data[members[a]]["endword"],
                               data[members[b]]["endword"])
                pairs.append(s["total"])
                sp = s.get("spans")
                if sp and sp["mosaic"]:
                    span_pairs.append(
                        {"lines": (members[a] + 1, members[b] + 1),
                         "note": spans_note(s)})
        ends = [data[m]["endword"].lower() for m in members]
        out.append({
            "figure": ("epiphora" if len(members) >= 3
                       and len(set(ends)) == 1 else "rhyme"),
            "lines": [m + 1 for m in members],
            "endwords": [data[m]["endword"] for m in members],
            "fillers": [(f + 1, data[f]["endword"]) for f in fillers],
            "length": len(members),
            "mean_coherence": (round(sum(pairs) / len(pairs), 3)
                               if pairs else None),
            "max_drift": (round(min(pairs), 3) if pairs else None),
            # `mean_coherence` is a mean over pairs and the endwords printed
            # beside it are only the pairs' LABELS. These are the pairs whose
            # contribution came from a span reaching past the end word, so a
            # reader can tell a chain of end rhymes from a chain of mosaics.
            "mosaic_pairs": span_pairs,
            # members AND fillers: a filler is where an unreadable line lands.
            "oov": sorted({w for m in list(members) + list(fillers)
                           for w in data[m]["oov"]}),
            "unreadable": [
                {"line": m + 1, "endword": records[m]["final_token"],
                 "role": "member" if m in members else "filler",
                 "reason": records[m]["reason"]}
                for m in sorted(set(members) | set(fillers))
                if records[m]["final_unreadable"]],
        })
    return out


def check_prasa(lex, lines, position=2):
    """Indic prasa: identical consonant at a fixed syllable position in
    every line (default: onset of syllable 2). Positional constraint —
    line-end anchoring does not apply."""
    report = []
    consonants = []
    for line in lines:
        phones, _, oov = lex.transcribe(line)
        sylls = syllabify(phones)
        c = (sylls[position - 1]["onset"][:1]
             if len(sylls) >= position else [])
        consonants.append(c[0] if c else None)
        report.append({"line": line, "consonant": c[0] if c else None,
                       "oov": oov})
    target = consonants[0]
    ok = all(c == target and c is not None for c in consonants)
    return {"position": position, "target": target, "satisfied": ok,
            "lines": report}


# ---------------------------------------------------------------------------
# Song structure — blueprint layer (declared, not discovered)
# ---------------------------------------------------------------------------

def parse_lyric_sections(text):
    """Split a lyric sheet on [Section Name] headers (Suno-compatible)."""
    sections, name, buf = [], None, []
    for raw in text.splitlines():
        line = raw.strip()
        m = re.fullmatch(r"\[(.+)\]", line)
        if m:
            if name is not None:
                sections.append((name, buf))
            name, buf = m.group(1).strip(), []
        elif line:
            buf.append(line)
    if name is not None:
        sections.append((name, buf))
    return sections


# `group_sounds`/`check_song`, the OLD blueprint schema this file's `song`
# verb used to read ({"sections":[{"name","type","lines","scheme"} |
# {"name","type","ref": prior name}]}), were REMOVED 2026-08-12. Every
# blueprint shipped in this repo had already moved to the bar-grid shape
# (bars/start_bar/meter/function, per-line bar/beat/duration) that
# `quality/grid.py`/`quality/fit.py`/`quality/revise.py` all read, and
# `check_song` could not process that shape at all -- it refused by name on
# EVERY real blueprint in `examples/`, silently, since the rewrite. `song`
# now reads the same shape and the same Reviser pipeline `brief`/`verify`/
# `revise --blueprint=` do; see its dispatch in `main()`.





LONG_VOWELS = {"IY", "UW", "AA", "AO", "ER", "EY", "OW", "AY", "AW", "OY",
               # extended inventory: the long, centring and diphthongal ones
               # (LOT OO and the Scottish centralised EO are short).
               "IA", "EA", "UA", "OA", "EU", "OE", "EE", "IE", "IU", "UI",
               "OU", "AI", "EI", "UU", "AU", "II", "UO", "IO", "UE", "OI"}


def syllable_weight(s):
    return "G" if (s["nucleus"] in LONG_VOWELS or s["coda"]) else "L"


def line_weights(lex, text):
    phones, _, oov = lex.transcribe(text)
    sylls = syllabify(phones)
    pattern = "".join(syllable_weight(s) for s in sylls)
    matra = sum(2 if c == "G" else 1 for c in pattern)
    return pattern, matra, oov


def word_syllable_map(lex, text):
    """Syllables of a line, each tagged with the word and word index it came
    from.

    A word CMUdict cannot read contributes NO syllables, so `out[-1]["word"]`
    is the last word the dictionary could READ, which is not in general the
    line's last word. Anything that wants the rhyme word must use
    `raw_final_token`, and `widx` is kept so a caller can see the gap.

    THE FULL PROVENANCE TAG SET SINCE 2026-08-23, and it was a CRASH before.
    This function tagged `word` and `widx`; `_tag_span_words` \u2014 the tagger on
    the `line_anchors` path \u2014 tags those plus `syl_in_word`, `word_syllables`,
    `word_read` and `word_unread`. `span_provenance` GUARDS on `widx` and then
    READS all six, so a span built from this map passed the guard and died on
    `KeyError: 'syl_in_word'` inside `best_score`. Nothing had ever handed it
    one: `internal_matches` is this map's only in-tree consumer and it calls
    `score()` directly, never `best_score`. The slot layer
    (`quality/slots.py`) is the first caller to route a non-final span through
    the full comparator, and it found this on its first probe.
    TAGGED HERE RATHER THAN AT THE NEW CALLER, because the alternative is a
    second tagging implementation beside `_tag_span_words` (doctrine 1), and
    because this map is the one object that already knows every value: it
    syllabifies word by word, so the count and the position within the word
    are what its own loop is holding. `span_provenance`'s guard is widened in
    the same commit to test every key it reads, so a span from a THIRD reader
    gets the documented `None` \u2014 "cannot say" \u2014 instead of a traceback.
    """
    lex = lex.for_line(text) if hasattr(lex, "for_line") else lex
    # `widx` is the `line_tokens` coordinate of the lexicon's scheme; a
    # numeral token without a declared reading emits no syllables (its
    # refusal is reported by `line_readability` and `fit.read_line`).
    words = line_tokens(text, strip_parens=lex.strip_parens, scheme=_scheme_of(lex))
    out = []
    for k, w in enumerate(words):
        reader = lex.for_token(k) if hasattr(lex, "for_token") else lex
        phones = []
        for piece in (reader.word_pieces(w) if hasattr(reader, "word_pieces") else re.split(r"[-\u2011]", w)):
            if not piece:
                continue
            p, _ = reader.transcribe_word(piece)
            phones.extend(p)
        lw = fold_apostrophes(w).lower().strip("'\".,;:!?()[]")
        final = (k == len(words) - 1)
        # A SMALL WORD MAY BE SUNG STRESSED (owner ruling 2026-10-01): the
        # demoted or unstressed reading stays the one every count is
        # calibrated on, and a whole dictionary reading that DOES carry a
        # stress is kept beside it as `sung_alt` -- the word's own stressed
        # reading (`by` B AY1), or another reading where the one read here
        # has none (`in` IH1 N, `a` EY1, `and` AE1 N D) -- so a slot that
        # needs a stressed syllable here can still find one, whole.
        sung = None
        stressed = lambda ph: [int(x[-1]) for x in ph if x[-1:].isdigit()]
        if weak_token(reader, lw, phrase_final=final):
            if any(x in (1, 2) for x in stressed(phones)):
                sung = list(phones)
            phones = [re.sub(r"[12]$", "0", ph) for ph in phones]
        if sung is None and phones and not any(
                x in (1, 2) for x in stressed(phones)):
            sung = next((list(alt) for alt in
                         getattr(reader, "entries", {}).get(lw, ())
                         if any(x in (1, 2) for x in stressed(alt))), None)
        # A line-final word with no stress in its entry may be heard
        # stressed (owner ruling 2026-11-23): where no reading of its own
        # carries a stress, its own vowel heard stressed is `sung_alt`.
        if (sung is None and final and phones
                and sung_stressed_at_line_end(reader, w)):
            sung = stressed_hearing(phones)
        # The hyphen halves, read exactly as `_tag_span_words` reads them:
        # a span may name a token that is only partly the string it was built
        # from, and a provenance record that cannot say so is the defect
        # `token_pieces` exists to close.
        rd, un = (token_pieces(reader, w) if HYPHEN_SPLIT.search(w)
                  else (None, None))
        sylls = syllabify(phones)
        sung_sylls = syllabify(sung) if sung else None
        if sung_sylls is not None and len(sung_sylls) != len(sylls):
            sung_sylls = None
        for n, s in enumerate(sylls):
            s = dict(s)
            s["word"] = w
            s["widx"] = k
            #: 1-BASED within its word, matching `_tag_span_words`' own
            #: `seen[w]` counter \u2014 `span_provenance.partial_word` tests
            #: `first_syllable > 1`, so a 0-based count here would report
            #: every span as partial.
            s["syl_in_word"] = n + 1
            s["word_syllables"] = len(sylls)
            s["word_read"] = tuple(rd) if rd is not None else ()
            s["word_unread"] = tuple(un) if un is not None else ()
            if sung_sylls is not None:
                s["sung_alt"] = {k: sung_sylls[n][k] for k in
                                 ("onset", "nucleus", "coda", "stress")}
            out.append(s)
    return out


def _span_words(sylls, i, j):
    seen = []
    for s in sylls[i:j]:
        if not seen or seen[-1] != s["word"]:
            seen.append(s["word"])
    return " ".join(seen)


def internal_matches(lex, text_a, decl, text_b=None, theta=None,
                     max_span=3):
    """Internal (within-line) or cross-line span matches between at most
    TWO texts.

    TWO AXES, TWO NAMES (`MISSING.md` E-3, closed 2026-09-06). `max_span` is
    the longest SPAN a candidate may cover, in SYLLABLES — it was called
    `max_window`, the same word `rhyme_density` needed for the LINE distance,
    one name over two coordinates (doctrine 1). This function has no line
    window of its own: it takes at most two texts and the CALLER decides which
    two, so the line-distance coordinate lives on `rhyme_density(window=)`,
    and the song-wide reading — every pair of lines, stanza breaks crossed — is
    `quality/relations.py`'s `internal rhyme` schema, `Figure(frame='song')`.
    Three readers, each declaring its own window; none answering for another.
    """
    if theta is None:
        theta = decl.theta_rhyme + 0.05
    A = word_syllable_map(lex, text_a)
    same = text_b is None
    B = A if same else word_syllable_map(lex, text_b)

    def anchors(X):
        out = []
        for i, s in enumerate(X):
            if s["stress"] in (1, 2):
                for L in range(1, max_span + 1):
                    if i + L <= len(X):
                        out.append((i, i + L))
        return out

    cands = []
    for (i, j) in anchors(A):
        for (k, m) in anchors(B):
            if same and k < j:
                continue
            if same and {x["widx"] for x in A[i:j]} == \
                    {x["widx"] for x in B[k:m]}:
                continue          # a word cannot rhyme with itself
            s = score(A[i:j], B[k:m], decl,
                      _span_words(A, i, j), _span_words(B, k, m))
            # A span pair is a match when it stands in ANY admittable
            # relation at the cut (RIME_RICHE at any scalar); the match
            # carries EVERY relation it stands in, never one label.
            if admits(s, theta) or "RIME_RICHE" in s["relations"]:
                cands.append((s["total"], (j - i) + (m - k),
                              i, j, k, m, s))
    cands.sort(key=lambda t: (-t[0], -t[1]))
    used_a, used_b, picked = set(), set(), []
    for tot, ln, i, j, k, m, s in cands:
        if any(x in used_a for x in range(i, j)):
            continue
        if any(x in used_b for x in range(k, m)):
            continue
        used_a.update(range(i, j))
        used_b.update(range(k, m))
        picked.append({"a": _span_words(A, i, j), "a_syll": (i, j),
                       "b": _span_words(B, k, m), "b_syll": (k, m),
                       "score": tot, "relations": sorted(s["relations"]),
                       "flags": s["flags"]})
    return picked, len(A), len(B)


def rhyme_density(lex, lines, decl, theta=None, window=1):
    """Share of a line's syllables caught in an internal or cross-line match.

    `window` is the LINE DISTANCE cross-line matches are asked at: 1 (the
    default, byte-identical to every reading before the coordinate existed)
    asks each line against its next; N asks every pair at distance 1..N; 0
    asks only within lines. DECLARED, and returned as `"window"`, because
    until E-3 closed this layer was distance <= 1 by the shape of one loop
    while `quality/relations.py`'s `internal rhyme` schema answered
    song-wide, and nothing said which window a number came from.

    `overall` is the union over every relation a match stands in;
    `by_relation` is each relation's own coverage (a perfect-rhyme match
    counts toward RHYME, ASSONANCE and CONSONANCE alike).

    `internal_matches` reads `word_syllable_map`, so an unreadable word is not
    in the denominator OR the numerator -- the density is computed over the
    readable part of the line and printed as if it were the line. Measured: two
    lines whose end word is `zzzqx` return 0.75 with no indication that a word
    was skipped. The number is left as it was (it is a fact about the readable
    material) and `unreadable` now says what was not in it.
    """
    per_line = []
    matched = [set() for _ in lines]
    # PER RELATION, TOO: a match stands in every relation it supports, so
    # each relation gets its own coverage; `overall` is their union.
    by_rel = {}

    def _mark(rels, idx, span):
        for r in rels:
            by_rel.setdefault(r, [set() for _ in lines])[idx].update(
                range(*span))
    totals = []
    for idx, line in enumerate(lines):
        picked, nA, _ = internal_matches(lex, line, decl, theta=theta)
        totals.append(nA)
        for p in picked:
            matched[idx].update(range(*p["a_syll"]))
            matched[idx].update(range(*p["b_syll"]))
            _mark(p["relations"], idx, p["a_syll"])
            _mark(p["relations"], idx, p["b_syll"])
    if not isinstance(window, int) or window < 0:
        raise ValueError(f"window must be a non-negative line distance, "
                         f"not {window!r}")
    for d in range(1, window + 1):
        for idx in range(len(lines) - d):
            picked, _, _ = internal_matches(lex, lines[idx], decl,
                                            text_b=lines[idx + d],
                                            theta=theta)
            for p in picked:
                matched[idx].update(range(*p["a_syll"]))
                matched[idx + d].update(range(*p["b_syll"]))
                _mark(p["relations"], idx, p["a_syll"])
                _mark(p["relations"], idx + d, p["b_syll"])
    for idx in range(len(lines)):
        d = len(matched[idx]) / totals[idx] if totals[idx] else 0.0
        per_line.append(round(d, 3))
    overall = (sum(len(m) for m in matched) / sum(totals)
               if sum(totals) else 0.0)
    records = readability_records(lex, lines)
    _den = sum(totals)
    by_relation = {r: round(sum(len(m) for m in ms) / _den, 3) if _den
                   else 0.0 for r, ms in sorted(by_rel.items())}
    return {"per_line": per_line, "overall": round(overall, 3),
            "by_relation": by_relation,
            "window": window,
            "readability": records,
            "unreadable": [{"line": r["line"], "words": r["unreadable"],
                            "reason": r["reason"]}
                           for r in records if r["unreadable"]]}


def consonant_skeleton(sylls):
    li = None
    for i in range(len(sylls) - 1, -1, -1):
        if sylls[i]["stress"] in (1, 2):
            li = i
            break
    if li is None:
        li = len(sylls) - 1
    cons = []
    for i, s in enumerate(sylls):
        if i < li:
            cons.extend(s["onset"])
            cons.extend(s["coda"])
        elif i == li:
            cons.extend(s["onset"])
    return cons



#: Typographic apostrophes fold to U+0027 BEFORE any word is extracted.
#:
#: Doctrine 26 was written after a curly apostrophe split `prepar'd` and put
#: the token `d` into an English rhyme table 75 times, which FLIPPED TWO
#: REGISTERED VERDICTS. The fix went into cym.py and fas.py and never came
#: back here: three strip sites in this file, and only ONE of them listed the
#: curly forms -- and stripping edges never helped anyway, because in `weep'd`
#: the apostrophe is INSIDE the word.
#:
#: The song corpus made it unavoidable: 7,550 curly apostrophes across 30
#: files, against 41,925 straight ones, so the SAME WORD arrives in two
#: typographies from two printers and produced two different end words.
APOSTROPHES = "\u2019\u2018\u02bc\u02bb\u055a\uff07`\u00b4"

#: The words whose leading apostrophe IS the word (folded, lower case):
#: every CMUdict headword that opens with one, every such row of
#: `data/eng_elision.tsv`, and the bare enclitics and `'n'`. Any other
#: token-initial `'` is an opening quotation mark and the reader drops it
#: (`_reader_line_v2`). `quality/test_reader_quotes.py` holds this list to
#: the two data files, and `src/lyric-tokens.js` mirrors it.
LEADING_ELISIONS = frozenset((
    "'bout", "'cause", "'course", "'cuse", "'em", "'frisco", "'gain",
    "'kay", "'round", "'til", "'tis", "'twas",
    "'gainst", "'mong", "'mongst", "'neath", "'twere", "'twixt", "'twould",
    "'d", "'ll", "'m", "'n", "'n'", "'re", "'s", "'t", "'ve",
))


def fold_apostrophes(text):
    """-> text with every typographic apostrophe folded to U+0027."""
    for ch in APOSTROPHES:
        text = text.replace(ch, "'")
    return text


def end_word_readings(reader, word):
    """-> the readings a check counts for `word` where it ends a line.

    Scheme v2 reads a word spelled with an apostrophe at its edge as spelled,
    its own entry first and then the bare word's readings it lacks
    (`Lexicon.pronunciation_variants`), so `'cause` is K AH0 Z before it is
    `cause`. A check that looked up only the bare key never counted the own
    entry: it judged a different word from the one the reader reads. Every
    other word, and every word under the frozen scheme v1, keeps the bare
    key's entry, as before."""
    # The bare key is the one every check already used, byte for byte.
    key = fold_apostrophes(word).lower().strip("'\".,;:!?()[]")
    bare = list((getattr(reader, "entries", None) or {}).get(key) or ())
    spelled = fold_apostrophes(word).lower().strip('"\u201c\u201d.,;:!?()[]')
    if (spelled != spelled.strip("'") and _scheme_of(reader) == "v2"
            and hasattr(reader, "pronunciation_variants")):
        return [list(p) for p in reader.pronunciation_variants(word)] or bare
    return bare


#: English enclitics that a 19th-century compositor may set with a SPACE before
#: the apostrophe: `There 's high and low`, `Wha 'll buy caller herrin'`.
#: Rogers's 1855 Modern Scottish Minstrel does it 189 times in Nairne and 81 in
#: Hogg, against THIRTEEN in all 17,555 lines of Burns -- same language, same
#: register, opposite tokenisation, purely because of the edition.
#:
#: Splitting there inflates the word count by up to 25% on an affected line,
#: which is the same defect class as fin.py counting a bare hyphen as a word.
#: The set is CLOSED and each member must be the WHOLE token, so word-initial
#: apheresis is untouched: Dorset's `'ithin`, `'twer`, `'oman` are single
#: tokens and never match, and neither does Scots `a'` or `o'`.
#:
#: ~~`'t` and `'n` WERE MEMBERS~~ -- STRUCK 2026-09-26, the day the joiner was
#: first wired (into `line_tokens`, `raw_final_token` and `Lexicon.transcribe`,
#: `MISSING.md` F-5). Neither is an enclitic: each is an ELIDED WORD that the
#: compositor set as a word. MEASURED over `lyric_reader.calibration_items` of
#: `corpus/song/eng_*`, all 99 spaced `'t` are the pronoun "it" -- `for 't`,
#: `in 't`, `Is 't Kate`, and the split proclitic of `'tis` in `now 't is
#: done` -- and all 5 spaced `'n` are elided "than"/"and"/"an"/Dorset "him"
#: (`More 'n it`, `keounty 'n' all`, `wi 'n`). Joining glued them onto the
#: word before (`for't`, `now't is`), which is a different word count and a
#: different end word, so the set is the six clitic FORMS and nothing else.
#: THE SET IS KEYED ON FORM, NOT SENSE, and three joins in that population
#: still glue an elided pronoun, named rather than hidden: `o 's heit` and
#: `At 's curpin` (`'s` = "his") and `gie 'm his dues` (`'m` = "them"), 3 of
#: 2,119. Telling those from `there 's`/`I 'm` needs the parse, not a list.
ENCLITICS = ("'s", "'ll", "'re", "'ve", "'d", "'m")
_SPACED_ENCLITIC = re.compile(
    r"(\w)\s+(" + "|".join(re.escape(e) for e in ENCLITICS) + r")\b", re.I)


def join_spaced_enclitics(text):
    """`There 's` -> `There's`; `for 't` stays two words. Folds apostrophes.

    The ONE reading of a spaced enclitic. Under reader scheme v2 the cut
    (`reader_line`) applies `_SPACED_ENCLITIC` itself, on its normalised
    stream, so the whitespace the join removes is known and the joined token
    keeps two raw pieces; this helper is the frozen v1 cutters' join and a
    public helper for callers that want the joined text. Three tokenisers
    that disagreed about what a word is misaligned `for_token(index)` and
    made `line_anchors` refuse a line whose last token and end word no
    longer matched. Leaves apheresis, elision and the elided words `'t`/`'n`
    alone (see `ENCLITICS`).
    """
    return _SPACED_ENCLITIC.sub(r"\1\2", fold_apostrophes(text))


#: A line that is not a line: `Oh, my poor Nelly Gray, &c.` is the printer's
#: shorthand for "and the rest of the chorus", i.e. LINE IDENTITY BY
#: REFERENCE. There are 941 of them in the English song corpus. Its last token
#: strips to `&c`, which is not a word and would enter the rhyme data as one.
#:
#: THE CONVENTION IS NOT ENGLISH, so the LANGUAGE IS A COORDINATE (doctrine
#: 45). The same mechanism, doing the same job in the same position, is spelt
#: differently in each printing tradition, and a single anonymous regex would
#: be a checker silently picking a language. Each entry is (LANGUAGES, gloss,
#: pattern); `chorus_stub_match` returns WHICH one fired.
#:
#: THE FIRST FIELD IS A SET, NOT A LANGUAGE, and that is the 2026-08-21 repair.
#: A form is attested in the printing traditions that USE it, and `&c.` is used
#: by two of the ones staged here: 989 line-final instances in `eng_*` and 33
#: in `cym_song_mynyddog.txt`, an 1915 Welsh edition whose printer reached for
#: the Latin abbreviation exactly as an English one would. Keying the table on
#: ONE language per form made both of the failures doctrine 45 names:
#:
#:   `chorus_stub_match("Ond dyma'r gwirionedd, &c.")`     -> ('eng', ...)
#:   `chorus_stub_match("Ond dyma'r gwirionedd, &c.", 'cym')` -> None
#:
#: the first attributing a Welsh line to English, the second -- the worse one,
#: because it is silent and it is what a caller who KNOWS the language gets --
#: telling that caller there is no pointer here at all, which puts 33 refrain
#: pointers into rhyme extraction as if they were sung text.
#:
#: BACKLOG 2.4 expected the remaining work to be a Welsh WORD (`ac ati`). It
#: is not: `ac ati`, `ac yn y blaen` and `a.y.y.b` occur ZERO times line-final
#: in the staged Welsh, and `&c.` occurs 33 times. The entry's premise was
#: falsified by the corpus and the fix is the opposite shape -- not a fourth
#: pattern, a second attestation on the first one.
#:
#: AND THE SET EARNS ITS KEEP IN THE OTHER DIRECTION TOO. Five lines in
#: `fin_wahanen_laulukirja.txt` end `etc.` and are NOT refrain pointers --
#: they are truncated source citations in editorial Finnish prose
#: (`Mukailtu C. M. Bellmanin teoksesta "Fader Berg i hornet stoter" etc.`).
#: No punctuation rule separates them: three Welsh and two English lines with
#: the identical `"quoted," &c.` shape ARE genuine pointers. What separates
#: them is the coordinate -- Finnish printing's pointer is `j. n. e.`, `etc.`
#: is not attested for `fin`, and so asking with `language='fin'` drops all
#: five without a heuristic.
#:
#: Every pattern is ANCHORED at end of line, because that is where the
#: abbreviation stands in all of them -- these are not general abbreviation
#: detectors and must not become them. `j. n. e.` mid-line is a writer using
#: the phrase, not a printer pointing at a refrain.
CHORUS_STUB_FORMS = (
    # `&c.` / `etc.` -- English songsters (941 instances when A-1 counted
    # them; 989 line-final in the corpus as staged 2026-08-21) AND Welsh
    # ones (33, all in `cym_song_mynyddog.txt`, e.g. `Rhowch, &c.`,
    # `Dysgwch ddweyd "Na," &c.`). Latin abbreviation, two printing
    # traditions, one form.
    (("eng", "cym"), "&c. / etc. (et cetera)",
     re.compile(r"&c\.?$|&amp;c\.?$|\betc\.?$", re.I)),
    # `j. n. e.` = ja niin edelleen. In the Kanteletar's cumulative chain-songs
    # every verse after the first is abbreviated this way -- a refrain pointer
    # doing exactly `&c.`'s job, in 1840 Finnish. The tokens `j` and `n` are
    # unreadable to fin.py; the `e` IS readable and enters the vowel-initial
    # alliteration class as a word Lonnrot never wrote, which is the worse of
    # the two failures because it is silent.
    (("fin",), "j. n. e. (ja niin edelleen)",
     re.compile(r"\bj\.\s*n\.\s*e\.?$", re.I)),
    # `d. s. b.` = dan sebagainya. M-4 records 108 in PG47873's SOURCE
    # (100 unspaced, eight spaced), but zero in the staged pantun extract.
    # These are different populations; the extract's zero never invalidated
    # the source convention. Both forms are recognised without rewriting text.
    (("msa",), "d. s. b. (dan sebagainya)",
     re.compile(r"\bd\.\s*s\.\s*b\.?$", re.I)),
)

#: What may stand BETWEEN the abbreviation and the end of the line and still
#: leave it a stub: closing quotes, and the EDITOR's own additions -- a
#: footnote reference `[41]` or a parenthetical gloss. Doctrine 58: an
#: editorial bracket is a coordinate, so the allowance is declared here and
#: named in the code rather than hidden inside three regexes.
#:
#: In the Kanteletar it is the difference between catching 6 of 8 stubs and
#: catching 8 of 8: `Aita mulle päälle kaatui j. n. e. [41]` and
#: `Pytikästä j. n. e. (vaikka loppumattomaan).` are stubs whose printer put
#: something after the pointer. Bounded to 60 characters and to bracketed
#: groups so this stays a tail-stripper and does not become a licence to
#: search the whole line.
_STUB_EDITORIAL_TAIL = re.compile(
    r"(?:\s*[\[(][^\[\]()]{0,60}[\])])*\s*[\"'”’.,;:!?]*\s*$")

#: Back-compatible single pattern: any declared convention. Kept because it
#: was the module's public name, and because a caller that does not care which
#: language answered should not have to iterate the table.
CHORUS_STUB = re.compile(
    "|".join(f"(?:{p.pattern})" for _, _, p in CHORUS_STUB_FORMS), re.I)


def _chorus_stub_text(line):
    """Ignore paired Gutenberg italic delimiters, not the words they enclose.

    D'Urfey prints `The Muses now, _&c._`; treating that line as complete
    admits a pointer-containing block as a target. Share this preparation
    across the detector, language reporter and incipit extractor.
    """
    return _STUB_EDITORIAL_TAIL.sub(
        "", re.sub(r"_([^_\n]+)_", r"\1", line.strip()))


def chorus_stub_incipit(line, language=None):
    """Printed words before the declared pointer; None means not a stub.

    Uses the detector's own forms and editorial-tail rule. An empty string
    means a bare pointer, which cannot identify a target by its words.
    """
    s = _chorus_stub_text(line)
    for langs, _, pat in CHORUS_STUB_FORMS:
        if language is not None and language not in langs:
            continue
        match = pat.search(s)
        if match:
            return s[:match.start()].strip()
    return None


def chorus_stub_languages(line):
    """-> the tuple of languages whose printing attests the pointer on this
    line, `()` if the line carries no declared pointer.

    Length > 1 means the FORM is shared -- `&c.` is attested for both `eng`
    and `cym` -- and therefore that the line alone cannot say which tradition
    printed it. A caller that needs one answer must supply the language.
    """
    s = _chorus_stub_text(line)
    for langs, _, pat in CHORUS_STUB_FORMS:
        if pat.search(s):
            return tuple(langs)
    return ()


def chorus_stub_match(line, language=None):
    """-> (language, gloss) of the refrain-pointer convention this line uses,
    or None if the line carries no declared pointer.

    NAMING A LANGUAGE restricts the test to the forms that tradition's printing
    attests, and answers with the language you asked about. This is the call to
    make whenever the language is known: it is what keeps a Welsh `&c.` from
    being reported as English, and what drops the five `etc.`-final Finnish
    citation lines that no punctuation rule separates (see the table above).

    LEAVING IT UNDECLARED answers `(None, gloss)` when the form is attested in
    more than one tradition -- `None` in the language slot means CANNOT TELL,
    never a guess, the same contract `Phonology.rhymes` carries. Before
    2026-08-21 this returned the first-declared language, so every Welsh
    pointer in the corpus was reported as English by a checker that had never
    been told the line was Welsh. The tuple is still truthy either way, so
    `is_chorus_stub` and every caller that only asks IS IT A POINTER are
    unaffected.
    """
    s = _chorus_stub_text(line)
    for langs, gloss, pat in CHORUS_STUB_FORMS:
        if language is not None and language not in langs:
            continue
        if pat.search(s):
            return (language if language is not None
                    else (langs[0] if len(langs) == 1 else None), gloss)
    return None


def is_chorus_stub(line, language=None):
    """True if the line is an abbreviated chorus return rather than sung text.

    Such a line must be EXCLUDED from rhyme extraction and RESOLVED against
    the chorus it points at -- it is not evidence about rhyme, it is a
    pointer. See MISSING.md A-1 and M-4. Use `chorus_stub_match` when the
    answer needs to say which language's convention it recognised.

    PASS THE LANGUAGE WHENEVER IT IS KNOWN. Undeclared, this asks whether ANY
    tradition's pointer stands at the end of the line, which is a wider
    question than any single corpus poses: five editorial-prose lines in
    `fin_wahanen_laulukirja.txt` end in a truncated Swedish title and answer
    True here, and answer False the moment `language="fin"` is supplied.
    """
    return chorus_stub_match(line, language) is not None


def _final_bits(sylls):
    """(line-final consonant, final stressed vowel) for groes strictness."""
    fc = sylls[-1]["coda"][-1] if sylls and sylls[-1]["coda"] else None
    fv = None
    for i in range(len(sylls) - 1, -1, -1):
        if sylls[i]["stress"] in (1, 2):
            fv = sylls[i]["nucleus"]
            break
    return fc, fv


def check_cynghanedd(lex, text, decl, language="cym", caesura="marked",
                     marks=None):
    """Cynghanedd, on the phonology of the language it belongs to.

    THE DEFECT THIS FIXES. This function has existed since the first commit and
    built its consonant skeleton with `word_syllable_map` -- CMUdict. Cynghanedd
    is a WELSH form and its whole substance is the consonant skeleton, so
    checking it on English phonemes meant the checker had never read a word of
    Welsh. The seven rule errors this function found are real findings about the
    RULES; they were never findings about Welsh, and nothing here said so.

    Welsh has eight digraphs -- ch dd ff ng ll ph rh th -- that are SINGLE
    consonants. An English reading splits `ll` into two /l/ and `dd` into two
    /d/, which corrupts every skeleton in the language while still producing
    plausible output. That is why this could not be approximated.

    `language` is now a coordinate of the declaration rather than an assumption
    (doctrine 1), and it DEFAULTS TO WELSH because that is what cynghanedd is.
    `language="eng"` keeps the original path for English-language imitation --
    Hopkins wrote it, and grading an English attempt at consonantal answering is
    a real use -- but it is now something a caller asks for by name.

    `caesura` is passed through to the Welsh path and is a declared coordinate:
    "marked" refuses a line whose caesura is not printed, "search" tries every
    word boundary and reports how many. A searched rate is not comparable with
    an unsearched one, which is why the caller has to name which it wanted.

    `marks` is the DECLARED caesura mark set (M-7/M-151): `None` reads
    `cym.CAESURA_MARKS` (`/` and `|`, never the dash unless declared), and a
    dash-printed edition declares its own convention (`marks=("--",)`). CYM
    ONLY: the eng imitation splits on commas and has no mark set, so a
    declared `marks` under `language="eng"` is REFUSED naming the
    conjunction rather than consumed and ignored — a coordinate accepted
    and dropped is this repo's most-filed defect.

    -> {"language", "phonology", "found": [(type, why)], "why_not": str,
        "positions_tried": int, "caesura": str, "marks": tuple (cym only)}
    """
    if language == "cym":
        from quality.phonology import get   # lazy: no base -> quality cycle
        w = get("cym")
        if caesura == "search":
            hit = w.cynghanedd_scan(text, marks=marks)
            kind, detail, tried = (hit["type"], hit["detail"],
                                   hit["positions_tried"])
        else:
            kind, detail = w.cynghanedd(text, caesura=caesura, marks=marks)
            tried = 1
        return {"language": "cym", "phonology": w.notation,
                "found": [(kind, detail)] if kind else [],
                "why_not": "" if kind else detail,
                "positions_tried": tried, "caesura": caesura,
                "marks": tuple(w.CAESURA_MARKS if marks is None else marks)}
    if marks is not None:
        raise ValueError(
            "marks= is a coordinate of the WELSH path: the eng imitation "
            "splits on commas and has no caesura mark set to declare. "
            "Refused rather than dropped (a declared coordinate consumed "
            "and ignored is the defect this repo keeps filing).")
    if language != "eng":
        raise ValueError(
            f"no cynghanedd phonology for {language!r}. Declared: 'cym' "
            f"(Welsh, the language of the form) and 'eng' (English "
            f"imitation). A language without a declared phonology is refused "
            f"rather than scored with another language's rules.")
    found = []
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) == 2:
        ma = word_syllable_map(lex, parts[0])
        mb = word_syllable_map(lex, parts[1])
        sa, sb = consonant_skeleton(ma), consonant_skeleton(mb)
        strict = []
        fca, fva = _final_bits(ma)
        fcb, fvb = _final_bits(mb)
        if fca and fca == fcb:
            strict.append("defect: identical line-final consonants")
        if fva and fva == fvb:
            strict.append("defect: identical final stressed vowels")
        if sa and sa == sb:
            found.append(("croes", f"skeleton {sa} answered exactly"
                          + ("; " + "; ".join(strict) if strict else "")))
        elif sa and len(sb) > len(sa) and sb[-len(sa):] == sa:
            found.append(("traws",
                          f"skeleton {sa} answered after unanswered "
                          f"bridge {sb[:-len(sa)]}"
                          + ("; " + "; ".join(strict) if strict else "")))
        elif sa and sb:
            chime = cluster_sim(sa, sb)
            if chime >= 0.6:
                found.append(("chime",
                              f"graded skeleton similarity {chime:.2f} "
                              f"({sa} ~ {sb}): cynghanedd-adjacent, "
                              f"not strict"))
    if len(parts) == 3:
        a1 = anchor(word_syllable_map(lex, parts[0]))
        a2 = anchor(word_syllable_map(lex, parts[1]))
        # The two half-lines' last words are in hand, so identity is asked
        # (M-136): a sain whose parts 1-2 END ON THE SAME WORD is a REPEAT,
        # not a rhyme, and scored wordless it read as one.
        s12 = score(a1, a2, decl,
                    (parts[0].split() or [""])[-1],
                    (parts[1].split() or [""])[-1])
        m2 = word_syllable_map(lex, parts[1])
        m3 = word_syllable_map(lex, parts[2])
        o2 = anchor(m2)[0]["onset"] if anchor(m2) else []
        link = None
        for s in m3:
            if s["stress"] in (1, 2) and o2 and s["onset"] == o2:
                link = s["word"]
                break
        # Parts 1-2 must STAND IN a rhyme relation at its cut, not merely
        # clear a scalar: an assonant-only pair is not the sain's rhyme.
        if admits(s12, decl.theta_rhyme, relations=RHYME_RELATIONS,
                  cuts=decl.theta_by_relation) and link:
            found.append(("sain",
                          f"parts 1-2 rhyme ({relation_label(s12)}) at "
                          f"{s12['total']}, part-3 "
                          f"link on onset {o2} at '{link}'"))
    sylls = word_syllable_map(lex, text)
    if len(sylls) >= 3 and sylls[-1]["stress"] == 0:
        final_word = sylls[-1]["word"]
        word_sylls = [s for s in sylls if s["word"] == final_word]
        if len(word_sylls) >= 2 and word_sylls[-2]["stress"] in (1, 2):
            pen = [word_sylls[-2]]
            limit = len(sylls) - len(word_sylls)
            for i in range(limit):
                if sylls[i]["stress"] in (1, 2):
                    s = score(pen, [sylls[i]], decl)
                    if admits(s, 0.9, relations=RHYME_RELATIONS):
                        found.append(
                            ("llusg",
                             f"penult of '{final_word}' rhymes "
                             f"'{sylls[i]['word']}' "
                             f"({relation_label(s)}) at {s['total']}"))
                        break
    return {"language": "eng",
            "phonology": "CMUdict General American — ENGLISH IMITATION of a "
                         "Welsh form, not cynghanedd on Welsh",
            "found": found, "why_not": ""}


RIDF_CLASS = {"AA": "alif", "UW": "waw", "OW": "waw",
              "IY": "ya", "AY": "ya", "EY": "ya",
              # a derived accent reading keeps its source vowel's class
              "IE": "ya", "EE": "ya", "UI": "ya", "OE": "waw", "IU": "waw"}


def _qafiya_parts(lex, line):
    """Rawi/ridf/ta'sis/wasl of a line's rhyme word, or a REFUSAL.

    This is where the shipped file carried `relations.py`'s bug: it took
    `word_syllable_map(...)[-1]["word"]`, the last word the DICTIONARY COULD
    READ, and called it the rhyme word. When the line's real last word is out
    of dictionary the two disagree and an earlier word is silently promoted to
    rhyme word -- REMEASURED 2026-08-11 at **9,806 of 189,985** corpus/song/
    lines (5.16%) and 61 of 2,128 sonnet lines (2.87%). Shakespeare's `grow'st`
    lines reported their rhyme word as `thou`; `zun` reported `the`. The whole
    qafiya profile is a MAJORITY over these, so a few substituted function
    words move the established rawi for every other line as well.

    Both figures here were `9,812 of 190,804` until the attribution cell
    removed 819 duplicated lines from the two Lyrical Ballads files and one
    hymn from the Tate file. The DIRECTION is the part worth keeping: the
    corpus lost 819 lines and the unreadable end-word rate went UP, 5.2677% ->
    5.2873%, because only 6 of the 819 that left had an unreadable end word.
    Every rate this repo measured over corpus/song/ before that date was
    diluted by text that was in it twice. `quality/test_readability.py` pins
    all four numbers.

    THE SUBSTITUTION IS NOT ONLY BETWEEN WORDS. It survives INSIDE one, on a
    hyphen, where `raw_final_token` and the syllable map agree and there is
    nothing left to disagree: 328 song line ends read a compound whose pieces
    did not all reach the lexicon. See `token_pieces` and `span_kind`'s
    `substituted`.

    It now refuses instead. Returning None was also not safe: `check_qafiya`
    read None as "radif/refrain line: licensed", turning 241 unreadable
    corpus/song/ lines into clean passes, so the refusal is typed.
    """
    final = raw_final_token(line, strip_parens=lex.strip_parens, scheme=_scheme_of(lex))
    if _scheme_of(lex) == "v2":
        # The end word is the line's last run only when that run IS its last
        # English token. `I said ×` ends on the token `×`, `love ×night` on a
        # fragment of `×night`: `line_anchors` and the relation stream refuse
        # both, and so does this, rather than judging `said` or `night`.
        # A closing sung ad-lib is not the end word (fix-list r16): the same
        # question is asked of the line up to its end word.
        rl = reader_line(line, lex.strip_parens, "v2")
        if rl.tokens and rl.runs:
            _tok, _run = rl.tokens[end_index(rl.tokens)], rl.runs[end_index(rl.runs)]
            if not (_tok.pieces == _run.pieces and _tok.text == _run.text):
                return {"unreadable": True, "endword": final,
                        "reason": (f"the line's last run {final!r} is not its last "
                                   f"English token {_tok.text!r}; its "
                                   f"printed end is no whole word. Refused, not "
                                   f"licensed.")}
    sylls = word_syllable_map(lex, line)
    if _scheme_of(lex) == "v2" and sylls:
        _e = end_word_index(line, lex.strip_parens, "v2")
        sylls = [s for s in sylls if s.get("widx") is None or _e is None or s["widx"] <= _e]
    if not sylls or final is None:
        return {"unreadable": True, "endword": final,
                "reason": (f"no readable syllable in the line; CMUdict reads "
                           f"none of it. Refused, not licensed.")}
    endword = sylls[-1]["word"]
    if endword != final:
        return {"unreadable": True, "endword": final,
                "reason": (f"CMUdict has no pronunciation for the end word "
                           f"{final!r}; the last READABLE word is "
                           f"{endword!r}. Refused rather than rhyming on "
                           f"{endword!r}, which is not the rhyme word.")}
    ws = [s for s in sylls if s["word"] == endword]
    ri = None
    for i in range(len(ws) - 1, -1, -1):
        if ws[i]["stress"] in (1, 2):
            ri = i
            break
    if ri is None:
        ri = len(ws) - 1
    rs = ws[ri]
    rawi = rs["coda"][-1] if rs["coda"] else (
        rs["onset"][-1] if rs["onset"] else None)
    ridf = (RIDF_CLASS.get(rs["nucleus"])
            if rs["coda"] and rs["nucleus"] in LONG_VOWELS else None)
    tasis = (ri >= 1 and ws[ri - 1]["nucleus"] == "AA"
             and bool(rs["onset"]))
    wasl = "".join(s["nucleus"] + "".join(s["coda"])
                   for s in ws[ri + 1:])
    wasl_nucleus = ws[ri + 1]["nucleus"] if ri + 1 < len(ws) else None
    return {"endword": endword, "rawi": rawi, "ridf": ridf,
            "tasis": tasis, "wasl": wasl, "wasl_nucleus": wasl_nucleus,
            "unreadable": False, "reason": None}


def check_qafiya(lex, lines, decl):
    norm = [re.sub(r"[^a-z ]", "", l.lower()).strip() for l in lines]
    from collections import Counter as _C
    counts = _C(norm)
    refrain = {i for i, nl in enumerate(norm) if counts[nl] >= 3}
    parts = [None if i in refrain else _qafiya_parts(lex, lines[i])
             for i in range(len(lines))]

    #: key -> {"candidates": [...], "count": n} for every profile slot the
    #: text left TIED. Empty when every slot had an outright winner. See
    #: `majority`; `profile` alone cannot carry this, which is the point.
    tied = {}

    def majority(key):
        # A refused line contributes NOTHING to the established profile. It
        # used to contribute a substituted function word, and the profile is a
        # majority, so one unreadable end word could move the declared rawi for
        # every other line in the poem.
        #
        # THE TIE IS NOT BROKEN BY THE SET'S ITERATION ORDER ANY MORE, and
        # that is doctrine 66 firing on this repo's own corpus. The line was
        # `max(set(vals), key=vals.count)`; `set` iteration is salted by
        # PYTHONHASHSEED, so on `corpus/song/eng_hymn_newton.txt` five runs of
        # the SAME command returned rawi D, R, R, D, D under seeds 0-4. Not a
        # near-miss: once the reader below is fixed, 23 of the 143
        # `corpus/song/eng_*.txt` files leave some slot tied -- 12 on rawi
        # (three of those four- and five-way), 10 on wasl_nucleus, 1 on ridf
        # -- and wasl_nucleus and ridf drive `iqwa` and `sinad al-ridf`
        # defects, so this was never a rawi-only problem.
        #
        # Sorting the candidates makes the pick reproduce. It does NOT make
        # the pick meaningful -- first-alphabetically is an arbitrary rule,
        # and a tie means the text genuinely does not establish this slot.
        # So the tie is RECORDED rather than swallowed: doctrines 20 and 28
        # want "cannot tell" kept mechanically distinct from a finding, and
        # here the two failure modes are already distinguishable in the return
        # value -- `None` means NO line offered a value for this slot, while a
        # `tied` entry means several did and the corpus does not choose among
        # them. Silently returning one of them collapses that distinction into
        # a coin flip. The caller discloses it; see `main`'s `qafiya` verb.
        vals = [p[key] for p in parts
                if p and not p.get("unreadable") and p[key] is not None]
        if not vals:
            return None
        counts = _C(vals)
        top = max(counts.values())
        # Homogeneous per key -- every value here is a phoneme/class string,
        # or (for `tasis`) a bool -- so a plain sort is total and stable.
        winners = sorted(v for v, n in counts.items() if n == top)
        if len(winners) > 1:
            tied[key] = {"candidates": list(winners), "count": top}
        return winners[0]

    prof = {k: majority(k) for k in ("rawi", "ridf", "tasis",
                                     "wasl", "wasl_nucleus")}
    audit, seen, refusals = [], {}, []
    for i, p in enumerate(parts):
        defects = []
        if p is None:
            audit.append((i + 1, "", ["radif/refrain line: licensed"]))
            continue
        if p.get("unreadable"):
            refusals.append({"line": i + 1, "endword": p["endword"],
                             "reason": p["reason"]})
            audit.append((i + 1, p["endword"] or "",
                          [f"REFUSED (not a defect): {p['reason']}"]))
            continue
        if p["rawi"] != prof["rawi"]:
            defects.append(f"rawi differs ({p['rawi']} vs "
                           f"{prof['rawi']}): not in the qafiya")
        if prof["ridf"] and p["ridf"] != prof["ridf"]:
            if {p["ridf"], prof["ridf"]} <= {"waw", "ya"}:
                pass
            else:
                defects.append(f"sinad al-ridf ({p['ridf']} vs "
                               f"{prof['ridf']})")
        if prof["tasis"] and not p["tasis"]:
            defects.append("sinad al-ta'sis (foundation alif missing)")
        if prof["wasl_nucleus"] and p["wasl_nucleus"] and \
                p["wasl_nucleus"] != prof["wasl_nucleus"]:
            defects.append(f"iqwa (post-rawi vowel {p['wasl_nucleus']} "
                           f"vs {prof['wasl_nucleus']})")
        ew = p["endword"].lower()
        if ew in seen:
            defects.append(f"ita (rhyme word repeats line {seen[ew]})")
        else:
            seen[ew] = i + 1
        audit.append((i + 1, p["endword"], defects))
    return {"profile": prof, "profile_tied": tied, "audit": audit,
            "refusals": refusals,
            "lines_total": len(lines), "lines_refused": len(refusals),
            "lines_judged": len(lines) - len(refusals)
            - sum(1 for p in parts if p is None)}


def dedupe_findings(findings):
    """Collapse identical findings, order preserved. BACKLOG 1.5.

    A slop-floor `Finding` carries one entry in `locations` per PAIR it was
    found on, and the revision loop fans it out one brief entry per entry --
    so a line standing in six shared-suffix pairs got the identical
    SHARED_SUFFIX paragraph six times. Cosmetic, and it actively buries the
    findings that are NOT repeated, which are the ones a writer needs.

    Keyed on (code, rendered text) rather than on identity, so two genuinely
    different findings of the same code both survive and only a true
    duplicate is dropped. This is the PRINT-layer guard: the fan-out itself
    lives in quality/revise.py and is that file's owner's to fix. Both are
    idempotent, so the guard is harmless once it is.
    """
    seen, out = set(), []
    for f in findings:
        key = (getattr(f, "code", None), str(f))
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


# ---------------------------------------------------------------------------
# THE ROLLUP — ONE FACT ABOUT THE DRAFT, SAID ONCE
#
# MEASURED, not guessed at. A real `song` run on a 16-line draft against a
# blueprint declaring `--subdivision 1` printed 91 findings over 208 lines, of
# which 48 were three codes each firing on ALL SIXTEEN lines --
# `SLOTS_EXCEEDED` x16, `CROWDED` x16, `PROMINENCE_EXCEEDS_HEADS` x16. Every
# one is CORRECT: the declared grid really is too tight for every line. But
# sixteen copies of one fact is one fact, and stating it sixteen times buries
# the three `REPEAT_IN_VERSE` flags that are the actual craft criticism.
#
# WHAT THIS IS NOT. It is not a filter and it does not decide anything. The
# FINDINGS are unchanged, the counts are unchanged, the severities are
# unchanged, and `song`'s exit code is computed from the finding set BEFORE
# this runs -- rendering may never move a verdict (doctrine 91: a count is a
# coordinate of the RENDERING, and this is the rendering). A rolled-up code
# names every line it fired on and carries its own count; nothing is summed
# across codes or across severities (doctrine 79).
#
# TWO RULES, ONE THRESHOLD, both spelled here so the number is not one nobody
# wrote down (doctrine 58):
#   SATURATED  the code fires on >= ROLLUP_SATURATION of the BRIEFED lines --
#              "(nearly) every line", which is a statement about the draft as
#              a whole rather than about any line in it.
#   IDENTICAL  every occurrence RENDERS THE SAME CHARACTERS. That is one fact
#              fanned out, not N measurements that happen to share a code:
#              `ANAPHORA_OVERLOAD` (removed 2026-11-22, owner's ruling) was a
#              whole-draft rate attached to each of the lines that carried the
#              opening word, so its message, its evidence AND its `locations`
#              list were byte-identical on all of them. A per-PAIR code (`NEAR_COLLISION`, `SCHEME_COLLISION`)
#              names different words every time and is never caught by this.
# Both need ROLLUP_MIN_LINES before they fire at all, so a four-line draft is
# rendered exactly as it was before this existed.
# ---------------------------------------------------------------------------

#: Share of the BRIEFED lines a code must fire on to be one fact about the
#: draft. 0.80 and not 1.00: the one-line-short case is the same fact --
#: on the measured 16-line run `SLOTS_EXCEEDED` would still have printed 15
#: blocks had a single short line fit its bar.
ROLLUP_SATURATION = 0.80

#: Below this many lines a rollup saves nothing and costs a reader the
#: per-line detail. Four is also the shortest draft `quality/floor.py` has a
#: calibrated profile for, so nothing shorter than a quatrain is ever folded.
ROLLUP_MIN_LINES = 4


def line_range(nums):
    """-> 'L1-L16' when the lines are contiguous, else every line named.

    NEVER truncated with an ellipsis. The rollup's whole warrant is that it
    loses nothing, and "L1, L3, L7 and 6 others" loses the six.
    """
    ns = sorted(set(nums))
    if not ns:
        return "no line"
    if len(ns) > 2 and ns == list(range(ns[0], ns[-1] + 1)):
        return f"L{ns[0]}-L{ns[-1]}"
    return ", ".join(f"L{n}" for n in ns)


def rollup_findings(briefs):
    """Group every per-line finding by (code, severity) and say which groups
    are ONE FACT. -> (groups, rolled).

    `groups` is {(code, severity): [(line_no, finding), ...]} in first-seen
    order; `rolled` is {(code, severity): "saturated" | "identical"} for the
    subset that renders as a single row. A key absent from `rolled` prints
    per line exactly as it always has.

    Pure and module-level on purpose: this is the arithmetic the report's
    headline counts are computed from, and a rendering rule that can only be
    checked by reading stdout is a rule nobody checks (`quality/test_verbs.py`
    §15 calls it directly).
    """
    n_briefed = len(briefs)
    groups = {}
    for b in briefs:
        for f in dedupe_findings(b.findings):
            key = (getattr(f, "code", "?"), getattr(f, "severity", "note"))
            groups.setdefault(key, []).append((b.line_no, f))
    need = math.ceil(ROLLUP_SATURATION * n_briefed) if n_briefed else 0
    rolled = {}
    for key, items in groups.items():
        lines_hit = {ln for ln, _ in items}
        if len(lines_hit) < ROLLUP_MIN_LINES:
            continue
        if len(lines_hit) >= need:
            rolled[key] = "saturated"
        elif len({str(f) for _, f in items}) == 1:
            rolled[key] = "identical"
    return groups, rolled


def _fmt_score(w1, w2, s):
    lines = [f"{w1}  ~  {w2}",
             f"  total: {s['total']}   relations: {relation_label(s)}"]
    note = spans_note(s)
    if note:
        lines.append(f"  {note}")
    for k, syl in enumerate(s["syllables"]):
        lines.append(f"  syllable {k+1}: nucleus {syl['nucleus']}"
                     f"  coda {syl['coda']}  onset {syl['onset']}"
                     f"  stress {'match' if syl['stress'] else 'MISMATCH'}")
    if s["flags"]:
        lines.append(f"  flags: {', '.join(s['flags'])}")
    return "\n".join(lines)


def _rel_show(stream, inst):
    """One relation instance as text: the two spans, in words."""
    def span_text(sp):
        us = [stream.units[i] for i in sp.idx if 0 <= i < len(stream.units)]
        toks, seen = [], set()
        for u in us:
            if (u.line, u.token) not in seen:
                seen.add((u.line, u.token))
                toks.append(u.token_text)
        lines = sorted({u.line + 1 for u in us})
        return f"L{'/'.join(map(str, lines))} {' '.join(toks)}"
    return f"{span_text(inst.a)}  ~  {span_text(inst.b)}"


# ---------------------------------------------------------------------------
#: Pair-scoped finding codes `screen` relays. Everything else the carrier
#: lines provoke is about the SCAFFOLD, not the pair, and relaying it
#: would teach a caller to distrust the instrument.
#: Writing-only prohibitions. Corpus reading does not use this screen.
SCREEN_PAIR_CODES = ("HOMEOTELEUTON", "MODAL_RHYME")

#: Two DIFFERENT carrier lines, every word CMUdict-readable, ending in the
#: screened words. Different on purpose: with identical carriers the
#: mosaic scorer finds the shared "evening to the" span and inflates a
#: non-rhyme's reported score (measured 0.762 on stone/window before this
#: was split), and two identical openings buy an ANAPHORA note about the
#: scaffold. The pair checks themselves read end words only.
_SCREEN_CARRIERS = ("we carry the evening to the {w}",
                    "and no one had to tell us about {w}")
#: Carriers for a NAMED schema whose placement two line ends cannot meet
#: (2026-10-27, end-of-day plan, #519 6448819660: the screen tests the
#: positions each type uses, not last words only). Keyed by the
#: `relations.placement_bindable` position each member is tried at.
_SCREEN_POSITION_CARRIERS = {
    "end": _SCREEN_CARRIERS,
    "head": ("{w} we carry the evening on",
             "{w} and no one had to tell us"),
    "internal": ("we carry the {w} to the evening",
                 "and no one told us {w} at all"),
}
#: The positions tried, in order; the first the schema's own placement
#: rules can meet is the one the screen judges at.
_SCREEN_POSITIONS = (("end", "end"), ("head", "head"),
                     ("internal", "internal"), ("head", "end"),
                     ("end", "head"), ("internal", "end"),
                     ("end", "internal"), ("head", "internal"),
                     ("internal", "head"))


def door_chance_note(door="any", entry=None):
    """-> one phrase pricing a RELATION FAMILY of the one default door by
    its PINNED chance rate, for a report line that names pairs standing in
    that family.

    ONE DOOR, COUNTED PER FAMILY (`quality/chance_rate.py`). Every pair is
    judged against every relation; `any` is the default door (at least one
    relation holds), and `admit` (the coarse relations at their cuts),
    `rhyme` (`RHYME_RELATIONS`) and `schema` (registry schemas) are families
    inside it, overlapping, never rival doors and never a rescue.

    THE FIGURE IS READ, NEVER RETYPED (standing rule 3, doctrine 1): the
    band is `chance_rate.ADOPTED[door]` over its sampler grid, rendered
    against the grid's draw size, so a repin there moves every report here.
    A disclosure; it moves no verdict. (Until 7 Dec 2026 it also printed the
    band as a multiple of one writer's poems' rate; that comparison was
    removed by the owner's ruling that no engine output rests on one
    writer.)
    """
    from quality import chance_rate as _CR
    lo, hi = _CR.ADOPTED[door]
    n = _CR.SHIPPED.n
    entry = entry or {"admit": "M-138", "rhyme": "M-138",
                      "schema": "M-140", "any": "M-140"}.get(door, "M-138")
    # The coarse families carry priced per-relation cuts (M-138,
    # `Declaration.theta_by_relation`); the schema family is unpriced
    # (M-140), and so is `any`, which contains it.
    priced = ("PRICED (M-138, quality/RESULTS_NEAR_RELATION_PRICING.md — "
              "each coarse relation carries its own cut, "
              "`Declaration.theta_by_relation`)"
              if door in ("admit", "rhyme") else f"UNPRICED ({entry})")
    return (f"chance rate is PINNED at {lo}..{hi} of {n:,} random CMUdict "
            f"pairs ({lo / n:.1%}–{hi / n:.1%}; quality/chance_rate.py, a "
            f"band over its sampler grid) and {priced}")


def _record_schemas(r):
    """-> the registry schema names a `pairs_schema_satisfied` record (or a
    verdict) stands in: its `schemas` when it carries them, else the
    registry names in `satisfied_by` (which also lists coarse relations)."""
    if r.get("schemas") is not None:
        return list(r["schemas"])
    # A DECLARED relation is stored namespaced (`schema:perfect rhyme`,
    # `class:RHYME`, `type:pararhyme`). Only the `schema:` namespace names a
    # registry schema; read as a bare name, `schema:perfect rhyme` resolved to
    # nothing and a declared perfect rhyme was reported "not heard as end
    # rhyme", and `class:RHYME` was listed as a schema (2026-10-02).
    #
    # A GROUP THAT DECLARES A CATALOG STRUCTURE is recorded as satisfied by
    # the structure's bare name (`masculine-rhyme`), which is no registry
    # schema either. It was listed as one, and a clean declared rhyme was
    # reported "not heard as end rhyme" at an UNCALIBRATED relation (bug hunt
    # 2026-11-20, finding 9). A catalog structure's name is skipped unless
    # the registry holds a schema of the same name. Any other name the
    # registry cannot resolve is still listed, and still counts as not
    # audible (`_split_by_audible_end`).
    from quality.relations import REGISTRY as _registry    # noqa: PLC0415
    from quality.structures import names as _structure_names  # noqa: PLC0415
    _structures = set(_structure_names())
    out = []
    for n in r.get("satisfied_by") or ():
        if n.startswith("schema:"):
            out.append(n[len("schema:"):])
        elif n.startswith(("class:", "type:")):
            continue
        elif n in _structures and n not in _registry:
            continue
        elif n not in ADMITTABLE_RELATIONS and n not in ("REPEAT", NO_ANCHOR):
            out.append(n)
    return out


def schema_default_disclosure(sch_sat):
    """-> the `SCHEMA RELATIONS` report lines for `grade()`'s
    `pairs_schema_satisfied`, or None when no pair stands in a schema.

    EVERY MANDATED PAIR IS JUDGED AGAINST THE WHOLE VOCABULARY (M-116), so
    this is not a rescue list: it names, for every pair that stands in any
    registry schema, EVERY schema it stands in, beside the coarse relations
    the verdict already carries. Laziness at these relations is
    UNCALIBRATED and the schema family's chance rate is printed beside
    them. Text only; nothing here gates.
    """
    recs = [dict(r, schemas=_record_schemas(r)) for r in (sch_sat or ())]
    recs = [r for r in recs if r["schemas"]]
    if not recs:
        return None
    egs = "; ".join(
        f"L{r['lines'][0]}~L{r['lines'][1]} (group "
        f"{r.get('label', '?')}): {', '.join(r['schemas'])}"
        for r in recs[:4])
    aud, inaud = _split_by_audible_end(recs)
    return (f"  SCHEMA RELATIONS: {len(recs)} mandated pair(s) stand in at "
            f"least one registry schema (every pair is judged against "
            f"every schema, beside the coarse relations) — {egs}"
            + (" …" if len(recs) > 4 else "")
            + " — laziness at these relations is UNCALIBRATED; "
            "declaring a relation narrows (M-116)\n"
            f"    of those, {len(aud)} read as END RHYME and {len(inaud)} "
            f"do NOT — two counts, never summed (M-140): a schema is the "
            f"end-rhyme reading only when BOTH its spans sit at the "
            f"line-final token and it requires the nucleus AND the coda to "
            f"agree. The rest are real relations this grade judges "
            f"correctly and a listener does not hear as the lines rhyming."
            + (("\n    not heard as end rhyme: "
                + "; ".join(f"L{r['lines'][0]}~L{r['lines'][1]}: "
                            f"{', '.join(r['schemas'])}" for r in inaud[:4])
                + (" …" if len(inaud) > 4 else "")) if inaud else "")
            + "\n"
            f"    (the schema family's {door_chance_note('schema')})")


def _split_by_audible_end(sch_sat):
    """-> (audible, not_audible) over `pairs_schema_satisfied` records —
    EVERY mandated pair that stands in a schema, not a rescued subset.

    `MISSING.md` M-140's reporting rule, registered in
    `quality/SCHEMA_END_READING_PREREGISTRATION.md` before it was measured.
    A pair is the END-RHYME READING when ANY schema it stands in is one
    `relations.audible_as_end_rhyme` accepts — M-120's derivation, both
    member spans at the line-final token and nucleus AND coda required to
    agree. `any` is the conservative direction: it can only move a pair into
    the audible half.

    A RENDERING, AND THE REGISTRATION'S OWN E3 SAYS SO. Nothing here moves a
    verdict, a score, a relation or a violation; the battery's
    mandated/judged/refused/violations quadruple is byte-identical either
    side of this function existing. ~~MEASURED on the maintained sonnet
    battery: 2 of 17 rescues read as end rhyme and 15 do not.~~ REPINNED
    2026-09-24 and MOVED OFF this docstring: that figure is the registered
    RESCUE population's (a pair satisfied by a schema and by no coarse
    relation), and under the N-relation model this function splits every
    pair standing in a schema, a wider population. The registered split is
    pinned in `quality/schema_end_reading.py` (2 of 31 audible), which
    `--check` holds; it is not this function's figure.

    LAZY, AND IT CATCHES NOTHING. The first draft wrapped both the import
    and the per-name judgement in `except Exception`, on the argument that a
    disclosure which crashes a grade is worse than the one it discloses.
    `test_verbs.py` §12 refused it — this file declares EXACTLY ONE broad
    handler, the span-lookup fallback — and the refusal was right twice
    over, because both handlers were guarding conditions that cannot occur:

      * the IMPORT is already paid by the caller. `sch_sat` is non-empty
        only when `grade()` judged pairs against the whole vocabulary, which
        imports from this same module.
      * an UNRESOLVABLE NAME never reaches the judge. `REGISTRY.get` returns
        None for it and the `is not None` test below is what makes it count
        as not audible — which is the behaviour the forgiving handler was
        added to provide, already provided.

    So the handlers were catching nothing and would have hidden a real
    failure the day one occurred, which is what §12 exists to stop. The
    registry import stays lazy because the cost is real; the swallowing is
    gone because the risk was not.
    """
    from quality.relations import REGISTRY as _REG, audible_as_end_rhyme as _aud
    audible, rest = [], []
    for r in sch_sat:
        hit = any(_REG.get(n) is not None and _aud(_REG[n])
                  for n in _record_schemas(r))
        (audible if hit else rest).append(r)
    return audible, rest


def near_relation_default_disclosure(verdicts, theta, *, default_groups=None,
                                     cuts=None):
    """-> the `NEAR ONLY` report line for `grade()`'s verdicts, or None when
    no satisfied mandated pair stands in a near relation WITHOUT any rhyme
    relation.

    A pair stands in every relation its sound supports, so a perfect rhyme
    is ALSO assonance and consonance and is not counted here. What this
    line names is the set-logic fact a reader needs: satisfied pairs whose
    COARSE relations include ASSONANCE or CONSONANCE and none of
    `RHYME_RELATIONS`, each printed with its FULL relation set and the cut
    each near relation was judged at (M-138). A disclosure: the verdicts
    are read, not moved. Grade verdicts carry one-based line numbers.
    """
    def _coarse(v):
        # The coarse relations the verdict ADMITTED at their cuts when it
        # says so; else the coarse names in its relation set.
        if v.get("admitted") is not None:
            return set(v["admitted"])
        return set(v.get("relations") or ()) & ADMITTABLE_RELATIONS
    near = [v for v in (verdicts or ())
            if v.get("why") is None
            and not _coarse(v) & RHYME_RELATIONS
            and _coarse(v) & NEAR_RELATIONS
            and (default_groups is None or v.get("group") in default_groups)]
    if not near:
        return None
    by = {}
    for v in near:
        for r in _coarse(v) & NEAR_RELATIONS:
            by[r] = by.get(r, 0) + 1
    egs = "; ".join(
        f"L{v['lines'][0]}~L{v['lines'][1]} "
        f"{v['endwords'][0]}/{v['endwords'][1]} "
        f"{relation_label(v.get('relations') or _coarse(v))} "
        f"{v['score']:.3f}" for v in near[:4])
    declared = _declared_cuts() if cuts is None else cuts
    active = {k: declared.get(k, theta) for k in by}
    cuts_text = ", ".join(f"{k} {v}" for k, v in sorted(active.items()))
    priced = all(v == _declared_cuts().get(k, Declaration().theta_rhyme)
                 for k, v in active.items())
    chance = (f"the coarse family's {door_chance_note('admit')}" if priced
              else "chance rate is not established here for these custom "
                   "cuts")
    return (f"  NEAR ONLY: {len(near)} mandated pair(s) satisfied standing "
            f"in a near relation and in NO rhyme relation ("
            + ", ".join(f"{k} x{by[k]}" for k in sorted(by))
            + (") on the priced near-relation cut" if priced else
               ") on the declared custom near-relation cut")
            + f" ({cuts_text})"
            + f" — {egs}"
            + (" …" if len(near) > 4 else "")
            + f"; {chance}")


def _declared_cuts():
    """-> the shipped per-relation cuts, read from the Declaration's own
    default rather than respelled in a report (doctrine 1)."""
    return dict(Declaration().theta_by_relation)


#: The carrier that follows a word when `token_anchorability` asks whether it
#: anchors BEFORE the line end. Any stressed content word does; it is here
#: so the probe line is the same bytes on every call (doctrine 1).
_ANCHOR_PROBE_TAIL = "tide"


def token_anchorability(lex, word):
    """-> (before_end, at_end): can `word` be ANCHORED as a declared token
    (`T1`..`Tn` — read from its last stressed syllable, `slots.resolve`)
    when it is NOT the line's last word, and when it is?

    THE SCREEN'S BLIND SPOT, MEASURED ON SEED 7009 (`MISSING.md` M-213,
    2026-09-03). `screen` judges a pair at position 'end', where every word
    the phonology knows anchors — so `window ~ in` and `by ~ buy ~ bye` both
    came back SATISFIES. The plan then bound `in` at L3's word 7 and `by` at
    L6's word 1, and the grade said NO ANCHOR on both: a function word
    demoted to weak before the line end has no stressed syllable to read a
    rhyme span from, so the pair was REFUSED unjudged (M-144) — three of the
    song's 21 mandated pairs, at exit 0. The screen had answered the
    end-word question truthfully and the writer had asked the token
    question. This is the token question, asked of the SAME resolver the
    grade uses, on two carrier lines: the word followed by one stressed
    word (not final), and the word closing a two-word line (final).
    `head`/`headrime` read the word's FIRST syllable and are not asked here:
    they anchor whatever the stress.
    """
    from quality import slots as _SLa
    before = _SLa.resolve(lex, f"{word} {_ANCHOR_PROBE_TAIL}",
                          _SLa.parse_slot("1.T1"))
    at_end = _SLa.resolve(lex, f"{_ANCHOR_PROBE_TAIL} {word}",
                          _SLa.parse_slot("1.T2"))
    return bool(before[0] and before[1]), bool(at_end[0] and at_end[1])


def anchor_disclosure_lines(lex, words):
    """-> the ANCHOR block `screen` prints under its counts (M-213): one
    line per word that cannot be anchored as a declared token somewhere,
    or one line saying every word can. A report, never a verdict on the
    pair — it sits below the counts so it cannot reach them (the M-111
    position argument)."""
    out = []
    for w in words:
        before, at_end = token_anchorability(lex, w)
        if before and at_end:
            continue
        # A small word may be sung stressed (owner ruling 2026-10-01), so a
        # word fails here only when no dictionary reading of it carries a
        # stressed syllable -- or the dictionary cannot read it at all.
        if not before and at_end:
            why = ("NO ANCHOR as a declared token BEFORE the line end "
                   "(T1..Tn, not the last word): no reading of it there has "
                   "a stressed syllable to read a rhyme span from; it "
                   "anchors as the line's last word")
        elif not before and not at_end:
            why = ("NO ANCHOR as a declared token at ANY position (T1..Tn, "
                   "last word included): no dictionary reading of it has a "
                   "stressed syllable, or the dictionary cannot read it; "
                   "only the default end slot and `head` (its first "
                   "syllable) can bind it")
        else:
            why = ("NO ANCHOR as the line's last declared token, though it "
                   "anchors before the end")
        out.append(f"  ANCHOR : {w!r} — {why}. A mandate binding it at such "
                   f"a slot is REFUSED unjudged (M-144), whatever the pair "
                   f"says above — the screen judged it at the line END.")
    if not out:
        out.append("  ANCHOR : every word anchors as a declared token "
                   "(T1..Tn) before the line end and at it — a plan may "
                   "bind any of them at any word")
    return out


_SCREEN_NA = None


def _screen_not_applicable():
    """-> the registry schemas that CANNOT hold between two line-final end
    words at all: a schema no single token can carry (`pair_bindable`
    False — a stream, stanza or multi-member figure) or one whose own
    placement two line ends can never satisfy (`placement_bindable` False —
    internal, head, cross...). A pair of end words is judged against every
    OTHER schema; these are named once in the screen's header."""
    global _SCREEN_NA
    if _SCREEN_NA is None:
        from quality import relations as _RLn
        na = set()
        # No handler: both predicates answer for every registered schema
        # (measured 2026-09-22), and a broad `except` here would turn a real
        # failure into a silently shortened vocabulary (test_verbs §12).
        for nm, sch in _RLn.REGISTRY.items():
            if not (_RLn.pair_bindable(sch)
                    and _RLn.placement_bindable(sch, ("end", "end"))):
                na.add(nm)
        _SCREEN_NA = frozenset(na)
    return _SCREEN_NA


def end_pair_relations(a, b, lex, decl, phon=None):
    """-> {'score', 'coarse', 'schemas', 'undecided'}: EVERY relation two
    words stand in as the end words of two lines.

    `coarse` is every coarse relation `best_score` finds at its own cut in
    `decl.admit` (plus REPEAT for an identical word); `schemas` is every
    registry schema true AT THE TWO END TOKENS of the screen's carrier
    lines (never on the scaffold); `undecided` names the schemas that could
    not decide at the pair. Schemas that cannot hold between two line-final
    words (`_screen_not_applicable`) and disowned ones are not asked.
    `score` is the best_score dict, or None when an end word is unreadable.

    The schemas are read through `lex` (`revise.relation_phonology_for`), the
    reader the grade's judge uses: a supplement-only word stands in what its
    supplemented reading supports instead of every schema reading it as
    unknown (`MISSING.md` M-321). `phon` is that reader when the caller
    already holds it (`screen_pairs`, once per screen).
    """
    from quality import relations as _RLall
    la = _SCREEN_CARRIERS[0].format(w=a)
    lb = _SCREEN_CARRIERS[1].format(w=b)
    ancs_a, ew_a, _ = line_anchors(lex, la, promote=decl.final_promotion)
    ancs_b, ew_b, _ = line_anchors(lex, lb, promote=decl.final_promotion)
    sc = (best_score(ancs_a, ancs_b, decl, ew_a, ew_b)
          if ancs_a and ancs_b else None)
    coarse = sorted(admitted_relations(
        sc, decl.theta_rhyme, frozenset(decl.admit),
        decl.theta_by_relation)) if sc else []
    if sc and "REPEAT" in sc["relations"]:
        coarse.append("REPEAT")
    if phon is None:
        from quality.revise import relation_phonology_for as _RPh
        phon = _RPh(lex)
    schemas, undecided, readings = [], [], {}
    # The stream is built from the two carrier lines, which are readable by
    # construction; an unreadable END word reaches the judge as a Refusal
    # per schema (listed as undecided below), never as an exception.
    pst = _RLall.build_stream([la, lb], phon)
    # THE ANY-READING RULE (owner, 2026-10-01): a schema the two end words'
    # several readings leave undecided is asked again under each whole
    # reading; it holds if one does, and the reading is reported.
    build = _RLall.cached_builder(lambda ph: _RLall.build_stream([la, lb], ph))
    for nm in sorted(_RLall.REGISTRY):
        sch = _RLall.REGISTRY[nm]
        if sch.normative in ("forbidden", "deprecated"):
            continue
        if nm in _screen_not_applicable():
            continue
        ans, wit = _RLall.pair_satisfies_any(sch, pst, (0, -1), (1, -1), build)
        if isinstance(ans, _RLall.Refusal) or ans is None:
            undecided.append(nm)
        elif ans:
            schemas.append(nm)
            if wit:
                readings[nm] = wit
    return {"score": sc, "coarse": coarse, "schemas": schemas,
            "undecided": undecided, "readings": readings}


def screen_pairs(words, lex=None, decl=None, relation=None):
    """Every unordered pair among `words`, judged by the REAL grader on a
    minimal mandated pair — the same `Reviser.inspect` the `song` verb
    runs, on two carrier lines whose only degree of freedom is the end
    word. PROMOTED FROM AN OPERATOR'S SCRATCH SCRIPT 2026-08-18 (the
    no-private-instruments rule, CLAUDE.md standing rule 3): this exact
    trick pre-screened both zero-flag songs before a word was drafted,
    and a step that decides which words even get tried must have an
    entrance the system owns.

    `relation` (M-58 item 3): a declared `type:`/`class:` relation name.
    When set, every pair is ALSO judged by `satisfies_relation` at
    position 'end' — THE QUESTION THE GRADE WILL ASK of a mandate
    declaring that relation — and the row carries `named`
    (True/False/None) and `named_reason` (the judge's own refusal
    sentence when None). Without it the row lists EVERY relation the pair
    stands in — `rain`/`reign` stands in RHYME and RIME_RICHE (and
    ASSONANCE, CONSONANCE) at once; nothing picks one of them.

    -> list of dicts, one per pair in declared order:
       a, b, relations (EVERY relation the pair stands in: the admitted
       coarse relations plus every registry schema true at the two end
       tokens), coarse_relations, schema_relations, undecided (schemas
       that could not decide at the pair, by name), score, why, codes (the
       SCREEN_PAIR_CODES present), refused (bool), reason.
    A banned pair is an ANSWER (refused=False, codes non-empty); refusal
    is reserved for what the grader itself refuses to judge (doctrine 28).
    """
    from quality.revise import Reviser
    from quality import schemes as SC
    _schema = None
    if relation is not None:
        from quality import rhyme_types as _RT
        # A SCHEMA IS JUDGED AT THE TWO DECLARED END TOKENS (M-189,
        # 2026-09-01). The screen refused every `schema:` name on the
        # argument that a schema is judged over LINES — true of the
        # instances route and false of the pair route: `relations.
        # pair_satisfies` (M-148 P2) judges a schema at two DECLARED
        # bindings, which is exactly what a mandate `1,3 --relation=schema:X`
        # asks of two line ends, and exactly what a plan's drawn relation
        # (M-117) asks of every group. So the screen builds the same stream
        # the grade builds over the carrier pair and asks the same judge at
        # (line 0, last token) / (line 1, last token). The shapes one token
        # cannot bind (`pair_bindable` False) still REFUSE by name, through
        # the judge's own `Refusal`.
        _canon, _kind = _RT.resolve_relation(relation)
        if _kind == "schema":
            from quality import relations as _RL
            _schema = _RL.REGISTRY[_canon]
    rv = Reviser(lex=lex, decl=decl, writing=True)
    # THE GRADE'S READER, THROUGH THE LEXICON THIS SCREEN WAS HANDED
    # (`MISSING.md` M-321): the broad schema column and the declared-relation
    # verdict both read the words exactly as `Reviser` judges a declared
    # relation, supplement included. The plain module reader dropped a
    # supplement, so a supplement-only word stood in every schema undecided
    # here while the grade judged it.
    _phon = rv._relation_phonology()
    if _schema is not None:
        # The DECLARED row, as the grade judges a declared relation: the
        # promoted final where this declaration promotes it (`MISSING.md`
        # M-319, `relations.declared_token_schema`).
        _schema = _RL.declared_token_schema(_schema, promote=rv._promote())
    out = []
    for i in range(len(words)):
        for j in range(i + 1, len(words)):
            a, b = words[i], words[j]
            _er = end_pair_relations(a, b, rv.lex, rv.decl, phon=_phon)
            _sc, _coarse = _er["score"], _er["coarse"]
            _schemas, _undecided = _er["schemas"], _er["undecided"]
            found = rv.inspect(
                [_SCREEN_CARRIERS[0].format(w=a),
                 _SCREEN_CARRIERS[1].format(w=b)],
                SC.mandate([[1, 2]], n_lines=2))
            g = found["grade"]
            codes = sorted({f.code for fs in found["per_line"].values()
                            for f in fs if f.code in SCREEN_PAIR_CODES})
            row = {"a": a, "b": b, "codes": codes, "refused": False,
                   "reason": None,
                   "relations": sorted(set(_coarse) | set(_schemas)),
                   "coarse_relations": _coarse,
                   "schema_relations": _schemas,
                   "undecided": _undecided,
                   "score": _sc["total"] if _sc else None,
                   "why": None,
                   "flags": [], "coda_no_evidence": False,
                   "spans": None, "attribution": "",
                   "named": None, "named_reason": None}
            if _er.get("readings"):
                row["readings"] = _er["readings"]
            if _sc is None:
                row["refused"] = True
                row["reason"] = (g["refusals"][0]["reason"] if g["refusals"]
                                 else "an end word the lexicon cannot read")
            elif g["refusals"]:
                row["reason"] = g["refusals"][0]["reason"]
            if g["verdicts"]:
                v = g["verdicts"][0]
                row["score"] = v["score"]
                row["why"] = v["why"]
                row["spans"] = v.get("spans")
                row["attribution"] = v.get("attribution", "")
                # E-5 / M-136 (2026-09-02): the comparator's own flags
                # ride the row, so a screen can say what a verdict did not
                # ask and what part of a CLEAN verdict was agreement by
                # absence — the disclosure, never a gate.
                row["flags"] = list(v.get("flags") or [])
                row["coda_no_evidence"] = any(
                    f.startswith("coda: no evidence") for f in row["flags"])
            # M-58 item 3: the NAMED verdict, judged exactly as a mandate
            # declaring this relation will judge the pair — same function,
            # same position, so the screen's answer and the grade's cannot
            # drift (doctrine 1).
            # The broad default and the requested name are independent
            # questions. Unresolved default schemas cannot suppress a
            # determinate requested cell; keep the broad refusal intact.
            if relation is not None:
                if _schema is not None:
                    _carriers = [_SCREEN_CARRIERS[0].format(w=a),
                                 _SCREEN_CARRIERS[1].format(w=b)]
                    _stream = _RL.build_stream(_carriers, _phon)
                    # THE ANY-READING RULE (owner, 2026-10-01): a pair whose
                    # words have several readings is answered by whether one
                    # whole reading of each holds it, and the readings used
                    # are reported.
                    # The pair route drops the schema's placement on
                    # purpose (`_pair_schema_unplaced`), but a mandate
                    # group at line ends is graded through the instances
                    # route, which enforces it: a schema two line ends
                    # cannot place would read SATISFIES here and
                    # SCHEME_VIOLATION at grade, for the same two words.
                    # THE POSITIONS THE TYPE USES (2026-10-27, end-of-day
                    # plan): the first member positions the schema's own
                    # placement rules can meet, line ends first. Each word
                    # is set at that position in its carrier and the judge
                    # is asked there.
                    _pos = next((pp for pp in _SCREEN_POSITIONS
                                 if _RL.placement_bindable(_schema, pp)),
                                None)
                    if _pos is None:
                        _ans = _wit = None
                        row["named"] = None
                        row["named_reason"] = (
                            f"the placement of {_schema.name!r} cannot be met "
                            f"by two words at a line's start, inside it or "
                            f"at its end on two lines")
                    else:
                        row["named_positions"] = list(_pos)
                        _carriers = [
                            _SCREEN_POSITION_CARRIERS[_pos[0]][0].format(w=a),
                            _SCREEN_POSITION_CARRIERS[_pos[1]][1].format(w=b)]
                        _stream = _RL.build_stream(_carriers, _phon)

                        def _at(li, w, where):
                            if where == "end":
                                return -1
                            if where == "head":
                                return 0
                            toks = [str(t).lower() for t in
                                    (_stream.lexical_tokens[li]
                                     if _stream.lexical_tokens else
                                     _RL.tokenise(_stream.text_lines[li]))]
                            return toks.index(str(w).lower())
                        _ans, _wit = _RL.pair_satisfies_any(
                            _schema, _stream, (0, _at(0, a, _pos[0])),
                            (1, _at(1, b, _pos[1])),
                            _RL.cached_builder(
                                lambda ph, _c=_carriers:
                                _RL.build_stream(_c, ph)))
                    if _wit:
                        row["named_readings"] = _wit
                    if row["named_reason"] is not None:
                        pass
                    elif isinstance(_ans, _RL.Refusal):
                        row["named"] = None
                        row["named_reason"] = str(
                            getattr(_ans, "reason", None)
                            or getattr(_ans, "why", None) or _ans)
                    elif _ans is None:
                        row["named"] = None
                        row["named_reason"] = (
                            f"{_schema.name!r} could not be read at the "
                            f"pair (a channel or anchor the two words do "
                            f"not supply) — a refusal, not a no")
                    else:
                        row["named"] = bool(_ans)
                elif _kind == "class":
                    row["named"] = _RT.coarse_relation_consensus(
                        rv.lex, _SCREEN_CARRIERS[0].format(w=a),
                        _SCREEN_CARRIERS[1].format(w=b), rv.decl,
                        relation=_canon, promote=rv._promote())
                    if row["named"] is None:
                        row["named_reason"] = (
                            "an end word has no reading the dictionary or its "
                            "declared derivations supply, so the requested "
                            "class cannot be judged — a refusal, not a no")
                else:
                    try:
                        row["named"] = _RT.satisfies_relation(
                            relation, frozenset(_coarse), a, b, _phon,
                            position="end")
                    except _RT.RelationRefused as e:
                        row["named"] = None
                        row["named_reason"] = str(e)
            out.append(row)
    return out


# THE USAGE TEXT AND THE WIRING MAP, AS DATA
#
# Both were previously inline in `main()`, and both went stale the moment a
# cell shipped a layer: on 2026-08-11 four tested layers -- quality/fit.py,
# `grid.Section.function`, `schemes.parse_refrain`, and three standalone
# runners -- had no verb, and the eleven-row wiring table still reported the
# harness fully plugged in. A map that is out of date is worse than absent,
# because it answers.
#
# So they are values now, and `wiring` CROSS-CHECKS them against the dispatch
# itself by walking this file's AST for `cmd == "..."`. A verb that is
# dispatched and unmapped is a printed row, not an omission somebody has to
# notice. Doctrine 48: a principle that lives only in prose gets followed
# exactly as often as someone remembers it -- and this one had to be
# remembered eight times in one round.
# ---------------------------------------------------------------------------

USAGE = """--input-format=literal|source|pasted (default: literal):
  Draft files retain every nonblank line, including #, [ and --- prefixes.
  Use source explicitly for printed apparatus and section headers; mandate
  coordinates then refer to the extracted sung lines. Use pasted for lyrics a
  person pasted: a row that is one whole bracketed label or a --- rule is
  set aside, a label (a bracketed performance cue, or a section name in front
  of words) is not sung and the rest of its row is read, and every other row,
  # and [ rows included, is sung. MCP drafts are literal; the connector's recover
  reads a paste as pasted and returns its sung lines.

--pronunciations=<JSON> on song, finish, brief, revise, verify and recover:
explicit occurrence readings: a list of {line, token, word, phones, basis, source}.
line is exact complete text; token is the 1-based sung word. Each choice applies
to every verbatim repeat of the line, never to a changed line. basis=dictionary
verifies the selected ARPABET phones against CMUdict; basis=declared accepts a
supplied pronunciation with its caller-stated source. Grade/check results expose
pronunciation_options for the lines a refused obligation names (every reading
agreed everywhere else, so no other choice moves a verdict; `total` still
counts every ambiguous word). Choose the intended reading, regrade, then revise
under the same choices. A changed declaration requires a new revision run.

--fallback=high|low, BEFORE any verb, on any command: opts every
verb's Lexicon into quality/g2p.py's morphology/elision/compound layer for
words CMUdict refuses outright (viewest, o'er, savour, groun'). Omitted by
default -- a refusal stays a refusal unless this is declared. 'low' also
reaches the letter-to-sound layer, measured net harmful
(quality/test_g2p.py); 'high' does not.

--voices, BEFORE any verb, same standing as --fallback: declares that
`(...)`/`*...*` in the lyric file that follows is voice-attribution
notation (who's singing -- a second voice, a group) rather than a
non-sung stage direction, so those words are read and scored like any
other. A parenthetical that closes a line after other words is an ad-lib:
sung, but not the line's end word -- the end rhyme is on the word before
it; a line wholly in parentheses keeps its own last word. Omitted by
default -- parenthetical text is stripped before
scoring exactly as it always has been, which is the correct reading for
this repo's own corpus/song/ (traditional literary asides, not vocal
attribution) and for anyone not writing in this notation.

--no-instance-evidence, BEFORE any verb, a bare flag like --voices: the
record this run prints carries no `schema_instance_evidence`. That report is
recomputed after grading, over every registry schema, and is most of a long
draft's running time. Nothing else in the record changes. Omitted by default
-- the record carries the report exactly as before.

--reader-scheme=v1|v2, BEFORE any verb: how the English reader cuts a line
into words. v2 (new work): one cut on every surface; NFC; `4ever`, `1999`
and `Catch-22` are whole numeral tokens, refused unless a pronunciation is
declared for them; `thee--Arise` is two words. v1: the cut before 2026-10-13,
for replaying a run recorded under it. Omitted, a resumed --propose=defer:
run keeps the scheme it recorded (v1 when it predates the field), and so does
`tryline --propose=defer:` asking against that state; a contrary value, or a
recorded scheme this build does not read, refuses on both.

commands (the fifteen spine verbs):
  declaration             print the active declaration
  score  W1 -- W2         graded pair score with sub-scores
  candidates W [n]        ranked rhyme candidates
  meter  'template' L... [--strict[=initial_inversion]]  meter check ('/'=strong, any other character weak; strong slots only, with each reading's source); --strict also compares every position, weak ones included (quality/meter_strict.py)
  scheme SCHEME L1 L2 ... scheme check, one letter per line
                          [--profile full|assonance|rawi] (or --profile=,
                          either position) REBINDS THE CHANNEL WEIGHTS every
                          score is computed under, so it is printed in the
                          report on every run and an undeclared name REFUSES
                          at exit 2 rather than falling back to `full`
  song   BLUEPRINT LYRIC [MANDATE] [--subdivision N] [--isochronous]
                          the marked [Section] lyric against the bar-grid
                          BLUEPRINT (positional, not --blueprint=): cross-
                          checks section names/line counts (STRUCTURE), then
                          runs the SAME brief report as `brief`, with meter
                          and song-function joining the finding set (see
                          `brief`, below). REBUILT 2026-08-12 off the dead
                          per-section {"lines", "scheme"} schema; MANDATE is
                          required for the same reason it is on `brief` --
                          doctrine 20.
                          EXIT CODES, and `song` is the only verb with three:
                          0 answered and no line carries a flag; 2 REFUSED
                          (no mandate, a blueprint/draft mismatch — the
                          harness did not answer); 3 answered and at least
                          one line carries a FLAG. NOTES never move it. This
                          is the WHOLE-SONG verb, so it is the one a pipeline
                          gates on; it used to exit 0 with sixteen flags
                          standing
  chains FILE [theta]     inferred rhyme chains
  graph  FILE [theta]     the full pairwise matrix, cliques and overlaps
  internal "line"         internal (within-line) matches
  density FILE [--window=N]  rhyme density per line at a declared line distance
  weight "line"           syllable weights and matras
  qafiya FILE|L...        Arabic/Persian qafiya profile audit
  cynghanedd [--lang=cym|eng] [--caesura=marked|search] [--marks=M,M] "line"   Welsh consonantal answer
  prasa  K L...           position-K consonant agreement

the quality layer (each says which module answered):
  normalize-numbering FILE [--groups=...] [--returns=...] [--numbering=...]
                          connector comparison entrance: normalize occurrence
                          declarations by raw pieces in the exact draft;
                          uses the pronunciation/reader globals, emits canonical
                          comparison data only -- no grading or proposing
  wiring                  which verb runs on which layer, which verbs are
                          dispatched and NOT on the map, and any STRANDED
                          module
  types  W1 -- W2 [--lang=] [--preset=] [--position=]
                          full rhyme-type coordinate: 9 axes, per-member
                          anchor, traditional names
  recover LYRIC.txt [--placements=a,b,c] [--form-reading[=lines]]
                          STRUCTURE A PASTED SONG — the second door into
                          the pipeline (M-72, M-195): counts the lines
                          and the syllables per line, reads [SECTION]
                          marks or blank lines into sections, recovers
                          the rhyme web as a cover over places in each
                          line, and prints every coordinate with how it
                          was obtained (counted / declared / derived /
                          REFUSED). Prints the MANDATE SPELLING — the
                          `--groups=` and `--returns=` the cover splits
                          into — so `brief`/`revise` judge the cover the
                          text carries. Exit 3 when any coordinate is
                          REFUSED (the meter, always: counting gives
                          syllables, not a grid); exit 0 otherwise. This
                          was `python3 quality/recover.py` alone until
                          2026-09-01 — a module with no verb and no tool.
  screen W1 W2 [W3...] [--bank]
                          is this rhyme pair USABLE before a word is
                          drafted: every unordered pair among the words,
                          judged by the song grader itself on a minimal
                          mandated pair (same Reviser, same declaration),
                          relaying only pair-scoped findings —
                          HOMEOTELEUTON, MODAL_RHYME — plus EVERY relation
                          the pair stands in (each coarse relation at its
                          cut and every registry schema judged at the two
                          end tokens) and the grader's own refusals. A
                          banned pair is
                          an ANSWER, exit 0. Promoted from an operator's
                          scratch script 2026-08-18 (the
                          no-private-instruments rule): this exact check
                          pre-screened both zero-flag songs, and a step
                          that decides which words get tried must have an
                          entrance the system owns.
                          --bank is a DECLARED COORDINATE (M-111,
                          2026-09-02) and is omitted by default: declared,
                          it APPENDS how many of your OWN banked songs
                          already sing each word as a content word, with
                          the matched human null's reading of that depth
                          beside it. It DISCLOSES and never grades — no
                          threshold, no code, no moved count, no changed
                          exit status — because the bank is this harness's
                          own output and a resource used to score a cell
                          must be independent of that cell's label
                          (doctrine 13/14), and because reusing your own
                          word across your own songs is a style fact, not
                          a defect (doctrine 96). Omitting it reads no
                          song and costs nothing
  capacity WORD | --top=N what the LEXICON can sustain (quality/capacity.py,
                          the density design's stage 1, derived 2026-08-18):
                          a word's rhyme family, its spelling classes (tier
                          1's ceiling — an earned scheme group needs distinct
                          spellings of one sound), and where certified, the
                          witness clique the grader itself accepted
                          (chain_lo). Read from data/rhyme_capacity_eng.tsv;
                          --check on the module re-derives it. A ceiling is
                          not a score: nothing grades a draft against this
  partition FILE|L...     the rhyme scheme as a SET PARTITION, canonical RGS,
                          crossings/nestings -- and it refuses when the
                          cliques overlap, because then no letter scheme
                          exists at all
  cycle  N/D [a+b+c]      metric cycle in exact rationals
  relations FILE [--schema=] [--lang=]   named relation instances found
  grid   BLUEPRINT        bar grid, uniformity, stanza lock, phrase profile
  fit    BLUEPRINT [--subdivision N] [--isochronous] [-v]
                          DO THE WORDS FIT THE BARS -- syllables against the
                          pulses of the bar they are declared in. The
                          subdivision is a DECLARED coordinate with no
                          default; without it the slot questions refuse
  function BLUEPRINT [--function=SECTION:FN,...] [--title=T] [--hook=H]
                          section FUNCTION, not section name: does a
                          returning function return in the same slot, does a
                          contrasting one contrast, is the title in the hook.
                          An undeclared function REFUSES rather than reading
                          a function out of a section's name
  refrain NOTATION|FORM [FILE]
                          the A-1 notation (capital = VERBATIM return,
                          lowercase = rhyme only), or a named form from the
                          verb's own table (`refrain` alone lists them), and,
                          given a lyric, whether the refrains actually came
                          back
  brief  FILE [MANDATE] [--blueprint=B] [--subdivision N] [--isochronous]
                          what to revise, and what is FORBIDDEN.
                          MANDATE is a letter scheme (one letter per line;
                          X = free), --groups=<line>,<line>;<line>,<line>
                          (1-based, may OVERLAP), --returns=<line>,<line>;...
                          (same syntax, but each group is a
                          RETURN CLASS -- REPEAT is the REQUIREMENT, not a
                          violation; use this for a section that returns
                          word for word,
                          NOT --groups=, which defaults every pair to
                          REQUIRE_RHYME and would charge an identical return
                          --structures=LABEL:NAME,... declares which catalog
                          row each group DEMANDS (quality/structures.py names()
                          lists the 58; world aliases resolve) -- shipped by
                          the Kalevala adoption 2026-08-18
                          --relations=LABEL:NAME,... declares which RELATION
                          each group demands, and --relation=NAME declares
                          one for the whole mandate (every group that does
                          not override). A group that declares none is
                          judged against EVERY relation -- each coarse
                          relation and every registry schema -- and is
                          satisfied by any one its pairs stand in. The
                          vocabulary is
                          quality.rhyme_types.relation_vocabulary() -- the
                          coarse classes and every named cell -- and a name
                          in two namespaces must say which (type:NAME /
                          schema:NAME / class:NAME, M-37). A group may not
                          declare BOTH a structure and a relation.
                          SCHEME_VIOLATION for being exactly identical), or
                          --cliques (the song's own graph structure).
                          With NO mandate it REFUSES: nothing declared means
                          nothing mandated, and "nothing flagged" about that
                          is a vacuous pass (doctrine 20). --blueprint joins
                          meter (quality/fit.py) and song-function
                          (quality/grid.py) to the SAME finding set --
                          omitted, only rhyme and the slop floor are asked,
                          same as before this flag existed
  verify BEFORE AFTER [MANDATE] [lines] [--blueprint=B] [--subdivision N]
         [--isochronous]  did the revision earn it
  revise FILE [MANDATE] [--blueprint=B] [--subdivision N] [--isochronous]
         [--propose=stub|replay:PATH|defer:PATH|call:MODULE:FACTORY]
                          the automated write-check-fix LOOP: brief() and
                          verify() driven to convergence (quality/loop.py).
                          Two tiers -- swap a flagged line's own word, or
                          BACKTRACK an anchor when `joint_conflict` says no
                          word answers a pivot at all -- and three stop
                          conditions: success, no_progress, or the declared
                          max_rounds.
                          --propose= says WHO WRITES THE LINE, and `stub` is
                          the DEFAULT: quality/loop.py's mechanical
                          single-word splice, which proves the control flow
                          and does not write. `replay:PATH` re-runs recorded
                          proposals and reaches nothing outside the process,
                          which is how the loop is driven over real proposed
                          text in CI. `call:MODULE:FACTORY` is the SEAM and
                          the caller states it: MODULE is any importable
                          module you supply, FACTORY an attribute on it
                          returning callable(prompt) -> str, wrapped in
                          quality/propose.py's ModelProposer. This harness
                          names no module of its own and has NO default one
                          -- an undeclared coordinate REFUSES with exit 2
                          rather than being guessed at, the same way
                          --subdivision does, and every failure to meet the
                          contract is a printed refusal, never a traceback
                          and never a silent downgrade to the stub
  plan --seed=N [--form=NAME] [--lines=N] [--group-types=JSON]
       [--functions=a,b,c] [--title=TEXT] [--melody=JSON] [--fill=DRAFT]
       [--want=PRED;PRED] [--out=PATH]
       [--catalog-form=ID [--catalog-variant=N] [--catalog-counts=JSON]]
                        plan, finish and tryline replay this same catalog selection.
                        the PLANNING phase: a request in, a blueprint and
                          a mandate out (quality/plan.py). Structure from a
                          declared pattern grammar, schemes from the FULL
                          rgs() enumeration, meters from a declared cycle
                          set -- every free choice seeded, disclosed beside
                          its choice set, and reproducible byte for byte.
                          Writes NO WORDS: emits line SLOTS, the writer
                          brief, and the exact grading command. --fill=DRAFT
                          completes the blueprint from a finished draft
                          (count mismatch REFUSED, never zipped).
                          --title=TEXT is CARRIED, never sampled (M-93): it
                          is what `grid.hook_findings` reads to ask "is the
                          title in the hook?". Without it the title is
                          DRAWN: the plan draws its line by the seed (the
                          hook line when one is declared) and --fill draws
                          an unbroken run of that line's words, recorded
                          as `title_draw` in the blueprint. Unknown
                          forms, blocked forms and unattainable lengths
                          refuse by name, saying what works instead.
                          --want conditions the plan on the existing closed
                          sweep predicates; all candidate outcomes are disclosed.
  plan --sweep=LO-HI [--want=PRED;PRED] [the same declarations]
                          THE SEED SWEEP, a verb since 2026-08-23 (the last
                          instrument standing rule 3 named and left manual).
                          A roster PERMITS and cannot COMPEL a draw to use
                          it -- compelling would weight the dice -- so the
                          honest way to compel is to DRAW AGAIN, and
                          rejection sampling from a uniform proposal is
                          uniform over the accepted set. It RETURNS SEEDS
                          and no plan: a plan is a pure function of its
                          seed, so run `plan --seed=N` on one and nothing
                          carries over from the search. IT DOES NOT RANK
                          (doctrine 7/19) and it has NO DEFAULT PREDICATE:
                          the numbers in a --want are the caller's
                          declaration about THIS song. Three counts, never
                          summed -- swept, planned, REFUSED-by-the-planner
                          -- plus how many planned seeds each predicate held
                          for on its own and the planner's reason for each
                          seed it refused; an empty accepted set REFUSES at
                          exit 2
  tryline DRAFT LINE "the new line" --seed=N [the same plan flags as finish]
         [--propose=defer:PATH]
                          THE PRE-FLIGHT: would this one line be ACCEPTED?
                          The verdict is `Reviser.verify` -- the same call,
                          with the same arguments, the revise loop makes to
                          decide whether to keep an answer -- and what the
                          answer MOVES is `loop.apply_candidate`, so a
                          declared verbatim return is mirrored here exactly
                          as the loop mirrors it. Nothing about acceptance
                          is decided in this verb. MEASURED: 31 s against a
                          `finish` cycle's 8-15 minutes, which is the whole
                          reason it exists -- a writer could otherwise learn
                          a candidate's fate only by spending a cycle on it,
                          and two agent writers answered that by improvising
                          four pre-flight scripts apiece (standing rule 3:
                          an improvised script used twice is a defect
                          report). Exit 0 ACCEPTED, 3 REJECTED, 2 REFUSED.
                          --propose=defer:PATH asks against that deferred
                          state's CURRENT draft -- the one its open brief was
                          issued on -- which past the loop's first accepted
                          answer is the only draft a pre-flight can be
                          truthfully asked about: the handed-in file never
                          moves and the ledger refuses a hand-edit of it;
                          asked without it once a state on the ledger has
                          moved past the file, this REFUSES and names the
                          state (M-303)
  finish DRAFT --seed=N [--form=NAME] [--lines=N] [--group-types=JSON]
         [--functions=a,b,c] [--title=TEXT] [--narrative=...]
         [--propose=stub|replay:PATH|defer:PATH|call:MODULE:FACTORY]
         [--pursue=CODE,CODE] [--profile=NAME]
                          THE WORKING ORDER'S LAST STEP AS ONE DOOR
                          (M-154). Re-derives the plan from --seed and the
                          SAME declarations `plan` takes (a different
                          declaration set grades a DIFFERENT plan), reads
                          the mandate, blueprint and subdivision off that
                          one artifact, runs the revise loop to a STOP
                          CONDITION, and only then renders the song in
                          performance order with a [FINISHED — seed N —
                          exit E — ...] stamp. A suspended run (deferred
                          proposer, unanswered question) exits 4 with the
                          writer's brief and NO RENDER — the render call
                          sits after the loop's return, so there is no
                          path to a presented song that skipped the loop.
                          Banned pairs (the two-tier ban) are reported
                          as notes and hold no line open (owner's ruling
                          2026-10-04; MANDATORY_PURSUE is empty).
                          Exit 0 converged clean, 3 a stop condition with
                          lines still open (the stamp names them), 4
                          suspended awaiting an answer, 2 refused
  readability FILE        what the ingestion layer could not read"""


#: OFFLINE RESEARCH TOOLS, DECLARED (doctrine 1; the owner's ruling of
#: 2026-09-26: declare, do not delete). The `data/labels/*` builders rebuild
#: the survival-label tables `quality/LABELS.md` inventories, from sources
#: they FETCH (and, for GRETIL, from text the provenance gate refuses to
#: admit), so no CI job can run them and no production module imports them.
#: That left them invisible to both instruments meant to find such things:
#: `wiring` skips `data/`, and test_verbs §24's orphan census globbed only
#: `quality/test_*.py` -- `verify.py` is a 24-assertion suite it never saw.
#: path (relative to lyric-harness/) -> how it is run. `wiring` prints this
#: table and checks it against every `.py` under `data/`, and §24 requires the
#: two to agree both ways, so a builder added without a row, or a row whose
#: file has gone, fails. Their outputs are gitignored (`.gitignore`).
OFFLINE_RESEARCH_TOOLS = {
    "data/labels/finnic_variant_counts/build_finnic_variant_counts.py":
        "python3 data/labels/finnic_variant_counts/build_finnic_variant_counts.py"
        " -- fetches hsci-r/filter-data and rahvaluule/erab into $FINNIC_CACHE"
        " (default /tmp/finnic_cache) and writes the label_variant_count /"
        " label_parish_spread tables beside itself",
    "data/labels/finnic_variant_counts/verify.py":
        "python3 data/labels/finnic_variant_counts/verify.py -- AFTER the"
        " builder, on the same $FINNIC_CACHE: an independent re-derivation of"
        " the emitted tables, 24 assertions, exit 1 on any failure (an offline"
        " suite: its inputs are fetched, so it cannot run in CI)",
    "data/labels/ja_hyakunin_isshu/build_ja_hyakunin_isshu.py":
        "python3 data/labels/ja_hyakunin_isshu/build_ja_hyakunin_isshu.py --"
        " fetches borh/hachidaishu (hachidai.db) and nyoronjp's Ogura"
        " Hyakunin Isshu CSV itself",
    "data/labels/pa_bani/build_pa_bani.py":
        "python3 data/labels/pa_bani/build_pa_bani.py -- fetches"
        " @shabados/database (version pinned in the file) from"
        " registry.npmjs.org into .shabados_cache/",
    "data/labels/sa_subhasita/build_sa_subhasita.py":
        "python3 data/labels/sa_subhasita/build_sa_subhasita.py -- fetches"
        " GRETIL through a git-pinned mirror into .gretil_cache/ (CC BY-NC-SA:"
        " the TEXT is inadmissible here, the LABEL is a fact about it); run"
        " it BEFORE sa_amarusataka",
    "data/labels/sa_subhasita/gretil_io.py":
        "not run: the GRETIL fetch / verse-extraction helper both sa builders"
        " import",
    "data/labels/sa_amarusataka/build_sa_amarusataka.py":
        "python3 data/labels/sa_amarusataka/build_sa_amarusataka.py -- fetches"
        " the GRETIL Amarusataka itself and reads sa_subhasita's dedup table,"
        " so that builder runs first",
}


#: verb spelling -> (module that answers it, what that layer is).
#: `wiring` prints this and then checks it against the dispatch.
VERB_LAYERS = (
    ("declaration", "lyric_harness.py", "the declaration tuple itself"),
    ("normalize-numbering", "quality/pronunciation.py",
     "connector comparison -- canonical occurrence coordinates by raw pieces; "
     "no grading or proposing"),
    ("score / candidates / graph / chains", "lyric_harness.py", "spine"),
    ("scheme (letters)", "lyric_harness.py", "spine"),
    ("meter (template)", "lyric_harness.py", "spine"),
    ("qafiya / prasa / cynghanedd", "lyric_harness.py", "spine"),
    ("internal / density / weight", "lyric_harness.py", "spine"),
    ("wiring", "lyric_harness.py", "this map, checked against the dispatch"),
    ("types", "quality/rhyme_types.py", "9-axis coordinate + anchor"),
    ("screen", "quality/revise.py", "pair screening -- every relation "
     "each pair stands in, plus the song grader's bans on a minimal "
     "mandated pair; --bank adds quality/cross_song.py's cross-song "
     "disclosure"),
    ("recover", "quality/recover.py", "structure recovery -- the second "
     "door: a pasted song's sections, syllables and rhyme web, each "
     "coordinate with how it was obtained"),
    ("capacity", "quality/capacity.py", "derived rhyme-family capacity -- "
     "what the lexicon sustains"),
    ("partition", "quality/schemes.py", "set partitions, Bell numbers"),
    ("refrain", "quality/schemes.py", "A-1 notation: the VERBATIM return"),
    ("cycle", "quality/meter.py", "exact-rational metric cycles"),
    ("relations", "quality/relations.py", "~~77~~ ~~78~~ ~~80~~ 79 named relation "
     "schemas (`len(relations.REGISTRY)` is the count)"),
    ("brief / verify / song", "quality/revise.py",
     "the revision loop -- song adds a structural pre-check against "
     "quality/grid.py, then shares this same report"),
    ("revise", "quality/loop.py", "the automated write-check-fix loop, "
     "driven on top of brief/verify"),
    ("tryline", "quality/loop.py", "the PRE-FLIGHT -- would this one line "
     "be accepted? -- a front door onto `Reviser.verify`, the loop's own "
     "acceptance decision, over `loop.apply_candidate`, the loop's own "
     "definition of what a one-line answer moves"),
    ("finish", "quality/loop.py", "the working order's last step as one "
     "door: plan-derived mandate, the loop to a stop condition, and the "
     "render exists only past one"),
    ("plan", "quality/plan.py", "the planning phase -- request to "
     "blueprint + mandate, generated from the enumerated scheme space"),
    ("readability", "quality/readability.py", "ingestion refusals"),
    ("grid", "quality/grid.py", "bar grid, stanza lock"),
    ("function", "quality/grid.py", "section function, returns, hook"),
    ("fit", "quality/fit.py", "syllables against the bar's pulses"),
)


def _mapped_verbs():
    """-> the verb names VERB_LAYERS claims to cover, one per name."""
    out = set()
    for verbs, _, _ in VERB_LAYERS:
        for v in verbs.split("/"):
            v = v.split("(")[0].strip()
            if v:
                out.add(v)
    return out


def _dispatched_verbs(path=None):
    """-> every verb `main()` actually dispatches, read from the AST.

    Not a hand-kept list, for the same reason `wiring`'s import check walks
    the tree rather than grepping: a hand-kept list of what is wired is the
    thing that went stale. This reads `cmd == "x"` and `cmd in (...)` out of
    `main` itself, so the only way to add a verb without appearing here is to
    not add a verb.
    """
    import ast as _ast
    src = open(path or os.path.abspath(__file__), errors="replace").read()
    fn = next((n for n in _ast.walk(_ast.parse(src))
               if isinstance(n, _ast.FunctionDef) and n.name == "main"), None)
    out = set()
    if fn is None:
        return out
    for node in _ast.walk(fn):
        if not isinstance(node, _ast.Compare):
            continue
        if not (isinstance(node.left, _ast.Name) and node.left.id == "cmd"):
            continue
        for op, comp in zip(node.ops, node.comparators):
            if isinstance(op, _ast.Eq) and isinstance(comp, _ast.Constant):
                out.add(comp.value)
            elif isinstance(op, _ast.In) and isinstance(comp,
                                                        (_ast.Tuple, _ast.List,
                                                         _ast.Set)):
                for e in comp.elts:
                    if isinstance(e, _ast.Constant):
                        out.add(e.value)
    return {v for v in out if isinstance(v, str)}


def _flag_value(args, flag, eq_only=False):
    """-> the value of `--flag=V`, or of `--flag V`, or None.

    Both spellings, because the quality-layer verbs already use `--lang=cym`
    and cell R's `fit` patch used `--subdivision 2`, and a caller should not
    have to remember which verb chose which. `eq_only` for values that may
    contain a space.
    """
    pre = flag + "="
    for a in args:
        if a.startswith(pre):
            return a.split("=", 1)[1]
    if not eq_only and flag in args:
        i = args.index(flag)
        if i + 1 < len(args):
            return args[i + 1]
    return None


def _strip_flag(args, flag, bare=False):
    """-> `args` with `--flag=V`, `--flag V`, or a bare `--flag` removed.

    THE COMPANION `_flag_value` NEVER HAD, and its absence is why `--profile`
    was only ever recognised in FIRST POSITION: the `scheme` verb read
    `rest[0] == "--profile"` and then consumed the flag by slicing `rest[2:]`,
    so reading and removing were two different pieces of code that agreed on
    exactly one spelling in exactly one place. `--profile=assonance` -- the
    `=` spelling every sibling flag on every other verb accepts -- matched
    neither, fell through into the LINE LIST as a fifth line, and died on
    `check_scheme`'s length assertion with a traceback at exit 1; a trailing
    `--profile assonance` after the lines did the same.

    One reader, one remover, both spellings, any position, so no site has to
    spell the parse twice and get it right twice. `bare` for a presence flag
    that takes no value at all (`--isochronous`, `--voices`), where the token
    AFTER the flag is an ordinary argument and must not be eaten.
    """
    out, skip, pre = [], False, flag + "="
    for a in args:
        if skip:
            skip = False
            continue
        if a == flag:
            skip = not bare
            continue
        if a.startswith(pre):
            continue
        out.append(a)
    return out


_CATALOG_FLAGS = ("--catalog-form", "--catalog-variant", "--catalog-counts",
                  "--catalog-contract", "--catalog-selection")


def _catalog_creation(args, lex):
    """Resolve the selected catalog rule once, before a sweep or an individual draw."""
    selected = {}
    rest = []
    for arg in args:
        flag, sep, value = arg.partition("=")
        if flag not in _CATALOG_FLAGS:
            rest.append(arg)
        elif not sep or not value or flag in selected:
            _refuse(f"{flag[2:].replace('-', ' ')} requires exactly one value")
        else:
            selected[flag] = value
    lex.catalog_placement_roles = ()
    if not selected:
        return args, None
    if not rest:
        _refuse("catalog options require a command")
    seeded = rest[0] in ("plan", "finish", "tryline")
    if not seeded and rest[0] not in ("song", "brief", "revise", "verify"):
        _refuse("catalog selection requires plan, finish, tryline, song, brief, revise or verify")
    if any(arg == "--form" or arg.startswith("--form=") for arg in rest):
        _refuse("choose either a built-in form or a catalog form")
    supplied = None
    try:
        if "--catalog-selection" in selected:
            if len(selected) != 1:
                _refuse("supply one catalog selection")
            selection = json.loads(selected["--catalog-selection"])
            if (not isinstance(selection, dict) or "id" not in selection or
                    set(selection) - {"id", "variant", "counts"}):
                _refuse("a catalog selection takes id and optional variant and counts")
        elif "--catalog-contract" in selected:
            if not seeded:
                _refuse("a pasted draft takes a catalog selection")
            if len(selected) != 1:
                _refuse("supply a catalog selection or a projected contract once")
            supplied = json.loads(selected["--catalog-contract"])
            selection = _contract_selector(supplied)
        else:
            if "--catalog-form" not in selected:
                _refuse("select a catalog form before specifying its variant or counts")
            selection = {"id": selected["--catalog-form"]}
            if "--catalog-variant" in selected:
                selection["variant"] = int(selected["--catalog-variant"])
            if "--catalog-counts" in selected:
                selection["counts"] = json.loads(selected["--catalog-counts"])
    except (ValueError, RecursionError) as error:
        _refuse(f"invalid catalog selection: {error}")
    lex.catalog_line_requirements = []
    lex.catalog_selection, contract = _resolve_catalog(
        selection, seeded=seeded, supplied=supplied, line_requirements=lex.catalog_line_requirements)
    from quality.grid import setting_roles
    lex.catalog_placement_roles = setting_roles(contract)
    return rest, contract if seeded else None


def _contract_selector(contract):
    if not isinstance(contract, dict) or not {"id", "variant", "counts"} <= contract.keys():
        _refuse("a projected catalog contract must carry id, variant and counts")
    return {key: contract[key] for key in ("id", "variant", "counts")}


def _resolve_catalog(selection, *, seeded, supplied=None, line_requirements=None):
    import subprocess
    compiler = os.path.join(os.path.dirname(HERE), "scripts", "song_forms.mjs")
    try:
        run = subprocess.run(["node", compiler, "create" if seeded else "realize"], input=json.dumps(selection),
                             text=True, capture_output=True, timeout=20)
        result = json.loads(run.stdout or run.stderr)
    except (ValueError, OSError, subprocess.TimeoutExpired, RecursionError) as error:
        _refuse(f"catalog compiler unavailable: {error}")
    if run.returncode or (seeded and not isinstance(result.get("contract"), dict)):
        diagnostic = {key: result[key] for key in ("id", "status", "needs", "reasons", "error")
                      if key in result}
        _refuse("catalog form unavailable for this operation",
                detail=[json.dumps(diagnostic, ensure_ascii=False)], machine={"catalog_selection": diagnostic})
    if not seeded:
        # A positioned line can have an exact count without a section map.
        if line_requirements is not None:
            line_requirements.extend(dict(r, line=r["index"]) for r in result["lines"]
                                     if r.get("positionKnown") and "syllables" in r)
        # Pasted scores can declare a form without carrying a seeded plan. Only
        # a completely positioned catalog section sequence may qualify placement.
        placement = result if result["coverage"]["sections"] == "complete" else None
        return {"id": result["id"], "variant": result["variant"], "counts": selection.get("counts", {})}, placement
    contract = result["contract"]
    # Numeric equality in Python equates True and 1. Compare canonical JSON to
    # reject changes to types as well as changes to the actual song obligations.
    if supplied is not None and json.dumps(supplied, sort_keys=True) != json.dumps(contract, sort_keys=True):
        _refuse("the supplied catalog contract differs from the selected catalog rule")
    return _contract_selector(contract), contract


def _bind_blueprint_catalog(lex, blueprint):
    if not isinstance(blueprint, dict) or "song_form" not in blueprint:
        return
    contract = blueprint["song_form"]
    selection, _ = _resolve_catalog(_contract_selector(contract), seeded=True, supplied=contract)
    previous = getattr(lex, "catalog_selection", None)
    if previous is not None and previous != selection:
        _refuse("the blueprint and command line select different catalog forms, variants or counts")
    lex.catalog_selection = selection
    lex.catalog_line_requirements = contract.get("lineRequirements", ())
    from quality.grid import setting_roles
    lex.catalog_placement_roles = setting_roles(contract)


def _catalog_selection_args(contract):
    """Print reproducible public selectors without copying the projected obligations."""
    import shlex
    fields = [f"--catalog-form={contract['id']}", f"--catalog-variant={contract['variant']}"]
    if contract["counts"]:
        fields.append("--catalog-counts=" + json.dumps(contract["counts"], separators=(",", ":")))
    return [shlex.quote(arg) for arg in fields]


def _ban_bindings(found, findings, *, writing=False):
    """Where each two-tier ban sits, and which pairs the ban never asked.

    A HOMEOTELEUTON / MODAL_RHYME finding names its two LINES, and the ban is
    about the WORDS the mandate binds there — which are the end words only
    when the group binds at the line end. `binding` is read off the grade's
    own pair verdict for that group (its bound words and the mandate's slot
    for each member), so a writer told to replace a banned word is told which
    word, at which place. Corpus readers skip non-default structures. Writing
    also checks their satisfied, non-repeat actual rhyme pairs; `not_asked`
    retains only the structured pairs outside that check, so a count of zero
    bans is never read as clean when the question was not put. Machine-record
    fields only: no finding, severity or verdict changes.
    """
    from quality import slots as _SLb
    from quality import structures as _STb
    m = found.get("mandate")
    verdicts = (found.get("grade") or {}).get("verdicts") or []
    by_pair = {}
    for v in verdicts:
        by_pair.setdefault((tuple(v["lines"]), v["label"]), v)
    if m is not None:
        for f in findings:
            if f.get("code") not in ("HOMEOTELEUTON", "MODAL_RHYME"):
                continue
            for label in f.get("groups") or ():
                v = by_pair.get((tuple(f.get("locations") or ()), label))
                if v is None:
                    continue
                binding = []
                for line, word in zip(v["lines"], v["endwords"]):
                    slot = m.slot_of(v["group"], line)
                    binding.append({"line": line, "word": word,
                                    "place": _SLb.spell_slot(slot),
                                    "what": _SLb.word_phrase(slot)})
                f["binding"] = binding
                break
    not_asked = [{"lines": list(v["lines"]), "group": v["label"],
                  "structure": v.get("structure")}
                 for v in verdicts
                 if v.get("structure") not in (None, _STb.DEFAULT)
                 and not (writing and not v["why"]
                          and "REPEAT" not in v["relations"]
                          and {"RHYME", "RIME_RICHE", "PROMOTED_RHYME"}
                              .intersection(v["relations"]))]
    return {"asked": len(verdicts) - len(not_asked), "not_asked": not_asked}


#: The supplement the CLI's lexicon reads ({"supplement_id", "sha256"}, both
#: null for CMUdict alone), set once the lexicon is built. Each verb's record
#: carries it through `_lexicon_kw()`, so a run's reading basis is in its
#: record. Deliberately NOT added inside `_lyric_result`: `_refuse` reaches
#: that function, `_refuse` is in the comparator's definition closure
#: (quality/song_profile_calibration.py), and moving the comparator discards
#: the predictability memo (standing rule 4). A refusal carries no basis.
_LEXICON_IDENTITY = None
#: Whether this call's record carries the schema instance report. Set once per
#: call, where the global flags are read (`--no-instance-evidence`).
_REPORT = {"instance_evidence": True}


def _lexicon_kw():
    """-> {"lexicon": ..., "reader_scheme": ...} once the lexicon is built,
    else {}. The reader scheme rides with the supplement: both are the run's
    reading basis, and a continuation keeps both (`_defer_proposer`)."""
    return ({} if _LEXICON_IDENTITY is None
            else {"lexicon": dict(_LEXICON_IDENTITY),
                  "reader_scheme": resolve_reader_scheme(None)})


def _lyric_result(**record):
    """Emit one authenticated machine record; report prose is never status."""
    import json
    record.update(version=1, transport_token=os.environ.get("LYRIC_CONTROL_TOKEN"))
    print("  lyric result: " + json.dumps(record, ensure_ascii=False,
                                          separators=(",", ":")), flush=True)


def _lyric_run_record(say_memo, say_proposer, plan=None):
    """Counters from the modules that own them, never parsed from disclosures."""
    memo_record = getattr(say_memo, "record", None)
    proposer_record = getattr(say_proposer, "record", None)
    out = dict(memo_record() if memo_record else {})
    out.update(proposer_record() if proposer_record else {"stale_answers": 0})
    if plan is not None:
        out["plan_lines"] = plan["total_lines"]
    return out


MANDATE_FIELDS = frozenset({"groups", "returns", "structures", "relation",
                            "group_types"})


def _as_field(flag):
    """`--group-types=` -> "`group_types`": a declaration named by its field.

    A refusal the connector can return names what its caller can SEND, and
    a connector caller sends fields, not flags (stage T, #871). On the
    command line the flag is the same word with `--` and `-` for `_`. Only
    a mandate flag a connector field carries becomes a field; any other stays
    its flag: `--cliques` is command-line only, and `--relations=` is what the
    connector builds from a plan, which no caller field carries."""
    name = flag.lstrip("-").rstrip("=").replace("-", "_")
    return f"`{name}`" if name in MANDATE_FIELDS else flag


def _refuse(msg, sides=(), detail=(), machine=None):
    """Print the ONE refusal shape and exit 2. Never returns.

    `_blueprint_or_refuse` has printed `  REFUSED -- {e}` at exit 2 since the
    `song` verb's own handler was generalised, and `--fallback=high|low` had
    a second, hand-rolled copy of the same idea two hundred lines away. This
    is that shape, extracted, so a flag that refuses does not have to invent
    one -- and so a caller in a pipeline can tell a refusal (2) from a pass
    (0) and from a crash (1) on EVERY flag rather than on the two whose
    authors happened to remember.

    TWO SUB-LISTS, TWO MEANINGS, AND THEY ARE NOT INTERCHANGEABLE. They were
    briefly two different FUNCTIONS of the same name, landing from two cells
    at the same insertion point -- `_refuse(msg, sides)` iterating PAIRS and
    `_refuse(msg, detail)` iterating STRINGS. Python keeps the second
    definition silently, so whichever lost the race would have had every one
    of its call sites unpack a string into `role, path` (`ValueError: too
    many values to unpack`) or print a tuple where a sentence belongs. That
    exact shadowing already crashed the `song` verb on this branch once, so
    the two are ONE function with two named parameters and neither is
    positional past the message:

      `sides`   [(role, path)] -- WHICH FILE IS WHICH, for a verb handed two
                of them (doctrine 79: the declaration and the draft are
                different things, and a caller cannot fix the right one
                without being told which is which).
      `detail`  [str] -- the sentences under the refusal: what was looked
                for, what was NOT silently substituted, and what to type
                instead. A flag refusal has no second file to name; it has
                a contract the caller can still meet.
    """
    print(f"  REFUSED — {msg}")
    for role, path in sides:
        print(f"    {role}: {path}")
    for ln in detail:
        print(f"    {ln}")
    _lyric_result(status="refused", exit=2, refusal=str(msg), **(machine or {}))
    sys.exit(2)


def _value_in_vocabulary_or_refuse(flag, value, vocabulary, why=""):
    """Membership-test a flag's value AT THE PARSE SITE, or refuse.

    AT THE PARSE SITE is the whole point, and it is where `--profile` did not
    have one. `PROFILES.get(profile)` three layers down returned the default
    weights for an unrecognised name, so `scheme ABAB --profile bogus dawn
    again silt rebuilt` was byte-identical to the same command with no flag
    -- same numbers, same relations, same counts, exit 0 -- while `--profile
    assonance` moved the violation count on those same four words. A flag
    that CHANGES A MEASUREMENT and accepts a name the harness does not have
    is a silent comparator substitution, which is doctrine 1 broken at the
    one place a user could still have seen it.

    The vocabulary is NAMED in the message, the same way `--fallback`'s and
    `grid.as_function`'s already are: a refusal that does not say what would
    have been accepted makes the reader guess a second time.
    """
    if value in vocabulary:
        return value
    _refuse(f"{flag} wants one of {', '.join(sorted(vocabulary))}; got "
            f"{value!r}." + (f" {why}" if why else ""))


def _bare_flag_or_refuse(args, flag, subject):
    """-> True/False for a PRESENCE flag, refusing the `=` spelling loudly.

    `--isochronous` takes no value, and the two flags standing beside it on
    the same verbs (`--blueprint=`, `--subdivision`) both take one -- so
    `--isochronous=true` is the natural guess, and `"--isochronous" in args`
    is simply False for it. Measured on `fit quality/fixtures/
    song.blueprint.json --subdivision 2`: `--isochronous=true` was
    BYTE-IDENTICAL to omitting the flag, restoring 16 `NO_SETTING` refusals
    at exit 0, and the string "isochron" appeared NOWHERE in either report --
    so there was nothing to read even for a reader who went looking. A value
    on a valueless flag is a REFUSAL now, not a shrug.
    """
    if flag in args:
        return True
    for a in args:
        if a.startswith(flag + "="):
            _refuse(f"{flag} takes NO value -- it is a bare presence flag "
                    f"declaring {subject}, and {a!r} is not it. Write "
                    f"{flag} on its own to declare it; omit it to leave it "
                    f"UNDECLARED.")
    return False


def _no_unknown_flags_or_refuse(rest, known, verb):
    """Refuse a flag this verb does not have, rather than ignoring it.

    `--isochronus` -- one letter short of `--isochronous` -- was silently not
    the flag: the membership test that reads it did not match, the declared
    assumption was dropped, `fit` printed a full report at exit 0, and the 16
    restored `NO_SETTING` refusals were the only trace. A typo in a flag that
    changes a measurement has to be louder than the measurement it changed.

    Call it with the flag VALUES already stripped (`_strip_flag`), so
    `--subdivision -1`'s value is not itself read as an unknown flag.
    """
    bad = [a for a in rest if a.startswith("-")]
    if bad:
        _refuse(f"{verb} has no flag {bad[0].split('=', 1)[0]!r}. It takes: "
                f"{', '.join(known)}. An unrecognised flag is refused rather "
                f"than ignored -- a flag that is silently not read leaves a "
                f"report that looks exactly like one you never asked for.")


def _phonology_or_refuse(lang):
    """`--lang=X` -> the declared phonology, or the ONE refusal shape.

    `quality.phonology.get` already refuses correctly AND names its whole
    declared vocabulary in the message -- it just did it as an `Unsupported`
    traceback at exit 1, on `types` and on `relations` both, while
    `--fallback=bogus` two hundred lines up printed a named refusal at exit
    2. The message is carried through verbatim; what changes is that a caller
    in a pipeline can now tell this refusal from a crash.
    """
    from quality.phonology import get as _get, Unsupported
    try:
        return _get(lang)
    except Unsupported as e:
        _refuse(f"--lang={lang}: {e}")


def _subdivision_or_refuse(FT, raw, source):
    """`--subdivision N` -> a `quality.fit.Subdivision`, or refuse by name.

    Both failures on this flag were tracebacks at exit 1 -- `int(raw)` raising
    `invalid literal for int() with base 10: 'x'`, and
    `Subdivision.__post_init__` raising `slots_per_pulse must be >= 1` -- one
    screen away from `--fallback`, which refuses by name at exit 2. Same
    class of user mistake, two different answers, decided by which flag was
    typed. The MESSAGES were never the problem and are carried through
    unchanged; the shape and the exit code were.
    """
    if raw is None:
        return None
    try:
        return FT.Subdivision(slots_per_pulse=int(raw), source=source)
    except ValueError as e:
        _refuse(f"`subdivision` wants a positive whole number of slots per "
                f"pulse; got {raw!r} ({e}). It is a DECLARED coordinate with "
                f"no default -- omit it entirely and the slot questions "
                f"refuse rather than assume a grid.")


def _number_or_refuse(raw, cast, role, usage, extra=""):
    """-> cast(raw), or the ONE refusal shape at exit 2. Never returns wrong.

    `_subdivision_or_refuse` above did this for ONE flag on 2026-08-14 and
    the argument it was written on is general: `int(raw)`/`float(raw)` on a
    positional the caller typed is the SAME class of user mistake as a bad
    `--subdivision`, and it was answered differently -- exit 1, a bare
    `ValueError: invalid literal for int() with base 10: 'two'` -- purely by
    which slot the wrong text landed in. MEASURED at `be8d1ea`, all exit 1:

        candidates lines two        chains FILE x        graph FILE x
        prasa x LINES               cycle x              cycle 4

    Exit 1 is Python's own uncaught-exception code, so five verbs told a
    caller the harness had crashed when the caller had mistyped a number
    (doctrine 20). The MESSAGE was never the problem -- the underlying
    `ValueError` says exactly what is wrong with the text and is carried
    through unchanged; the SHAPE and the exit code were.
    """
    try:
        return cast(raw)
    except (TypeError, ValueError) as e:
        _refuse(f"{role} wants {'a whole number' if cast is int else 'a number'}"
                f"; got {raw!r} ({e})",
                detail=[f"usage: {usage}"] + ([extra] if extra else []))


def _two_sides_or_refuse(rest, verb, usage):
    """-> (left, right) around a single `--`, or refuse by name.

    `score` and `types` both read `w1, w2 = [s.strip() for s in
    rest.split("--")]`, which raises on BOTH sides of the arity: too few
    fields (`score dawn again`, no separator) is `not enough values to
    unpack`, and too many (`score dawn -- again --nope`, where an unknown
    flag splits a third field) is `too many values to unpack`. Both were
    exit 1. The separator IS this verb's grammar, so a missing one is the
    ordinary user mistake, not a defect in the grader.
    """
    parts = [s.strip() for s in rest.split("--")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        _refuse(f"{verb} compares TWO words and needs `--` between them; "
                f"got {len(parts)} field(s) from {rest!r}",
                detail=[f"usage: {usage}",
                        "a third field usually means an unrecognised flag "
                        "was counted as one side of the comparison."])
    return parts[0], parts[1]


def _is_scheme_notation(spec):
    """-> True if `spec`'s distinct letters are the alphabet's first N.

    Which is what a rhyme scheme IS. 7 of the 8 forms `quality/schemes.py`
    ships satisfy it; `zzznotaform` draws on {z,n,o,t,a,f,r,m} and does not.
    THE EIGHTH IS WHY THIS IS NOT THE WHOLE TEST, and it was found by running
    the rule over the shipped vocabulary before trusting it: the rondeau's
    `aabba aabR aabbaR` uses `R` for the RENTREMENT, a conventional letter
    outside the run, so a strict prefix rule refuses a real notation.
    """
    letters = {c.lower() for c in spec if c.isalpha()}
    return bool(letters) and letters == {
        chr(ord("a") + i) for i in range(len(letters))}


def _refrain_spec_or_refuse(name, forms):
    """-> the A-1 spec for `name`, refusing a mistyped FORM rather than
    reading it as notation. Discloses which of the two readings it took.

    `spec = FORMS.get(args[1], args[1])` is the silent downgrade: `refrain
    zzznotaform` printed `rhyme partition: AAABCDEFCGH` at exit 0 -- eleven
    "lines" that are the letters of the typo -- while the verb already knew
    the declared vocabulary and prints it when called with no argument.

    THE TWO READINGS GENUINELY OVERLAP IN SHAPE, so this refuses on a
    CONJUNCTION and discloses otherwise (doctrine 20: the reading is stated,
    never assumed). A token is a mistyped form when it is not declared AND
    carries no capital AND is not an alphabet-prefix scheme. Each signal
    alone is too weak -- `abab` is a real capital-less notation, the rondeau
    is a real non-prefix one -- and every one of the 8 shipped specs carries
    a capital, because a notation with none marks no verbatim return at all
    and this verb's whole subject is the return.
    """
    if name in forms:
        return forms[name], f"named form {name!r}"
    if not any(c.isupper() for c in name) and not _is_scheme_notation(name):
        _refuse(f"refrain — {name!r} is not a declared form, and does not "
                f"read as A-1 notation either",
                detail=[f"declared forms: {', '.join(sorted(forms))}",
                        "A-1 notation is a rhyme scheme where a CAPITAL is a "
                        "line that must come back VERBATIM — `ABaAabAB`. "
                        f"{name!r} has no capital and its letters are not the "
                        f"alphabet's first few, so reading it as notation "
                        f"would print a partition of the typo itself."])
    return name, "raw A-1 notation (no declared form of that name)"


def _blueprint_or_refuse(fn, *a, **k):
    """Run a blueprint reader, or print the ONE refusal shape and exit 2.

    The `song` verb has had this since 2026-08-12 and the argument is written
    out where it lives (see the `except ValueError` near the bottom of
    `main`): one refusal shape, reached by every verb that can provoke it,
    because a user-facing verb tracebacking where its sibling refuses is the
    same defect twice. `grid`, `fit` and `function` were outside that handler
    and printed a raw traceback on the identical bad file.

    Deliberately `ValueError` and no wider, for the reason recorded at the
    other site: it is the blueprint-reading family a wrong file provokes --
    an undeclared time signature, `pulses must be positive`, `groups (3, 3)
    sum to 6, not 4`, and `json.JSONDecodeError`, which is a subclass. It
    does NOT catch `KeyError`, because `KeyError: 'bars'` from a malformed
    section is indistinguishable at this frame from a `KeyError` that is a
    real defect in the spine -- and one of those was found precisely because
    it escaped.

    `_reraise=` NAMES THE ValueError SUBCLASSES THIS MUST NOT SWALLOW, and it
    exists because the first version of this helper swallowed one. `ValueError`
    is a wide net and `grid.UnknownFunction` is a subclass of it, so catching
    the family caught the one member `_grid_song`'s own docstring says is
    "deliberately not caught". `quality/test_verbs.py` failed on it inside the
    hour, and it was right to: a blueprint declaring "vibes" is a defect in
    ("middle8" was this sentence's example until 2026-08-18, when the
    bridge row's aliases made it resolve — the mechanism is unchanged)
    a DECLARED coordinate, not a file this reader could not read, and the two
    must not reach the operator wearing the same word. `except ()` matches
    nothing, so the default is a no-op.
    """
    reraise = k.pop("_reraise", ())
    try:
        return fn(*a, **k)
    except reraise:
        raise
    except ValueError as e:
        _refuse(e)
# ---------------------------------------------------------------------------
# WHO WRITES THE LINE — `--propose=stub|replay:PATH|defer:PATH|call:MODULE:FACTORY`
#
# `revise` drives `quality/loop.py`'s accept/reject/retry/backtrack/stop
# control flow, and until this flag existed the only thing it could drive was
# `default_propose`, a single-word splice whose output reads "boarded up the
# main". That proposer exists to prove the control flow and says so in its own
# docstring; it is not a way to get a line. `revise_loop` has taken
# `propose=`/`propose_group=` since it was written and NOTHING on this command
# line could hand it one -- the same built-and-tested-was-not-the-reachable
# shape `--blueprint` and `--fallback` were, one layer further in.
#
# `stub` IS THE DEFAULT AND STAYS IT. A default that opens a socket is not a
# default: CI runs `quality/test_verbs.py`, which runs `revise`, and a run
# that reached out over the network would make a test suite's result depend on
# a remote service being up. Reaching anything at all is a DECLARED coordinate
# (doctrine 1), spelled on the command line, never inferred from an
# environment variable happening to be set.
#
# `replay:PATH` REACHES NOTHING AT ALL. It reads proposals recorded from an
# earlier run, so the loop's control flow can be driven over REAL proposed
# text in CI and in review, reproducibly -- which a live call is not.
#
# `call:MODULE:FACTORY` IS THE SEAM, AND THE CALLER STATES IT. This project's
# first page says the model proposes and these tools grade. The proposing half
# is not this repo's to ship: an adapter that dials one service is a choice
# about a vendor, a product and a price, made inside a music repository, and
# every one of those is the caller's to make and to change without touching
# this file. So the harness NAMES NOTHING. It is told which module to import
# and which attribute on it produces the call, it checks that what came back
# meets the contract below, and it refuses by name when it does not.
#
#   MODULE   any importable module -- installed, or on PYTHONPATH, or beside
#            this script. The harness imports exactly what it is told.
#   FACTORY  an attribute on it (dotted paths walked) that, CALLED WITH NO
#            ARGUMENTS, returns the `call` a `ModelProposer` takes:
#            `callable(prompt) -> str`.
#
# THERE IS NO DEFAULT MODULE AND NO FALLBACK ONE, the same way `--subdivision`
# has no default: an undeclared coordinate REFUSES rather than being guessed
# at, and a guess here would be this file choosing a vendor by omission.
#
# `quality/propose.py` IS IMPORTED LAZILY, inside the one branch that needs
# it. It is another cell's module and may not have landed; `stub` and
# `replay:` must keep working meanwhile, and a top-level import would make the
# whole CLI un-runnable until it exists. `wiring`'s import reachability walks
# the AST and reads lazy imports inside function bodies (its own comment says
# so), so it is NOT reported STRANDED on the strength of being imported this
# way.
# ---------------------------------------------------------------------------

#: THE CONTRACT, keyed on the ROLE rather than on a module name, because only
#: one of the two roles has a name this file is entitled to know. Printed by
#: the refusals, so a caller reads what was checked rather than "it did not
#: work", and a sibling cell reads what it has to satisfy.
#:
#: `quality.propose` is this repo's own and vendor-neutral: `ModelProposer`
#: takes any `callable(prompt) -> str`. Its members are PROBED in order and
#: the first hit wins, because that seam is a sibling's to spell.
#:
#: The other row has no probe list on purpose. The caller declared the exact
#: attribute in `--propose=call:MODULE:FACTORY`, so there is nothing to guess
#: at -- guessing would be the failure mode this whole spelling removes.
PROPOSE_CONTRACT = {
    "quality.propose": ("ModelProposer",),
    "MODULE:FACTORY (declared by --propose=call:)":
        ("FACTORY() -> callable(prompt) -> str",),
}


def _first_attr(mod, names):
    """-> (name, value) for the first of `names` `mod` actually has, else
    (None, None). The probe is declared in `PROPOSE_CONTRACT` rather than
    guessed at the call site, so a refusal can print what it looked for."""
    for n in names:
        if hasattr(mod, n):
            return n, getattr(mod, n)
    return None, None


def _group_key(members, texts, words, round_no=None, attempt=None, question=None):
    """-> the hashable identity of ONE tier-2 proposal request.

    AND THE ROUND (M-183, 2026-09-01), for the reason tier 1's key carries
    it: `texts` pins the draft as it stands, and round 2 opens on the draft
    round 1 ended on, so a group whose rewrite was rejected in round 1 was
    answered from the record in round 2 rather than asked. `None` is the
    legacy value and matches only itself.

    THE THREE LISTS TOGETHER, and none of them alone. `members` says which
    lines the record answers, so a record cannot be replayed onto a group it
    was not written for; `texts` pins the draft AS IT STANDS, so a later
    attempt on the same lines after an earlier one moved them is a different
    request; `words` pins what the loop is ASKING FOR, so the several
    attempts inside one backtrack search are several records rather than one
    replayed forever.

    ATTEMPT also belongs to the question. A rejected whole-repair proposal
    can leave members, texts and requested words unchanged on its next try.
    Old attempt-less records are consumed by the first matching question in
    `_group_lookup`, rather than reused throughout that retry budget. The
    question digest binds its pivot (attempts restart per pivot), label and
    full rendered context, including outside lines and rejection feedback.

    A RAGGED RECORD REFUSES. Three lists of different lengths cannot name a
    proposal — position is the only thing tying a member to its text and its
    word — and silently zipping to the shortest would replay a set nobody
    proposed onto a group nobody asked about (doctrine 20).
    """
    m, t, w = list(members), list(texts), list(words)
    if not (len(m) == len(t) == len(w)) or not m:
        raise ValueError(
            f"a propose_group record needs members/texts/words all the same "
            f"non-zero length; got {len(m)}/{len(t)}/{len(w)}")
    return (tuple(int(x) for x in m), tuple(t), tuple(w),
            None if round_no is None else int(round_no),
            None if attempt is None else int(attempt), question)


def _group_lookup(groups, group_brief):
    """-> the recorded `new` lines for THIS group question, or None — the
    exact key first. A legacy answer without attempt identity is bound to
    its first matching question for this replay walk, never every retry.
    Binding is deterministic and repeated reads of that question still hit.
    New connector builds refuse old semantic envelopes before this layer;
    this compatibility path serves standalone native replay journals."""
    key = _brief_key(group_brief)
    hit = groups.get(key)
    if hit is None:
        # A question journalled under an earlier wording
        # (`LEGACY_QUESTION_RENDERINGS`), hashed as `_brief_key` hashes it.
        import hashlib
        from quality.propose import render_group
        for older in legacy_question_texts("propose_group",
                                           render_group(group_brief)):
            digest = hashlib.sha256(json.dumps([
                getattr(group_brief, "pivot_line_no", None),
                getattr(group_brief, "label", None), older
            ], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            hit = groups.pop(key[:5] + (digest,), None)
            if hit is not None:
                groups[key] = hit
                break
    if hit is None:
        for legacy in (key[:5] + (None,), key[:4] + (None, None),
                       key[:3] + (None, None, None)):
            if legacy == key:
                continue
            hit = groups.pop(legacy, None)
            if hit is not None:
                groups[key] = hit
                break
    return hit


def _brief_key(group_brief):
    """-> `_group_key` read off a `quality.loop.GroupBrief` BY ATTRIBUTE.

    Duck-typed the same way `quality/propose.py` is, so a hand-built stand-in
    in a test replays exactly as the real one does. The pivot and the anchors
    are folded into ONE ordered pair of lists keyed on `members`, which is
    the mandate's own order — the same order `propose_group`'s return is in,
    so the record and the answer cannot be zipped differently (doctrine 1).
    """
    members = list(getattr(group_brief, "members", ()) or ())
    texts, words = [], []
    for n in members:
        got = group_brief.proposal_for(n)
        texts.append(None if got is None else got[0])
        words.append(None if got is None else got[1])
    import hashlib
    from quality.propose import render_group
    question = hashlib.sha256(json.dumps([
        getattr(group_brief, "pivot_line_no", None),
        getattr(group_brief, "label", None), render_group(group_brief)
    ], ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    # The round is read off the PIVOT'S brief, where the loop stamps it.
    return _group_key(members, texts, words,
                      getattr(getattr(group_brief, "brief", None),
                              "round_no", None),
                      getattr(group_brief, "attempt", 0), question)


def _line_key(rec):
    """-> the tier-1 record key `(line, attempt, round)`; `round` is None
    for a record written before the round coordinate existed (M-183)."""
    _r = rec.get("round")
    return (int(rec["line"]), int(rec["attempt"]),
            None if _r is None else int(_r))


def _line_lookup(ones, brief, attempt):
    """-> the recorded text for THIS question, or None.

    THE ROUND IS PART OF THE QUESTION. A record carrying a `round` answers
    only the question of that round; a legacy record with none answers on
    `(line, attempt)` alone, exactly as every record did before 2026-09-01.
    Legacy first would let an old record shadow a newer one for the same
    slot, so the exact key is consulted first and the legacy key only when
    it misses.
    """
    text = ones.get((brief.line_no, attempt,
                     getattr(brief, "round_no", None)))
    if text is None:
        text = ones.get((brief.line_no, attempt, None))
    return text


def _catalog_run_basis(lex):
    selection = getattr(lex, "catalog_selection", None)
    readings = getattr(lex, "catalog_function_readings", ())
    if selection and readings:
        import hashlib
        canonical = json.dumps(sorted(readings, key=lambda r: r["section"]), sort_keys=True, separators=(",", ":"))
        return dict(selection, textual_reading_sha256=hashlib.sha256(canonical.encode()).hexdigest())
    return selection


def _check_run_catalog(record, selection):
    if record.get("catalog_selection") != selection:
        _refuse("CATALOG_SELECTION_MISMATCH: resume with the original catalog form, variant and counts")


def _replay_proposer(path, *, catalog_selection=None):
    """-> (propose, propose_group, disclosure) reading recorded proposals.

    THE FILE IS THE RECORD OF A RUN, not a script: JSON, one object.

        {"propose": [{"line": 3, "attempt": 0, "text": "..."}],
         "propose_group": [{"members": [3, 7, 11],
                            "texts": ["...", "...", "..."],
                            "words": ["...", "...", "..."],
                            "new": ["...", "...", "..."]}]}

    THE TWO ARE KEYED DIFFERENTLY BECAUSE THE LOOP CALLS THEM DIFFERENTLY.
    Tier 1's `propose(brief, lines, attempt, reasons=None, whole=())` has a
    line number, ~~so (line, attempt) is its key~~ **so (line, attempt,
    round) is its key — STRUCK AND WIDENED 2026-09-01 (`MISSING.md` M-183).**
    `attempt` restarts at 0 on EVERY round (`quality/loop.py:_try_tier1`),
    so a key without the round made a line's round-1 answers the answers
    to every later round's question about it: a line whose three round-1
    proposals were all rejected was never asked again, the record replayed
    the same rejected text into round 2, and the loop walked to NO_PROGRESS
    with the writer never consulted (round 10's ladder, M-168/M-169). The
    round rides `Brief.round_no`, stamped by the loop, so no proposer's
    contract moved; the record ALSO carries `draft`, the fingerprint of the
    lines the question was asked against, as provenance (a draft fingerprint
    alone was tried first and is NOT enough: round 2 opens on the draft
    round 1 ended on, so the same line at attempt 0 fingerprinted the same
    and replayed). A record with no `round` field (every file written before
    today) still matches on `(line, attempt)` alone, which keeps every
    recorded run on disk replaying exactly as it did; tier 2's key gains the
    round the same way, with the same legacy match. Tier 2's
    `propose_group(group_brief)` is handed ONE `quality.loop.GroupBrief`,
    whose `word` fields are THE WORDS THIS ATTEMPT IS ASKING FOR rather than
    the ones currently bound — so the key is the three parallel lists that
    identify the proposal: the members, their texts as they stand and the
    words being asked for. Keying on the pivot's line number alone would
    collapse every attempt in one backtrack search into a single record and
    replay the first one forever.

    ~~"pivot"/"anchor", four scalar coordinates.~~ **THREE PARALLEL LISTS
    SINCE 2026-08-24 (`MISSING.md` M-105)**, because tier 2 rewrites a whole
    group now and a group of nine has no anchor. `members` is stored so a
    record says which lines it answers rather than leaving that to position,
    and the three lists are required to be the same length — a record whose
    lists disagree is malformed and REFUSES rather than replaying a set
    nobody proposed.

    READ OFF THE `GroupBrief` BY ATTRIBUTE, never by unpacking. The contract
    moved on 2026-08-14 from four positional strings to one object, and this
    reader is duck-typed the same way `quality/propose.py` is: it takes
    `getattr`s off whatever it is handed, so a hand-built stand-in in a test
    replays exactly as the real one does.

    A MISS IS A MISS AND IS COUNTED. Returning `None` for an unrecorded key
    is exactly what the stub does when it runs out of candidates — the loop
    reads it as "this proposer gave up here", which is true. What would be
    dishonest is a miss that silently fell back to the stub's word swap, so
    it does not: the counts are printed under the result, and a replay that
    matched NOTHING says so rather than reporting the loop's verdict on a
    draft no recorded proposal ever touched.
    """
    try:
        with open(path) as fh:
            rec = json.load(fh)
    except OSError as e:
        _refuse(f"--propose=replay:{path} — {e.strerror or e}",
                detail=["`replay:PATH` reads a recorded run; the path is read "
                 "relative to the working directory, not to the lyric file"])
    except ValueError as e:                    # json.JSONDecodeError IS-A this
        _refuse(f"--propose=replay:{path} — not readable as JSON: {e}",
                detail=['expected {"propose": [{"line": N, "attempt": N, '
                 '"text": "..."}], "propose_group": [...]}'])
    if not isinstance(rec, dict):
        _refuse(f"--propose=replay:{path} — the top level is "
                f"{type(rec).__name__}, not an object",
                detail=['expected {"propose": [...], "propose_group": [...]}'])
    # THE RECORD'S READER SCHEME (a finished state's `answered` block carries
    # it under v2; a record without it predates the field and was cut under
    # v1). `main` inherits it when no `--reader-scheme` is declared
    # (`_recorded_reader_scheme`); a declared other one refuses, as a
    # deferred run's does.
    _check_run_catalog(rec, catalog_selection)
    _rs = _record_scheme(rec)
    if _rs not in READER_SCHEMES:
        _refuse(_malformed_scheme_message(f"--propose=replay:{path}", _rs))
    if _rs != resolve_reader_scheme(None) and _READER_SCHEME_DECLARED:
        _refuse("READER_SCHEME_MISMATCH: this replay file was recorded under "
                f"reader scheme {_rs}, and this call declares "
                f"{resolve_reader_scheme(None)}. Replay it under "
                f"--reader-scheme={_rs} (or with no --reader-scheme).")
    ones, groups = {}, {}
    try:
        for r in rec.get("propose", []):
            ones[_line_key(r)] = r["text"]
        for r in rec.get("propose_group", []):
            # A LIST, or the record is malformed (bug hunt 2026-11-20,
            # finding 29): `tuple()` of a recorded string is its letters, one
            # "line" each. What each entry holds is the loop's to refuse.
            if not isinstance(r["new"], list):
                raise TypeError("`new` is not a list of lines")
            groups[_group_key(r["members"], r["texts"], r["words"],
                              r.get("round"), r.get("attempt"),
                              r.get("question_sha256"))] = tuple(r["new"])
    except (KeyError, TypeError, ValueError) as e:
        _refuse(f"--propose=replay:{path} — a record is malformed: {e!r}",
                detail=["`propose` records need line/attempt/text; "
                 "`propose_group` records need members/texts/words/new, all "
                 "four the same length"])
    if not ones and not groups:
        _refuse(f"--propose=replay:{path} — the file parses and records "
                f"NOTHING (0 propose, 0 propose_group)",
                detail=["an empty replay would drive the loop with a proposer that "
                 "gives up on every line, and report that as the loop's "
                 "verdict on the draft. Doctrine 20: that is a refusal, not "
                 "a result"])
    tally = {"hit": 0, "miss": 0}

    def propose(brief, lines, attempt, reasons=None, whole=()):
        # `whole` is accepted and unused, exactly as `reasons` is: a replay
        # answers from a record and reads neither. A proposer that WRITES
        # reads both (`quality/propose.py` renders them into the prompt);
        # this one only has to have the signature the loop calls.
        text = _line_lookup(ones, brief, attempt)
        tally["hit" if text is not None else "miss"] += 1
        return text

    def propose_group(group_brief):
        hit = _group_lookup(groups, group_brief)
        tally["hit" if hit is not None else "miss"] += 1
        return hit

    def disclosure(done=False):
        head = (f"  PROPOSER: replay:{path} — {len(ones)} recorded line "
                f"proposal(s), {len(groups)} recorded group(s)")
        if not done:
            return head + "; nothing outside this process is reached by " \
                          "this spelling"
        return (f"{head}; {tally['hit']} consulted and answered, "
                f"{tally['miss']} asked and NOT recorded (the loop read "
                f"those as this proposer giving up, never as the stub's "
                f"word swap)"
                + ("" if tally["hit"] else
                   ". NOT ONE recorded proposal matched what the loop asked "
                   "for, so every line below is the loop's verdict on the "
                   "draft it was handed and no recorded text was tried"))
    return propose, propose_group, disclosure


class _NeedProposal(Exception):
    """The loop asked for a line nobody has written yet. NOT an error.

    This is the control flow `defer:` exists for, and it is an exception
    because the loop is a CALL STACK: `revise_loop` -> `_try_tier1` ->
    `propose`, and the proposer is four frames down with no way to return
    "stop, ask a human, and come back later" through a contract whose return
    type is `str | None`. `None` already means something else and means it
    load-bearingly — the loop reads it as THIS PROPOSER GAVE UP and moves on,
    which is the one reading a suspension must not have.
    """

    def __init__(self, kind, record, prompt):
        super().__init__(f"a {kind} proposal is required")
        self.kind, self.record, self.prompt = kind, record, prompt


# These are decoded compact UTF-8 JSON bounds, not gzip estimates. The outer
# connector reserves another 32 KiB for declarations under its ~~512 KiB~~
# 1152 KiB codec (STATE_DECODED_BYTES, raised 2026-10-04).
# Working journals leave 64 KiB for the final accepted draft and stop metadata.
#: RAISED 2026-10-04 (owner's ruling) from ~~384 * 1024~~ and ~~448 * 1024~~.
#: The cap is checked against the record PLUS a worst-case reserve for the
#: next answer — about 7.3 KB per asked line when a question is asked
#: (`_suspend`), whatever the lines actually hold. A whole-song repair on a
#: 104-line song reserves ~765 KB on top of a ~33 KB record, so the old cap
#: stopped every such run the moment the loop asked one (measured 2026-10-03:
#: journal_capacity with 15-53 KB actually recorded). 1 MiB admits a
#: whole-song question on songs up to ~135 lines; line and group questions
#: fit far beyond that.
#: The connector's WORKER_STATE_BYTES / STATE_DECODED_BYTES
#: (mcp/state_codec.js) move with it.
JOURNAL_WORK_BYTES = 1024 * 1024
JOURNAL_BYTES = (1024 + 64) * 1024
#: THE LINE THE JOURNAL'S RESERVES ARE SIZED FOR. Until 2026-11-12 this was
#: also the longest line an answer could carry; the two are separate numbers
#: now (issue #851). LINE_CHARS below is the line limit; this one stays the
#: basis of every reserve (`_journal_answer_reserve`, `_suspend`, the
#: proposer's dispatch), so what a run has room to ask did not shrink when
#: the limit rose. An answer longer than 200 characters is recorded when it
#: fits the room a line was already given (`_line_fits_journal`), which any
#: ordinary text of 512 characters does.
JOURNAL_LINE_CHARS = 200
#: THE ONE LINE LIMIT, in characters: the longest sung line a writer verb
#: takes in a draft and the longest line an answer may carry. It is
#: `quality.propose.MAX_LINE_CHARS` and the connector's MAX_LINE_CHARS
#: (mcp/lyric_tools.js); quality/test_meter_digit_bound.py holds the three
#: equal. RAISED 200 -> 512 on 2026-11-12 (issue #851).
LINE_CHARS = 512
#: The room one answered line has in the journal: its raw form, as UTF-8 with
#: its marker, and its JSON form in each parsed copy. Both are what the
#: reserves have always set aside for a 200-character line.
ANSWER_LINE_RAW_BYTES = JOURNAL_LINE_CHARS * 4 + 16
ANSWER_LINE_JSON_BYTES = JOURNAL_LINE_CHARS * 6 + 2


def _line_fits_journal(text):
    """Is this answered line inside the line limit AND the room reserved for it?

    At most LINE_CHARS characters, and at most ANSWER_LINE_JSON_BYTES as a
    JSON string. Every line of at most JOURNAL_LINE_CHARS characters passes
    the second test whatever it holds, so nothing that was accepted before is
    refused; a longer line passes it unless it is mostly characters that take
    several bytes each (512 ASCII characters are 514 bytes)."""
    return (isinstance(text, str) and len(text) <= LINE_CHARS
            and len(json.dumps(text, ensure_ascii=False).encode("utf-8"))
            <= ANSWER_LINE_JSON_BYTES)


def _line_too_wide(line_no, text):
    """Why `_line_fits_journal` refused this line, in the writer's words."""
    if len(text) > LINE_CHARS:
        return (f"L{line_no}: the line is {len(text)} characters, and a line "
                f"is at most {LINE_CHARS}")
    return (f"L{line_no}: the line is too long for this run to record. A line "
            f"of at most {JOURNAL_LINE_CHARS} characters always fits; a longer "
            f"one fits unless most of its characters take several bytes each")


_ANSWER_LIMITS = (
    f"INVALID_INTERVIEW_ANSWER: pending.answer must be a string within the "
    f"line limits (each line at most {LINE_CHARS} characters and "
    f"{ANSWER_LINE_RAW_BYTES} bytes as UTF-8, the room this run reserved for "
    f"it); correct the answer and resume this same run. Accepted progress "
    f"and the pending question are retained.")


#: STATE KEYS MEASURED OUTSIDE THE WORKER JOURNAL'S CAPACITY
#: (LOOP_REDESIGN.md §2.8 C, 2026-10-02). `dispositions` is the record of
#: batch answers the walk passed by without judging (option B, owner's
#: ruling). Counting it here would move where a batch is trimmed and where a
#: run stops at JOURNAL_CAPACITY, which option B promised not to change. It is
#: bounded by construction (at most one short row per recorded answer) and the
#: connector's decoded-state bound (STATE_DECODED_BYTES) still covers it.
JOURNAL_OUTSIDE_KEYS = ("dispositions", "cursor")

#: THE CURRENT ROUND'S FLAGGED LINES on a deferred state and a kitchen
#: checkpoint (2026-11-16, Refs #665): the lines carrying a flag when the
#: loop last briefed the draft (the round's opening, or the re-brief after
#: an accepted fix), without the pursued-note and unjudged lines the round
#: also walks. Written by the proposers' `pass_opened` hook
#: (`quality/loop.py`), so an exit-4 or exit-5 state, and a checkpoint read
#: after a killed call, name them; dropped from a `finished` checkpoint,
#: whose `complete.flagged_lines` and lyric result `flagged_lines` say it.
#: Counted inside the journal, as every key not listed above is.
PASS_FLAGGED_KEY = "pass_flagged_lines"


def _journal_bytes(value):
    if isinstance(value, dict) and any(k in value for k in JOURNAL_OUTSIDE_KEYS):
        value = {k: v for k, v in value.items() if k not in JOURNAL_OUTSIDE_KEYS}
    return len(json.dumps(value, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8"))


class _JournalCapacity(Exception):
    """A known capacity stop, before another answer can become unrecordable."""
    def __init__(self, state, lines, path=None, code="JOURNAL_CAPACITY"):
        import copy
        super().__init__(code + ": keep this exact accepted artifact and journal; "
                         "this run cannot resume. An identical restart can reach "
                         "the same limit; reduce the requested scope explicitly "
                         "before starting independent work")
        self.state = copy.deepcopy(state)
        self.lines = list(lines or state.get("accepted_lines") or ())
        self.path, self.code = path, code


class _QuestionChanged(_JournalCapacity):
    """A held run whose next replayed question is no longer the one it asked.

    The journal pins each completed writer question by the sha256 of its
    prompt, so an update that rewords the questions (2026-10-27: D6 removed
    the word lists they offered) makes a run held across it unreplayable.
    Replaying its old answers under new questions would carry the old
    prompts' steering forward, and asking again would re-dispatch completed
    writer calls. Neither happens: the run parks the way a capacity stop
    does -- its accepted draft kept, `new_run_required`, no writer request --
    and the user continues it as new work from that draft and their own
    requirements, which the website already offers on this park. `path` is
    None on purpose: the input checkpoint is left byte-identical."""
    def __init__(self, state):
        super().__init__(state, state.get("accepted_lines"), None,
                         "QUESTION_CHANGED")
        Exception.__init__(self, "QUESTION_CHANGED: this run was held across "
                           "an update that changed its questions; the "
                           "accepted draft and requirements are kept; "
                           "continue as new work from that draft")


def _journal_admit(state, reserve=0, *, lines=None, path=None,
                   ceiling=JOURNAL_WORK_BYTES, prior=None):
    if _journal_bytes(state) + reserve > ceiling:
        raise _JournalCapacity(state if prior is None else prior, lines, path)


def _journal_answer_reserve(count, copies=2):
    # A parsed answer's line is at most ANSWER_LINE_JSON_BYTES as JSON
    # (`_line_fits_journal`): what 200 code points come to at JSON's largest
    # representation, six bytes per code point (escaped ASCII controls),
    # larger than UTF-8's four bytes. Include array delimiters and record keys.
    return copies * count * (JOURNAL_LINE_CHARS * 6 + 8) + 4096


def _journal_stop(error, machine=None, plan=None):
    """Persist the exact accepted prefix and emit a typed, non-resumable park."""
    import tempfile
    st = error.state
    st.update(accepted_lines=error.lines, status="journal_capacity",
              stop_reason=error.code, new_run_required=True)
    # No answer or prompt is deleted to make this fit. Incoming over-capacity
    # artifacts are refused by connector admission before reaching the worker.
    fits = _journal_bytes(st) <= JOURNAL_BYTES
    if error.path and fits:
        fd, tmp = tempfile.mkstemp(prefix=".lyric-capacity-",
                                  dir=os.path.dirname(os.path.abspath(error.path)))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(st, fh, ensure_ascii=False, separators=(",", ":"))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, error.path)
            directory_fd = os.open(os.path.dirname(os.path.abspath(error.path)), os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    if fits:
        print("  lyric checkpoint: " + json.dumps(
            dict(st, transport_token=os.environ.get("LYRIC_CONTROL_TOKEN")),
            ensure_ascii=False, separators=(",", ":")), flush=True)
    text = "\n".join(error.lines)
    if plan is not None:
        from quality.plan import render_song
        text = render_song(plan, error.lines).rstrip()
    if isinstance(error, _QuestionChanged):
        text += ("\n\n[STOPPED — " + error.code + " — accepted draft preserved; "
                 "not certified. This run was held across an update that "
                 "changed its questions, so it cannot replay them. No writer "
                 "request was made. Continue as new work from the accepted "
                 "draft; your requirements carry over.]")
    else:
        text += ("\n\n[STOPPED — " + error.code + " — accepted draft preserved; "
                 "not certified. Keep the journal. This run cannot resume; an "
                 "identical restart can reach the same limit. Reduce the requested "
                 "scope explicitly before starting independent work.]")
    _lyric_result(**_lexicon_kw(), status="journal_capacity", exit=3, stop_reason=error.code,
                  code=error.code, input_draft=st.get("input_draft", error.lines),
                  accepted_lines=error.lines, final_draft=error.lines,
                  certified=False, resumable=False, new_run_required=True,
                  coverage={"certified": False, "scope": "capacity_stop"},
                  presentation_text=text, **(machine or {}))
    print(text)
    sys.exit(3)


_SCORER_IDENTITY = None


def _scorer_identity():
    """-> sha256 over everything that decides a verdict here: this file, every
    non-test module under `quality/`, the pronouncing dictionary, the
    top-level data tables, and the Python version.

    THE CLI'S TWIN OF THE CONNECTOR'S `continuationSemanticIdentity`
    (LOOP_REDESIGN.md §2.0.1, judge 1 of round 1, A4). A saved position is
    trusted only under the scorer that took it: a cursor taken before a
    harness or lexicon change would otherwise resume acceptances the current
    `verify` never judged. On any mismatch the run replays from round 1, as
    every run did before the cursor existed. Computed once per process.
    """
    global _SCORER_IDENTITY
    if _SCORER_IDENTITY is not None:
        return _SCORER_IDENTITY
    import hashlib
    here = os.path.dirname(os.path.abspath(__file__))
    paths = [os.path.join(here, "lyric_harness.py"),
             os.path.join(here, "cmudict.dict")]
    for root, dirs, files in os.walk(os.path.join(here, "quality")):
        dirs[:] = sorted(d for d in dirs
                         if d not in ("archive", "__pycache__")
                         and not d.startswith("."))
        paths += [os.path.join(root, f) for f in sorted(files)
                  if f.endswith(".py") and not f.startswith("test_")]
    data = os.path.join(here, "data")
    if os.path.isdir(data):
        paths += [os.path.join(data, f) for f in sorted(os.listdir(data))
                  if os.path.isfile(os.path.join(data, f))]
    h = hashlib.sha256(sys.version.encode("utf-8"))
    for p in paths:
        h.update(os.path.relpath(p, here).encode("utf-8") + b"\0")
        try:
            with open(p, "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
        except OSError:
            h.update(b"<missing>")
    _SCORER_IDENTITY = h.hexdigest()
    return _SCORER_IDENTITY


def _defer_state(path):
    """-> the deferred-run state at `path`, or an empty one. Never raises."""
    empty = {"version": 1, "answered": {"propose": [], "propose_group": []},
             "pending": None}
    if not os.path.exists(path):
        return empty
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except OSError as e:
        _refuse(f"--propose=defer:{path} — {e.strerror or e}")
    except ValueError as e:
        _refuse(f"--propose=defer:{path} — not readable as JSON: {e}",
                detail=["this file is written by this verb; if you edited it, "
                        "only the `pending.answer` field is yours to fill"])
    if not isinstance(st, dict) or "answered" not in st:
        _refuse(f"--propose=defer:{path} — not a deferred-run state",
                detail=['expected {"answered": {...}, "pending": {...}}'])
    st.setdefault("pending", None)
    st["answered"].setdefault("propose", [])
    st["answered"].setdefault("propose_group", [])
    return st


def _record_scheme(rec):
    """-> the reader scheme a record (a deferred state, a kitchen checkpoint,
    a replay file or an `answered` block) names: `v1` when the field is
    ABSENT (the record predates it), else the value AS WRITTEN -- a present
    `null` stays None and an unknown name stays itself, so the caller can
    tell a pre-batch record from a malformed one (3PO #527 6163315071)."""
    return rec["reader_scheme"] if "reader_scheme" in rec else "v1"


def _malformed_scheme_message(where, value):
    """-> the one refusal for a recorded reader scheme that is present but
    not one this build reads (`null` included): absent means pre-batch `v1`,
    so a present value must name a scheme."""
    shown = "null" if value is None else repr(value)
    return (f"{where} — recorded reader scheme {shown} is malformed: a record "
            f"either names one this build reads ({', '.join(READER_SCHEMES)}) "
            "or omits the field (a pre-batch record, read as v1). Restore the "
            "field the run wrote, or start a new run.")


def _recorded_reader_scheme(args):
    """-> the reader scheme a resumed run recorded -- `v1` for a record that
    predates the field -- or None when the call starts new work. Read before
    the lexicon is built, because the scheme is a coordinate of the lexicon
    (`main`). Two records carry it: a deferred run's state
    (`--propose=defer:PATH`) and a kitchen run's checkpoint
    (`--propose=call:` with `LYRIC_CHECKPOINT_PATH`).

    A third is a replay file (`--propose=replay:PATH`): a finished state's
    `answered` block, and a kitchen checkpoint's, carries the scheme its
    answers were asked under (`_defer_proposer`, `_checkpoint_proposer`), so
    a recorded run replays on its own cut.

    It NEVER refuses. A record it cannot read answers None here, and the
    proposer that owns the record refuses later, at the point in the verb's
    output it always did (`_defer_state`, `_checkpoint_proposer`); an
    unknown recorded scheme is refused there too.
    """
    spec = _flag_value(args, "--propose")
    if not spec:
        return None
    if spec.startswith(("defer:", "replay:")):
        path = spec.split(":", 1)[1]
    elif spec.startswith("call:"):
        path = os.environ.get("LYRIC_CHECKPOINT_PATH")
    else:
        return None
    try:
        if not path or not os.path.exists(path) or not os.path.getsize(path):
            return None
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(st, dict):
        return None
    if spec.startswith("defer:"):
        if not isinstance(st.get("answered"), dict):
            return None
        scheme = _defer_record_scheme(st, recorded=True)
    else:
        # A checkpoint, or a replay file (a finished state's `answered`
        # block): one without the field predates it.
        scheme = _record_scheme(st)
    return scheme if scheme in READER_SCHEMES else None


def _defer_record_scheme(st, recorded):
    """-> the reader scheme a deferred-run state records, or None when there
    is no record: `recorded` is False only for the empty template
    `_defer_state` answers for a missing file, which is new work.

    EVERY STATE FILE IS A RECORD. This build writes `reader_scheme` into
    every state it creates (`_defer_proposer`, before any write), so a state
    file without the field was written by the pre-batch harness and was cut
    under `v1` -- whatever else it holds. That includes the states that hold
    no answer, no pending question and no completion marker: the safe-point
    stop (status `stopped`, exit 5, written whenever the call has a
    deadline) and the mid-run saves (`started`, `grading`, `resumed`, with
    or without a saved position). Reading those by their content instead
    resumed a pre-batch run under `v2`. The value is not checked here
    (`_defer_proposer` refuses an unknown one)."""
    if not recorded:
        return None
    return _record_scheme(st)


def _defer_scheme_check(path, st):
    """-> the reader scheme the deferred state `st` (read from `path`)
    records, or None for new work; refuses a record this call may not read.

    READ-ONLY: it inspects `st` and the process's declared scheme and writes
    nothing. It is the ONE check every reader of a deferred state applies
    before reading the state's lines -- the proposer that resumes the run
    (`_defer_proposer`) and `tryline`'s pre-flight, which answers against the
    state's current draft without resuming it -- so neither can read a
    state under a scheme the other would refuse. Two refusals, with the same
    words on both paths: a recorded scheme this build does not read (which
    `_recorded_reader_scheme` answers None for, on purpose, so `main` falls
    back to the default and the refusal lands here), and an explicit
    `--reader-scheme` naming another scheme than the state's. With no flag,
    `main` has already inherited the recorded scheme."""
    here = resolve_reader_scheme(None)
    recorded = os.path.exists(path)
    run = _defer_record_scheme(st, recorded=recorded)
    # A present `"reader_scheme": null` is malformed, never new work: only a
    # missing file is new work (`recorded` False); a record without the
    # field is pre-batch v1.
    if recorded and run not in READER_SCHEMES:
        _refuse(_malformed_scheme_message(f"--propose=defer:{path}", run))
    if run not in (None, here) and _READER_SCHEME_DECLARED:
        _refuse("READER_SCHEME_MISMATCH: this deferred run was started under "
                f"reader scheme {run}, and this call declares "
                f"{here}. Resume it under --reader-scheme={run} "
                "(or with no --reader-scheme), or start a new run.")
    return run


def _defer_proposer(path, lines=None, *, catalog_selection=None):
    """-> (propose, propose_group, disclosure) that SUSPENDS rather than guess.

    THE PROBLEM THIS SOLVES, stated plainly because it is not a Python
    problem and the first diagnosis of it in this project said it was. A
    proposer is `callable(prompt) -> str`; anything can be one. What cannot
    happen is a CHILD PROCESS re-entering the agent that spawned it: while
    `revise_loop` runs, whoever started it is blocked waiting for it to
    return, so a proposer that needs a writer's judgement has nobody to ask.
    `call:` answers this by reaching a service — which needs a credential and
    is not always available. `defer:` answers it WITHOUT reaching anything:
    the loop stops at the first unanswered request, writes down exactly what
    it asked for, and exits. The writer answers in the file. The same command
    run again picks up where it stopped.

    SO THE LOOP IS NOT DRIVEN, IT IS RESUMED, and that is the whole design.
    Re-running replays every answer already given IN ORDER and continues past
    them — which is sound only because `revise_loop` is deterministic:
    verified by inspection (it iterates no set in its control flow, doctrine
    66) and empirically (three separate processes, byte-identical output, so
    hash randomisation would have shown).

    ENFORCEMENT IS THE POINT, not convenience. There is no path from "flags
    outstanding" to a final draft except through the gates, because this verb
    will not emit one until the loop it is resuming actually converges. A
    writer who skips a round does not get a worse song; they get exit 4 and
    the same question again. That matters because the failure this closes was
    never that the loop was wrong — it was that a writer with the discipline
    to run it by hand is a writer who can also decide not to.

    THE STATE FILE'S `answered` BLOCK IS A REPLAY FILE, byte-for-byte the
    schema `--propose=replay:` reads, and that is deliberate rather than
    convenient: a finished deferred run is a recorded run, so the session
    that wrote a song can be re-run by anyone with no writer present and no
    credential (doctrine 14's independence, and the only way a measurement
    involving a writer is reproducible here at all).
    """
    from quality import propose as PR
    from quality.revise import draft_fingerprint as _dfp
    st = _defer_state(path)
    # The recorded reader scheme is checked FIRST, before this function
    # touches the state (a malformed one -- `null`, an unknown name -- refuses
    # with the state exactly as read); it is applied below.
    _run_scheme = _defer_scheme_check(path, st)
    # THE RUN KEEPS THE SUPPLEMENT IT WAS STARTED UNDER. A resumed state
    # replays every recorded answer, so reading it under another supplement
    # would re-judge the same song on different words. A state written before
    # this field existed was read on CMUdict alone (null/null). A different
    # basis refuses; it is never replayed (quality/lexicon_supplement.py).
    _here_basis = dict(_LEXICON_IDENTITY or {"supplement_id": None, "sha256": None})
    _resuming = bool(st["answered"]["propose"] or st["answered"]["propose_group"]
                     or st.get("pending"))
    if _resuming or st.get("complete") or "input_draft" in st:
        _check_run_catalog(st, catalog_selection)
    if catalog_selection is not None:
        st["catalog_selection"] = catalog_selection
        st["answered"]["catalog_selection"] = catalog_selection
    if _resuming:
        _run_basis = st.get("lexicon") or {"supplement_id": None, "sha256": None}
        if _run_basis != _here_basis:
            _refuse("LEXICON_SUPPLEMENT_UNAVAILABLE: this deferred run was started "
                    f"under lexicon supplement {_run_basis.get('supplement_id') or 'none'} "
                    f"(sha256 {_run_basis.get('sha256')}), and this call reads "
                    f"{_here_basis.get('supplement_id') or 'none'} "
                    f"(sha256 {_here_basis.get('sha256')}). Resume it under its own "
                    "supplement, or start a new run.")
    st["lexicon"] = _here_basis
    # THE RUN KEEPS ITS READER SCHEME TOO, on the same rule: its recorded
    # answers were asked against one cut of the lines. A state written before
    # the field existed was cut under v1. `main` inherits the recorded scheme
    # when none is declared (`_recorded_reader_scheme`), so on the CLI a
    # mismatch is an explicit `--reader-scheme` naming the other one, and it
    # refuses. The state keeps the scheme the run started under.
    _here_scheme = resolve_reader_scheme(None)
    st["reader_scheme"] = _run_scheme or _here_scheme
    # The `answered` block is a replay file (below), so it carries the scheme
    # too -- under v2 only: the pre-batch block carried no such key, and a
    # replay file without one replays as v1 (`_replay_proposer`).
    if st["reader_scheme"] == "v1":
        st["answered"].pop("reader_scheme", None)
    else:
        st["answered"]["reader_scheme"] = st["reader_scheme"]
    st.setdefault("input_draft", list(lines or ()))
    st.setdefault("accepted_lines", list(lines or ()))
    pending = st.get("pending")
    if isinstance(pending, dict) and pending.get("answer") not in (None, "", {}):
        pending_record = pending.get("record") or {}
        pending_answer = pending["answer"]
        count = (len(pending_record.get("records") or ()) if pending.get("kind") == "propose_batch"
                 else len(pending_record.get("members") or ()) if pending.get("kind") == "propose_group"
                 else 1)
        if (not isinstance(pending_answer, str)
                or len(pending_answer.encode("utf-8")) > count * ANSWER_LINE_RAW_BYTES):
            _refuse(_ANSWER_LIMITS)
    _journal_admit(st, lines=st["accepted_lines"], path=path,
                   ceiling=JOURNAL_BYTES)
    if st.get("new_run_required"):
        raise _JournalCapacity(st, st["accepted_lines"], path)
    # A STATE THAT REACHED A STOP CONDITION IS COMPLETE, and the marker is
    # taken OFF the state here so it is never written back stale: a run that
    # suspends again (the draft moved, or the writer struck some answers)
    # writes a state without it, and only the verb's own stop writes a fresh
    # one (M-183). Read below by `disclosure()`, which is the one place a
    # re-run is told, before the loop starts, that it is about to replay a
    # finished run rather than continue one.
    complete = st.pop("complete", None)
    pend = st.get("pending")
    if pend is not None:
        # A pending request with no answer is the gate. Refusing to advance is
        # the enforcement; printing the prompt again is so the writer never has
        # to go looking for what was asked.
        if pend.get("answer") in (None, "", {}):
            # Repeating a question executes no replay or grading. Preserve the
            # artifact and say which counters belong to this no-work call.
            _lyric_result(**_lexicon_kw(), status="suspended", exit=4,
                          final_draft=list(st["accepted_lines"]),
                          stale_answers=0, memo_state="no run key")
            print(f"  SUSPENDED — a {pend['kind']} proposal is required and "
                  f"`pending.answer` in {path} is still empty.")
            print(f"  Answer it there, then run the same command again.\n")
            print(pend.get("prompt", ""))
            sys.exit(4)
        # Answered: fold it into the record and clear the slot. The loop below
        # re-runs from the top and replays it along with everything earlier.
        rec, ans = dict(pend["record"]), pend["answer"]
        count = (len(rec.get("records") or ()) if pend["kind"] == "propose_batch"
                 else len(rec.get("members") or ()) if pend["kind"] == "propose_group"
                 else 1)
        if (not isinstance(ans, str)
                or len(ans.encode("utf-8")) > count * ANSWER_LINE_RAW_BYTES):
            _refuse(_ANSWER_LIMITS)
        # _suspend reserved this growth before asking the writer. Recheck an
        # externally supplied journal without consuming or changing its answer.
        folded_base = dict(st, pending=None)
        _journal_admit(folded_base, _journal_answer_reserve(count),
                       lines=st["accepted_lines"], path=path, prior=st)
        if pend["kind"] == "propose_batch":
            # A BATCH IS SEVERAL TIER-1 RECORDS ANSWERED IN ONE ROW SET
            # (M-236): parsed on the group parser's contract (every marker,
            # once, none extra) and folded as ordinary per-line records, so
            # the replay file's shape does not move.
            _recs = list(rec.get("records") or ())
            _members = [int(r["line"]) for r in _recs]
            parsed = (PR.parse_batch(ans, _members)
                      if isinstance(ans, str) else None)
            if parsed is None:
                _refuse(f"--propose=defer:{path} — `pending.answer` is not "
                        f"one `L<n>: line` row per member for "
                        f"{_members}",
                        detail=["the batch asked about every one of these "
                                "lines and needs every one back, each "
                                "marker once and nothing else "
                                "(quality/propose.py `parse_batch`)."])
            if any(not _line_fits_journal(text) for text in parsed.values()):
                _refuse(_ANSWER_LIMITS)
            for r in _recs:
                r2 = dict(r)
                # The whole row set was asked against ONE draft. Record its
                # first question even when folding a legacy pending batch.
                r2["batch"] = list(_line_key(_recs[0]))
                r2["text"] = parsed[int(r["line"])]
                st["answered"]["propose"].append(r2)
        elif pend["kind"] == "propose":
            parsed = ans if isinstance(ans, str) else None
            parsed = PR.parse_line(parsed, line_no=rec["line"]) if parsed is not None else None
            if parsed is None:
                _refuse(f"--propose=defer:{path} — `pending.answer` is not "
                        f"unambiguously one line",
                        detail=["`quality.propose.parse_line` is STRICT on "
                                "purpose: a mis-parsed answer writes a line "
                                "nobody proposed into the draft, and verify() "
                                "cannot catch that — a mis-parsed line is just "
                                "a changed line, which is what was asked for."])
            if not _line_fits_journal(parsed):
                _refuse(_ANSWER_LIMITS)
            rec["text"] = parsed
            rec["batch"] = None  # known single question, including legacy pending singles
            st["answered"]["propose"].append(rec)
        else:
            parsed = (PR.parse_group(ans, rec.get("members") or ())
                      if isinstance(ans, str) else None)
            if parsed is None:
                _refuse(f"--propose=defer:{path} — `pending.answer` is not a "
                        f"readable set of L<n>: lines for "
                        f"{rec.get('members')}",
                        detail=["tier 2 has one slot PER MEMBER and their "
                                "order is not something a response format "
                                "can be trusted to have got right, so every "
                                "L<n>: marker is required and each may "
                                "appear once (quality/propose.py "
                                "`parse_group`)."])
            if any(not _line_fits_journal(text) for text in parsed):
                _refuse(_ANSWER_LIMITS)
            rec["new"] = list(parsed)
            st["answered"]["propose_group"].append(rec)
        st["pending"] = None

    ones = {_line_key(r): r["text"] for r in st["answered"]["propose"]}
    # THE DRAFT EACH ANSWER WAS RECORDED AGAINST, beside the answer (M-183,
    # disclosed 2026-09-02). `draft` is provenance and not part of the key —
    # round 2 opens on the draft round 1 closed on, so keying on it would
    # re-ask what was answered — but a state file REUSED ON AN EDITED DRAFT
    # replays every answer keyed to the other draft with no question and,
    # until this count, no warning (the tier-A verification's one residual
    # on this entry). The count is read at the stop, where it is known.
    drafts = {_line_key(r): r.get("draft")
              for r in st["answered"]["propose"]}
    # Already-folded old native batches lost their shared origin. Equal
    # fingerprints on different lines could also be independent rejected
    # answers; neither history can be reconstructed safely from that alone.
    # Pending batches above can migrate because their row set still exists.
    legacy_origins = {}
    for r in st["answered"]["propose"]:
        if r.get("draft") and "batch" not in r:
            legacy_origins.setdefault((r.get("round"), r["draft"]), set()).add(r["line"])
    if any(len(members) > 1 for members in legacy_origins.values()):
        _refuse(f"--propose=defer:{path} — legacy batch origin is ambiguous",
                detail=["Keep this journal unchanged and recover its accepted_lines "
                        "as an uncertified artifact. Start an independent run with "
                        "that complete draft and the same declarations in a NEW "
                        "state file; automatic replay cannot reconstruct the old "
                        "batch boundaries. Do not delete history to force a resume."])
    batches = {_line_key(r): tuple(r["batch"])
               for r in st["answered"]["propose"] if r.get("batch")}
    batch_stale = {}
    groups = {_group_key(r["members"], r["texts"], r["words"],
                         r.get("round"), r.get("attempt"),
                         r.get("question_sha256")): tuple(r["new"])
              for r in st["answered"]["propose_group"]}
    tally = {"hit": 0, "stale": []}
    # WHAT VERIFY MADE OF EACH ANSWER, BESIDE THE ANSWERS (M-236). Written
    # by the loop through the `record` hook as it replays, keyed on the
    # question, idempotent under replay (the memo re-serves the verdict and
    # the hook overwrites the same entry). `last_rej` is the derived view
    # this run's next question about a line reads: with one attempt per
    # line the loop never re-asks inside a round, so the previous round's
    # rejection is the only place the grader's reasons could reach the
    # writer, and the state file is the only place they survive a resume.
    st["outcomes"] = [o for o in (st.get("outcomes") or [])
                      if isinstance(o, dict)]
    _outcome_at = {(int(o["line"]), int(o["attempt"]),
                    None if o.get("round") is None else int(o["round"])): i
                   for i, o in enumerate(st["outcomes"])
                   if "line" in o and "attempt" in o}
    last_rej = {}
    # THE GROUP HALF (M-253, 2026-09-06). Tier 2 had no record hook and no
    # prior: a rejected joint rewrite was written nowhere, the connector
    # folded it as `unknown`, and the SAME group question came back next
    # round with `attempt` and `reasons` reset — asked three times on one
    # song with the rejection never mentioned once. Its own list, keyed on
    # (members, round): every reader of `outcomes` keys on `line`.
    st["group_outcomes"] = [o for o in (st.get("group_outcomes") or [])
                            if isinstance(o, dict)]
    _goutcome_at = {(tuple(int(x) for x in o["members"]),
                     None if o.get("round") is None else int(o["round"]),
                     o.get("attempt"), o.get("question_sha256")): i
                    for i, o in enumerate(st["group_outcomes"])
                    if "members" in o}
    last_grej = {}
    active_group_attempt = None
    active_group_question = None
    # THE PASS-BY RECORD (LOOP_REDESIGN.md §2.2 option B, §2.8 D; owner's
    # ruling 2026-10-02). A batch answer the walk passes by without judging —
    # its finding already closed, its line already rewritten by an accepted
    # group or return, or no finding left on it — was written nowhere, and
    # the connector folded it as `unknown` forever. One row per such answer,
    # in its OWN list: never `outcomes`, so `last_rej`, the round history and
    # every question's bytes are exactly what they were.
    st["dispositions"] = [d for d in (st.get("dispositions") or [])
                          if isinstance(d, dict)]
    _disp_at = {(int(d["line"]), int(d["attempt"]),
                 None if d.get("round") is None else int(d["round"])): i
                for i, d in enumerate(st["dispositions"])
                if "line" in d and "attempt" in d}

    def skipped(line_no, attempt, round_no, why, by=()):
        """The loop passed `line_no` without judging the answer on record
        for it. Written only when there IS such an answer; idempotent."""
        k = (int(line_no), int(attempt),
             None if round_no is None else int(round_no))
        if k not in ones and (k[0], k[1], None) not in ones:
            return
        entry = {"line": k[0], "attempt": k[1], "round": k[2],
                 "disposition": "not_applied", "why": str(why),
                 "by": sorted({int(x) for x in (by or ())})}
        i = _disp_at.get(k)
        if i is None:
            _disp_at[k] = len(st["dispositions"])
            st["dispositions"].append(entry)
        else:
            st["dispositions"][i] = entry

    # THE SAVED POSITION, PROPOSER SIDE (LOOP_REDESIGN.md §2.0, §2.8 A-B).
    # The loop keeps its position in a live dict (`position`) and says when a
    # unit starts (`unit_started`). The bookkeeping a resumed unit must start
    # from is taken THERE, because the unit re-runs on resume: the hit count,
    # the stale keys, batch staleness, and the rejection history by REFERENCE
    # into `outcomes` / `group_outcomes` (§2.8 A1). `new` counts verdicts
    # written for the first time this call and `verify` the verifies actually
    # run, so `replayed_answers` = verify - new is 0 on a resume.
    box = {"live": None, "unit": None, "resume": None, "strip": None,
           "new": 0, "verify": {"miss": 0}, "run_key": None, "scorer": None}
    _rej_idx, _grej_idx = {}, {}

    def record(line_no, attempt, round_no, text, accepted, reasons):
        entry = {"line": int(line_no), "attempt": int(attempt),
                 "round": None if round_no is None else int(round_no),
                 "text": text, "accepted": bool(accepted),
                 "reasons": [str(r) for r in (reasons or ())]}
        k = (entry["line"], entry["attempt"], entry["round"])
        i = _outcome_at.get(k)
        trial = dict(st, outcomes=list(st["outcomes"]))
        if i is None:
            trial["outcomes"].append(entry)
        else:
            trial["outcomes"][i] = entry
        _journal_admit(trial, lines=st["accepted_lines"], path=path, prior=st)
        if i is None:
            _outcome_at[k] = len(st["outcomes"])
            st["outcomes"].append(entry)
            box["new"] += 1
        else:
            st["outcomes"][i] = entry
        if accepted:
            last_rej.pop(entry["line"], None)
            _rej_idx.pop(entry["line"], None)
        else:
            last_rej[entry["line"]] = {"round": entry["round"],
                                       "text": text,
                                       "reasons": entry["reasons"]}
            _rej_idx[entry["line"]] = _outcome_at[k]

    def _suspend(kind, record, prompt):
        pending = {"kind": kind, "record": record, "prompt": prompt,
                   "answer": None}
        count = (len(record.get("records") or ()) if kind == "propose_batch"
                 else len(record.get("members") or ()) if kind == "propose_group"
                 else 1)
        # Full prompt/records are counted, including return-closure expansion.
        # Reserve the raw answer's worst JSON escaping and two parsed copies
        # (answered + outcome). Rejection details are measured before accepting.
        trial = dict(st, pending=pending)
        reserve = count * ANSWER_LINE_RAW_BYTES * 6 + _journal_answer_reserve(count)
        _journal_admit(trial, reserve, lines=st["accepted_lines"], path=path, prior=st)
        st["pending"] = pending
        _snap = _snapshot()
        if _snap is not None:
            st["cursor"] = _snap
        raise _NeedProposal(kind, record, prompt)

    def _prior(brief, attempt):
        # The previous round's rejection is shown on a NEW round's first
        # attempt only; inside a round `reasons` carries the re-ask.
        _r = last_rej.get(brief.line_no)
        if attempt != 0 or not _r:
            return None
        _rn = getattr(brief, "round_no", None)
        if _r.get("round") is not None and _rn is not None \
                and _r["round"] >= _rn:
            return None
        return _r

    def propose(brief, lines, attempt, reasons=None, whole=()):
        text = _line_lookup(ones, brief, attempt)
        if text is not None:
            tally["hit"] += 1
            _k = (brief.line_no, attempt, getattr(brief, "round_no", None))
            if _k not in ones:
                _k = (brief.line_no, attempt, None)
            _rd = drafts.get(_k)
            _batch = batches.get(_k)
            if _batch is not None:
                # Compare at the first member, before accepted edits from
                # this batch advance the draft. A genuinely changed input
                # still marks every consulted member of that batch stale.
                if _batch not in batch_stale:
                    batch_stale[_batch] = bool(_rd and _rd != _dfp(lines))
                stale = batch_stale[_batch]
            else:
                stale = bool(_rd and _rd != _dfp(lines))
            if stale:
                tally["stale"].append(_k)
            return text
        # THE RECORD NAMES THE ROUND IT WAS ASKED IN (M-183): the same line
        # at the same attempt in a later round is a NEW question, and the
        # writer is asked it. `draft` is provenance — what the question was
        # asked against — and is not part of the key.
        _suspend("propose",
                 {"line": brief.line_no, "attempt": attempt,
                  "round": getattr(brief, "round_no", None),
                  "draft": _dfp(lines), "text": None},
                 PR.render_line(brief, lines, whole=whole, attempt=attempt,
                                reasons=reasons, prior=_prior(brief, attempt)))

    def _related(brief):
        """-> the line numbers whose answer this line's brief depends on:
        every member of every group it binds in (return classes included —
        they are groups the brief already lists) and its first rhyme
        partner. Two briefs are INDEPENDENT when neither line is in the
        other's set and the sets do not meet."""
        rel = set()
        for _lab, _members, _pairs in (getattr(brief, "must_answer", None)
                                       or ()):
            for _ln in _members or ():
                rel.add(int(_ln))
            for _pr in _pairs or ():
                try:
                    rel.add(int(_pr[0]))
                except (TypeError, ValueError, IndexError):
                    pass
        _mr = getattr(brief, "must_rhyme_with", None)
        if _mr:
            try:
                rel.add(int(_mr[0]))
            except (TypeError, ValueError, IndexError):
                pass
        rel.update(int(n) for n in getattr(brief, "return_members", ()) or ())
        rel.discard(int(brief.line_no))
        return rel

    def prefetch(brief, ahead, lines, whole=()):
        """THE BATCH (M-236). Called by the loop before `brief`'s first
        question of a pass with the open briefs still ahead of it. Returns
        when that question is answered; otherwise asks it TOGETHER with
        every ahead line that is unanswered and independent of everything
        already in the batch — one suspension, one `L<n>:` row set back. A
        batch of one is the plain `propose` question, byte-for-byte."""
        if _line_lookup(ones, brief, 0) is not None:
            return
        chosen = [brief]
        rels = [_related(brief)]
        nos = {int(brief.line_no)}
        for x in ahead:
            xr = _related(x)
            xn = int(x.line_no)
            # EVERY ahead line the batch leaves out is still walked, in
            # order, before the batched lines behind it, and its answer may
            # be accepted there. So it BLOCKS what it relates to exactly as a
            # batched line does: otherwise a batched answer written against
            # the partner's old word is verified against its new one, which
            # no brief showed the writer ("as fresh as it would be asked
            # alone", `propose.render_batch`).
            if _line_lookup(ones, x, 0) is not None or xn in nos \
                    or any(xn in r for r in rels) \
                    or (xr & nos) or any(xr & r for r in rels):
                rels.append(xr)
                nos.add(xn)
                continue
            # Independence and replay are decidable from the assessed
            # mandate context. Only a question that survives those tests
            # needs its exact current candidate menu.
            materialize = getattr(x, "_materialize", None)
            if materialize is not None:
                x = materialize()
            rels.append(xr)
            nos.add(xn)
            if x is None or x.joint_conflict:
                continue
            chosen.append(x)
        _rn = getattr(brief, "round_no", None)
        # Independent questions may fit separately even when their combined
        # full briefs do not. Keep the largest fitting prefix of this exact
        # order. A failed _suspend admission has not mutated the journal or
        # asked the writer, so retrying a smaller batch loses no work. The
        # omitted tail is still unanswered and the replay walk asks it later;
        # no constraint or text inside an admitted question is shortened.
        while True:
            if len(chosen) == 1:
                _suspend("propose",
                         {"line": brief.line_no, "attempt": 0, "round": _rn,
                          "draft": _dfp(lines), "text": None},
                         PR.render_line(brief, lines, whole=whole, attempt=0,
                                        reasons=None, prior=_prior(brief, 0)))
            try:
                _suspend("propose_batch",
                         {"records": [{"line": b.line_no, "attempt": 0,
                                       "round": _rn, "draft": _dfp(lines),
                                       "text": None} for b in chosen],
                          "round": _rn},
                         PR.render_batch(chosen, lines, whole=whole,
                                         priors={b.line_no: _prior(b, 0)
                                                 for b in chosen}))
            except _JournalCapacity:
                chosen.pop()

    propose.prefetch = prefetch
    propose.skipped = skipped
    propose.record = record

    def propose_group(group_brief):
        nonlocal active_group_attempt, active_group_question
        members, texts, words, round_no, attempt, question = _brief_key(group_brief)
        active_group_attempt = attempt
        active_group_question = question
        hit = _group_lookup(groups, group_brief)
        if hit is not None:
            tally["hit"] += 1
            return hit
        _suspend("propose_group",
                 {"members": list(members), "texts": list(texts),
                  "words": list(words), "round": round_no,
                  "attempt": attempt, "question_sha256": question, "new": None},
                 PR.render_group(group_brief))

    def record_group(members, round_no, texts, accepted, reasons):
        """What verify made of one joint rewrite, beside the answer
        (M-253) — the tier-2 twin of `record`, written by the loop as it
        replays and idempotent under replay."""
        _m = tuple(int(x) for x in members)
        entry = {"members": list(_m),
                 "round": None if round_no is None else int(round_no),
                 "attempt": active_group_attempt,
                 "question_sha256": active_group_question,
                 "text": "\n".join(f"L{n}: {t}" for n, t in zip(_m, texts)),
                 "accepted": bool(accepted),
                 "reasons": [str(r) for r in (reasons or ())]}
        k = (_m, entry["round"], entry["attempt"], entry["question_sha256"])
        i = _goutcome_at.get(k)
        trial = dict(st, group_outcomes=list(st["group_outcomes"]))
        if i is None:
            trial["group_outcomes"].append(entry)
        else:
            trial["group_outcomes"][i] = entry
        _journal_admit(trial, lines=st["accepted_lines"], path=path, prior=st)
        if i is None:
            _goutcome_at[k] = len(st["group_outcomes"])
            st["group_outcomes"].append(entry)
            box["new"] += 1
        else:
            st["group_outcomes"][i] = entry
        if accepted:
            last_grej.pop(_m, None)
            _grej_idx.pop(_m, None)
        else:
            last_grej[_m] = {"round": entry["round"], "text": entry["text"],
                             "reasons": entry["reasons"]}
            _grej_idx[_m] = _goutcome_at[k]

    def _prior_group(members, round_no):
        """-> the LAST ROUND's rejection of this exact group, or None — the
        same rule `_prior` applies to a line: shown on a new round only,
        never inside the round that produced it."""
        _r = last_grej.get(tuple(int(x) for x in members))
        if not _r:
            return None
        if _r.get("round") is not None and round_no is not None \
                and _r["round"] >= round_no:
            return None
        return _r

    propose_group.record = record_group
    propose_group.prior = _prior_group

    def _prefix_digest(k1, k2):
        import hashlib
        return hashlib.sha256(json.dumps(
            [st.get("input_draft"), st["answered"]["propose"][:k1],
             st["answered"]["propose_group"][:k2]],
            sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode("utf-8")).hexdigest()

    def position(live):
        box["live"] = live

    def unit_started():
        box["unit"] = {
            "tally_hit": tally["hit"],
            "stale": [list(x) for x in tally["stale"]],
            "batch_stale": [[list(k), bool(v)] for k, v in batch_stale.items()],
            "rej": [[int(ln), int(i)] for ln, i in _rej_idx.items()],
            "grej": [[list(m), int(i)] for m, i in _grej_idx.items()]}

    def _snapshot():
        """-> the cursor to save now, or None before the loop has a unit."""
        if box["live"] is None or box["unit"] is None:
            return None
        import copy as _copy
        snap = {"version": 1, "loop": _copy.deepcopy(box["live"])}
        snap.update(_copy.deepcopy(box["unit"]))
        k1 = len(st["answered"]["propose"])
        k2 = len(st["answered"]["propose_group"])
        snap.update(k1=k1, k2=k2, digest=_prefix_digest(k1, k2),
                    run_key=box["run_key"], scorer=box["scorer"])
        return snap

    def bind(run_key, scorer, use=True, strip=None):
        """Decide, once, whether this call resumes from the saved position.
        The cursor is used only when it was taken under the same run (argv
        and input contents) and the same scorer, and the journal still
        begins with the answers it was taken against; otherwise the run
        replays from round 1 and says why (`cursor_stripped`)."""
        nonlocal replaying
        box["run_key"], box["scorer"] = run_key, scorer
        if not use:
            box["strip"] = strip
            return None
        # The connector strips an untrusted cursor before the harness sees the
        # state and names why (`seal`, `key_unavailable`): reported as is.
        _connector_strip = st.pop("cursor_strip", None)
        if _connector_strip:
            st.pop("cursor", None)
            box["strip"] = str(_connector_strip)
            return None
        cur = st.get("cursor")
        if not isinstance(cur, dict) or not isinstance(cur.get("loop"), dict):
            box["strip"] = "missing" if st["answered"]["propose"] or \
                st["answered"]["propose_group"] else None
            return None
        try:
            k1, k2 = int(cur["k1"]), int(cur["k2"])
            ok_digest = (k1 <= len(st["answered"]["propose"])
                         and k2 <= len(st["answered"]["propose_group"])
                         and cur.get("digest") == _prefix_digest(k1, k2))
        except (KeyError, TypeError, ValueError):
            ok_digest = False
        if not ok_digest:
            box["strip"] = "digest"
            return None
        if cur.get("run_key") != run_key or cur.get("scorer") != scorer:
            box["strip"] = "run_key"
            return None
        tally["hit"] = int(cur.get("tally_hit", 0))
        tally["stale"][:] = [tuple(x) for x in cur.get("stale", ())]
        batch_stale.clear()
        batch_stale.update({tuple(k): bool(v)
                            for k, v in cur.get("batch_stale", ())})
        last_rej.clear(); _rej_idx.clear()
        for ln, i in cur.get("rej", ()):
            o = st["outcomes"][int(i)]
            _rej_idx[int(ln)] = int(i)
            last_rej[int(ln)] = {"round": o.get("round"), "text": o.get("text"),
                                 "reasons": list(o.get("reasons") or ())}
        last_grej.clear(); _grej_idx.clear()
        for m, i in cur.get("grej", ()):
            o = st["group_outcomes"][int(i)]
            _grej_idx[tuple(int(x) for x in m)] = int(i)
            last_grej[tuple(int(x) for x in m)] = {
                "round": o.get("round"), "text": o.get("text"),
                "reasons": list(o.get("reasons") or ())}
        # §2.8 B: the draft is never regressed. Until the walk's draft
        # reaches `accepted_lines`, only the cursor advances.
        replaying = list(cur["loop"].get("draft") or ()) != st["accepted_lines"]
        box["resume"] = cur["loop"]
        return cur["loop"]

    propose.position = position
    propose.unit_started = unit_started
    propose.verify_tally = box["verify"]

    def disclosure(done=False):
        n = len(ones) + len(groups)
        head = (f"  PROPOSER: defer:{path} — {n} answer(s) already given; "
                f"the run resumes from its saved position, or replays its "
                f"journal in order when that position cannot be trusted")
        if not done:
            head += ("; nothing outside this process is reached, and "
                     "the loop SUSPENDS at the first unanswered request "
                     "rather than guessing")
            # THE RE-RUN OF A FINISHED RUN SAYS SO, UP FRONT (M-183). Before
            # this sentence a writer (or the chat driver's parked-continue
            # push) re-running a complete state got the identical stop with
            # nothing in the output saying that no question could ever be
            # asked again. Said only when the draft handed in IS the draft
            # the run finished on: a draft that moved is a new set of
            # questions and needs no warning.
            if complete and (lines is None
                             or complete.get("draft") == _dfp(lines)):
                _un = complete.get("unresolved") or []
                _wf = complete.get("whole_flags") or []
                head += (f"\n  THIS STATE IS COMPLETE: it already reached "
                         f"{str(complete.get('stop', '?')).upper()} at exit "
                         f"{complete.get('exit')} on this same draft "
                         f"({complete.get('draft')})"
                         + (f", leaving {', '.join('L%d' % x for x in _un)} "
                            f"open" if _un else "")
                         + (f", with WHOLE-DRAFT FLAG(S) standing: "
                            f"{', '.join(_wf)}" if _wf else "")
                         + ". Every answer below is replayed and the loop "
                         "stops where it stopped; nothing is asked. To be "
                         "asked again, start a new state file, or delete "
                         "the `answered` records for the lines you want "
                         "re-asked (each answer is keyed on the round and "
                         "attempt it answered, so the loop asks afresh "
                         "wherever the record is silent)")
            return head
        tail = (f"{head}; {tally['hit']} consulted and answered. The loop "
                f"ran to a stop condition, so this state is COMPLETE and its "
                f"`answered` block is a valid --propose=replay: file")
        if tally["stale"]:
            _sk = ", ".join(f"L{l} attempt {a}" + (f" round {r}" if r else "")
                            for l, a, r in tally["stale"])
            tail += (f"\n  {len(tally['stale'])} of those answer(s) were "
                     f"recorded against a DIFFERENT draft ({_sk}): this "
                     f"state file was reused on an edited draft, and a "
                     f"recorded answer is replayed as written, never "
                     f"re-asked. To be asked afresh on this draft, start a "
                     f"new state file (M-183)")
        return tail

    replaying = st["accepted_lines"] != list(lines or ())

    def checkpoint(current, round_no, status, **extra):
        """Print a checkpoint. The call's FIRST one (`started`/`resumed`) is
        also written to the state file and timed when a deadline is set:
        a safe-point stop does exactly those two writes, so their measured
        cost is the `stop_cost` the deadline keeps clear (§2.3b, B12)."""
        dl = box.get("deadline")
        if dl is None or status not in ("started", "resumed"):
            return _checkpoint_now(current, round_no, status, **extra)
        t0 = dl.clock()
        _checkpoint_now(current, round_no, status, **extra)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(st, fh, indent=2)
            fh.write("\n")
        dl.stop_cost = max(dl.stop_cost, dl.clock() - t0)

    def menu_saved():
        """A menu or place was just saved: checkpoint the saved position
        alone, so a kill before the next safe point keeps it (§2.3c). Only
        the cursor moves; `accepted_lines` and every progress field stay."""
        _snap = _snapshot()
        if _snap is None:
            return
        st["cursor"] = _snap
        print("  lyric checkpoint: " + json.dumps(
            dict(st, transport_token=os.environ.get("LYRIC_CONTROL_TOKEN")),
            ensure_ascii=False, separators=(",", ":")), flush=True)

    def stopped(step):
        """A safe-point stop (exit 5): the last checkpoint holds the stop
        position, and the verb writes the same state to the file."""
        live = box["live"] or {}
        draft = list(live.get("draft") or st["accepted_lines"])
        _checkpoint_now(draft, live.get("round", st.get("round", 0)), "stopped")

    def _checkpoint_now(current, round_no, status, **extra):
        nonlocal replaying
        if replaying:
            if list(current) != st["accepted_lines"]:
                # §2.8 B / B5: behind the frontier only the cursor advances;
                # `accepted_lines` and every progress field keep their
                # furthest values, so a kill here never regresses the draft.
                _snap = _snapshot()
                if _snap is not None:
                    st["cursor"] = _snap
                    print("  lyric checkpoint: " + json.dumps(
                        dict(st, transport_token=os.environ.get(
                            "LYRIC_CONTROL_TOKEN")),
                        ensure_ascii=False, separators=(",", ":")), flush=True)
                return
            replaying = False
        _snap = _snapshot()
        if _snap is not None:
            st["cursor"] = _snap
        trial = dict(st, accepted_lines=list(current), round=round_no, status=status)
        if status != "finished":
            for key in ("final_draft", "coverage", "stop", "exit"):
                trial.pop(key, None)
        else:
            trial.pop(PASS_FLAGGED_KEY, None)
        trial.update(extra)
        _journal_admit(trial, lines=current, path=path, ceiling=JOURNAL_BYTES, prior=st)
        st.clear()
        st.update(trial)
        print("  lyric checkpoint: " + json.dumps(
            dict(st, transport_token=os.environ.get("LYRIC_CONTROL_TOKEN")),
            ensure_ascii=False, separators=(",", ":")), flush=True)

    def pass_opened(flagged):
        """The loop briefed the draft (a round opened, or an accepted fix
        moved it): keep its flagged lines on the state, so
        an exit-4/5 state names them (`PASS_FLAGGED_KEY`). Behind the
        frontier the furthest value stays, as `accepted_lines` does."""
        if not replaying:
            st[PASS_FLAGGED_KEY] = list(flagged)

    propose.checkpoint = checkpoint
    propose.pass_opened = pass_opened
    propose.saved = menu_saved
    propose.checkpoint_state = st
    disclosure.record = lambda: {
        "stale_answers": len(tally["stale"]),
        # Unpublished test markers (LOOP_REDESIGN.md §2.8 H): verifies run
        # this call for answers judged in an earlier call — 0 on a resume.
        "replayed_answers": max(0, box["verify"]["miss"] - box["new"]),
        "cursor_resumed": box["resume"] is not None,
        "cursor_stripped": box["strip"]}
    disclosure.bind = bind
    disclosure.stopped = stopped
    disclosure.set_deadline = lambda d: box.__setitem__("deadline", d)
    disclosure.state = st                    # the verb writes it on suspension
    return propose, propose_group, disclosure


def _legacy_unadmitted_tail(kind, prompt):
    """-> the question as worded before 2026-10-27's default-admit tail."""
    if _UNADMITTED_DEFAULT_TAIL not in prompt:
        return None
    return prompt.replace(_UNADMITTED_DEFAULT_TAIL,
                          _UNADMITTED_DEFAULT_TAIL_BEFORE)


#: The sentence each question ends on, as `quality/propose.py` words it
#: (`render_line`: "The line is ..."; `render_group`: "Each line is ...").
_LINE_LIMIT_TAIL = " characters; a longer one is not accepted."
_LINE_LIMIT_NOW = f"is at most {LINE_CHARS}{_LINE_LIMIT_TAIL}"
_LINE_LIMIT_BEFORE = f"is at most {JOURNAL_LINE_CHARS}{_LINE_LIMIT_TAIL}"


def _legacy_line_limit(kind, prompt):
    """-> the question as worded while the line limit it states was 200."""
    if _LINE_LIMIT_NOW not in prompt:
        return None
    return prompt.replace(_LINE_LIMIT_NOW, _LINE_LIMIT_BEFORE)


#: The rejection rows `quality/propose.py` printed from `VERIFY_REJECTIONS`
#: when #671 pass 2 introduced them, FROZEN: an undo restores one change's
#: bytes, so it may not read a table a later change can move.
_REJECTION_ROWS_671 = "\n".join(f"  {i}. {t}" for i, t in enumerate((
    "line count changed <before> -> <after>; the loop revises lines, it does "
    "not restructure the draft",
    "explicit targets must be nonempty integer line numbers within the "
    "normalized draft",
    "lines <lines> were changed but not targeted; revise flagged lines only",
    "previously judged required check(s) became refused: <checks>",
    "previously judged obligation(s) became refused: <pairs>; unknown is "
    "neither a violation nor a repaired obligation",
    "introduced a prohibited writing rhyme pair: <pairs>; HOMEOTELEUTON "
    "and MODAL_RHYME cannot be traded for a repair",
    "nothing was fixed",
    "introduced <n> new flagged finding(s) <flags> while fixing <fixed>; a "
    "revision may not trade one defect for another"), start=1))
_ENFORCES_671 = ("  Reviser.verify rejects an answer with the first of these "
                 "reasons that applies:\n" + _REJECTION_ROWS_671)
_LINE_ENFORCED_671 = re.compile(
    r"  ONE line back, and it replaces L(\d+)\. The draft stays (\d+) lines\. "
    r"ONLY (L\d+(?:, L\d+)*) changes \(declared returns are mirrored\)\. "
    r"allow_net_new: 0 by default\.\n" + re.escape(_ENFORCES_671))
_GROUP_ENFORCED_671 = re.compile(
    r"  (\d+) line\(s\) back — one for each of (L\d+(?:, L\d+)*)\. The draft "
    r"stays (\d+) lines\. ONLY (L\d+(?:, L\d+)*) change\. allow_net_new: 0 by "
    r"default\.\n" + re.escape(_ENFORCES_671))
_HOMEOTELEUTON_TAIL_671 = (
    " The near relations the taxonomy names (declared via Declaration.admit) "
    "are the palette that keeps this ban from closing the class: reach for a "
    "differently-spelled partner or a declared near rhyme, not the next word "
    "in the same spelling family.")


def _legacy_671_prose(kind, prompt):
    """-> the question as worded before #671 pass 2 cut its prose (A9-A13):
    the whole-draft WORSE sentence, "leave that word alone", the meaning
    sentences, the HOMEOTELEUTON advice and the hand-written enforced rules."""
    text = prompt
    for now, then in (
            ("in this single edit.\n",
             "in this single edit.\n  The grader reads them too: a revision "
             "that makes one WORSE is rejected.\n"),
            ("so fix the violated place.",
             "so fix the violated place and keep the word at any place that "
             "holds."),
            ("reading judgeable. If the current reading",
             "reading judgeable. Keep the intended meaning; do not invent a "
             "pronunciation to obtain a pass. If the current reading"),
            ("Preserve the line count, placement and all declared relations.\n"
             "Clear the following whole-draft requirements.",
             "Preserve the song's meaning, line count, placement and all "
             "declared relations.\nChange only what is needed to clear the "
             "following whole-draft requirements."),
            ("  a new FLAG under rule 8 below.", "  a new FLAG under item 3 below.")):
        text = text.replace(now, then)
    text = re.sub(r"( — HOLDS as written(?: \(NOTE [^)\n]*\))?)$",
                  r"\1; leave that word alone", text, flags=re.M)
    text = re.sub(r"(rhyme on the SAME SPELLED ENDING \([^\n]*?\)) — banned "
                  r"before any frequency judgment",
                  r"\1 — the laziest class, banned before any frequency "
                  r"judgment", text)
    text = re.sub(r"(evidence: spelled rime '[^'\n]*' on both sides\.)$",
                  lambda m: m.group(1) + _HOMEOTELEUTON_TAIL_671, text,
                  flags=re.M)
    text = _LINE_ENFORCED_671.sub(lambda m: (
        f"  1. ONE line back, and it replaces L{m[1]}. The draft stays {m[2]} "
        f"lines — a different\n     line count is rejected outright: this loop "
        f"revises lines, it does not restructure\n     the draft.\n  2. ONLY "
        f"{m[3]} changes (declared returns are mirrored). Any other line that "
        f"comes back different is rejected\n     outright, whatever else the "
        f"revision achieved.\n  3. The line must FIX at least one finding. A "
        f"rewrite that is differently defective\n     is rejected as 'nothing "
        f"was fixed'.\n  4. It may not trade one defect for another: new FLAG "
        f"findings anywhere in the draft\n     — including on lines you did "
        f"not touch — reject it once they exceed the declared\n     "
        f"`allow_net_new` (0 by default). New NOTES do not reject."), text)
    text = _GROUP_ENFORCED_671.sub(lambda m: (
        f"  1. {m[1]} line(s) back — one for each of {m[2]}. The draft stays "
        f"{m[3]} lines.\n  2. ONLY {m[4]} change. Every other line must come "
        f"back\n     byte-identical, or the revision is rejected outright.\n  "
        f"3. The rewrite must FIX something. It may not trade one defect for "
        f"another: new FLAG\n     findings anywhere in the draft reject it (new "
        f"NOTES do not)."), text)
    # A QUOTED REJECTION NAMES THE PAIR IT REFUSED (same step, 2026-11-14);
    # before, that reason was one fixed sentence. After the two blocks above,
    # so the row of the rules table (`<pairs>`) is already gone.
    text = re.sub(r"(introduced a prohibited writing rhyme pair): [^\n]*?(; "
                  r"HOMEOTELEUTON and MODAL_RHYME cannot be traded for a "
                  r"repair)", r"\1\2", text)
    return None if text == prompt else text


_RETURN_ROW_2026_11_21 = re.compile(
    r"^  the (\d+) pair\(s\) above are declared returns of the same line; at "
    r"the (\d+) rhyme pair\(s\) a repeated word is allowed and is judged "
    r"under its group's rhyme like any other word\.$", re.M)


def _legacy_return_row(kind, prompt):
    """Undo the 2026-11-21 rewording of the declared-mandate return row
    (`Mandate.describe`, the self-rhyme ruling's leftover): the row as the
    group question printed it before, byte for byte."""
    text = _RETURN_ROW_2026_11_21.sub(lambda m: (
        f"  doctrine 3, per PAIR: REPEAT is the REQUIREMENT at the {m[1]} "
        f"pair(s) above and a VIOLATION at the {m[2]} rhyme pair(s); the "
        f"mandate no longer needs one song-wide licence to mean both."), prompt)
    return None if text == prompt else text


#: The block `quality/propose.py` prints under the rejection rows since
#: 2026-11-21 (bug hunt 2026-11-20, finding 3: the question named the two
#: writing bans and never said what either forbids), FROZEN for the reason
#: `_REJECTION_ROWS_671` is: an undo restores one change's bytes, so it may
#: not read a table a later change can move.
_BAN_DEFINITIONS_1121 = (
    "\n  Rule 6 names two bans. What each one forbids:\n"
    "    HOMEOTELEUTON: two different paired words whose endings sound alike "
    "are also spelled the same from the stressed vowel on (the same word, or "
    "two words that sound exactly alike, is never caught).\n"
    "    MODAL_RHYME: two paired words whose endings sound alike, where one "
    "is among the 6 or fewer differently spelled partners most often paired "
    "with the other in songs.")


def _legacy_ban_definitions(kind, prompt):
    """-> the question as worded before it said what the two bans forbid."""
    if _BAN_DEFINITIONS_1121 not in prompt:
        return None
    return prompt.replace(_BAN_DEFINITIONS_1121, "")


#: The rows a group question prints since 2026-11-21 when it is asked right
#: after its pivot's own line answer was rejected (bug hunt 2026-11-20,
#: finding 5), FROZEN as `_BAN_DEFINITIONS_1121` is. Before, the first try at
#: such a group said no attempt had been rejected, unless last round's
#: rejection of the same group was quoted there, in which case it said nothing
#: more.
_PIVOT_REJECTION_1121 = re.compile(
    r"(?s)(?P<above>[^\n]*)\n  L\d+'s line question \(attempt \d+, round "
    r"\d+\) was asked first, and its answer was REJECTED\. The grader's "
    r"reasons, verbatim:\n.*?\n  This question is asked because of that "
    r"rejection; do not send back something the same reason would reject "
    r"again\.(?=\n)")
_ATTEMPT_ROW_1121 = re.compile(
    r"  This is ATTEMPT \d+ of this line's retry budget\.")
_NO_REJECTION_1121 = ("  No previous attempt was rejected on this line in this "
                      "round.")


def _legacy_pivot_rejection(kind, prompt):
    """-> the group question as worded before it quoted the rejected line."""
    if kind != "propose_group":
        return None
    found = _PIVOT_REJECTION_1121.search(prompt)
    if found is None:
        return None
    above = found.group("above")
    # Directly under the attempt row the block took the place of one
    # sentence; under last round's rejection it was added and replaced
    # nothing.
    was = (above + "\n" + _NO_REJECTION_1121
           if _ATTEMPT_ROW_1121.fullmatch(above) else above)
    return prompt[:found.start()] + was + prompt[found.end():]


#: What a question says since 2026-11-21 of a group that declares a rule (bug
#: hunt 2026-11-20, finding 2), FROZEN as `_BAN_DEFINITIONS_1121` is. Before,
#: every group was stated as the default obligation and no rule was printed:
#: the rule rows are removed, each sentence that points at them goes back to
#: the sentence it replaced, and the heading over the rows in the question
#: that repairs the declared requirements goes with its rows.
_RULE_ROW_1121 = re.compile(
    r"(?m)^ +RULE of group [^\n]*, where N and M are any two lines of the "
    r"group, N first, P is the part of line N the rule reads and Q the part "
    r"of line M: [^\n]*\n")
_RULE_WORDING_1121 = (
    ("this line must satisfy the rule printed under this row with each of: ",
     "this line must stand in at least one relation with: "),
    ("this line must satisfy every rule printed under this row with each of: ",
     "this line must stand in at least one relation with: "),
    ("must satisfy this group's rule, printed under this paragraph, with "
     "what\n",
     "must stand in a relation with what\n"),
    ("must satisfy every rule printed under this paragraph with what\n",
     "must stand in a relation with what\n"),
    ("\n\nTHE RULE EACH GROUP THAT DECLARES ONE IS GRADED BY\n\nCURRENT "
     "DRAFT\n",
     "\n\nCURRENT DRAFT\n"),
)


def _legacy_group_rules(kind, prompt):
    """-> the question as worded before it stated a declared group's rule."""
    text = _RULE_ROW_1121.sub("", prompt)
    for now, was in _RULE_WORDING_1121:
        text = text.replace(now, was)
    return None if text == prompt else text


#: The common-partner line of the block `_BAN_DEFINITIONS_1121` holds, as it
#: read until 2026-11-22 and as it reads since: the owner ruled that day that
#: the common-partner ban (MODAL_RHYME) bans at most 3 differently spelled
#: partners, not 6, and `quality/propose.py` prints the new count. Both
#: FROZEN as `_BAN_DEFINITIONS_1121` is, which keeps saying 6.
_BAN_PARTNERS_LINE_1121 = (
    "    MODAL_RHYME: two paired words whose endings sound alike, where one "
    "is among the 6 or fewer differently spelled partners most often paired "
    "with the other in songs.")
_BAN_PARTNERS_LINE_1122 = (
    "    MODAL_RHYME: two paired words whose endings sound alike, where one "
    "is among the 3 or fewer differently spelled partners most often paired "
    "with the other in songs.")


def _legacy_ban_partners(kind, prompt):
    """-> the question as worded before the common-partner ban fell to 3."""
    if _BAN_PARTNERS_LINE_1122 not in prompt:
        return None
    return prompt.replace(_BAN_PARTNERS_LINE_1122, _BAN_PARTNERS_LINE_1121)


#: The same-spelled-ending line of the block `_BAN_DEFINITIONS_1121` holds, as
#: it read until 2026-11-27 and as it reads since. The ban compares two words'
#: spelling from each one's last stressed vowel, whether that stress is the
#: word's main one or a lighter one (bug hunt 2026-11-21, finding 17, and the
#: owner's ruling of 23 Nov 2026 that a pair sharing a lighter last syllable
#: is stopped as well). "The stressed vowel" read as the main stress alone,
#: so the line told a writer such a pair was allowed, and the grader then
#: rejected it. `quality/propose.py` prints the new line. Both FROZEN as
#: `_BAN_DEFINITIONS_1121` is, which keeps the old one.
#: The new line's bracket was reworded the same evening, BEFORE the change
#: reached main, so no held run carries the line as first reworded and the
#: one undo below covers the whole change: it now lists what is never caught
#: as the ban has it (the owner's decisions of 27 Nov 2026 on pairs that
#: sound the same from the start of the stressed syllable, and on a word
#: said letter by letter). ~~"(the same word, or two words that sound
#: exactly alike, is never caught)"~~ stays in the old line, which is frozen.
_BAN_ENDING_LINE_1121 = (
    "    HOMEOTELEUTON: two different paired words whose endings sound alike "
    "are also spelled the same from the stressed vowel on (the same word, or "
    "two words that sound exactly alike, is never caught).")
_BAN_ENDING_LINE_1127 = (
    "    HOMEOTELEUTON: two different paired words whose endings sound alike "
    "are also spelled the same from the last stressed vowel on, main stress "
    "or lighter (never caught: the same word, two words that sound the same "
    "from the start of the syllable that vowel is in, or a pair with a word "
    "said letter by letter).")


def _legacy_ban_ending(kind, prompt):
    """-> the question as worded before the same-spelled-ending line said
    which stressed vowel the two spellings are compared from."""
    if _BAN_ENDING_LINE_1127 not in prompt:
        return None
    return prompt.replace(_BAN_ENDING_LINE_1127, _BAN_ENDING_LINE_1121)


#: What a group question says since 2026-11-23 when the reply to its pivot's
#: own line question never reached the grader (the review of the bug hunt's
#: fixes), FROZEN as `_BAN_DEFINITIONS_1121` is. From 2026-11-21 until then
#: it used the words of a rejected answer (`_PIVOT_REJECTION_1121`) over the
#: same rows; the first and last rows go back to those words, each only
#: where the other is found after it.
_PIVOT_UNREAD_1123 = re.compile(
    r"(?s)(?P<asked>\n  L\d+'s line question \(attempt \d+, round \d+\) was "
    r"asked first, and )the reply to it never reached the grader\. Why, "
    r"verbatim:(?P<why>\n.*?\n  )This question is asked because that line "
    r"still has no accepted answer\. The reason above is about the reply to "
    r"that earlier question; how to answer this one is stated below\."
    r"(?=\n)")
_PIVOT_REJECTED_HEAD_1121 = ("its answer was REJECTED. The grader's reasons, "
                             "verbatim:")
_PIVOT_REJECTED_CLOSE_1121 = ("This question is asked because of that "
                              "rejection; do not send back something the same "
                              "reason would reject again.")


def _legacy_pivot_unread(kind, prompt):
    """-> the group question as worded while a line reply that was never read
    was called a rejected answer."""
    if kind != "propose_group":
        return None
    found = _PIVOT_UNREAD_1123.search(prompt)
    if found is None:
        return None
    return (prompt[:found.start()] + found.group("asked")
            + _PIVOT_REJECTED_HEAD_1121 + found.group("why")
            + _PIVOT_REJECTED_CLOSE_1121 + prompt[found.end():])


#: What a question says since 2026-11-23 when the previous try never reached
#: the grader: the reply could not be read, was not one line of text
#: for each line asked for, or held the wrong number of lines (the review of
#: the bug hunt's fixes), FROZEN as `_BAN_DEFINITIONS_1121` is. Until then
#: those reasons stood under the words of a rejected attempt. The row over
#: them and the row under them go back to those words, each only where the
#: other is found after it, directly under an attempt row.
_ATTEMPT_NOT_GRADED_1123 = re.compile(
    r"(?s)(?P<row>\n  This is ATTEMPT \d+ of this line's retry budget\.\n  )"
    r"The PREVIOUS attempt never reached the grader\. Why, verbatim:"
    r"(?P<why>\n.*?\n  )Do not send back a reply the same reason would stop "
    r"again\.(?=\n)")
_ATTEMPT_REJECTED_HEAD_1123 = ("The PREVIOUS attempt was REJECTED. The "
                               "grader's reasons, verbatim:")
_ATTEMPT_REJECTED_CLOSE_1123 = ("Do not send back something the same reason "
                                "would reject again.")


def _legacy_attempt_not_graded(kind, prompt):
    """-> the question as worded while a try the grader never read was called
    a rejected attempt."""
    if kind not in ("propose", "propose_group"):
        return None
    found = _ATTEMPT_NOT_GRADED_1123.search(prompt)
    if found is None:
        return None
    return (prompt[:found.start()] + found.group("row")
            + _ATTEMPT_REJECTED_HEAD_1123 + found.group("why")
            + _ATTEMPT_REJECTED_CLOSE_1123 + prompt[found.end():])


#: A REASON THAT NAMES ITS FINDINGS IN WORDS (2026-11-23). Three of the
#: grader's reasons printed Python values to the writer, and a question quotes
#: a reason on a row of its own. The old text of each such reason is kept
#: beside the new one as the grader writes it (`quality.propose.
#: LEGACY_REASONS`), because the words leave out part of the record and the
#: old text cannot be rebuilt from them.
_REASON_ROW_1123 = re.compile(r"(?m)^(?P<lead>[ \t]+- )(?P<reason>.+)$")


def _legacy_reason_lists(kind, prompt):
    """-> the question as worded while a quoted reason printed the grader's
    records the way Python prints them, or None when no row of it is such a
    reason (or the old text of one is not known for certain)."""
    if kind not in ("propose", "propose_group"):
        return None
    from quality.propose import LEGACY_REASONS

    def older(found):
        old = LEGACY_REASONS.get(found.group("reason"))
        return found.group(0) if old is None else found.group("lead") + old
    text = _REASON_ROW_1123.sub(older, prompt)
    return None if text == prompt else text


#: HOW A HELD RUN'S QUESTIONS WERE WORDED BEFORE, oldest change first
#: (2026-10-27, #519 finding f). A checkpoint stores the hash of each question
#: it asked and replays an answer only to the same question, so a change to a
#: question's wording would strand every run held across the deploy. Each
#: entry is (date and change, fn(kind, prompt) -> the prompt as that change
#: found it, or None when the change did not touch it). Replay accepts a
#: recorded hash that matches the current question, or the question with the
#: newest changes undone in turn (newest first, so a run held between two
#: changes matches after undoing only the later one). A new question is
#: always journalled under its current hash. Undoing a change must restore
#: the old bytes exactly; a change that cannot be undone that way does not
#: belong here.
LEGACY_QUESTION_RENDERINGS = (
    ("2026-10-27 grader: default-admit NO_RELATION tail",
     _legacy_unadmitted_tail),
    ("2026-11-12 writer: the line limit a question states, 200 -> 512 (#851)",
     _legacy_line_limit),
    ("2026-11-14 writer: #671 pass 2 cuts prose from the question (A9-A13)",
     _legacy_671_prose),
    ("2026-11-21 writer: the return row after the self-rhyme ruling",
     _legacy_return_row),
    ("2026-11-21 writer: the question says what the two writing bans forbid "
     "(bug hunt finding 3)",
     _legacy_ban_definitions),
    ("2026-11-21 writer: a group asked for after a rejected line answer says "
     "so (bug hunt finding 5)",
     _legacy_pivot_rejection),
    ("2026-11-21 writer: a question states the rule a declared group is "
     "graded by (bug hunt finding 2)",
     _legacy_group_rules),
    ("2026-11-23 writer: a group asked for after a line reply that was never "
     "read no longer calls it a rejected answer",
     _legacy_pivot_unread),
    ("2026-11-23 writer: a try that never reached the grader is no longer "
     "called a rejected attempt",
     _legacy_attempt_not_graded),
    ("2026-11-23 writer: a rejection reason names its findings in words, not "
     "as the grader's records print",
     _legacy_reason_lists),
    # Ruled 2026-11-22 but reaching main after the 2026-11-23 changes above,
    # so it is the newest change a held run can meet, and undone first.
    ("2026-11-22 writer: the common-partner ban bans 3 partners, not 6 "
     "(owner's ruling)",
     _legacy_ban_partners),
    ("2026-11-27 writer: the same-spelled-ending ban says it reads from the "
     "last stressed vowel, main stress or lighter (bug hunt finding 17)",
     _legacy_ban_ending),
)


def legacy_question_texts(kind, prompt):
    """-> each earlier wording of this question, newest first."""
    out, text = [], prompt
    for _name, undo in reversed(LEGACY_QUESTION_RENDERINGS):
        older = undo(kind, text)
        if older is None or older == text:
            continue
        text = older
        out.append(text)
    return out


def legacy_question_identities(kind, prompt):
    """-> the sha256 of each earlier wording of this question, newest first."""
    import hashlib
    return [hashlib.sha256(t.encode("utf-8")).hexdigest()
            for t in legacy_question_texts(kind, prompt)]


def _checkpoint_proposer(one, two, lines, config_key, spec, *, legacy_config_key=None,
                         catalog_selection=None):
    """Journal the call: seam before grading can fail or a worker can die.

    Resume replays the original draft and exact ordered questions/answers.
    Accepted lines are a recovery artifact, not a replacement replay input.
    A question/configuration mismatch refuses before another paid call.
    """
    from quality.propose import ProposerUnavailable, render_line, render_group
    from quality.revise import draft_fingerprint
    import hashlib
    import tempfile
    import uuid

    path = os.environ.get("LYRIC_CHECKPOINT_PATH")
    initial = list(lines or ())
    state = {"version": 1, "input_draft": initial,
             "journal_id": uuid.uuid4().hex,
             "input_fingerprint": draft_fingerprint(initial),
             "config_key": config_key, "proposer": spec,
             "accepted_lines": initial, "round": 0, "status": "started",
             "proposals": [], "answered": {"propose": [], "propose_group": []}}
    # THE CHECKPOINT KEEPS ITS READER SCHEME, on the deferred state's rule
    # (`_defer_proposer`): its journal's questions were asked against one cut
    # of the lines. Absent means `v1` -- a checkpoint written before the
    # field, and a fresh `v1` run, whose checkpoint bytes stay pre-batch.
    # `main` inherits it when no `--reader-scheme` is declared
    # (`_recorded_reader_scheme`), so only a contrary flag reaches the refusal.
    here_scheme = resolve_reader_scheme(None)
    if here_scheme != "v1":
        state["reader_scheme"] = here_scheme
    input_checkpoint_sha256 = None
    if path and os.path.exists(path) and os.path.getsize(path):
        try:
            with open(path, "rb") as fh:
                checkpoint_bytes = fh.read()
            input_checkpoint_sha256 = hashlib.sha256(checkpoint_bytes).hexdigest()
            prior = json.loads(checkpoint_bytes)
            if not isinstance(prior, dict):
                raise ValueError("checkpoint must be an object")
            if prior.get("catalog_selection") != catalog_selection:
                raise ValueError("catalog form, variant or counts differ")
            run_scheme = _record_scheme(prior)
            if run_scheme not in READER_SCHEMES:
                raise ValueError(_malformed_scheme_message(
                    "LYRIC_CHECKPOINT_PATH", run_scheme))
            if run_scheme != here_scheme:
                raise ValueError(
                    f"READER_SCHEME_MISMATCH: this run was started under reader "
                    f"scheme {run_scheme!r}, and this call reads {here_scheme}; "
                    f"resume it with no --reader-scheme (or --reader-scheme="
                    f"{run_scheme}), or start a new run")
            legacy_policy = (legacy_config_key is not None
                             and prior.get("config_key") == legacy_config_key
                             and prior.get("config_key") != config_key)
            if (prior.get("version") != 1
                    or prior.get("input_draft") != initial
                    or (prior.get("config_key") != config_key and not legacy_policy)
                    or prior.get("proposer") != spec
                    or not isinstance(prior.get("proposals"), list)):
                raise ValueError("input, declaration, proposer or version differs")
            if (prior.get("input_fingerprint") != draft_fingerprint(initial)
                    or not isinstance(prior.get("accepted_lines"), list)
                    or len(prior["accepted_lines"]) != len(initial)
                    or not all(isinstance(x, str) for x in prior["accepted_lines"])
                    or not isinstance(prior.get("answered"), dict)
                    or not all(isinstance(prior["answered"].get(k), list)
                               for k in ("propose", "propose_group"))):
                raise ValueError("invalid checkpoint draft or answer record")
            for event in prior["proposals"]:
                if not isinstance(event, dict):
                    raise ValueError("proposal journal contains a non-object")
                kind, answer = event.get("kind"), event.get("answer")
                digest = event.get("question_sha256")
                if (kind not in ("propose", "propose_group")
                        or not isinstance(digest, str) or len(digest) != 64
                        or any(c not in "0123456789abcdef" for c in digest)
                        or "answer" not in event
                        or (answer is not None and not (
                            isinstance(answer, str) if kind == "propose" else
                            isinstance(answer, list)
                            and all(isinstance(x, str) for x in answer)))):
                    raise ValueError("invalid completed proposal record")
            journal_id = prior.get("journal_id", state["journal_id"])
            if (not isinstance(journal_id, str) or len(journal_id) != 32
                    or any(c not in "0123456789abcdef" for c in journal_id)):
                raise ValueError("invalid journal identity")
            # A recognized pre-policy run is recoverable, never resumable.
            # Validate it fully first, then park without replaying answers or
            # rewriting the input journal under the new writing policy.
            if legacy_policy:
                raise _QuestionChanged(prior)
            state = dict(prior, journal_id=journal_id)
        except (OSError, ValueError, TypeError) as e:
            raise ProposerUnavailable(f"checkpoint cannot resume: {e}") from e
    # The `answered` block is a replay file (`--propose=replay:`), as the
    # deferred state's is, so under v2 it names its scheme too
    # (`_defer_proposer`); under v1 it carries none, as the pre-batch block
    # did, and a block without one replays as v1 (`_replay_proposer`).
    if catalog_selection is not None:
        state["catalog_selection"] = catalog_selection
        state["answered"]["catalog_selection"] = catalog_selection
    if here_scheme != "v1":
        state["answered"]["reader_scheme"] = here_scheme
    cursor = 0
    replay_count = len(state["proposals"])
    accepted_at_start = list(state["accepted_lines"])
    applied_ids_at_start = sorted({o["outcome_id"]
        for o in state.get("verified_outcomes", ())
        if isinstance(o, dict) and o.get("accepted") is True and o.get("applied") is True
        and isinstance(o.get("outcome_id"), str) and len(o["outcome_id"]) == 64
        and all(c in "0123456789abcdef" for c in o["outcome_id"])})
    # A prior answer is replay input, not a new verifier receipt. Rebuild
    # this projection only as the actual verifier visits each proposal.
    # Stable IDs let consumers deduplicate the same decision across resumes.
    state["verified_outcomes"] = []
    confirmed = {}
    active = None
    replayed_completed = 0
    dispatched = []
    _journal_admit(state, lines=state["accepted_lines"], path=path,
                   ceiling=JOURNAL_BYTES)
    if state.get("new_run_required"):
        raise _JournalCapacity(state, state["accepted_lines"], path)

    def resume_record():
        return {"version": 1, "journal_id": state["journal_id"],
                "checkpoint_loaded": input_checkpoint_sha256 is not None,
                "input_checkpoint_sha256": input_checkpoint_sha256,
                "input_draft_sha256": draft_sha(initial),
                "accepted_draft_sha256_at_start": draft_sha(accepted_at_start),
                "applied_outcome_ids_at_start": applied_ids_at_start,
                "completed_proposals_at_start": replay_count,
                "completed_proposals_replayed": replayed_completed,
                "new_proposer_dispatches": len(dispatched),
                "completed_proposal_redispatches": sum(i < replay_count for i in dispatched),
                "replay_prefix_consumed": cursor >= replay_count}

    def emit():
        state["resume_proof"] = resume_record()
        _journal_admit(state, lines=state["accepted_lines"], path=path,
                       ceiling=JOURNAL_BYTES)
        data = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        if path:
            fd, tmp = tempfile.mkstemp(prefix=".lyric-checkpoint-",
                                       dir=os.path.dirname(os.path.abspath(path)))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(data + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, path)
                directory_fd = os.open(os.path.dirname(os.path.abspath(path)),
                                       os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        print("  lyric checkpoint: " + json.dumps(
            dict(state, transport_token=os.environ.get("LYRIC_CONTROL_TOKEN")),
            ensure_ascii=False, separators=(",", ":")), flush=True)

    def checkpoint(current, round_no, status, **extra):
        # Replaying a prefix may temporarily visit older accepted drafts.
        # Keep the durable furthest checkpoint until that prefix is consumed.
        applied = None
        if status == "accepted" and active is not None:
            index = active["index"]
            prior_outcome = confirmed.get(index)
            if prior_outcome is not None and prior_outcome["accepted"]:
                current_hash = draft_sha(current)
                if current_hash != prior_outcome["after_draft_sha256"]:
                    raise ProposerUnavailable(
                        "accepted checkpoint differs from the verified candidate")
                applied = dict(prior_outcome, applied=True,
                               applied_draft_sha256=current_hash)
        if cursor < replay_count and applied is None:
            return
        trial = (dict(state) if cursor < replay_count else
                 dict(state, accepted_lines=list(current), round=round_no, status=status))
        if applied is not None:
            projection = dict(confirmed)
            projection[active["index"]] = applied
            trial["verified_outcomes"] = [projection[i] for i in sorted(projection)]
        if status != "finished" and cursor >= replay_count:
            for key in ("final_draft", "coverage", "stop", "exit"):
                trial.pop(key, None)
        if status == "finished":
            trial.pop(PASS_FLAGGED_KEY, None)
        trial.update(extra)
        _journal_admit(trial, lines=current, path=path, ceiling=JOURNAL_BYTES,
                       prior=state)
        previous = dict(state)
        state.clear()
        state.update(trial)
        try:
            emit()
        except BaseException:
            state.clear()
            state.update(previous)
            raise
        if applied is not None:
            confirmed[active["index"]] = applied

    def _same_question_coordinates(event, kind, record):
        if event.get("kind") != kind or event.get("answer") is None:
            return False
        k = sum(1 for e in state["proposals"][:cursor]
                if e.get("kind") == kind and e.get("answer") is not None)
        recorded = state.get("answered", {}).get(kind, [])
        if k >= len(recorded) or not isinstance(recorded[k], dict):
            return False
        # The question's IDENTITY, never its wording: a group record also
        # carries `question_sha256`, the hash of its rendered text, which is
        # exactly what a rewording moves (3PO on #627). A group's draft is
        # read through its members' `texts`; group records carry no
        # whole-draft fingerprint.
        keys = [x for x in record
                if x not in ("text", "new", "batch", "question_sha256")]
        return bool(keys) and all(recorded[k].get(x) == record.get(x)
                                  for x in keys)

    def ask(kind, prompt, current, round_no, call, record):
        nonlocal cursor, active, replayed_completed
        identity = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        active = {"index": cursor, "kind": kind, "record": dict(record),
                  "current": list(current), "question_sha256": identity}
        if cursor < replay_count:
            event = state["proposals"][cursor]
            recorded = event.get("question_sha256")
            if event.get("kind") != kind or (
                    recorded != identity
                    and recorded not in legacy_question_identities(kind, prompt)):
                # In this order (agreed by BB8 and Don on #519):
                # 1. an exact undo of a dated rewording matched -> replay
                #    (the condition above, BB8's `legacy_question_identities`);
                # 2. SAME QUESTION, NEW WORDING -> park: the recorded answer's
                #    identity (line or members, attempt, round, draft
                #    fingerprint or member texts) matches this question's, so
                #    only the prompt text moved, which is what an update that
                #    rewords the questions does and no undo restores. The
                #    accepted draft is the way forward;
                # 3. anything else is a replay that diverged (another draft,
                #    another line), and that stays a refusal by name.
                if _same_question_coordinates(event, kind, record):
                    raise _QuestionChanged(state)
                raise ProposerUnavailable(
                    "checkpoint replay question differs; no new writer request was made")
            cursor += 1
            replayed_completed += 1
            # A reply that came back unreadable was journalled with why
            # (below), so a resumed run makes of it what the first run did:
            # one attempt used and the next one asked. A record without the
            # mark is a writer that sent nothing back, as it always replayed.
            if event.get("answer") is None and isinstance(event.get("unread"), str):
                from quality.propose import UnreadReply
                return UnreadReply(event["unread"])
            return event.get("answer")
        count = 1 if kind == "propose" else len(record["members"])
        # Count actual record text/return-closure metadata, both answer copies,
        # and the largest possible accepted-draft growth before dispatch. Only
        # the prompt hash is stored here; defer's full prompts are counted above.
        reserve = (_journal_answer_reserve(count) + _journal_bytes(record)
                   + len(initial) * (JOURNAL_LINE_CHARS * 6 + 8))
        _journal_admit(state, reserve, lines=current, path=path)
        checkpoint(current, round_no, "proposing")
        try:
            dispatched.append(cursor)
            answer = call()
        except ProposerUnavailable as error:
            if getattr(error, "code", None) == "PROVIDER_PROPOSAL_TOO_LARGE":
                raise _JournalCapacity(state, current, path, error.code) from error
            raise
        # AN UNREAD REPLY IS NOT A DECLINE (bug hunt 2026-11-20, finding 25;
        # `quality.propose.UnreadReply`). It has no text to journal, so the
        # record keeps `answer: null` and says why beside it.
        unread = getattr(answer, "unread_reason", None)
        returned = answer
        if unread is not None:
            answer = None
        if isinstance(answer, tuple):
            answer = list(answer)
        texts = [answer] if kind == "propose" else answer
        # A LINE TOO WIDE TO RECORD COSTS ONE ATTEMPT, NOT THE RUN (bug hunt
        # 2026-11-20, finding 27). The question allows `LINE_CHARS` characters;
        # the journal's room is in bytes, so a line inside the limit whose
        # characters take several bytes each did not fit, and that ended the
        # run for good. A well-formed answer with such a line is an unread
        # reply: nothing of it is journalled but why, the writer is told, and
        # the next attempt is asked. An answer of the wrong shape keeps the
        # stop below.
        if (answer is not None and isinstance(texts, list) and len(texts) == count
                and all(isinstance(text, str) for text in texts)):
            numbers = ([record["line"]] if kind == "propose"
                       else list(record["members"]))
            wide = [_line_too_wide(n, text) for n, text in zip(numbers, texts)
                    if not _line_fits_journal(text)]
            if wide:
                from quality.propose import UnreadReply
                returned = UnreadReply("; ".join(wide))
                unread, answer = returned.unread_reason, None
        if answer is not None and (not isinstance(texts, list)
                or len(texts) != count
                or any(not _line_fits_journal(text) for text in texts)):
            raise _JournalCapacity(state, current, path,
                                   "PROVIDER_PROPOSAL_TOO_LARGE")
        state["proposals"].append({"kind": kind,
                                   "question_sha256": identity, "answer": answer,
                                   **({} if unread is None else
                                      {"unread": str(unread)})})
        cursor += 1
        if answer is not None:
            record["text" if kind == "propose" else "new"] = answer
            state["answered"][kind].append(record)
        # This write precedes verify: a returned paid proposal is never
        # forgotten merely because its verification was interrupted.
        state["status"] = "proposal_completed"
        emit()
        return returned if unread is not None else answer

    def draft_sha(current):
        # Same canonical line-array bytes as the connector's final draft hash.
        return hashlib.sha256(json.dumps(list(current), ensure_ascii=False,
            separators=(",", ":")).encode("utf-8")).hexdigest()

    def verified(kind, before, after, members, verdict, round_no):
        if (active is None or active["kind"] != kind
                or active["index"] != cursor - 1
                or active["current"] != before
                or type(verdict.get("accepted")) is not bool):
            raise ProposerUnavailable("verifier outcome has no matching completed proposal")
        event = state["proposals"][active["index"]]
        answer, record = event["answer"], active["record"]
        if record.get("round") is not None and record["round"] != round_no:
            raise ProposerUnavailable("verifier round differs from the completed proposal")
        members = list(members)
        if (answer is None or len(after) != len(before)
                or not members or len(set(members)) != len(members)
                or any(type(n) is not int or n < 1 or n > len(before) for n in members)):
            raise ProposerUnavailable("verifier outcome has invalid proposal coordinates")
        proposed = ([answer] * len(members) if kind == "propose" else answer)
        if (kind == "propose" and record["line"] not in members
                or kind == "propose_group" and members != record["members"]
                or [after[n - 1] for n in members] != proposed
                or any(after[i] != before[i] for i in range(len(before))
                       if i + 1 not in members)):
            raise ProposerUnavailable("verifier outcome differs from the returned proposal")
        entry = {"kind": kind, "proposal_index": active["index"],
                 "question_sha256": active["question_sha256"],
                 "round": round_no, "attempt": record.get("attempt"),
                 "members": members, "accepted": verdict["accepted"],
                 "applied": False, "reasons": list(verdict.get("reasons") or ()),
                 "before_draft_sha256": draft_sha(before),
                 "after_draft_sha256": draft_sha(after)}
        key = [state["journal_id"], config_key, state["input_fingerprint"], entry["proposal_index"],
               kind, entry["question_sha256"], round_no, entry["attempt"], members,
               answer, entry["after_draft_sha256"]]
        entry["outcome_id"] = hashlib.sha256(json.dumps(key, ensure_ascii=False,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        projection = dict(confirmed)
        projection[active["index"]] = entry
        trial = dict(state, verified_outcomes=[projection[i] for i in sorted(projection)])
        _journal_admit(trial, lines=state["accepted_lines"], path=path, prior=state)
        previous = dict(state)
        state.clear()
        state.update(trial)
        # Persist the decision before control returns to the loop. Only the
        # subsequent accepted checkpoint can attest that it was applied.
        try:
            emit()
        except BaseException:
            state.clear()
            state.update(previous)
            raise
        confirmed[active["index"]] = entry

    def wrapped_one(brief, current, attempt, reasons=None, whole=()):
        round_no = getattr(brief, "round_no", None)
        prompt = render_line(brief, current, whole=whole,
                             attempt=attempt, reasons=reasons)
        return ask("propose", prompt, current, round_no,
                   lambda: one(brief, current, attempt, reasons=reasons, whole=whole),
                   {"line": brief.line_no, "attempt": attempt, "round": round_no,
                    "draft": draft_fingerprint(current), "batch": None})

    def wrapped_two(brief):
        members, texts, words, round_no, attempt, question = _brief_key(brief)
        return ask("propose_group", render_group(brief), brief.lines, round_no,
                   lambda: two(brief),
                   {"members": list(members), "texts": list(texts),
                    "words": list(words), "round": round_no,
                    "attempt": attempt, "question_sha256": question})

    def pass_opened(flagged):
        # `PASS_FLAGGED_KEY`, emitted with the next checkpoint, which
        # precedes every new dispatch. A resume replays from round 1, so
        # behind the frontier the loaded checkpoint's value stays, as
        # `accepted_lines` does: an earlier round's set would otherwise be
        # emitted beside the frontier's lines.
        if cursor >= replay_count:
            state[PASS_FLAGGED_KEY] = list(flagged)

    wrapped_one.checkpoint = checkpoint
    wrapped_one.pass_opened = pass_opened
    wrapped_one.checkpoint_state = state
    wrapped_one.verified = lambda *args: verified("propose", *args)
    wrapped_two.verified = lambda *args: verified("propose_group", *args)
    def verification_record():
        import copy
        return {"verified_outcomes": copy.deepcopy(state["verified_outcomes"]),
                "resume_proof": resume_record(), "stale_answers": 0}
    wrapped_one.verification_record = verification_record
    return wrapped_one, wrapped_two if two is not None else None


def _resolve_proposer(spec, lines=None, checkpoint_key=None, *,
                      legacy_checkpoint_key=None, catalog_selection=None):
    """`--propose=`'s value -> (propose, propose_group, disclosure).

    `lines` is the input draft. `defer:` uses it to disclose a completed
    replay; `call:` uses it with `checkpoint_key` to validate its journal
    and preserve the exact accepted draft across interruption.

    `disclosure(done=False)` is printed TWICE — once before the loop, for
    the identity, and once after it with `done=True`, because `replay:` only
    knows how much of its record was actually consulted once the run is over
    and a proposer that answered nothing must say so under its own result
    rather than only in a count nobody re-reads. Every failure in this
    function is a printed refusal and exit 2, never a traceback and never a
    silent fall back to the stub.
    """
    if spec == "stub":
        def disclosure(done=False):
            return ("  PROPOSER: stub (the default) — quality/loop.py's "
                    "`default_propose`, a single-word splice that proves the "
                    "loop's control flow and does not write. Nothing outside "
                    "this process was reached. `--propose=replay:PATH` or "
                    "`--propose=call:MODULE:FACTORY` for text something else "
                    "actually wrote")
        return None, None, disclosure           # `revise_loop`'s own defaults

    if spec.startswith("replay:"):
        return _replay_proposer(spec.split(":", 1)[1], catalog_selection=catalog_selection)

    if spec.startswith("defer:"):
        return _defer_proposer(spec.split(":", 1)[1], lines=lines, catalog_selection=catalog_selection)

    if not spec.startswith("call:"):
        _refuse(f"--propose wants 'stub', 'replay:PATH', 'defer:PATH' or "
                f"'call:MODULE:FACTORY', got {spec!r}",
                detail=["a value this flag does not define is not coerced to the "
                 "nearest one and is not defaulted to `stub` (doctrine 1) — "
                 "the same shape `--fallback=bogus` already holds"])

    # `call:MODULE:FACTORY`. EVERY NAME HERE CAME OFF THE COMMAND LINE. This
    # file imports what it was told to import and nothing else; there is no
    # default module, no fallback module and no probe list for the caller's
    # half of the seam, because a guess at any of the three would be this
    # harness choosing a proposer on the writer's behalf.
    rest = spec[len("call:"):]
    if ":" not in rest or not rest.split(":", 1)[0].strip() \
            or not rest.split(":", 1)[1].strip():
        _refuse(f"--propose=call: — MODULE and FACTORY are both required, "
                f"got {rest!r}",
                detail=["spelling: --propose=call:MODULE:FACTORY, e.g. "
                 "`--propose=call:my_adapters.drafting:make_call`",
                 "MODULE is any importable module you supply; FACTORY is an "
                 "attribute on it (dotted paths are walked) that, called "
                 "with NO arguments, returns callable(prompt) -> str",
                 "nothing is assumed for an omitted half — an undeclared "
                 "coordinate refuses rather than being guessed at, the same "
                 "way `--subdivision` does (doctrine 1)"])
    mod_name, attr_path = rest.split(":", 1)
    mod_name, attr_path = mod_name.strip(), attr_path.strip()

    # THE CALLER'S HALF IS RESOLVED FIRST, and the order is a decision. Both
    # halves have to be there, so either could be checked first — but one of
    # them is a string the caller typed on this command line and the other is
    # a module they did not name, and a refusal about the thing they typed is
    # the one they can act on. Resolving `quality/propose.py` first would
    # answer `--propose=call:no_such_module:x` by complaining about a file
    # the caller never mentioned.
    import importlib
    try:
        mod = importlib.import_module(mod_name)
    except ImportError as e:
        _refuse(f"--propose=call:{mod_name}:{attr_path} — {mod_name!r} is "
                f"not importable ({e})",
                detail=["this harness imports exactly the module it is told to and "
                 "names none of its own — nothing is substituted for one it "
                 "cannot find",
                 "the module must be installed, on PYTHONPATH, or beside "
                 "lyric_harness.py"])
    obj, walked = mod, mod_name
    for part in attr_path.split("."):
        walked += "." + part
        if not hasattr(obj, part):
            _refuse(f"--propose=call:{mod_name}:{attr_path} — {mod_name!r} "
                    f"has no {walked[len(mod_name) + 1:]!r}",
                    detail=[f"resolved as far as {walked.rsplit('.', 1)[0]!r}",
                     "FACTORY is the attribute YOU declared, so it is not "
                     "searched for under another name"])
        obj = getattr(obj, part)
    if not callable(obj):
        want = PROPOSE_CONTRACT["MODULE:FACTORY (declared by "
                                "--propose=call:)"][0]
        _refuse(f"--propose=call:{mod_name}:{attr_path} — the declared "
                f"FACTORY is a {type(obj).__name__}, not callable",
                detail=[f"the contract is {want}"])
    try:
        call = obj()
    except TypeError as e:
        _refuse(f"--propose=call:{mod_name}:{attr_path} — the declared "
                f"FACTORY did not accept a no-argument call: {e}",
                detail=["FACTORY is called with NO arguments and must return the "
                 "callable(prompt) -> str, so anything it needs — an "
                 "endpoint, a credential, a model choice, a budget — is "
                 "closed over on YOUR side of this seam and named nowhere "
                 "in this repository"])
    if not callable(call):
        _refuse(f"--propose=call:{mod_name}:{attr_path} — FACTORY() returned "
                f"a {type(call).__name__}, not a callable",
                detail=["quality/propose.py's ModelProposer takes one `call`, and "
                 "calls it with a rendered prompt"])

    # THE CALLER'S HALF IS SATISFIED. Now this repo's own, and it is the
    # LAST thing checked for the reason given above.
    try:
        from quality import propose as PR
    except ImportError as e:
        _refuse(f"--propose=call:{mod_name}:{attr_path} — the declared "
                f"FACTORY resolved, and quality/propose.py is not importable "
                f"({e})",
                detail=["the prompt renderer is another cell's module and may not "
                 "have landed yet; `--propose=stub` and "
                 "`--propose=replay:PATH` do not need it",
                 "NOTHING was called on your side before this refusal — the "
                 "FACTORY was invoked, the callable it returned was not"])
    # PROBED, not assumed: `ModelProposer` is a sibling's to spell and an
    # `AttributeError` from three frames down is exactly the traceback this
    # flag's whole shape exists to replace.
    _pname, Proposer = _first_attr(PR, PROPOSE_CONTRACT["quality.propose"])
    if Proposer is None:
        _refuse("--propose=call: — quality/propose.py has no "
                f"{PROPOSE_CONTRACT['quality.propose'][0]}",
                detail=[f"probed for: "
                 f"{', '.join(PROPOSE_CONTRACT['quality.propose'])}"])
    try:
        proposer = Proposer(call)
    except TypeError as e:
        _refuse(f"--propose=call:{mod_name}:{attr_path} — ModelProposer(call) "
                f"did not accept it: {e}",
                detail=["quality/propose.py's ModelProposer takes one `call`"])
    one = getattr(proposer, "propose", None)
    two = getattr(proposer, "propose_group", None)
    if one is None:
        _refuse("--propose=call: — the ModelProposer has no `.propose`",
                detail=["quality/loop.py calls propose(brief, lines, attempt, "
                        "reasons=None, whole=()) and "
                        "propose_group(group_brief)"])

    def disclosure(done=False):
        return (f"  PROPOSER: call:{mod_name}:{attr_path} — DECLARED on the "
                f"command line and imported as named; this harness supplied "
                f"no module of its own. Wrapped in quality/propose.py's "
                f"{Proposer.__name__}. Whatever that call reaches, and what "
                f"it costs, is on the far side of this seam"
                + ("" if two is not None else
                   ". NO `.propose_group`: tier 2 (the backtrack) fell "
                   "back to quality/loop.py's own stub slot-swap, so any "
                   "backtracked line is a SPLICE and not proposed text"))
    one, two = _checkpoint_proposer(
        one, two, lines, checkpoint_key, spec,
        legacy_config_key=legacy_checkpoint_key, catalog_selection=catalog_selection)
    disclosure.record = one.verification_record
    return one, two, disclosure


def _grid_song(GR, bp):
    """A blueprint dict -> a `quality.grid.Song`. One loader, two verbs.

    IT USED TO BE A THIRD LOADER, WHICH IS WHAT THIS DOCSTRING'S OWN FIRST
    LINE SAID IT WAS NOT. Until 2026-08-14 this function re-derived the
    blueprint shape by hand alongside `grid.song_from_blueprint` and
    `fit.from_blueprint`, and got three coordinates wrong in the same
    direction, all toward the common-time cliche the harness exists to
    resist:

      * `meter` fell to 4/4 in silence. Worse, after the 2026-08-14 refusal
        landed in the other two readers it did NOT pass `declared=`, so the
        invented 4/4 inherited `Meter.declared = True` -- the coordinate
        added to DETECT the default ended up certifying it, and `stanza_lock`
        then charged the writer with a `METER_LOCKED` monotony that no
        blueprint had declared and the harness had invented.
      * `start_bar` fell to the literal 1 instead of the running cursor both
        siblings keep, so every section began at bar 1 and they all overlapped
        -- and `grid.py` attributes lines to sections by bar range, so a whole
        song collapsed onto its first section.
      * `beat`/`duration` fell to 1 and 4, and a `duration` of 4 is the same
        4/4 assumption smuggled in as a span; under a declared 7/8 it silently
        covers 4 of 7 pulses and fires `CROWDED` off a span nobody wrote.

    So this delegates now. `function` and `title` remain DECLARED coordinates
    read straight through: an absent `function` stays UNDECLARED and every
    function check refuses -- the harness must not read "chorus" out of a
    section's NAME. `GR.UnknownFunction` is deliberately not caught: a
    blueprint declaring "vibes" has a defect ("middle8" resolves since
    the 2026-08-18 aliases), and swallowing it would hand
    back a silently UNDECLARED section.

    The `hooks` half of the reader's pair is dropped here on purpose -- the
    `function` verb assembles its own hook list from the blueprint AND from
    `--hook=` flags, and taking this one too would double every hook.
    """
    song, _hooks = GR.song_from_blueprint(bp)
    return song


def _parse_melody_flag(raw):
    if raw is None:
        return None
    from quality.melody import validate_melody
    try:
        return validate_melody(json.loads(raw))
    except (ValueError, TypeError) as exc:
        _refuse(f"`melody` requires a valid phrase JSON object: {exc}")


def _parse_group_types_flag(raw):
    """`--group-types=JSON` -> the `group_types` list `quality/plan.py` takes.

    The website's per-link choice (`[{group, type}]`, `type` a registry
    index). This reads the JSON and nothing more: each entry is checked by
    `plan.group_types_to_relations`, the one definition, which refuses a
    non-integer, an index outside the registry or a group below 1 by name.
    `None` in, `None` out."""
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except ValueError as exc:
        _refuse(f"`group_types` requires a JSON list of {{group, type}}: "
                f"{exc}")
    if not isinstance(value, list):
        _refuse(f"`group_types` requires a JSON list of {{group, type}}; got "
                f"{type(value).__name__}")
    return value


def _parse_narrative_flag(raw):
    """`--narrative=`'s value -> what `make_plan(narrative=)` accepts.

    ONE definition for the two verbs that carry the flag — `plan`, where it
    was born (M-121), and `finish`, which re-derives the SAME plan from the
    same declarations and would silently derive a DIFFERENT one if this
    spelling lived only in `plan`'s branch (the lyric_grade contract:
    "every one that was declared there must be declared here, or a
    DIFFERENT plan is graded"). `None` in, `None` out — no flag leaves the
    planner drawing, exactly as before.
    """
    if raw is None:
        return None
    if raw.strip().lower() == "off":
        return "off"
    atoms, juncs = [], []
    for i, cell in enumerate(raw.split(",")):
        atom, _, junc = cell.strip().partition("/")
        atoms.append(atom.strip().upper())
        if i == 0:
            if junc:
                _refuse("the FIRST section takes no inbound "
                        "junction — nothing precedes it",
                        detail=["`narrative` reads ATOM,ATOM/JUNCTION,"
                                "... — the opening cell is a "
                                "bare atom"])
        else:
            if not junc:
                _refuse(f"cell {i + 1} ({cell.strip()!r}) "
                        "declares no inbound junction",
                        detail=["every section after the first "
                                "is ATOM/JUNCTION"])
            juncs.append(junc.strip().upper())
    return {"atoms": atoms, "junctions": juncs}


def _line_runs(lines):
    """-> the line numbers, sorted, as runs joined by ", ": a run of
    consecutive numbers is written as its first and last joined by "-"."""
    out, run = [], []
    for n in sorted(set(lines)):
        if run and n == run[-1] + 1:
            run.append(n)
            continue
        if run:
            out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
        run = [n]
    if run:
        out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
    return ", ".join(out)


def seed_redraw_summary(redraw):
    """-> `choices.seed_redraw` with each refused candidate's per-line
    findings folded by code: how many lines, which lines, and the first
    detail. Every other field is kept as it is."""
    out = dict(redraw)
    rows = []
    for cand in redraw.get("refused", []):
        cand = dict(cand)
        by = {}
        for f in cand.pop("findings", None) or []:
            row = by.setdefault(f["code"], {"count": 0, "lines": [],
                                            "first_detail": f["detail"]})
            row["count"] += 1
            row["lines"].append(f["line"])
        cand["findings_by_code"] = {
            code: dict(row, lines=_line_runs(row["lines"]))
            for code, row in sorted(by.items())}
        rows.append(cand)
    if "refused" in redraw:
        out["refused"] = rows
    return out


def _request_scoped_reader_scheme(fn):
    """Restore this process's reader scheme when one request's `main` ends.

    The warm worker (`mcp/worker.py`) serves lyrics requests through `main`
    and Library analyses through `AnalysisSession` directly, in one process.
    `main` sets the scheme for its own request (a declared `--reader-scheme`,
    or `v1` inherited from a pre-batch recorded run); without this the next
    Library analysis on that worker read under the previous request's scheme.
    """
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        saved = (_ACTIVE_READER_SCHEME, _READER_SCHEME_DECLARED)
        try:
            return fn(*a, **kw)
        finally:
            globals()["_ACTIVE_READER_SCHEME"], globals()["_READER_SCHEME_DECLARED"] = saved
    return wrapper


def _request_scoped_memos(fn):
    """Run one request under its song's own memos (quality/memo_scope.py).

    The connector names the song a lyric session call belongs to in
    `LYRIC_MEMO_SCOPE` (mcp/python_bridge.js). On the warm worker the
    process-wide memos would otherwise carry one song's pairs, scores and
    replay runs into the next song's run and its printed report; under a
    scope each song sees only what it stored itself, and the connector
    deletes that when the song finishes. No scope keeps the shared memos.
    """
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        from quality import memo_scope
        scope = os.environ.get("LYRIC_MEMO_SCOPE") or None
        memo_scope.enter(scope)
        try:
            return fn(*a, **kw)
        finally:
            memo_scope.leave()
    return wrapper


def _report_inspector(rv):
    # Hand the selected inspection to this report only. The same
    # Reviser owns the lexicon, declaration and floor throughout.
    selected = None

    def inspect_for_report(draft, mandate, *, profile, blueprint,
                           subdivision, assume):
        from pathlib import Path
        nonlocal selected
        previous, selected = selected, None
        data = None
        if isinstance(blueprint, (str, Path)):
            try:
                data = Path(blueprint).read_bytes()
            except OSError:
                return rv.inspect(draft, mandate, profile, blueprint,
                                  subdivision, assume)
        inputs = (draft, mandate, profile, blueprint, data, subdivision, assume,
                  rv.decl, rv.rdecl, rv.writing, rv.lex.pronunciations,
                  rv.lex.strip_parens, rv._pronunciation_origin)
        if previous is not None and previous[0] == inputs:
            return previous[1]
        snapshot = copy.deepcopy(inputs)
        result = rv.inspect(draft, mandate, profile, blueprint, subdivision, assume)
        selected = snapshot, result
        return result

    return inspect_for_report


@_request_scoped_memos
@_request_scoped_reader_scheme
def main():
    # One worker process serves many requests: a record emitted before this
    # request's lexicon is built must not carry the previous request's basis.
    global _LEXICON_IDENTITY, _ACTIVE_READER_SCHEME, _READER_SCHEME_DECLARED
    _LEXICON_IDENTITY = None
    _ACTIVE_READER_SCHEME = None
    _READER_SCHEME_DECLARED = False
    decl = Declaration()
    args = sys.argv[1:]
    # Normalize these declared value flags before individual verbs read or
    # remove them. A space spelling must never be consumed without its value
    # reaching the same reader as the equals spelling.
    value_flags = {"--blueprint", "--relation", "--placements", "--lang",
                   "--window", "--marks", "--caesura", *_CATALOG_FLAGS}
    normalized, index = [], 0
    while index < len(args):
        arg = args[index]
        if arg in value_flags:
            if index + 1 == len(args) or args[index + 1].startswith("--"):
                _refuse(f"{arg} requires a value")
            normalized.append(arg + "=" + args[index + 1])
            index += 2
        else:
            normalized.append(arg)
            index += 1
    args = normalized
    input_format = _flag_value(args, "--input-format") or "literal"
    if input_format not in ("literal", "source", "pasted"):
        _refuse("--input-format wants literal, source or pasted")
    args = _strip_flag(args, "--input-format")
    def read_input(path, with_indent=False):
        # The song verb learns its form from the filled blueprint, after
        # parsing command-line selectors. Read with the current selection.
        selected = (getattr(lex, "catalog_selection", None) or {}).get("id")
        printing = selected == "triadic-line"
        if selected == "prose-poem":
            lex.catalog_paragraph_starts = _printed_paragraph_starts(path, input_format)
        if printing:
            lex.catalog_printing = True
        return load_draft_lines(path, with_indent=with_indent, input_format=input_format,
                                preserve_indent=printing)

    # --fallback=high|low is a GLOBAL declared coordinate: `Lexicon()` is
    # built once here, before any verb dispatches, so it cannot live inside
    # one verb's own flag parsing the way --blueprint does for brief/verify/
    # revise. Consumed before `cmd` is read from `args`, so it works ahead of
    # EVERY verb and is never mistaken for the verb name itself.
    #
    # `eq_only` on purpose. --blueprint/--subdivision accept a following
    # space-separated token because each is read inside ONE verb's own
    # argument list, where the shape of what follows is already known.
    # --fallback sits ahead of an ARBITRARY verb's own arguments -- "
    # --fallback high FILE.txt" would have no way to tell "high" the
    # fallback value from "high" a file whoever ran the command happened to
    # name that. `=` removes the ambiguity instead of guessing past it.
    fallback = _flag_value(args, "--fallback", eq_only=True)
    if fallback is not None:
        if fallback not in ("high", "low"):
            # THE MODEL THE OTHER FLAGS NOW COPY. Text unchanged apart from
            # the `REFUSED --` prefix `_refuse` supplies: this flag has
            # validated and exited 2 since it was written, and what was wrong
            # was that it did so ALONE, in its own hand-rolled shape, while
            # `--profile`, `--isochronous` and `--schema=` beside it took an
            # undeclared value and changed a measurement in silence.
            _refuse(f"--fallback wants 'high' or 'low', got {fallback!r} "
                    f"(quality.g2p.Fallback.min_confidence's own vocabulary; "
                    f"doctrine 1 -- not free text, not coerced)")
        args = [a for a in args if not a.startswith("--fallback=")]

    # --voices is a GLOBAL, bare-presence flag (no value, like --isochronous)
    # sitting alongside --fallback for the same reason: `Lexicon()` is built
    # once here, before any verb dispatches. Declares that `(...)` (and
    # `*asterisk*`, never special) text in the lyric file that follows is
    # voice-attribution notation -- real sung words in a second voice or a
    # group, not a non-sung aside -- so `line_tokens`/`Lexicon.transcribe`
    # keep those words instead of erasing them. Omitted, nothing changes:
    # every verb reads `(...)` as a stage direction exactly as it always has.
    voices = _bare_flag_or_refuse(
        args, "--voices",
        "that `(...)`/`*...*` in the lyric file is VOICE-ATTRIBUTION notation "
        "(a second voice, a group) rather than a non-sung stage direction")
    if voices:
        args = [a for a in args if a != "--voices"]

    # --no-instance-evidence is a GLOBAL, bare-presence flag like --voices.
    # The whole-vocabulary instance report (quality/schema_instance_evidence,
    # `for_grade`) is recomputed at report time, over every registry schema.
    # On a 100-line grade it was 1,014 of 1,198 profiled seconds (2026-11-15),
    # and its only reader is the Lyrics page's inspection view, through a
    # review's check. A caller that will not read it says so here, and the
    # record then carries none, exactly as it carries none under reader scheme
    # v1. Omitted, nothing changes. Set on every call: the worker runs many
    # calls in one process.
    _REPORT["instance_evidence"] = not _bare_flag_or_refuse(
        args, "--no-instance-evidence",
        "that this run's record carries no schema instance report")
    if not _REPORT["instance_evidence"]:
        args = [a for a in args if a != "--no-instance-evidence"]

    # --lexicon-supplement=<id|none> is a GLOBAL reading coordinate, built
    # once, here, like --voices. It names a FROZEN version of the reviewed
    # supplement (data/lexicon_supplement_versions.json; quality/
    # lexicon_supplement.py names what the rows are and what they never
    # touch). `--lexicon-supplement-sha256=<hex>` is a saved run's record of
    # that version's bytes: when given, a file that is not those bytes
    # REFUSES, so a run is never re-read under a different supplement. The
    # bare flag is #522's spelling of v1. Omitted or `none`, `Lexicon` is
    # built exactly as before and no supplement file is opened.
    supplement = None
    supplement_sha = None
    for a in args:
        if a == "--lexicon-supplement" or a.startswith("--lexicon-supplement="):
            if supplement is not None:
                _refuse("declare one --lexicon-supplement")
            supplement = True if a == "--lexicon-supplement" else a.split("=", 1)[1]
        elif a.startswith("--lexicon-supplement-sha256"):
            if supplement_sha is not None or not a.startswith("--lexicon-supplement-sha256="):
                _refuse("declare one --lexicon-supplement-sha256=<64 hex>")
            supplement_sha = a.split("=", 1)[1]
    args = [a for a in args if not (a == "--lexicon-supplement"
                                    or a.startswith("--lexicon-supplement="))
            and not a.startswith("--lexicon-supplement-sha256")]

    # --reader-scheme=v1|v2 is a GLOBAL reading coordinate beside the
    # supplement (`READER_SCHEMES`): how every English surface cuts a line
    # into words. Omitted, a resumed deferred run keeps the scheme it
    # recorded -- `v1` when it predates the field -- and new work reads
    # `READER_SCHEME`; an explicit value that is not one of the two refuses.
    declared_scheme = [a for a in args if a == "--reader-scheme"
                       or a.startswith("--reader-scheme=")]
    if len(declared_scheme) > 1 or "--reader-scheme" in declared_scheme:
        _refuse("declare one --reader-scheme=v1|v2")
    if declared_scheme:
        reader_scheme = declared_scheme[0].split("=", 1)[1]
        if reader_scheme not in READER_SCHEMES:
            _refuse(f"--reader-scheme wants {' or '.join(READER_SCHEMES)}, got "
                    f"{reader_scheme!r} (not free text, not coerced)")
        args = [a for a in args if not a.startswith("--reader-scheme=")]
    else:
        reader_scheme = _recorded_reader_scheme(args) or READER_SCHEME
    _ACTIVE_READER_SCHEME = reader_scheme
    _READER_SCHEME_DECLARED = bool(declared_scheme)

    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        print(USAGE)
        return
    if "--pronunciations" in args or sum(a.startswith("--pronunciations=") for a in args) > 1:
        _refuse("use one --pronunciations=<JSON> declaration")
    pronunciation_json = _flag_value(args, "--pronunciations", eq_only=True)
    args = [a for a in args if not a.startswith("--pronunciations=")]
    try:
        choices = json.loads(pronunciation_json) if pronunciation_json is not None else []
        if supplement in (None, False, "none"):
            if supplement_sha is not None:
                _refuse("LEXICON_SUPPLEMENT_UNAVAILABLE: --lexicon-supplement-sha256 "
                        "names a supplement's bytes, and no supplement version is "
                        "declared; declare the version it belongs to")
            lex = Lexicon(fallback=fallback, strip_parens=not voices, pronunciations=None,
                          reader_scheme=reader_scheme)
            _LEXICON_IDENTITY = {"supplement_id": None, "sha256": None}
        else:
            from quality import lexicon_supplement as _LS
            try:
                lex = _LS.SupplementedLexicon(fallback=fallback, strip_parens=not voices,
                                              pronunciations=None,
                                              version=_LS.canonical_version(supplement),
                                              expected_sha256=supplement_sha,
                                              reader_scheme=reader_scheme)
            except (_LS.SupplementUnavailable, OSError) as e:
                _refuse(str(e))
            _LEXICON_IDENTITY = _LS.lexicon_identity(lex)
        from quality.pronunciation import validate_choices
        lex._numbering_guard = True
        lex._numbering_notices = []
        lex.pronunciations = validate_choices(choices, lex)
        for notice in lex._numbering_notices:
            print(notice)
    except (ValueError, TypeError) as e:
        _refuse(f"invalid pronunciation declaration: {e}")

    from quality.pronunciation import reading_options, NUMBERINGS
    if '--numbering' in args or sum(a.startswith('--numbering=') for a in args) > 1:
        _refuse('use one --numbering=v1|v1+voices|v2|v2+voices')
    numbering = _flag_value(args, '--numbering', eq_only=True)
    if numbering is not None and numbering not in NUMBERINGS:
        _refuse('numbering must be v1, v1+voices, v2 or v2+voices')
    args = [a for a in args if not a.startswith('--numbering=')]
    if not args:
        _refuse("a pronunciation declaration requires a command")
    readings_flag = "--catalog-function-readings"
    readings_args = [a for a in args if a == readings_flag or a.startswith(readings_flag + "=")]
    if readings_args:
        if len(readings_args) != 1 or "=" not in readings_args[0]:
            _refuse("supply a single catalog function readings declaration as JSON")
        try:
            readings = json.loads(readings_args[0].split("=", 1)[1])
            keys = {"section", "role", "draft_sha256", "judgment", "source", "reason"}
            if (not isinstance(readings, list) or not 1 <= len(readings) <= 64
                    or any(not isinstance(r, dict) or set(r) != keys
                           or type(r["section"]) is not int or not 1 <= r["section"] <= 64
                           or not all(isinstance(r[k], str) and r[k].strip() for k in keys - {"section"})
                           or not re.fullmatch(r"[0-9a-f]{64}", r["draft_sha256"])
                           or r["judgment"] not in ("affirmed", "rejected")
                           or len(r["source"]) > 128 or len(r["reason"]) > 512 for r in readings)
                    or len({r["section"] for r in readings}) != len(readings)):
                raise ValueError("expected unique sections with a role, draft_sha256, judgment, source and reason")
        except (ValueError, RecursionError) as exc:
            _refuse(f"invalid catalog function readings: {exc}")
        lex.catalog_function_readings = readings
        args = [a for a in args if a not in readings_args]
        if not args or args[0] not in ("song", "finish", "revise", "tryline"):
            _refuse("catalog function readings apply to grading and revision")
    args, catalog_form = _catalog_creation(args, lex)
    cmd = args[0]
    if pronunciation_json is not None and cmd not in {"song", "finish", "brief", "revise", "verify", "recover", "normalize-numbering"}:
        _refuse("--pronunciations is supported on song, finish, brief, revise, verify and recover")
    if numbering is not None and cmd not in {'brief', 'verify', 'revise', 'song', 'finish', 'tryline', 'normalize-numbering'}:
        _refuse('--numbering applies to groups and returns on song, finish, brief, revise and verify')
    numbered_mandate = {}

    def _numbering_kw():
        out = {}
        if lex._numbering_notices:
            out['numbering_notices'] = list(dict.fromkeys(lex._numbering_notices))
        if numbered_mandate:
            from quality.pronunciation import numbering_of
            out['numbered_mandate'] = dict(numbered_mandate, numbering=numbering_of(lex))
        return out

    if cmd == 'normalize-numbering':
        # Private worker comparison only. Never save these canonical rows over
        # caller declarations or feed these argv into a legacy replay key.
        from quality.pronunciation import numbered_groups, numbering_of
        tail = args[1:]
        flags = [a for a in tail if a.startswith('--')]
        paths = [a for a in tail if not a.startswith('--')]
        if len(paths) != 1 or any(not a.startswith(('--groups=', '--returns=')) for a in flags):
            _refuse('normalize-numbering requires one draft and optional groups/returns')
        lines = read_input(paths[0])
        canonical = {'pronunciations': [dict(row, numbering=numbering_of(lex))
                                        for row in lex.pronunciations],
                     'numbering': numbering_of(lex)}
        for field in ('groups', 'returns'):
            values = [a.split('=', 1)[1] for a in flags if a.startswith(f'--{field}=')]
            if len(values) > 1:
                _refuse(f'normalize-numbering accepts one {field} declaration')
            groups = [[m.strip() for m in g.split(',') if m.strip()]
                      for g in (values[0] if values else '').split(';') if g.strip()]
            try:
                # A short place is kept in a group and refused in a return,
                # as the grade does (`numbered_groups`).
                groups = numbered_groups(groups, lines, lex, numbering,
                                         returns=field == 'returns')
            except ValueError as e:
                _refuse(f'{field}: {e}')
            canonical[field] = ';'.join(','.join(g) for g in groups)
        _lyric_result(status='normalized', exit=0, canonical_declarations=canonical)
        return

    elif cmd == "declaration":
        print(decl.show())
        if hasattr(lex, "declaration_line"):
            print(lex.declaration_line())

    elif cmd == "score":
        rest = " ".join(args[1:])
        w1, w2 = _two_sides_or_refuse(rest, "score", "score A -- B")
        _, _, oov1 = lex.transcribe(w1)
        _, _, oov2 = lex.transcribe(w2)
        ancs1, _, _ = line_anchors(lex, w1)
        ancs2, _, _ = line_anchors(lex, w2)
        s = best_score(ancs1, ancs2, decl, w1, w2)
        if oov1 or oov2:
            print(f"  WARNING out-of-vocabulary: {oov1 + oov2}")
        print(_fmt_score(w1, w2, s))

    elif cmd == "candidates":
        word = args[1]
        n = (_number_or_refuse(args[2], int, "candidates N",
                              "candidates W [n] [--modal]")
             if len(args) > 2 else 20)
        eng = CandidateEngine(lex, decl)
        res = eng.candidates(word, n)
        # A query the declared dialect cannot READ is a REFUSAL, named and
        # exited 2 -- never a traceback, and never an empty field printed as
        # though the search had run and found nothing (doctrine 79: the
        # refusal is charged to CMUdict, not to the word; doctrine 28: a
        # caller in a pipeline has to be able to tell "cannot tell" from
        # "none"). This verb raised `KeyError: 'anchor_syllables'` on every
        # OOV query for as long as it has shipped -- including on
        # `hypotenuse`, the canary this repo's own known gap 1 names.
        if res.get("error"):
            print(f"  REFUSED — '{word}': {res['error']}. Its end word is "
                  f"not readable in the declared dialect "
                  f"(out-of-vocabulary: {res['oov'] or 'none'}), so there is "
                  f"no anchor to search a candidate field against. Nothing "
                  f"here says the word has no rhymes. `--fallback=high|low`, "
                  f"ahead of the verb, reaches quality/g2p.py's derivation "
                  f"layers; known gap 1 says what that does and does not "
                  f"close.")
            sys.exit(2)
        print(f"candidates for '{word}' "
              f"(anchor {res['anchor_syllables']} syllable(s)); each is "
              f"listed with EVERY coarse relation it stands in with the "
              f"query at that relation's cut:")
        for c in res["candidates"]:
            fl = f"   [{', '.join(c['flags'])}]" if c["flags"] else ""
            print(f"  {c['score']:.3f}  {c['word']}  "
                  f"{relation_label(c['relations'])}{fl}")
        # WHICH ORDERING THIS IS, AND THE OTHER ONE — FIXED 2026-08-15.
        # THE DEFECT: this verb ranks by RHYME SCORE and the loop's modal
        # exclusion ~~ranks by FREQUENCY~~ ranks by the song-corpus
        # conditional (tier 1 bans the same-spelled class without limit;
        # tier 2 bans at most `modal_exclusion` partners, ranked by that
        # conditional and evidence-gated since 2026-09-25, `MISSING.md`
        # M-310; struck 2026-09-25), and neither said so. They are two
        # answers to one question — "is this rhyme too predictable" — and the
        # one a writer can reach from the command line is NOT the one the
        # grader enforces. MEASURED on 'lines': this verb's top 7 is
        # signs/mines/designs/shines/headlines/airlines/whines and the loop
        # forbade shines/signs/designs/vines/declines/pines/sign — THREE in
        # common. A writer pre-screening a rhyme here was screening against
        # the wrong list and had nothing to tell them (doctrine 1: one
        # question, one reading, and where there are two they are declared).
        # `modal_field` is the LOOP'S OWN method, called here rather than
        # reimplemented, so the two cannot drift.
        # "ranked by FREQUENCY" was false from 2026-08-11 (the conditional)
        # and the set's SIZE stopped being fixed on 2026-09-24 (the
        # evidence gate, `MISSING.md` M-310); the printed sentence says both.
        print(f"\n  ORDERED BY RHYME SCORE, high to low. This is NOT the "
              f"order doctrine 9 forbids on: `--modal` prints the loop's own "
              f"set, which is ~~ranked by FREQUENCY~~ ranked by how often the "
              f"song corpus realised each word as this one's rhyme partner, "
              f"and holds only words that count has seen (evidence-gated "
              f"2026-09-24), over the words the GRADER would accept; the two "
              f"lists differ.")
        # A BARE FLAG, AND `--modal=yes` WAS SILENTLY NOT IT — 2026-08-15.
        # `"--modal" in args` is an exact membership test, so the `=`
        # spelling every sibling flag on this file accepts fell through and
        # the run came back BYTE-IDENTICAL to passing no flag at all: the
        # caller who asked for the ~~FREQUENCY-ranked~~ modal forbidden set
        # (conditional-ranked; struck 2026-09-25, M-310) was handed
        # the RHYME-SCORE list, which is the exact substitution §22 exists to
        # stop. It takes no value, so a value is refused rather than guessed.
        _modal_eq = [a for a in args if a.startswith("--modal=")]
        if _modal_eq:
            _refuse(f"--modal takes no value; got {_modal_eq[0]!r}",
                    detail=["usage: candidates W [n] --modal",
                            "bare `--modal` prints the loop's own "
                            "~~FREQUENCY-ranked~~ evidence-ranked forbidden "
                            "set; without it the "
                            "list is ranked by RHYME SCORE, and the two "
                            "differ (doctrine 9)."])
        if "--modal" in args:
            from quality.revise import (Reviser as _Rv,
                                        ReviseDeclaration as _RD)
            offered, forbidden = _Rv(lex=lex, decl=decl).modal_field(word)
            # THE CLAIM IS SCOPED NOW — 2026-08-16. It read "what `verify()`
            # rejects a revision for taking" flat, and that is true only for
            # a line in ONE mandated group. `brief()` enforces off
            # `joint_field(calls, ...)` — a head over the INTERSECTION of
            # every call's field, ranked on the summed conditional — so for a
            # PIVOT the two are different POPULATIONS, not just different
            # orders, and this verb takes one word and cannot express a pivot
            # at all. It was also wrong a second way until the same day: the
            # list `brief()` printed carried the INCUMBENT as well, so the
            # two sets were not the same KIND of object. The split fixed that
            # half; this states the half that remains.
            print(f"\n  FORBIDDEN (modal — doctrine 9), what `verify()` "
                  f"rejects a revision for MOVING TO on a line in ONE "
                  f"mandated group, modal_exclusion="
                  f"{_RD().modal_exclusion}:")
            print(f"    {', '.join(forbidden) or '(none)'}")
            print(f"  A PIVOT is a different question: a line in k groups is "
                  f"enforced against the head of the INTERSECTION of its k "
                  f"fields, which this one-word verb cannot state.")
            print(f"  OFFERED after the exclusion ({len(offered)}):")
            print(f"    {', '.join(offered[:24]) or '(none)'}")

    elif cmd == "meter":
        template = args[1]
        # `--strict` (#677 b2): ALSO compare every position, weak ones
        # included, with `quality/meter_strict.py`. `--strict=initial_inversion`
        # declares the one supported variation. The strong-only report and
        # its exit code are unchanged; the strict verdict is added beneath.
        strict_flags = [a for a in args[2:]
                        if a == "--strict" or a.startswith("--strict=")]
        lines = [a for a in args[2:] if a not in strict_flags]
        strict_policy = None
        if len(strict_flags) > 1:
            _refuse("meter takes --strict at most once")
        if strict_flags and "=" in strict_flags[0]:
            strict_policy = strict_flags[0].split("=", 1)[1]
            if strict_policy != "initial_inversion":
                _refuse(f"meter --strict has no policy {strict_policy!r}. It "
                        f"takes: --strict, --strict=initial_inversion")
        # ZERO LINES ITERATED ZERO TIMES AND THE VERB FELL OFF THE END —
        # exit 0, stdout empty, stderr empty, which a caller in a pipeline
        # reads as "meter checked, nothing wrong" (doctrine 20). A verb whose
        # entire output is per-line has nothing to say about no lines, and
        # saying nothing is the one answer it must not give.
        # AND AN UNRECOGNISED FLAG WAS SCORED AS A LINE OF VERSE. `meter`
        # declares no flags at all, so every `--token` in the line list is a
        # mistake, and it was measured as one syllable of sung text.
        _no_unknown_flags_or_refuse(lines, ("--strict",
                                            "--strict=initial_inversion"),
                                    "meter")
        if not lines:
            _refuse("meter was given a TEMPLATE and no lines to check it "
                    "against",
                    detail=["usage: meter TEMPLATE L...",
                            "every line of this verb's output is per-line, "
                            "so an empty draft produces an empty report that "
                            "is indistinguishable from a clean one."])
        if strict_flags:
            from quality import meter_strict as MS
        for e in check_meter(lex, lines, template):
            for row in meter_report_lines(e):
                print(row)
            if strict_flags:
                for row in MS.report_lines(
                        MS.from_entry(e, template, policy=strict_policy)):
                    print(row)
        print(meter_basis_line())
        if strict_flags:
            print("  strict basis: " + MS.BASIS)
            print("  strict source: " + MS.B1_SOURCE)

    elif cmd == "internal":
        picked, nA, _ = internal_matches(lex, " ".join(args[1:]), decl)
        for p in picked:
            print(f"  {p['a']} ~ {p['b']}  {p['score']}  "
                  f"{relation_label(set(p['relations']))}")
        if not picked:
            print("  no internal matches")

    elif cmd == "weight":
        pat, matra, oov = line_weights(lex, " ".join(args[1:]))
        print(f"  {pat}  ({len(pat)} syllables, {matra} matras)"
              + (f"  OOV {oov}" if oov else ""))

    elif cmd == "density":
        rest = args[1:]
        raw = _flag_value(rest, "--window", eq_only=True)
        rest = _strip_flag(rest, "--window")
        bad_flag = [a for a in rest if a.startswith("--")]
        if bad_flag:
            _refuse(f"density does not take {bad_flag[0]!r}",
                    detail=["usage: density FILE [--window=N]"])
        window = 1 if raw is None else _number_or_refuse(
            raw, int, "--window", "density FILE [--window=N]",
            "the LINE DISTANCE cross-line matches are asked at: 1 is each "
            "line against its next (the default), 0 is within lines only")
        if window < 0:
            _refuse("--window must be a non-negative line distance",
                    detail=["usage: density FILE [--window=N]"])
        lines = read_input(rest[0])
        res = rhyme_density(lex, lines, decl, window=window)
        # THE WINDOW IS PRINTED ON EVERY RUN (E-3): a density read at line
        # distance 1 and one read song-wide are different numbers under one
        # name, and this line is what keeps them from being quoted as one.
        print(f"  window: {res['window']} line(s) — cross-line matches asked "
              f"at distance 1..{res['window']}; the `internal rhyme` schema "
              f"(relations) asks song-wide")
        for i, d in enumerate(res["per_line"]):
            print(f"  L{i+1}: {d}")
        print(f"  overall density: {res['overall']} (union over every "
              f"relation a match stands in)")
        for r, d in res["by_relation"].items():
            print(f"    {r}: {d}")
        for u in res["unreadable"]:
            print(f"  UNREADABLE L{u['line']}: {u['words']} "
                  f"(not in the numerator or the denominator)")

    elif cmd == "cynghanedd":
        # SAME DEFECT AS `scheme --profile`, FOUND WHILE FIXING IT: `--lang=`
        # was read in FIRST POSITION ONLY, so `cynghanedd "the cattle waded"
        # --lang=eng` was scored under the DEFAULT Welsh phonology AND had
        # the literal token `--lang=eng` joined into the line it scored.
        # Doctrine 45 -- every result declares which phonology produced it --
        # held in the printed header and not in the parse.
        rest = args[1:]
        language = _flag_value(rest, "--lang", eq_only=True) or "cym"
        _value_in_vocabulary_or_refuse(
            "--lang", language, ("cym", "eng"),
            "cynghanedd is a WELSH form: 'cym' is the language of the form "
            "and 'eng' is a labelled English imitation (doctrine 45). "
            "Another language's phonology is refused, not substituted.")
        rest = _strip_flag(rest, "--lang")
        # THE TWO COORDINATES THE VERB COULD NEVER SPELL (M-151, 2026-08-28).
        # `check_cynghanedd` has implemented both caesura readings since
        # 2026-08-15 and M-7 made the MARK SET declarable — and this arm
        # passed only `language=`, so every CLI run was marked-mode by a
        # default the caller could not see, and `positions_tried` (the k
        # doctrine 19/56's correction needs) reached the command line
        # through nothing. Both are the `--lang` pattern: eq_only, refused
        # by vocabulary, cym-only for the mark set.
        caesura = _flag_value(rest, "--caesura", eq_only=True) or "marked"
        _value_in_vocabulary_or_refuse(
            "--caesura", caesura, ("marked", "search"),
            "'marked' refuses a line whose caesura is not printed; 'search' "
            "tries every word boundary and reports how many (k), because a "
            "searched rate is not comparable with an unsearched one "
            "(doctrine 19/56). Which was wanted is the caller's to name.")
        marks_raw = _flag_value(rest, "--marks", eq_only=True)
        rest = _strip_flag(_strip_flag(rest, "--caesura"), "--marks")
        marks = None
        if marks_raw is not None:
            marks = tuple(m for m in marks_raw.split(",") if m)
            if not marks:
                _refuse("--marks= declared an EMPTY mark set. Declare the "
                        "edition's own marks (--marks=--  for a dash-printed "
                        "edition; the default is / and |), or omit the flag.")
        if language == "eng" and (marks is not None or caesura != "marked"):
            _refuse(f"--lang=eng with "
                    f"{'--marks' if marks is not None else '--caesura'}: the "
                    f"English imitation splits on commas — it has no caesura "
                    f"mark set and no placement search, so the coordinate "
                    f"would be consumed and ignored, which is the silent "
                    f"drop this CLI refuses by name everywhere else "
                    f"(doctrine 20). The coordinates belong to --lang=cym.")
        res = check_cynghanedd(lex, " ".join(rest), decl, language=language,
                               caesura=caesura, marks=marks)
        print(f"  phonology: {res['language']} — {res['phonology']}")
        if res["language"] == "cym":
            # the declared reading, and the k the correction needs — the
            # coordinate this verb existed to report and never printed.
            print(f"  caesura: {res['caesura']} — {res['positions_tried']} "
                  f"position(s) tried; marks: "
                  f"{' '.join(res['marks'])}")
        if not res["found"]:
            print(f"  no cynghanedd detected"
                  + (f": {res['why_not']}" if res["why_not"] else ""))
        for kind, why in res["found"]:
            print(f"  {kind.upper()}: {why}")

    elif cmd == "qafiya":
        # THE LAST READER THAT SCORED APPARATUS AS SUNG TEXT. It was
        # `open(args[1]).read().splitlines()` filtered for blanks only -- no
        # `is_apparatus_line`, no `encoding="utf-8"` -- while every sibling
        # verb (density, graph, chains, partition, refrain, brief, verify,
        # revise) went through `load_lyric_lines` and `relations`/`song`
        # spell the apparatus test inline. So this one verb scored
        # `#` provenance headers and `--- TITLE:` markers as sung text: over
        # `corpus/song/eng_*.txt` it admitted 36,948 lines of the 189,261 it
        # read that `load_lyric_lines` drops (19.5%). That is not cosmetic,
        # it moves the ANSWER -- on `corpus/song/eng_hymn_newton.txt` the
        # established rawi flips, and one run charged "ita (rhyme word
        # repeats line 2)" against a fragment of an md5 checksum.
        #
        # The file-vs-lines guard is `partition`'s, for `partition`'s reason:
        # the documented usage is `qafiya FILE|L...`, so a two-token
        # invocation whose second token is a LINE must not be opened as a
        # path. `os.path.exists` decides, exactly as it does there -- and
        # BOTH verbs spelled that decision themselves until 2026-08-15, which
        # is how they came to share a defect neither could see: the
        # else-branch read a MISTYPED PATH as a lyric line. `_lyric_source`
        # is the one definition now; the normalization below stays here.
        src = args[1:]
        lines = _lyric_source(src, "qafiya", input_format)
        if lines is None:
            lines = [l.strip() for l in src if l.strip()]
        res = check_qafiya(lex, lines, decl)
        print(f"  established profile: {res['profile']}   "
              f"(from {res['lines_judged']} judged line(s); "
              f"{res['lines_refused']} refused)")
        # A tie is DISCLOSED, not resolved behind the reader's back: "this
        # text does not establish a single rawi" is a real answer about the
        # text, and it is the answer for 12 of the 143 English corpus files.
        # The audit below is scored against one arbitrary candidate, so
        # saying which -- and what it was tied with -- is the difference
        # between a reproducible report and a reproducible-looking one.
        for key, t in sorted(res["profile_tied"].items()):
            cands = ", ".join(repr(c) for c in t["candidates"])
            print(f"  TIED: the text does not establish {key} -- "
                  f"{cands} each occur {t['count']} time(s). Scoring the "
                  f"audit below against {t['candidates'][0]!r}, the first "
                  f"in sort order, so the run reproduces; another candidate "
                  f"would score it differently.")
        for n, ew, defects in res["audit"]:
            print(f"  L{n} ({ew}): "
                  + ("; ".join(defects) if defects else "sound"))

    elif cmd == "graph":
        lines = read_input(args[1])
        th = (_number_or_refuse(args[2], float, "graph THETA",
                                "graph FILE [theta]")
              if len(args) > 2 else None)
        g = rhyme_graph(lex, lines, decl, theta=th)
        print(f"nodes {len(g['endwords'])}  edges {len(g['edges'])}  "
              f"pairs judged {g['pairs_judged']}/{g['pairs_total']}"
              + (f"  REFUSED {g['pairs_refused']}"
                 if g["pairs_refused"] else ""))
        for u in g["unreadable_nodes"]:
            print(f"  UNREADABLE L{u['line']} ({u['endword']}): "
                  f"{u['reason']}")
        print("  an edge is a pair standing in ANY admittable relation at "
              "its cut (or REPEAT); each edge lists EVERY relation it "
              "stands in")
        for k, (i, j, sc, rel) in enumerate(g["edges"]):
            print(f"  L{i+1}({g['endwords'][i]}) -- L{j+1}"
                  f"({g['endwords'][j]})  {sc}  {rel}")
            note = g["edge_spans"][k]["note"]
            if note:
                print(f"        {note}")
        print("maximal cliques (tolerance classes):")
        for cl in g["cliques"]:
            print("  {" + ", ".join(f"L{v+1} {g['endwords'][v]}"
                                    for v in cl) + "}")
        if g["overlapping_nodes"]:
            print("OVERLAPPING nodes (no letter-scheme representation):")
            for v, cs in g["overlapping_nodes"].items():
                print(f"  L{v+1} ({g['endwords'][v]}) in cliques {cs}")
        else:
            print("disjoint cliques: letter-representable")

    elif cmd == "prasa":
        pos = _number_or_refuse(args[1], int, "prasa K",
                                "prasa K L...")
        res = check_prasa(lex, args[2:], pos)
        for r in res["lines"]:
            print(f"  syllable-{pos} consonant "
                  f"{r['consonant'] or '-'}: {r['line']}")
        print(f"  prasa at position {pos}: "
              f"{'SATISFIED' if res['satisfied'] else 'BROKEN'} "
              f"(target {res['target']})")

    elif cmd == "chains":
        lines = read_input(args[1])
        th = (_number_or_refuse(args[2], float, "chains THETA",
                                "chains FILE [theta]")
              if len(args) > 2 else None)
        print("  a chain links lines whose end words stand in ANY "
              "admittable relation (or REPEAT), not only RHYME")
        for ch in infer_chains(lex, lines, decl, theta_chain=th):
            single = ch["length"] == 1
            tag = ("free " if single else
                   "EPIPH" if ch.get("figure") == "epiphora" else "chain")
            fill = (f"   fillers {['L%d %s' % f for f in ch['fillers']]}"
                    if ch["fillers"] else "")
            print(f"  {tag} L{ch['lines'][0]}-L{ch['lines'][-1]} "
                  f"({ch['length']}): {' / '.join(ch['endwords'])}"
                  + (f"   coherence {ch['mean_coherence']}"
                     f" drift-floor {ch['max_drift']}" if not single else "")
                  + fill
                  + (f"   OOV {ch['oov']}" if ch["oov"] else ""))
            for m in ch.get("mosaic_pairs", []):
                print(f"    L{m['lines'][0]}-L{m['lines'][1]} {m['note']}")
            for u in ch["unreadable"]:
                print(f"    UNREADABLE L{u['line']} ({u['endword']}, "
                      f"{u['role']}): {u['reason']}")

    elif cmd == "scheme":
        # `--profile` IS THE COMPARATOR. It rebinds the channel weights every
        # number below is computed under, so it is a declared coordinate in
        # exactly doctrine 1's sense -- and it was read by `rest[0] ==
        # "--profile"` with no membership test and consumed by a slice, which
        # got three separate things wrong at once:
        #
        #   * AN UNKNOWN NAME WAS THE DEFAULT. `PROFILES.get(profile)` three
        #     frames down returned `None` for `bogus` and `None` for `full`
        #     alike, so `scheme ABAB --profile bogus dawn again silt rebuilt`
        #     was BYTE-IDENTICAL to the same command with no flag (md5
        #     c41b1dcd..., both), exit 0, while `--profile assonance` on
        #     those four words moves the violation count 2 -> 1. The library
        #     half is closed at `channel_profile`; this is the parse site,
        #     where a user can still be told.
        #   * `--profile=assonance` -- the spelling every sibling flag
        #     accepts -- was not the flag. It fell into the LINE LIST and
        #     died on `check_scheme`'s length assertion, traceback, exit 1.
        #   * so did a trailing `--profile assonance` after the lines.
        #
        # `_flag_value`/`_strip_flag` take both spellings in any position;
        # the membership test is `_value_in_vocabulary_or_refuse`, the shape
        # `--fallback` has had since it was written.
        scheme = args[1]
        rest = args[2:]
        profile = _flag_value(rest, "--profile")
        if profile is not None:
            _value_in_vocabulary_or_refuse(
                "--profile", profile, PROFILES,
                "The profile rebinds the CHANNEL WEIGHTS every score below "
                "is computed under, so an unrecognised name cannot fall "
                "through to the default ones -- that is a silent comparator "
                "substitution (doctrine 1).")
            rest = _strip_flag(rest, "--profile")
        lines = rest
        # AN AssertionError AT EXIT 1 WHERE `brief` AND `song` REFUSE THE
        # IDENTICAL MISMATCH AT 2 — 2026-08-15. `check_scheme`'s own
        # `assert len(scheme) == len(lines)` is a library CONTRACT and stays
        # exactly where it is; what was missing is the verb reading its own
        # arguments before handing them over. It bites twice, and the second
        # is the quiet one: any unrecognised flag on this verb is counted as
        # a FIFTH LINE, so `scheme AABB a b c d --nope` failed on arity and
        # blamed the scheme.
        _no_unknown_flags_or_refuse(lines, ("--profile assonance|rawi",),
                                    "scheme")
        if len(scheme) != len(lines):
            _refuse(f"scheme — the scheme {scheme!r} is {len(scheme)} "
                    f"character(s) and the draft is {len(lines)} line(s)",
                    detail=["usage: scheme LETTERS [--profile P] L...",
                            "one letter per line, in order. A stray token "
                            "counts as a line, so an unrecognised flag "
                            "reaches this check as an extra one."])
        res = check_scheme(lex, lines, scheme, decl, profile=profile)
        # THE COMPARATOR, NAMED, ON EVERY RUN -- declared or not. Nothing in
        # this report said which profile produced it, so a run under
        # non-default channel weights and a run under the default ones were
        # two identically-shaped reports whose numbers disagreed, with the
        # deciding coordinate visible only in the shell history. Doctrine 1
        # broken in the RENDERING (doctrine 91): the declaration was read
        # correctly and then not stated. House style is `fit`'s `subdivision:
        # ... DECLARED` and `function`'s `rhyme key: ...` lines.
        print(f"  profile: "
              + (f"{profile} — channel weights DECLARED at the command "
                 f"line, not the Declaration's"
                 if profile is not None and PROFILES[profile] else
                 f"{profile} — the Declaration's own channel weights, "
                 f"DECLARED at the command line" if profile is not None else
                 "NONE DECLARED — the Declaration's own channel weights "
                 "(equivalent to --profile full)"))
        print(f"scheme {scheme}  endwords {res['endwords']}")
        for p in res["pair_scores"]:
            head, *rest = report_pair(
                {"total": p["score"], "relations": p["relations"],
                 "spans": p["spans"]},
                p["endwords"][0], p["endwords"][1])
            print(f"  L{p['lines'][0]}-L{p['lines'][1]} {head}"
                  + (f"  [{', '.join(p['flags'])}]" if p["flags"] else ""))
            for line in rest:
                print(line)
        for v, vs in zip(res["violations"], res["violation_spans"]):
            print(f"  VIOLATION L{v[0]}-L{v[1]} score {v[2]}: {v[3]}")
            if not vs["claim"]:
                print(f"        the MANDATE names "
                      f"{vs['endwords'][0]}/{vs['endwords'][1]}; that is not "
                      f"what was compared -- triage the SPANS below, not "
                      f"those two words")
            if vs["note"]:
                print(f"        {vs['note']}")
        for r in res["refusals"]:
            print(f"  REFUSED   L{r['lines'][0]}-L{r['lines'][1]}: "
                  f"{r['reason']}")
        for c in res["collisions"]:
            print(f"  COLLISION L{c[0]}-L{c[1]} score {c[2]} "
                  f"[{c[3]}]: {c[4]}")
        print(f"  mandated {res['pairs_mandated']}  judged "
              f"{res['pairs_judged']}  refused {res['pairs_refused']}"
              + ("   (a violation RATE divides by judged, not mandated)"
                 if res["pairs_refused"] else ""))
        print(f"  transitivity defect triangles: "
              f"{res['transitivity_defect_triangles']}"
              + (f"  (unknown: {res['transitivity_unknown_triangles']})"
                 if res["transitivity_unknown_triangles"] else ""))

    # ---------------------------------------------------------------------
    # THE QUALITY LAYER, REACHABLE.  Until this block existed, lyric_harness
    # imported nothing from quality/ but `quality.phonology.get`, so 11,540
    # lines of tested production code -- the whole rhyme-type space, the
    # set-partition scheme space, the metric-cycle system, the revision loop
    # -- could not be run by any user-facing path.  Every verb below declares
    # which layer answered it; `wiring` prints the map.
    #
    # These are ADDITIVE.  The fifteen original verbs are untouched, because
    # battery.py is the only calibrated oracle in the project and silently
    # re-pointing `score` or `scheme` at a different comparator would move
    # every recorded number without a single test noticing.
    # ---------------------------------------------------------------------
    elif cmd == "wiring":
        import importlib
        import os as _os
        print("VERB -> LAYER")
        for verb, mod, what in VERB_LAYERS:
            print(f"  {verb:38s} {mod:28s} {what}")

        # THE MAP CHECKS ITSELF. Eleven rows sat here while four shipped
        # layers had no verb at all, and the table went on reporting the
        # harness fully wired. A map nobody can falsify is decoration, so the
        # dispatch is read out of this file's own AST and the usage text is
        # searched for every verb it dispatches.
        print("\nTABLE COVERAGE (the map, checked against the dispatch)")
        disp = _dispatched_verbs()
        mapped = _mapped_verbs()
        undoc = sorted(v for v in disp
                       if not re.search(rf"^\s*{re.escape(v)}\b",
                                        USAGE, re.M))
        unmapped = sorted(disp - mapped)
        phantom = sorted(mapped - disp)
        print(f"  dispatched {len(disp)}   on the map {len(mapped)}   "
              f"in --help {len(disp) - len(undoc)}/{len(disp)}")
        for v in unmapped:
            print(f"  UNMAPPED      {v} — dispatched and not on the map "
                  f"above, so `wiring` was lying about it")
        for v in phantom:
            print(f"  PHANTOM       {v} — on the map and not dispatched "
                  f"anywhere in main()")
        for v in undoc:
            print(f"  UNDISCOVERABLE {v} — dispatched and absent from "
                  f"--help; a verb nobody can find is a verb nobody runs")
        if not (unmapped or phantom or undoc):
            print("  every dispatched verb is on the map and in --help, and "
                  "every mapped verb is dispatched")

        print("\nIMPORT REACHABILITY (production modules with no non-test caller)")
        # AST, not regex.  The first version of this check used a regular
        # expression and under-reported: it could not see a parenthesised
        # multi-name import, nor a LAZY import inside a function body -- which
        # is exactly how this file reaches quality/, to avoid the base->quality
        # cycle.  A wiring audit that reports a wired module as STRANDED is
        # worse than no audit, so it walks the tree.
        import ast as _ast
        base = _os.path.dirname(_os.path.abspath(__file__))
        prod = []
        for root, _, fs in _os.walk(base):
            if any(x in root for x in (".git", "__pycache__")):
                continue
            for f in fs:
                if f.endswith(".py"):
                    prod.append(_os.path.relpath(_os.path.join(root, f), base))
        imported = set()
        for m in prod:
            if _os.path.basename(m).startswith("test_"):
                continue
            try:
                tree = _ast.parse(open(_os.path.join(base, m),
                                       errors="replace").read())
            except SyntaxError:
                continue
            for node in _ast.walk(tree):
                names = []
                if isinstance(node, _ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, _ast.ImportFrom):
                    root_mod = node.module or ""
                    names = [root_mod] + [f"{root_mod}.{a.name}"
                                          for a in node.names]
                for n in names:
                    for part in (n, n.split(".")[-1]):
                        imported.add(part)
                    imported.add(n.replace(".", "/") + ".py")
        def _stranded(m):
            b = _os.path.basename(m)
            if b.startswith("test_") or b == "__init__.py":
                return False
            if "data/" in m or b == "lyric_harness.py":
                return False
            return _os.path.splitext(b)[0] not in imported
        orphan = [m for m in sorted(prod) if _stranded(m)]
        # "Runnable as a script" is the honest signal for a one-shot runner,
        # not a filename prefix: quality/kalevala_rate.py and hafez_rate.py are
        # exactly as standalone as audit_*.py and were being reported as
        # stranded because they do not happen to start with the right word.
        # A `__main__` block is the author saying this is meant to be RUN.
        def _runnable(m):
            try:
                t = _ast.parse(open(_os.path.join(base, m),
                                    errors="replace").read())
            except SyntaxError:
                return False
            return any(isinstance(n, _ast.If)
                       and _ast.dump(n.test).find("__main__") >= 0
                       for n in t.body)
        runners = [m for m in orphan if _runnable(m)]
        stranded = [m for m in orphan if m not in runners]
        print(f"  one-shot runners, standalone by design "
              f"(`__main__`): {len(runners)}")
        # A COUNT IS NOT DISCOVERABILITY. "standalone by design" was true of
        # quality/audit_corpus.py, quality/relations_null.py and
        # quality/ltc_overlap.py the whole time they were unfindable: nobody
        # reads a number and learns that the corpus auditor exists. So each
        # one is named with the command that runs it and its own first line.
        # These do NOT become verbs — a one-shot audit over 258 corpus files
        # is not a thing to put behind `lyric_harness.py <verb>`, and wrapping
        # it would make the spine own a runtime it cannot bound.
        for m in sorted(runners):
            try:
                doc = _ast.get_docstring(_ast.parse(
                    open(_os.path.join(base, m), errors="replace").read()))
            except SyntaxError:
                doc = None
            head = (doc or "").strip().splitlines()[0] if doc else ""
            print(f"    python3 {m:<34} {head[:76]}")
        # RUNNABLE AND IMPORTED — the blind spot this verb had until
        # 2026-08-13. `runners` above is drawn from `orphan`, and `orphan`
        # excludes anything that appears in an import anywhere, so a module
        # that is BOTH a library and a command could never reach either list.
        # `battery.py` was the case that matters: the first line of CLAUDE.md's
        # Test discipline, absent from README, and invisible to the one verb
        # written so that "is this plugged in?" is a command rather than an
        # audit -- because `audit_spans.py` and `redteam_band.py` import it.
        # `verify_doctrines.py` the same, via `counters.py`/`audit_register.py`.
        # A COUNT IS NOT DISCOVERABILITY applies here too: these are named,
        # with the command that runs them, exactly like the standalone set.
        also = sorted(m for m in prod
                      if m not in orphan
                      and not _os.path.basename(m).startswith("test_")
                      and _os.path.basename(m) != "__init__.py"
                      and "data/" not in m
                      and _runnable(m))
        print(f"\n  ALSO RUNNABLE, and imported by production code "
              f"(`__main__` + a caller): {len(also)}")
        print("    not 'standalone by design' -- these are libraries you can "
              "also run, and the count above deliberately excludes them")
        for m in also:
            try:
                doc = _ast.get_docstring(_ast.parse(
                    open(_os.path.join(base, m), errors="replace").read()))
            except SyntaxError:
                doc = None
            head = (doc or "").strip().splitlines()[0] if doc else ""
            print(f"    python3 {m:<34} {head[:76]}")

        tot = 0
        for m in stranded:
            n = sum(1 for _ in open(_os.path.join(base, m), errors="replace"))
            tot += n
            print(f"  STRANDED  {m}  ({n} lines) — a library with no caller "
                  f"and no way to run it")
        if not stranded:
            print("  STRANDED  none — every production module is either "
                  "imported or runnable")
        else:
            print(f"  stranded total: {tot:,} lines")

        # THE OFFLINE RESEARCH TOOLS under data/, which the walk above skips
        # on purpose (a data directory is not a module tree) and which were
        # therefore findable by nothing. DECLARED in `OFFLINE_RESEARCH_TOOLS`
        # with how each is run, and CHECKED here against the tree both ways.
        on_disk = sorted(m for m in prod if m.startswith("data" + _os.sep))
        on_disk = [m.replace(_os.sep, "/") for m in on_disk]
        undeclared = [m for m in on_disk if m not in OFFLINE_RESEARCH_TOOLS]
        ghosts = [m for m in OFFLINE_RESEARCH_TOOLS if m not in on_disk]
        print(f"\nOFFLINE RESEARCH TOOLS (declared; they fetch their sources, "
              f"so CI runs none of them): {len(OFFLINE_RESEARCH_TOOLS)}")
        for m, how in OFFLINE_RESEARCH_TOOLS.items():
            print(f"    {m}\n        {how}")
        if undeclared or ghosts:
            for m in undeclared:
                print(f"  UNDECLARED  {m} — a .py under data/ with no row in "
                      f"OFFLINE_RESEARCH_TOOLS")
            for m in ghosts:
                print(f"  GHOST  {m} — declared, not on disk")
        else:
            print("  every .py under data/ is declared, and every declared "
                  "tool is on disk")

    elif cmd == "types":
        from quality import rhyme_types as RT
        rest, lang, preset, position = args[1:], "eng", None, None
        keep = []
        for a in rest:
            if a.startswith("--lang="):
                lang = a.split("=", 1)[1]
            elif a.startswith("--preset="):
                preset = a.split("=", 1)[1]
            elif a.startswith("--position="):
                position = a.split("=", 1)[1]
            else:
                keep.append(a)
        w1, w2 = _two_sides_or_refuse(
            " ".join(keep), "types",
            "types W1 -- W2 [--lang=] [--preset=] [--position=]")
        # BOTH of this verb's flags name a declared vocabulary, both already
        # refuse an undeclared value with a message that names it, and both
        # did it as a traceback at exit 1 -- `phonology.Unsupported` and
        # `rhyme_types.classify_pair`'s `ValueError`. Same class of mistake
        # as `--fallback=bogus`, one screen away, which refuses at exit 2.
        # Membership-tested HERE, at the parse site, so the refusal names the
        # FLAG the user typed rather than the parameter four frames down.
        if lang == "eng":
            from quality.phonology.eng import English
            from quality.revise import _relation_phonology
            # Read as the grade reads (`_relation_phonology`): a word whose
            # pronunciations differ in length is read, not skipped.
            phon = English(fallback=fallback, lexicon=lex,
                           syllable_disputes=_relation_phonology().syllable_disputes)
        else:
            phon = _phonology_or_refuse(lang)
        if preset is not None:
            _value_in_vocabulary_or_refuse(
                "--preset", preset, RT.PRESETS,
                "A preset sets the ANCHOR RULE and the channel selection at "
                "once (doctrine 83), so an unrecognised name cannot fall "
                "through to the default pair.")
        # `--position=` DECLARES THE COORDINATE THE VERB COULD NEVER SPELL
        # (`MISSING.md` M-34, 2026-09-06). 31 of the 49 NAMED keys need a
        # non-None position and `classify_pair` takes two bare words and no
        # line, so with nothing declared those 31 can never match and
        # `night -- light` printed UNNAMED for a masculine rhyme. A mandate
        # supplies 'end' because its groups are line-final by construction;
        # a caller with two words supplies it here, over the declared
        # vocabulary, or declares nothing and is TOLD the coordinate is
        # missing rather than told the space is larger than the vocabulary.
        if position is not None:
            _value_in_vocabulary_or_refuse(
                "--position", position, RT.POSITION,
                "Position is where in the line the pair sits (doctrine 83's "
                "locator, one axis of the 9); 'end' is a line-final pair, "
                "which is what a mandate group's members are.")
        kw = {"preset": preset} if preset else {}
        # NOT `classify_pair(position=...)`: that path VERIFIES a position
        # against a Frame or refuses, and two bare words have no honest
        # frame (each word as its own whole line measures HOLORHYME, not
        # `end` — tried, refused by the library, recorded here). The verb
        # takes the mandate path's own move instead: the caller DECLARES the
        # placement and every registered name is judged at its own
        # coordinate under that declaration (`rhyme_types.names_at`, the
        # M-44 loop turned around). The axis line below says DECLARED.
        try:
            t = RT.classify_pair(w1, w2, phon, **kw)
        except RT.Indeterminate as e:
            print(f"  INDETERMINATE: {e}")
            _lyric_result(**_lexicon_kw(), status="indeterminate", exit=0)
            return
        # READINGS THAT DISAGREE ON SYLLABLE COUNT (bug-hunt finding 10,
        # 2026-11-21): the merged reading of fire, hour, every or flower is
        # refused because its readings do not align, where the grade reads
        # the same words by the any-reading rule. The lookup now does the
        # same before calling a member unreadable: each whole reading of
        # each word, paired within one accent, classified on its own.
        per_reading = []
        if t is None:
            combos, _ = RT._member_reading_combos(w1, w2, phon, phon)
            for pinned in combos:
                try:
                    tt = RT.classify_pair(w1, w2, phon, member_phons=pinned, **kw)
                except RT.Indeterminate:
                    continue
                if tt is not None:
                    per_reading.append(tt)
            if per_reading:
                t = per_reading[0]
                print("  readings differ in syllable count, so no merged "
                      "reading exists; each whole reading is listed below "
                      "and the first stands for the pair")
        if t is None:
            print(f"  UNREADABLE in {lang}: the phonology refuses one or both "
                  f"members. That is a refusal, not a non-rhyme.")
            _lyric_result(**_lexicon_kw(), status="unreadable", exit=0)
            return
        # THE ANY-READING RULE (owner ruling 2026-10-01): where the merged
        # readings leave a channel undecided, each whole reading of each
        # word, paired within one accent, is classified on its own.
        if not per_reading and any(v is None for syl in t.agreement for v in syl):
            combos, _ = RT._member_reading_combos(w1, w2, phon, phon)
            for pinned in combos:
                try:
                    tt = RT.classify_pair(w1, w2, phon, member_phons=pinned, **kw)
                except RT.Indeterminate:
                    continue
                if tt is not None:
                    per_reading.append(tt)
        print(f"  phonology: {lang} — {phon.name}")
        print(f"  agreement (onset,nucleus,coda) per syllable: {t.agreement}")
        print(f"  cells: {t.cells()}")
        for k, tt in enumerate(per_reading, 1):
            print(f"  whole reading {k}: agreement {tt.agreement}, cells {tt.cells()}")
        for side, a in (("A", t.anchor_a), ("B", t.anchor_b)):
            print(f"  anchor {side}: {a.rule} / {a.determinacy} / span "
                  f"{a.span}" + (f" / index {a.index}" if a.index is not None
                                 else ""))
        for ax in ("identity", "stress", "position", "boundary", "length",
                   "realisation"):
            if ax == "position" and position is not None:
                print(f"  position: {position} (DECLARED by `position`, "
                      f"as a mandate declares it for a line-final group — "
                      f"asserted, not measured from a line)")
                continue
            print(f"  {ax}: {getattr(t, ax)}")
        if position is not None:
            at = RT.names_at(w1, w2, phon, position, preset=preset)
            names, skipped = at if at is not None else ((), ())
            if skipped:
                print(f"  not asked at this length: {', '.join(skipped)} "
                      f"(a registered anchor has no referent in one member "
                      f"— a refusal, not a no)")
        else:
            # EVERY name the pair supports, over EVERY alignment
            # `classify_pair` tried — not the one alignment it kept.
            names = t.every_name()
            for tt in per_reading:
                names += tuple(n for n in tt.every_name() if n not in names)
        if position is None:
            # An INCOMPLETE coordinate is not an unnamed one. Say which axis
            # is missing and how many names need it, derived from the table
            # rather than quoted (M-34).
            _pi = RT.AXIS_INDEX["position"]
            _need = sum(1 for k in RT.NAMED if k[_pi] is not None)
            _un = (f"UNNAMED — and the coordinate is INCOMPLETE: no "
                   f"`--position=` was declared, and {_need} of "
                   f"{len(RT.NAMED)} named keys need one "
                   f"({', '.join(RT.POSITION)}). A line-final pair is "
                   f"`--position=end`.")
        else:
            _un = ("UNNAMED at this coordinate — the space is larger than "
                   "the vocabulary, and that is the point of it being a "
                   "space")
        print(f"  NAMES: {', '.join(names) if names else _un}")
        # M-35's INTERIM GATE. A name the engine fires carries a TRADITION,
        # and firing a Persian or Old Norse name on an English draft is the
        # case M-44's open item names. The label is printed exactly when the
        # ordinary reading would be wrong: a name inside its own tradition
        # says nothing (`type_canon.label` returns None), so silence here is
        # the in-tradition verdict and not an unasked question.
        if names:
            from quality import type_canon as _TCn
            _lab = []
            for _n in names:
                try:
                    _l = _TCn.label(_n, lang)
                except KeyError:
                    # A name with no ruling is not a name with no tradition
                    # (doctrine 20). `type_canon --check` is what fails on it;
                    # this reader says so rather than inventing a verdict.
                    _l = (f"{_n!r} has no canon ruling in "
                          f"`quality/type_canon.py` — CANNOT TELL")
                if _l:
                    _lab.append(_l)
            if _lab:
                print(f"  TRADITION ({len(_lab)} of {len(names)} name(s) "
                      f"come from outside {lang!r}):")
                for _l in _lab:
                    print(f"    - {_l}")
        # EVERY relation this coordinate answers, side by side — no single
        # verdict line stands in for them.
        print("  relations: " + ", ".join(
            f"{k}={v}" for k, v in t.relations().items()))
        if lang == "eng":
            _er = end_pair_relations(w1.split()[-1], w2.split()[-1], lex,
                                     decl)
            print(f"  as two line-final words — coarse relations: "
                  f"{', '.join(_er['coarse']) or 'none'}; registry schemas: "
                  f"{', '.join(_er['schemas']) or 'none'}"
                  + (f"; undecided: {len(_er['undecided'])}"
                     if _er["undecided"] else ""))
        route = getattr(t, "route", None)
        if route:
            print(f"  route: {route}   "
                  f"(doctrine 84 — 'declared_relation' means the phonology "
                  f"answered, not the channels)")
        # THE READING BASIS, ON THE RECORD (`MISSING.md` M-321): which
        # supplement this lookup read the pair under, as `screen` reports it,
        # so a caller comparing the two answers sees they share a basis.
        _lyric_result(**_lexicon_kw(), status="typed", exit=0)

    elif cmd == "recover":
        from quality import recover as RC
        from quality import slots as _SLr
        rest = args[1:]
        # The legacy flag requests the full reader record. A realized form
        # with no positioned syllable rhyme needs only the line measurements.
        full_form_reading = "--form-reading" in rest
        paragraph_reading = "--form-reading=paragraphs" in rest
        alliterative_reading = "--form-reading=alliteration" in rest
        printed_reading = "--form-reading=printing" in rest
        rondo_reading = "--form-reading=rondo" in rest
        form_reading = full_form_reading or rondo_reading or alliterative_reading or "--form-reading=lines" in rest
        rest = [item for item in rest if item not in ("--form-reading", "--form-reading=lines", "--form-reading=rondo", "--form-reading=printing", "--form-reading=alliteration", "--form-reading=paragraphs")]
        spec = _flag_value(rest, "--placements", eq_only=True)
        rest = _strip_flag(rest, "--placements")
        bad_flag = [a for a in rest if a.startswith("--")]
        if bad_flag:
            _refuse(f"recover does not take {bad_flag[0]!r}",
                    detail=["usage: recover LYRIC.txt [--placements=a,b,c] [--form-reading[=lines|rondo|printing|alliteration]]",
                            "an unrecognised flag is refused rather than "
                            "ignored (doctrine 20)"])
        if len(rest) != 1:
            _refuse("recover takes exactly one LYRIC.txt",
                    detail=["usage: recover LYRIC.txt [--placements=a,b,c] [--form-reading[=lines|rondo|printing|alliteration]]"])
        try:
            declared = RC.parse_placements(spec) if spec is not None else None
        except _SLr.SlotUnsupported as exc:
            _refuse(f"recover `placements` {spec!r}: {exc}")
        try:
            rec = RC.recover_file(rest[0], lex=lex, decl=decl,
                                  placements=declared, input_format=input_format, preserve_printing=printed_reading)
        except OSError as e:
            _refuse(f"recover {rest[0]!r} — {e.strerror or e}")
        print(RC.render(rec))
        # THE MANDATE SPELLING, PRINTED AS THE TWO DECLARATIONS (M-195): the
        # render carries it inside the `mandate_spelling` coordinate's prose.
        # Named by field, not flag (stage T): a connector caller reads this
        # report, while `lyric_recover` takes the mandate off the record.
        ms = rec.get("mandate_spelling") or {}
        print("  MANDATE SPELLING (the cover as the two declarations `groups` "
              "and `returns`, for lyric_check and lyric_revise; `groups` "
              "allows an equal end word as identical rhyme, `returns` is the "
              "only declaration that requires a whole line to come back):")
        print(f"    groups: {ms.get('--groups=', '')}")
        print(f"    returns: {ms.get('--returns=', '')}")
        # THE NEXT COMMAND, SPELLED (2026-09-02): `plan` prints GRADE IT and
        # this door printed only "hand them to brief/revise" — the tier-A
        # verification of M-195 named the gap. Quoted, so the line pastes.
        import shlex as _shlex
        _gi = ["python3 lyric_harness.py brief", _shlex.quote(rest[0]),
               _shlex.quote(f"--groups={ms.get('--groups=', '')}")]
        if input_format != "literal":
            _gi.append(f"--input-format={input_format}")
        if ms.get('--returns='):
            _gi.append(_shlex.quote(f"--returns={ms['--returns=']}"))
        print(f"  GRADE IT: {' '.join(_gi)}")
        print("      (lyric_revise drives the same mandate to a stop condition "
              "and stamps it)")
        _refs = rec.refusals()
        # THE MACHINE RECORD: the sung lines the mandate is numbered over,
        # the rows the reader set aside, the two flags and every refusal WITH
        # its reason. The render above names two refused keys only in its
        # closing list, so a reader of the report alone gets no reason for
        # them; the record carries all of them, read off `rec.how`.
        form_observations = {"printed_lines": rec.printed_lines} if printed_reading else {}
        if paragraph_reading:
            form_observations["paragraph_starts"] = _printed_paragraph_starts(rest[0], input_format)
        if rondo_reading:
            from quality.catalog_rondo import lyrical_returns, printed_spans
            form_observations["rondo_text_returns"] = lyrical_returns(
                rec.sung_lines, printed_spans(rec.get("sections") or []))
        if form_reading:
            form_observations["form_reading"] = [
                {**_form_reading(lex, line, syllable_rimes=full_form_reading), "sungWords": _form_word_tokens(lex, line)}
                for line in rec.sung_lines]
            if alliterative_reading:
                from quality.catalog_grading import alliterative_halves
                for line, obs in zip(rec.sung_lines, form_observations["form_reading"]):
                    proof = alliterative_halves(lex, line)
                    if proof is not None:
                        obs["alliterativeHalves"] = proof
        _lyric_result(**_lexicon_kw(), **form_observations, status="recovered", exit=3 if _refs else 0,
                      **_numbering_kw(),
                      input_format=input_format,
                      lines=list(getattr(rec, "sung_lines", []) or []),
                      set_aside=list(getattr(rec, "set_aside", []) or []),
                      sections=rec.get("sections") or [],
                      mandate={"groups": ms.get("--groups=", ""),
                               "returns": ms.get("--returns=", "")},
                      refusals=[{"coordinate": k, "why": why}
                                for k, why in _refs.items()])
        if _refs:
            print(f"  EXIT 3 — {len(_refs)} coordinate(s) REFUSED "
                  f"({', '.join(_refs)}): a work order for the caller to "
                  f"DECLARE, never a guess (doctrine 20). Not a failure: "
                  f"everything counted, declared or derived above stands.")
            sys.exit(3)

    elif cmd == "screen":
        rest = args[1:]
        _usage = ("usage: screen WORD WORD [WORD...] [--relation=NAME] "
                  "[--bank] — every unordered pair among the words, judged "
                  "by the song grader on a minimal mandated pair; "
                  "--relation ALSO asks the named question a mandate "
                  "declaring it will ask (M-58); --bank ALSO discloses "
                  "cross-song depth over your own banked songs (M-111)")
        # --bank IS A DECLARED COORDINATE, THE SAME STANDING `--voices` AND
        # `--fallback` HAVE (M-111, 2026-09-02). Omitted by default, and
        # omitting it costs NOTHING: `quality/cross_song.py` is not
        # imported, no banked song is opened, and every byte this verb
        # prints is what it printed before the flag existed — MEASURED on a
        # real run, `test_cross_song.py` §6, which asserts neither this
        # module nor the content partition it reads the bank with reaches
        # `sys.modules`. WHAT IS NOT CLAIMED: that the tagger is spared.
        # The slop floor loads it on every screen either way, so the saving
        # is this module and the sixteen files, not the nltk import — the
        # first draft of this comment said otherwise and the test that
        # asserted it went red (doctrine 20 on the scope of a claim).
        # Declared, it APPENDS a block after the summary and may
        # do nothing else — the ruling on M-111 is that a reading of
        # `songs/` DISCLOSES and never grades, and `test_cross_song.py` §5
        # holds it mechanically by pinning the un-flagged output as a
        # PREFIX of the flagged one. A code, a flag, a moved count or a
        # different exit status cannot be introduced here without turning
        # that check red.
        want_bank = _bare_flag_or_refuse(
            rest, "--bank",
            "that this screen ALSO discloses, for each word, how many of "
            "your OWN banked songs already sing it as a content word "
            "(a disclosure with no threshold on it, M-111)")
        rest = [a for a in rest if a != "--bank"]
        # M-58 ITEM 3: THE SCREEN CAN ASK THE QUESTION THE GRADE WILL ASK.
        # Without this, a writer screening before writing (mandatory,
        # standing rule 3) was answered from the COARSE class while the
        # grade asks the NAMED cell — both directions measured live on
        # one draft.
        screen_rel = _flag_value(rest, "--relation")
        rest = _strip_flag(rest, "--relation")
        if screen_rel is not None:
            from quality import rhyme_types as _RT_s
            try:
                _canon_s, _kind_s = _RT_s.resolve_relation(screen_rel)
            except _RT_s.RelationRefused as e:
                _refuse(f"screen `relation` {screen_rel!r} names no "
                        f"declarable relation: {e}")
            if _kind_s == "schema":
                # ~~a schema is judged over LINES — which do not exist yet at
                # the screen~~ STRUCK 2026-09-01 (M-189): the PAIR route
                # (`relations.pair_satisfies`) judges a schema at two
                # declared tokens, which is what a mandate or a drawn plan
                # asks of two line ends. Only a shape one token cannot bind
                # (`pair_bindable` False: a searched anchor, a span wider
                # than a token) still refuses here, by name, for the reason
                # the judge itself gives.
                from quality import relations as _RL_s
                _sch = _RL_s.REGISTRY[_canon_s]
                if not _RL_s.pair_bindable(_sch):
                    _refuse(f"screen `relation` {screen_rel!r} names a "
                            f"schema no single declared token can bind "
                            f"(`relations.pair_bindable`): its member span "
                            f"is searched or wider than a token, so judging "
                            f"it at two end words would answer a different "
                            f"question under its name",
                            detail=["declare it in the mandate and the grade "
                                    "judges it over the draft at its own "
                                    "loci (`line_pairs_for`); the 29 "
                                    "end-rhyme schemas ARE screenable, and "
                                    "so is every drawn relation a plan can "
                                    "put on a pair of line ends.",
                                    "`type:`/`class:` names judge word "
                                    "pairs as before."])
        bad_flag = [a for a in rest if a.startswith("--")]
        if bad_flag:
            _refuse(f"screen does not take {bad_flag[0]!r}",
                    detail=[_usage,
                            "an unrecognised flag is refused rather than "
                            "ignored (doctrine 20)"])
        words = [w for w in rest if w.strip()]
        if len(words) < 2:
            _refuse("screen needs at least two words",
                    detail=[_usage,
                            "one word screens against nothing — the "
                            "question is about a PAIR"])
        multi = [w for w in words if len(w.split()) != 1]
        if multi:
            _refuse(f"screen takes single words and {multi[0]!r} is not "
                    f"one",
                    detail=[_usage,
                            "the screen judges END WORDS; a phrase's "
                            "rhyme is graded in a draft, by `brief`/`song`"])
        rows = screen_pairs(words, lex=lex, decl=decl, relation=screen_rel)
        n_banned = sum(1 for r in rows if r["codes"])
        n_ref = sum(1 for r in rows if r["refused"])
        n_rel = sum(1 for r in rows
                    if not r["codes"] and not r["refused"] and r["relations"])
        n_non = len(rows) - n_banned - n_ref - n_rel
        print(f"  SCREEN: {len(rows)} pair(s) from {len(words)} word(s) — "
              f"each pair listed with EVERY relation it stands in: the "
              f"coarse relations its end words hold at their cuts and "
              f"every registry schema judged at the two end tokens; "
              + (f"bans ({', '.join(SCREEN_PAIR_CODES)}) are relayed "
                 f"separately" if SCREEN_PAIR_CODES
                 else "no system ban is relayed"))
        _na = sorted(_screen_not_applicable())
        print(f"  NOT APPLICABLE to two line-final end words "
              f"({len(_na)} schemas — stream, stanza, figure or placement "
              f"forms no pair of end words can instantiate): "
              f"{', '.join(_na)}")
        if screen_rel:
            print(f"  NAMED  : every pair is ALSO judged under "
                  f"{screen_rel!r} at position 'end' — the question a "
                  f"mandate declaring it will ask (same judge, same "
                  f"coordinate, so screen and grade cannot drift)")
        w = max(len(f"{r['a']} ~ {r['b']}") for r in rows)
        for r in rows:
            pair = f"{r['a']} ~ {r['b']}".ljust(w)
            named_status = ""
            _at = (f" at {'/'.join(r['named_positions'])}"
                   if r.get("named_positions")
                   and r["named_positions"] != ["end", "end"] else "")
            if screen_rel:
                if r["named"] is True:
                    named_status = f"  |  SATISFIES {screen_rel}{_at}"
                elif r["named"] is False:
                    named_status = (f"  |  VIOLATES {screen_rel}{_at} — a "
                                    f"mandate declaring it will charge "
                                    f"this pair")
                else:
                    _nr = (r["named_reason"]
                           or "the judge could not read the pair")
                    named_status = f"  |  {screen_rel} REFUSED: {_nr[:110]}"
            if r["refused"]:
                print(f"  {pair}  REFUSED — {r['reason']}{named_status}")
                continue
            rels = ", ".join(r["relations"]) if r["relations"] else "none"
            status = f"{len(r['relations'])} relation(s): {rels}"
            if r["codes"]:
                status = f"BANNED: {', '.join(r['codes'])}  |  " + status
            if r["undecided"]:
                status += (f"  |  {len(r['undecided'])} undecided at the "
                           f"pair: {', '.join(r['undecided'])}")
            if r.get("readings"):
                _rd = "; ".join(f"{n} ({', '.join(w)})"
                                for n, w in sorted(r["readings"].items()))
                status += f"  |  held under one reading: {_rd}"
            if r["coda_no_evidence"]:
                _cf = next(f for f in r["flags"]
                           if f.startswith("coda: no evidence"))
                status += f"  |  {_cf}"
            # The grader's own sentence on the minimal mandated pair: why a
            # bare group would charge it, or which of its schemas it could
            # not resolve — beside the relation list, never instead of it.
            if r["why"]:
                status += f"  |  grade: {r['why']}"
            elif r["reason"]:
                status += f"  |  grade: {r['reason']}"
            print(f"  {pair}  {r['score']:.3f}  {status}"
                  f"{r['attribution']}{named_status}")
        print(f"  {n_banned} banned, {n_ref} refused, {n_rel} standing in "
              f"at least one relation, {n_non} standing in none")
        if screen_rel:
            print(f"  NAMED COUNTS: "
                  f"{sum(r['named'] is True for r in rows)} satisfies, "
                  f"{sum(r['named'] is False for r in rows)} violates, "
                  f"{sum(r['named'] is None for r in rows)} refused — "
                  f"{screen_rel}, independent of the broad default above")
        # ANCHORABILITY AS A DECLARED TOKEN (M-213) — the question the
        # end-word screen above cannot ask, printed under the counts for the
        # same reason the bank block below is: a report, not a verdict.
        for _l in anchor_disclosure_lines(lex, words):
            print(_l)
        # THE PAIRS, MACHINE-READABLE: every relation each pair stands in,
        # read by the connector off the authenticated record rather than
        # parsed out of the table above. Printed before the bank block so
        # the un-flagged output stays a prefix of the flagged one.
        _lyric_result(**_lexicon_kw(), status="screened", pairs=[
            {"a": r["a"], "b": r["b"], "relations": list(r["relations"]),
             "coarse_relations": list(r["coarse_relations"]),
             "schema_relations": list(r["schema_relations"]),
             "undecided": list(r["undecided"]), "score": r["score"],
             **({"readings": r["readings"]} if r.get("readings") else {}),
             "codes": list(r["codes"]), "refused": r["refused"],
             "reason": r["reason"], "why": r["why"],
             **({"named": r["named"], "named_reason": r["named_reason"]}
                if screen_rel else {}),
             **({"named_positions": r["named_positions"]}
                if screen_rel and r.get("named_positions") else {})}
            for r in rows])
        # AFTER EVERYTHING, AND THAT POSITION IS THE POINT. The block is
        # appended below the verdict table and below the summary counts so
        # that it structurally CANNOT reach either: the disclosure is a
        # report, and putting a report in the control layer charges the
        # wrong layer (doctrine 79, M-111).
        if want_bank:
            from quality import cross_song as _CS
            for _l in _CS.disclosure_lines(_CS.disclose(words)):
                print(_l)

    elif cmd == "capacity":
        from quality import capacity as CAP
        rest = args[1:]
        _usage = ("usage: capacity WORD | capacity --top=N — what the "
                  "lexicon can sustain (quality/capacity.py), read from "
                  "the derived artifact")
        top = _flag_value(rest, "--top")
        rest = _strip_flag(rest, "--top")
        bad_flag = [a for a in rest if a.startswith("--")]
        if bad_flag:
            _refuse(f"capacity does not take {bad_flag[0]!r}",
                    detail=[_usage])
        try:
            rows = CAP.read_table()
        except (FileNotFoundError, ValueError) as e:
            _refuse(str(e))
        if top is not None:
            try:
                n = int(top)
                assert n > 0
            except (ValueError, AssertionError):
                _refuse("--top takes a positive integer", detail=[_usage])
            _rels = sorted({r.get("relation", "") for r in rows})
            print(f"  CAPACITY: the {min(n, len(rows))} deepest rhyme "
                  f"families of {len(rows)} — chain_hi is the spelling-"
                  f"class count (tier 1's ceiling: an earned scheme group "
                  f"needs distinct spellings), chain_lo is the size of a "
                  f"witness clique THE GRADER ITSELF accepted")
            print(f"  relation: {', '.join(_rels)} — a capacity is a "
                  f"coordinate of its relation (M-41) and covers THAT "
                  f"relation's partition only; family members also stand "
                  f"in every other relation their sound supports, which "
                  f"this table does not count. The other partitions are "
                  f"`python3 quality/capacity.py --families=RELATION`, "
                  f"uncertified")
            for r in rows[:n]:
                lo = (f"chain_lo {r['chain_lo']}" if r["certified"]
                      else "uncertified (below the certification floor)")
                print(f"  {r['family']:<14} {r['words']:4} word(s)  "
                      f"chain_hi {r['chain_hi']:3}  {lo}  e.g. "
                      f"{' '.join(r['examples'].split()[:5])}")
            print(f"  Construction pools: "
                  f"{sum(1 for r in rows if r['chain_hi'] >= 12)} "
                  f"have at least 12 spelling classes; "
                  f"{sum(1 for r in rows if r['chain_hi'] >= 20)} "
                  f"have at least 20. These are first-reading upper bounds, "
                  f"not earned-chain witnesses or a proof that the lexicon "
                  f"forces a family change. Read chain_lo for the actually "
                  f"certified witness size.")
        elif len(rest) == 1 and rest[0].strip():
            word = rest[0].strip().lower()
            from quality.revise import Reviser
            rv = Reviser()
            phones, oov = rv.lex.transcribe_word(word)
            if oov or not phones:
                _refuse(f"CMUdict has no pronunciation for {word!r} — "
                        f"capacity is derived over the readable "
                        f"population and refuses rather than guessing")
            key = CAP._rime_key(phones)
            label = CAP.fam_label(key)
            row = next((r for r in rows if r["family"] == label), None)
            fams = CAP.families(rv)
            classes = fams.get(key, {})
            mine = rv._spelled_rime(word)
            mates = classes.get(mine, [])
            print(f"  CAPACITY of {word!r}: family {label} under "
                  f"relation {CAP.ADOPTED_RELATION} (that relation's "
                  f"partition only; the pairs stand in other relations "
                  f"too) — "
                  f"{sum(len(v) for v in classes.values())} word(s), "
                  f"{len(classes)} spelling class(es) = chain_hi "
                  f"{len(classes)}")
            from quality import letter_sound as _letters
            if _letters.is_letters_key(mine):
                # A word said as its letters' names: its key is its own
                # (`letter_sound.letters_key`), so it is a class of one and
                # the line below would name the word as banned against
                # itself.
                print(f"  its class: {word!r} alone. It is said letter by "
                      f"letter, so no pair with it is tier-1 banned "
                      f"(HOMEOTELEUTON: same spelled ending)")
            else:
                # ~~"ALL tier-1 banned against"~~ CORRECTED 2026-11-27: the
                # class of `night` lists `tonight` and `midnight`, which the
                # ban never catches (they sound the same from the start of
                # the stressed syllable; the owner decided that day that
                # such pairs stay allowed).
                print(f"  its class (-{mine}): "
                      f"{', '.join(mates[:12])}"
                      f"{'…' if len(mates) > 12 else ''}"
                      f" — tier-1 banned against {word!r} "
                      f"(HOMEOTELEUTON: same spelled ending), except a "
                      f"word that sounds the same as it from the start of "
                      f"the stressed syllable")
            if row and row["certified"]:
                print(f"  certified chain_lo {row['chain_lo']} — a "
                      f"witness clique the grader accepted:")
                print(f"    {row['witness']}")
            else:
                print(f"  below the certification floor "
                      f"({CAP.CERTIFY_MIN_CLASSES} classes) — tier-1 "
                      f"this construction pool contains "
                      f"{len(classes)} spelling classes, an upper bound "
                      f"without an actually certified chain here")
        else:
            _refuse("capacity takes one word or --top=N", detail=[_usage])

    elif cmd == "plan":
        from quality import plan as PLN
        rest = args[1:]
        seed = _flag_value(rest, "--seed")
        # No --form and no catalog form means the planner draws a catalog
        # shape by the seed (owner's ruling, 2026-12-07, "Yes if one is not
        # named pick with a seed"); ~~`PLN.DEFAULT_FORM`, the built-in
        # `open`~~ is no longer applied here. A CLI default of its own drew a
        # returning chorus nobody asked for (#671, Jony's pass 2).
        form = _flag_value(rest, "--form") or None
        form_label = catalog_form["id"] if catalog_form else form
        nlines = _flag_value(rest, "--lines")
        fill = _flag_value(rest, "--fill")
        out_path = _flag_value(rest, "--out")
        # THE WRITER'S DECLARATION (`MISSING.md` M-55). Neither is sampled:
        # the planner does not pick a relation, because putting
        # `type:pararhyme` on a group nobody asked for is the "move 37" ban
        # pointed at rhyme. What it does is CARRY what the writer declared
        # into the plan artifact and into the GRADE IT line.
        relation = _flag_value(rest, "--relation")
        # THE WEBSITE'S PER-GROUP CHOICE, `[{group, type}]` with `type` a
        # registry index: each entry becomes that group's explicit type
        # (`plan.group_types_to_relations`), carried like `--relation`.
        group_types_raw = _flag_value(rest, "--group-types")
        rest = _strip_flag(rest, "--group-types")
        melody_raw = _flag_value(rest, "--melody")
        rest = _strip_flag(rest, "--melody")
        funcs_raw = _flag_value(rest, "--functions")
        # THE TITLE, SAME STANDING, A FLAG SINCE 2026-08-24. `grid.py` asks
        # "is the title in the hook?" and refuses on an empty `Song.title`;
        # `fill_plan` hardcoded `""`, so answering it meant editing the
        # blueprint JSON by hand after the planner wrote it -- a step in
        # producing a delivered song with no entrance the system owns
        # (standing rule 3). A given title is carried, never inferred.
        # ~~No flag leaves `""` and TITLE_UNDECLARED stands~~ (2026-12-14):
        # with no flag the plan draws the title's line by the seed and
        # `fill_plan` draws an unbroken run of that line's words.
        title = _flag_value(rest, "--title")
        # THE SEED SWEEP, A VERB SINCE 2026-08-23 (`MISSING.md` M-82, owner's
        # ruling "make it a verb"). It was the last instrument standing rule 3
        # named and left manual, and a song delivered through it was a song
        # delivered through a scratch script.
        # THE NARRATIVE COLLAPSE, A FLAG SINCE 2026-08-25 (M-121, the
        # M-55 lesson: a coordinate the API carries and the CLI cannot
        # spell is built-but-unreachable). `--narrative=off` silences
        # the layer; `--narrative=ATOM,ATOM/JUNCTION,...` declares the
        # line-up — one atom per SUNG section in order, the first bare,
        # each later one carrying its inbound junction after a slash.
        # No flag leaves the default: the planner draws the narrative.
        narrative_raw = _flag_value(rest, "--narrative")
        sweep_raw = _flag_value(rest, "--sweep")
        check_path = None
        if sweep_raw is not None and os.environ.get("LYRIC_CONTROL_TOKEN"):
            check_path = _flag_value(rest, "--catalog-check")
            rest = _strip_flag(rest, "--catalog-check")
        candidates_path = _flag_value(rest, "--catalog-candidates")
        rest = _strip_flag(rest, "--catalog-candidates")
        if candidates_path is not None and (
                sweep_raw is None or catalog_form is not None or _flag_value(rest, "--form") is not None):
            _refuse("catalog candidates require an automatic sweep")
        want_raw = _flag_value(rest, "--want")
        rest = _strip_flag(rest, "--narrative")
        rest = _strip_flag(rest, "--sweep")
        rest = _strip_flag(rest, "--want")
        rest = _strip_flag(rest, "--relation")
        rest = _strip_flag(rest, "--functions")
        rest = _strip_flag(rest, "--title")
        rest = _strip_flag(rest, "--seed")
        rest = _strip_flag(rest, "--form")
        rest = _strip_flag(rest, "--lines")
        rest = _strip_flag(rest, "--fill")
        rest = _strip_flag(rest, "--out")
        if rest:
            _refuse(f"plan does not take {rest[0]!r}",
                    detail=["usage: plan --seed=N [--form=NAME] "
                            "[--lines=N] "
                            "[--group-types=JSON] "
                            "[--functions=a,b,c] [--title=TEXT] "
                            "[--narrative=off|ATOM,ATOM/JUNCTION,...] "
                            "[--want=PRED;PRED] [--melody=JSON] "
                            "[--fill=DRAFT] [--out=PATH]",
                            "   or: plan --sweep=LO-HI [--want=PRED;PRED] "
                            "[the same declarations]",
                            "an unrecognised flag is refused rather than "
                            "ignored -- a flag silently not read leaves a "
                            "plan that looks exactly like one you never "
                            "asked for"])
        # Parsed by the ONE definition `finish` also reads —
        # `_parse_narrative_flag`, extracted 2026-08-28 with the `finish`
        # verb, byte-identical behaviour to the inline block it replaces.
        narrative = _parse_narrative_flag(narrative_raw)
        try:
            parsed_nlines = int(nlines) if nlines is not None else None
        except ValueError:
            _refuse("plan --lines takes an integer")
        plan_kw = dict(
            form=form,
            lines=parsed_nlines,
            relation=relation,
            group_types=_parse_group_types_flag(group_types_raw),
            title=title,
            narrative=narrative,
            melody=_parse_melody_flag(melody_raw),
            functions=[x for x in (funcs_raw or "").split(",") if x.strip()]
            or None)
        if catalog_form is not None:
            plan_kw["song_form"] = catalog_form
        if sweep_raw is not None:
            if seed is not None:
                _refuse("plan takes --seed OR --sweep, never both",
                        detail=["a sweep FINDS seeds and a seed NAMES one; "
                                "reading both would leave a caller unable to "
                                "tell which produced the answer"],
                        machine={"sweep": {"version": 1, "outcome": "arguments refused"}})
            if fill is not None or out_path is not None:
                _refuse("plan --sweep does not take --fill or --out",
                        detail=["a sweep returns SEEDS and no plan, because "
                                "a plan is a pure function of its seed — run "
                                "`plan --seed=N` on one of them and the "
                                "artifact is reproducible with nothing "
                                "carried over from the search"],
                        machine={"sweep": {"version": 1, "outcome": "arguments refused"}})
            lo_hi = str(sweep_raw).split("-")
            try:
                lo, hi = int(lo_hi[0]), int(lo_hi[-1])
            except (ValueError, IndexError):
                _refuse(f"--sweep={sweep_raw!r} is not a range",
                        detail=["--sweep=LO-HI over integer seeds: LO is the "
                                "first seed planned, HI the first one not"],
                        machine={"sweep": {"version": 1, "outcome": "arguments refused"}})
            if hi <= lo:
                # HI is exclusive (`range(lo, hi)`): an equal pair names no
                # seed, and sweeping it would report "the planner refused
                # every seed" about a window the caller left empty.
                _refuse(f"--sweep={sweep_raw!r} "
                        + ("runs backwards" if hi < lo else
                           "names no seed (HI is exclusive)"),
                        machine={"sweep": {"version": 1, "outcome": "arguments refused"}})
            try:
                wants, refused_wants = [], []
                for index, w in enumerate(str(want_raw or "").split(";")):
                    if not w.strip():
                        continue
                    try:
                        wants.append(PLN.parse_sweep_want(w))
                    except PLN.PlanRefused as exc:
                        refused_wants.append(dict(index=index, reason=str(exc)))
                if refused_wants:
                    _refuse(refused_wants[0]["reason"],
                            machine={"sweep": {"version": 1, "outcome": "arguments refused",
                                               "refused_wants": refused_wants}})
                inline_check = None
                if check_path is not None and not relation:
                    try:
                        with open(check_path, encoding="utf-8") as source:
                            sweep_input = json.load(source)
                        if sweep_input["version"] == 1:
                            settings = sweep_input["settings"]
                            result = dict(version=sweep_input["version"], digest=sweep_input["digest"],
                                          size=len(settings), excluded={})
                            try:
                                result["excluded"] = PLN.catalog_exclusions(
                                    [item.get("contract") for item in settings],
                                    wants=wants, form=form, lines=parsed_nlines,
                                    functions=plan_kw["functions"], group_types=plan_kw["group_types"],
                                    narrative=narrative, melody=plan_kw["melody"])
                            except (PLN.SeedRefused, PLN.CountSearchPastBound, PLN.NoBuiltPattern):
                                result["limited"] = True
                            except PLN.PlanRefused as exc:
                                result["request"] = str(exc)
                            inline_check = result
                    except (OSError, ValueError, TypeError, LookupError, AttributeError,
                            ArithmeticError, RuntimeError, AssertionError):
                        inline_check = None
                    # Without a native form this invocation only checks. The
                    # connector supplies the settings for the actual sweep.
                    if form is None:
                        _lyric_result(sweep_check=inline_check)
                        return
                if candidates_path is None:
                    res = PLN.sweep(range(lo, hi), wants=wants, **plan_kw)
                else:
                    # The connector compiles these settings from the same catalog
                    # and projection used for a named form. Use the normal sweep
                    # for each candidate, including its native feasibility gates.
                    try:
                        with open(candidates_path, encoding="utf-8") as source:
                            candidates = json.load(source)
                    except (OSError, ValueError):
                        _refuse("The automatic catalog settings could not be loaded.")
                    # WHY EACH CANDIDATE FAILED IS KEPT. A candidate the planner
                    # turned down, or one that planned but met no want, used to
                    # vanish into one generic sentence, so a caller could not
                    # tell a request fault from a narrow window.
                    tried = []
                    for candidate in candidates:
                        candidate_kw = {**plan_kw, "form": None, "song_form": candidate}
                        res = PLN.sweep((lo,), wants=wants, **candidate_kw)
                        # A setting the planner refuses as a REQUEST on the first
                        # seed refuses on every seed, so the window is not swept.
                        request_only = not res["planned"] and all(
                            item["scope"] == "request" for item in res["refusals"])
                        if not request_only and hi > lo + 1:
                            res = PLN.sweep(range(lo, hi), wants=wants, **candidate_kw)
                        if res["accepted"]:
                            catalog_form = candidate
                            form_label = candidate["id"]
                            break
                        # Named by form and variant. That NAME is shared by
                        # several settings (a form's settings can differ only
                        # in their counts), so the record counts settings and
                        # lists names separately.
                        tried.append((f"{candidate.get('id', '?')}:{candidate.get('variant', 0)}",
                                      res))
                    else:
                        # ONE ENTRY PER DISTINCT REASON. The catalog holds about
                        # a thousand settings and they mostly fail for the same
                        # reason, so a record per setting would repeat one
                        # reason a thousand times. Each entry counts the
                        # settings that gave it (`setting_count`) and lists
                        # their names, sorted (`names`, `more_names`). The entries keep the shape of a
                        # named sweep's `planner_refusals`, which the connector
                        # already reads.
                        grouped, planned_names, planned_count = {}, set(), 0
                        for cid, cres in tried:
                            if cres["planned"]:
                                planned_count += 1
                                planned_names.add(cid)
                            for key in dict.fromkeys((g["scope"], g["reason"])
                                                     for g in cres["refusals"]):
                                g = next(g for g in cres["refusals"]
                                         if (g["scope"], g["reason"]) == key)
                                entry = grouped.setdefault(key, {
                                    "scope": g["scope"], "reason": g["reason"],
                                    **({"text": g["text"]} if g.get("text")
                                       and g["text"] != g["reason"] else {}),
                                    "setting_count": 0, "names": set()})
                                entry["setting_count"] += 1
                                entry["names"].add(cid)
                        # The candidate list is shuffled on every call. Sorting
                        # the widest reason first (request scope first on a
                        # tie) keeps the output the same for the same request,
                        # and keeps a reason most settings share from being cut.
                        ordered = sorted(grouped.values(), key=lambda g: (
                            -g["setting_count"], g["scope"] != "request", g["reason"]))
                        planned_sorted = sorted(planned_names)

                        def _named(ids, count):
                            shown = ", ".join(ids[:6]) + (
                                f" and {len(ids) - 6} more name(s)" if len(ids) > 6 else "")
                            return f"{count} setting(s): {shown}"
                        lines_out = []
                        if planned_count:
                            lines_out.append("planned, but no seed met every want — "
                                             + _named(planned_sorted, planned_count))
                        for g in ordered[:8]:
                            lines_out.append(f"{g['scope']} — {g['reason']} "
                                             f"({_named(sorted(g['names']), g['setting_count'])})")
                        if len(ordered) > 8:
                            lines_out.append(f"… and {len(ordered) - 8} more reason(s)")
                        headline = ("No executable catalog setting matched the declared "
                                    "constraints in this seed window.")
                        if planned_count:
                            headline += (f" {planned_count} of the {len(tried)} settings tried "
                                         f"planned seeds, and none of those seeds met every want.")
                        elif len(ordered) == 1:
                            headline += (f" Every setting was refused for one reason: "
                                         f"{ordered[0]['reason']}")
                        reasons = []
                        for g in ordered[:24]:
                            names = sorted(g["names"])
                            reasons.append({**{k: v for k, v in g.items() if k != "names"},
                                            "names": names[:12],
                                            "more_names": max(0, len(names) - 12)})
                        _refuse(headline,
                                detail=lines_out,
                                machine={"sweep": {
                                    "version": 1, "outcome": "arguments refused",
                                    # The 24 widest distinct reasons; a seed-scope
                                    # reason is often distinct per seed.
                                    "planner_refusals": reasons,
                                    "more_reasons": max(0, len(ordered) - 24),
                                    # `settings` and `planned_settings` count
                                    # settings; `planned_names` names them.
                                    "catalog": {"settings": len(tried),
                                                "planned_settings": planned_count,
                                                "planned_names": planned_sorted[:12],
                                                "more_planned_names": max(
                                                    0, len(planned_sorted) - 12)}}})
            except PLN.PlanRefused as e:
                _refuse(str(e), machine={"sweep": {"version": 1, "outcome": "arguments refused"}})
            print(f"  SWEEP: seeds {lo}..{hi - 1} ({res['seeds']}), "
                  f"form={form_label or 'a catalog shape drawn by each seed'}"
                  + (f", lines={nlines}" if nlines else "")
                  + (f", roster={funcs_raw}" if funcs_raw else ""))
            if wants:
                for nm, op, val in wants:
                    gloss = (PLN.SWEEP_MEASURES.get(nm)
                             or PLN.SWEEP_SETS.get(nm)
                             or (PLN.SWEEP_ORDERS.get(nm),))[0]
                    print(f"    WANT {nm}{op}{val} — {gloss}")
            else:
                print("    (no predicate declared, so every seed that plans "
                      "at all is accepted; there is no default predicate)")
            # THREE COUNTS, NEVER SUMMED (doctrine 79). `refused` is the
            # planner turning a request down — an unattainable length, or a
            # seed whose every redraw the joint gate refused (since option
            # (b) one refused draw is redrawn, not counted) — and charging
            # it to the predicates would blame the declaration for the
            # envelope.
            print(f"    swept {res['seeds']}  planned {res['planned']}  "
                  f"REFUSED by the planner {res['refused']}  "
                  f"accepted {len(res['accepted'])}"
                  + (f" ({100.0 * len(res['accepted']) / res['planned']:.1f}%"
                     f" of the planned)" if res["planned"] else ""))
            # WHAT EMPTIED IT (P3 F3, #519 6349551161): each predicate's
            # count on its own, and the planner's reason for each seed it
            # refused, marked as about that SEED's draw or about the REQUEST.
            held_by = [{"want": f"{nm}{op}{val}", "held": k}
                       for (nm, op, val), k in zip(wants, res["passed"])]
            if wants and res["planned"]:
                print(f"    HELD ALONE (each predicate on its own, of the "
                      f"{res['planned']} planned): "
                      + "; ".join(f"{h['want']} {h['held']}" for h in held_by))
            reasons = []
            if res["refusals"]:
                print(f"    THE PLANNER'S REASONS ({res['refused']} seed(s) "
                      f"refused; first line of each):")
                for i, g in enumerate(res["refusals"]):
                    if i < 12:
                        ss, more = g["seeds"][:12], len(g["seeds"]) - 12
                        print(f"      {g['scope']} — seed(s) "
                              + ", ".join(str(x) for x in ss)
                              + (f" and {more} more" if more > 0 else "")
                              + f": {g['reason']}")
                    # `text`: the refusal's lines after the first, kept
                    # for a reader who asks (a session's detail read); only
                    # where there are any.
                    reasons.append({"scope": g["scope"], "reason": g["reason"],
                                    **({"text": g["text"]} if g.get("text")
                                       and g["text"] != g["reason"] else {}),
                                    "seeds": g["seeds"], "more_seeds": 0})
                if len(res["refusals"]) > 12:
                    print(f"      … and {len(res['refusals']) - 12} more "
                          f"reason(s)")
            # THE SWEEP'S OWN RECORD (P3 F1): the four counts the line above
            # prints, from the same variables, and one outcome; the
            # connector reads these instead of parsing the report.
            record = {"version": 1, "swept": res["seeds"],
                      "planned": res["planned"],
                      "planner_refused": res["refused"],
                      "accepted_count": len(res["accepted"]),
                      "held_by": held_by, "planner_refusals": reasons}
            if inline_check is not None:
                record["sweep_check"] = inline_check
            if not res["accepted"] and not res["planned"]:
                # "TRY OTHER SEEDS" IS SAID ONLY FOR A REASON ABOUT A SEED
                # (writer plan, stage 2). This line used to end "or try other
                # seeds" whatever the reasons were, so a window refused for a
                # fault in the request sent its caller to sweep again.
                #
                # AND WHAT "NO SEED PLANNED" SAYS ABOUT THE NEXT SEED. A
                # reason about one seed's draw leaves open that another seed
                # plans; none of N doing so bounds how often that happens.
                # With no plan in N independent seeds, the share of seeds
                # that plan is below 1 - 0.05**(1/N) at 95% confidence (the
                # exact one-sided bound; about 3/N). It is printed and
                # recorded, so "sweep again" is weighed and not assumed.
                scopes = {g["scope"] for g in res["refusals"]}
                bound = 1.0 - 0.05 ** (1.0 / res["seeds"])
                odds = (f"none of the {res['seeds']} seed(s) planned, so at "
                        f"most {100.0 * bound:.1f}% of seeds plan under this "
                        f"request (95% bound)")
                way_on = (
                    "every reason above is about the request: change what "
                    "it names; other seeds are refused the same way"
                    if scopes == {"request"} else
                    "every reason above is about that seed's own draw: "
                    f"another seed may plan; {odds}"
                    if scopes == {"seed"} else
                    "change what a request-scope reason names; a seed-scope "
                    "reason is about that seed's own draw, and another seed "
                    f"may plan; {odds}")
                _refuse(
                    f"the planner refused every seed in {lo}..{hi - 1}",
                    detail=["no seed planned, so no predicate ran; the "
                            "reasons above say whether the request or each "
                            "seed was refused",
                            way_on],
                    machine={"sweep": {**record,
                                       "plan_share_bound": round(bound, 4),
                                       "outcome": "planner refused every seed"}})
            if not res["accepted"]:
                # WHAT "NONE KEPT" SAYS ABOUT THE NEXT WINDOW (writer plan,
                # stage 2). Stage 0's agents swept 7, 15 and 22 windows on
                # "widen the range, or drop a predicate" and nothing said
                # how little a further window could hold. With no seed kept
                # in N swept, the share of seeds this request keeps is below
                # 1 - 0.05**(1/N) at 95% confidence (the same one-sided
                # bound as for a window no seed planned in). And the
                # predicate to look at is named: the one that held on its
                # own least often, from the counts already printed.
                bound = 1.0 - 0.05 ** (1.0 / res["seeds"])
                low = min((h["held"] for h in held_by), default=0)
                least = [h["want"] for h in held_by if h["held"] == low]
                _refuse(
                    f"no seed in {lo}..{hi - 1} satisfies every declared "
                    f"predicate",
                    detail=[f"{res['planned']} seed(s) planned and none held "
                            f"every predicate; the HELD ALONE counts above "
                            f"say how many held each one",
                            f"none of the {res['seeds']} seed(s) swept was "
                            f"kept, so at most {100.0 * bound:.1f}% of seeds "
                            f"are kept under this request (95% bound)",
                            *([f"held on its own least often ({low} of the "
                               f"{res['planned']} planned): "
                               + "; ".join(least)] if least else []),
                            "widen the range, or drop a predicate"],
                    machine={"sweep": {**record,
                                       "accept_share_bound": round(bound, 4),
                                       "outcome": "no seed kept"}})
            print(f"    ACCEPTED (in seed order — this does NOT rank them; "
                  f"doctrine 7 enforces a floor and does not order the "
                  f"permitted region, and an argmax over a swept parameter "
                  f"is doctrine 19's own bias):")
            print(f"      {', '.join(str(x) for x in res['accepted'][:40])}"
                  + (f" ... and {len(res['accepted']) - 40} more"
                     if len(res["accepted"]) > 40 else ""))
            import shlex as _shlex
            print(f"    NEXT: python3 lyric_harness.py plan "
                  f"--seed={res['accepted'][0]}"
                  + (" " + " ".join(_catalog_selection_args(catalog_form)) if catalog_form else
                     f" --form={form}" if form else "")
                  + (f" --lines={nlines}" if nlines else "")
                  + (f" --functions={funcs_raw}" if funcs_raw else "")
                  # Every declaration the sweep planned under, or the
                  # printed seed plans something the sweep never judged.
                  + "".join(f" {_shlex.quote(f'--{k}={v}')}" for k, v in (
                      ("relation", relation), ("group-types", group_types_raw),
                      ("title", title), ("narrative", narrative_raw),
                      ("melody", melody_raw), ("want", want_raw))
                      if v is not None))
            _lyric_result(status="swept", exit=0,
                          sweep={**record, "outcome": "accepted",
                                 **({"catalog_selection": _contract_selector(catalog_form)}
                                    if candidates_path is not None else {})})
            return 0
        try:
            # ONE SPELLING OF THE ARGUMENT LIST. This branch used to build its
            # own `make_plan(...)` call beside the identical `plan_kw` the
            # sweep branch passes, and the two drifted the moment a coordinate
            # was added: `--title` reached the sweep and not the plan, so the
            # flag parsed, the usage line advertised it, and the blueprint
            # came out with `"title": ""` anyway (doctrine 1).
            the_plan = PLN.make_plan(
                seed=int(seed) if seed is not None else None,
                wants=[w for w in str(want_raw or "").split(";") if w.strip()], **plan_kw)
        except PLN.PlanRefused as e:
            # THE REFUSAL'S KIND, AS DATA (writer plan, stage 2). The planner
            # already knows whether it refused what this SEED drew or the
            # REQUEST itself: that is the exception's class, and the sweep
            # has read it since P3 F3 (`plan._sweep_one`, the same test).
            # A single plan printed the sentence alone, so its caller could
            # not tell "another seed may plan" from "every seed refuses the
            # same way" without reading prose. A joint refusal's codes and
            # per-line findings ride with it.
            record = {"version": 1,
                      "scope": ("seed" if isinstance(e, PLN.SeedRefused)
                                else "repeat"
                                if isinstance(e, PLN.ToolUnanswered)
                                else "request")}
            if getattr(e, "codes", ()):
                record["codes"] = list(e.codes)
            if getattr(e, "findings", ()):
                record["findings"] = [dict(f) for f in e.findings][:24]
            _refuse(str(e), machine={"plan_refusal": record})
        except ValueError:
            _refuse("plan --seed and --lines take integers")
        pat = the_plan["choices"]["pattern"]
        if form_label is None and "drawn_shape" in the_plan["choices"]:
            # No shape named: the catalog shape the seed drew (2026-12-07).
            _drawn = the_plan["choices"]["drawn_shape"]
            form_label = f"{_drawn['id']} (variant {_drawn['variant']}, drawn by the seed)"
        print(f"  PLAN: form={form_label} seed={seed} -> "
              f"{the_plan['total_lines']} line(s), "
              f"{len(the_plan['sections'])} section(s): "
              f"{'-'.join(pat['functions'])}")
        print(f"    (pattern drawn from {pat['chosen_from']})")
        if "brief_selection" in the_plan["choices"]:
            print("  BRIEF SELECTION: " + json.dumps(the_plan["choices"]["brief_selection"], sort_keys=True))
        # A REDRAWN SEED IS SAID, as a brief selection is (option (b),
        # 2026-10-22): the joint gate refused this seed's own draw and the
        # plan is the first candidate after it that the gate accepted.
        # PRINTED BY CODE, NOT LINE BY LINE (stage 4, 2026-11-16): a refused
        # candidate can carry a finding on hundreds of lines, and printing
        # each made one plan's output pass 100,000 characters. The line
        # says, per code, how many lines, which lines and one detail; the
        # plan's own `choices.seed_redraw` keeps every finding.
        if "seed_redraw" in the_plan["choices"]:
            print("  SEED REDRAW: " + json.dumps(
                seed_redraw_summary(the_plan["choices"]["seed_redraw"]),
                sort_keys=True))
        # DECLARED, OUT LOUD. Silence here would make `plan --seed=3` and
        # `plan --seed=3 --relation=type:rime riche` look identical on a run
        # where the relation happens not to change the sampled shape — the
        # byte-identical shape `_say_relation` was written to end one verb
        # over.
        # A GROUP'S OWN RELATION WINS (`Mandate.relation_of`), so a group the
        # request typed beside a song-wide `--relation` is named as the
        # exception it is, never folded into "every group" (BB8, #519).
        _own = {k: v for k, v in (the_plan.get("relations") or {}).items()
                if the_plan.get("relation") and v != the_plan["relation"]}
        if the_plan.get("relation") and _own:
            print(f"  RELATION: every mandated group is judged under "
                  f"{the_plan['relation']!r} — DECLARED, not sampled — "
                  f"except {len(_own)} group(s) the request chose: "
                  + "; ".join(f"{k} under {v!r}" for k, v in _own.items())
                  + ". No group draws a type of its own.")
        elif the_plan.get("relation"):
            print(f"  RELATION: every mandated group is judged under "
                  f"{the_plan['relation']!r} — DECLARED, not sampled; no "
                  f"group draws a type of its own.")
        elif the_plan.get("relations"):
            _chosen = [r for r in the_plan["choices"]["relations"]["groups"]
                       if r["chosen_from"] == "declared"]
            _n = len(the_plan["relations"])
            print(f"  RELATION: each of the {_n} mandated group(s) is judged "
                  f"by its own type alone ({len(_chosen)} chosen by the "
                  f"request, {_n - len(_chosen)} drawn).")
        else:
            print("  RELATION: this plan mandates no group, so no type is "
                  "judged.")
        if the_plan.get("functions"):
            print(f"  ROSTER: {', '.join(the_plan['functions'])} — an "
                  f"ALLOW-LIST, checked against each function's own "
                  f"`requires` before any shape was drawn.")
            if the_plan.get("functions_unused"):
                print(f"    NOT USED by this seed's draw: "
                      f"{', '.join(the_plan['functions_unused'])} — a roster "
                      f"permits, it does not compel.")
        m = the_plan["choices"]["meter"]["value"]
        print(f"  METER: {m['beats']}/{m['unit']} as "
              f"{tuple(m['groups'])} -- "
              f"{the_plan['choices']['meter']['chosen_from']}; "
              f"subdivision {the_plan['subdivision']}, "
              f"{the_plan['choices']['bars_per_line']} bar(s) per line")
        # A section whose scheme its kind's first section already says is
        # named once after the others (`scheme_rows`, 2026-11-30).
        for _row in PLN.scheme_rows(the_plan["choices"]["schemes"]):
            print(_row)
        print(f"  GROUPS : {the_plan['groups']}")
        print(f"  RETURNS: {the_plan['returns'] or '(none)'}")
        # No plan has drawn a density since 2026-10-04 (rhymes tie only line
        # ends); a plan file written before then still prints its own.
        _dn = the_plan["choices"].get("density")
        if _dn:
            print(f"  DENSITY: binding cap {_dn['binding_cap']} — "
                  f"{_dn['chosen_from']}")
        _au = the_plan["choices"].get("audible")
        if _au:
            print(f"  AUDIBLE: {_au['audible']} of {_au['end_bound']} "
                  f"end-bound group(s) require a schema heard as "
                  f"END RHYME (nucleus and coda agree at the line end: "
                  f"{', '.join(sorted(set(_au['audible_names']))) or 'none'}); "
                  f"{_au['bare']} on the bare default; "
                  f"{len(_au['inaudible'])} on a relation heard as "
                  f"something else ("
                  f"{', '.join(sorted(set(_au['inaudible']))) or 'none'}). "
                  f"{len(_au['unclassified'])} explicit class/type declaration(s) "
                  f"outside this schema-only inventory ("
                  f"{', '.join(sorted(set(_au['unclassified']))) or 'none'}). "
                  f"A record, not a gate (M-192); no relation is drawn: "
                  f"a bare group is judged against EVERY relation, coarse "
                  f"and schema, and stands in any its pairs support.")
        # M-112: the mandate's own weight on each section, said out loud.
        # The series' third song cleared every gate with a chorus binding
        # 23 of ~31 sung tokens and nothing had disclosed the share — it
        # was a number a session computed by hand, which is the
        # private-instrument shape standing rule 3 ends. A DISCLOSURE,
        # not a gate: the ceiling needs a calibration the corpus cannot
        # yet give (no corpus mandates), so nothing here refuses.
        _shares = PLN.bound_token_share(the_plan)
        if _shares:
            print("  BOUND  : distinct bound words / token capacity, per "
                  "section (a disclosure — no calibrated ceiling exists):")
            # A row its kind's first section already says is named once
            # after the table (`bound_share_rows`, 2026-11-30).
            for _row in PLN.bound_share_rows(_shares):
                print(_row)
        print()
        print(the_plan["writer_brief"])
        print()
        if fill:
            # THE ONE DEFINITION OF SUNG TEXT, and this verb was the SIXTH
            # holdout from it (2026-08-23, `MISSING.md` M-83). It read the
            # draft with a bare `open()` + `if l.strip()`, so `[SECTION]`,
            # `#` and `--- TITLE:` all counted as LYRIC -- and the plan's
            # own `writer_brief`, printed six lines above this one, tells
            # the writer to lay the song out in exactly those sections. A
            # draft that follows the brief was refused BY THE LINE COUNT,
            # naming the draft ("declares 18 ... carries 24") for a
            # miscount this reader made (doctrine 20). `render_song` takes
            # the same list, so the performance-order artifact -- the
            # no-private-instruments deliverable -- would have printed the
            # headers as sung lines. `load_lyric_lines` also carries the
            # strict decode, so an undecodable draft now refuses by name
            # rather than through a third inline `encoding="utf-8"`.
            try:
                draft_lines = read_input(fill)
            except UndecodableLyricFile as e:
                _refuse(str(e))
            except OSError as e:
                _refuse(f"cannot read the draft: {e}")
            try:
                bp = PLN.fill_plan(the_plan, draft_lines)
            except PLN.PlanRefused as e:
                _refuse(str(e))
            payload, what = bp, "completed blueprint"
            # THE SONG, PERFORMANCE ORDER — the copy-paste artifact is
            # the system's output (no-private-instruments rule,
            # 2026-08-18): headers from each section's own measurements,
            # every line written out in full, returns included verbatim.
            if catalog_form:
                print("  Draft rendering; writing grade pending.")
            print("  THE SONG, PERFORMANCE ORDER:")
            print()
            print(PLN.render_song(the_plan, draft_lines))
        else:
            payload = the_plan
            what = "plan (line slots empty -- the writer is outside)"
        if out_path:
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=1, sort_keys=True)
                fh.write("\n")
            print(f"  WROTE {what} -> {out_path}")
        else:
            print(json.dumps(payload, indent=1, sort_keys=True))
        _lyric_result(**_lexicon_kw(), status="planned", exit=0,
                      multiword_relations=PLN.multiword_relations(the_plan),
                      plan_lines=the_plan["total_lines"],
                      plan_version=the_plan["plan_version"])
        print()
        if fill:
            print("  GRADE IT: " + PLN.grading_command(
                the_plan, draft_path=fill,
                bp_path=out_path or "BP.json", input_format=input_format))
        else:
            # M-58 ITEM 4: THE ONE COMMAND THE PLANNER TELLS A WRITER TO
            # RUN MUST RUN. On the plan-first path `--out=` writes a PLAN,
            # and `song` reads a BLUEPRINT — so the old single GRADE IT
            # line named a file `song` refuses. The honest instruction is
            # two steps: fill (the same plan invocation, which re-derives
            # the identical plan because a plan is a pure function of its
            # seed, plus --fill/--out — that run also renders the song and
            # writes the blueprint), then grade against the blueprint.
            import shlex as _shlex
            _refill = [f"python3 lyric_harness.py plan --seed={seed}"]
            _refill.extend(_catalog_selection_args(catalog_form) if catalog_form else
                           [f"--form={form}"] if form else [])
            if nlines:
                _refill.append(f"--lines={nlines}")
            if relation:
                _refill.append(_shlex.quote(f"--relation={relation}"))
            if group_types_raw:
                _refill.append(
                    _shlex.quote(f"--group-types={group_types_raw}"))
            if funcs_raw:
                _refill.append(_shlex.quote(f"--functions={funcs_raw}"))
            if title:
                _refill.append(_shlex.quote(f"--title={title}"))
            if melody_raw:
                _refill.append(_shlex.quote(f"--melody={melody_raw}"))
            if narrative_raw:
                _refill.append(_shlex.quote(f"--narrative={narrative_raw}"))
            if want_raw:
                _refill.append(_shlex.quote(f"--want={want_raw}"))
            _refill.append(f"--input-format={input_format}")
            _refill.append("--fill=DRAFT.txt --out=BP.json")
            print("  GRADE IT — TWO STEPS on the plan-first path (the "
                  "file --out wrote is a PLAN; `song` reads a BLUEPRINT):")
            print("    1. write the draft to DRAFT.txt, then render and "
                  "get the blueprint:")
            print("       " + " ".join(_refill))
            print("    2. " + PLN.grading_command(
                the_plan, draft_path="DRAFT.txt", bp_path="BP.json",
                input_format=input_format))
    elif cmd == "partition":
        from quality import schemes as SC
        src = args[1:]
        lines = _lyric_source(src, "partition", input_format)
        if lines is None:
            lines = src
        g = rhyme_graph(lex, lines, decl)
        # The graph numbers lines from 0 and a cover's groups are 1-based
        # line numbers. Passed straight through, line 0 was written to the
        # last line's place, so a draft rhymed in pairs printed as the
        # enclosed scheme (bug hunt 2026-11-20, finding 36).
        cov = SC.Cover(n_lines=len(lines),
                       groups=[sorted(v + 1 for v in c) for c in g["cliques"]])
        part = cov.to_partition()
        print(f"lines {len(lines)}   cliques {len(g['cliques'])}   "
              f"(edges: ANY admittable relation at its cut — one "
              f"partition over the union of the relations, not one per "
              f"relation)")
        if part is None:
            print("  NO LETTER SCHEME EXISTS for this text.")
            print("  The maximal cliques OVERLAP, so no assignment of one "
                  "letter per line can represent it (doctrine 2). The graph "
                  "is the object; a letter scheme is a lossy projection and "
                  "here the projection does not exist.")
            for v, cs in g["overlapping_nodes"].items():
                print(f"    L{v+1} ({g['endwords'][v]}) in cliques {cs}")
            return
        code = SC.canonical(part)
        c = SC.coordinates(code)
        print(f"  canonical RGS: {code}")
        print(f"  letters:       {SC.label(code)}")
        print(f"  sounds {c.n_sounds}  block sizes {c.block_sizes}  "
              f"singletons {c.singletons}")
        print(f"  max span {c.max_span}  mean span {c.mean_span}  "
              f"crossings {c.crossings}  nestings {c.nestings}  "
              f"adjacencies {c.adjacencies}")
        n = len(lines)
        print(f"  this is ONE of B({n}) = {SC.bell(n):,} partitions of "
              f"{n} lines")
        named = SC.identify(code)
        _un = ("UNNAMED — and the harness says so rather than snapping to "
               "the nearest named scheme")
        print(f"  identified as: {named or _un}")

    elif cmd == "cycle":
        from fractions import Fraction as _F
        from quality import meter as MT
        spec = args[1] if len(args) > 1 else "4/4"
        if spec.count("/") != 1 or not all(spec.split("/")):
            _refuse(f"cycle wants a time signature as N/D; got {spec!r}",
                    detail=["usage: cycle N/D [a+b+c]"])
        num, den = spec.split("/")
        groups = tuple(int(x) for x in args[2].split("+")) if len(args) > 2 \
            else ()
        cy = MT.Cycle(pulses=_F(num), unit=int(den), groups=groups)
        print(f"  cycle {spec}   pulses {cy.pulses}  unit {cy.unit}")
        print(f"  bar duration: {cy.pulses}/{cy.unit} = "
              f"{_F(cy.pulses, cy.unit)} whole notes (exact rational, so "
              f".125/1 through 64/32 and fractional numerators all hold)")
        pg = cy.pulse_groups()
        print(f"  pulse groups: {pg if pg else 'NONE DECLARED'}")
        if pg is None:
            n = int(cy.pulses) if cy.pulses.denominator == 1 else 0
            if n:
                print(f"    {spec} admits {MT.n_compositions(n):,} ordered "
                      f"groupings ({', '.join('+'.join(map(str, c)) for c in list(MT.compositions(n))[:4])}"
                      f", ...). The harness returns None rather than asserting "
                      f"one -- a conventional grouping is a CONVENTION and is "
                      f"labelled as such by conventional_grouping().")
                print(f"    conventional: {cy.conventional_grouping()}")

    elif cmd == "relations":
        from quality import relations as RL
        from quality.phonology import get as _getphon
        rest, lang, want = args[1:], "eng", None
        keep = []
        for a in rest:
            if a.startswith("--lang="):
                lang = a.split("=", 1)[1]
            elif a.startswith("--schema="):
                want = a.split("=", 1)[1]
            else:
                keep.append(a)
        # Blank lines are KEPT: relations.py derives the stanza frame from
        # them (its P8 fix), and five schemas declare frame="stanza". Stripping
        # them first -- which every other verb here does -- would silently put
        # the whole text in stanza 0 and make those five unreachable.
        # `encoding="utf-8"` for `load_lyric_lines`'s reason, not its
        # reading: this verb genuinely cannot call it (blank lines are
        # load-bearing here, see above), but it read the same UTF-8
        # corpus through a locale-dependent decode. 169 of the
        # `corpus/song/*.txt` files hold non-ASCII bytes, so under
        # `LC_ALL=C` this raised UnicodeDecodeError rather than reading
        # a curly apostrophe.
        #
        # `read_lyric_text` 2026-08-15, for the same reason one step on: the
        # decode was right and it was a SECOND SPELLING of a rule that now
        # has one definition, so this verb alone turned an undecodable file
        # into a raw `UnicodeDecodeError` at exit 1 after every sibling had
        # learned to refuse it. What that function does NOT do is drop blank
        # lines -- it returns the text -- so the split and the filtering below
        # stay here, where the stanza frame needs them.
        #
        # AND THE `[MARK]` ROWS ARE KEPT TOO, 2026-08-22, which is the half of
        # M-39 the stanza commit left open. `is_apparatus_line` deleted them
        # BEFORE `build_stream` was called, so this verb ground on blank lines
        # alone and a lyric that marks its sections and prints no blank line
        # refused here while the null panel -- whose readers see the marks --
        # framed the same text seven ways. `relation_ground` above is the one
        # place that rule now lives; see its comment for which apparatus kinds
        # carry a coordinate and which are still dropped.
        ground = relation_ground(
            [l.rstrip() for l in read_lyric_text(keep[0]).splitlines()], lang)
        raw = ground.lines
        lines = ground.verse_lines
        phon = _phonology_or_refuse(lang)
        if lang == "eng":
            # The grade's own relation reader: a word whose pronunciations
            # differ in length is read, not skipped (`_relation_phonology`).
            from quality.revise import _relation_phonology
            phon = _relation_phonology()
        # `--voices` is the aside rule this run declared; under reader scheme
        # v2 the English stream cuts its words under it, as `line_anchors`
        # does (v1's stream read no aside rule here, and still does not).
        if lang == "eng" and voices:
            from quality.phonology.eng import English
            phon = English(fallback=phon.fallback, readings=phon.readings,
                           strip_parens=False,
                           syllable_disputes=phon.syllable_disputes)
        # `stanzas=` IS THE PAGE'S OWN GROUND WHERE THE PAGE HAS ONE (M-39,
        # 2026-08-22), and `stanzas=None` -- NOT the pre-computed derivation --
        # where it does not.  Until this entry the line read
        #
        #     stanzas=RL.stanzas_from_blank_lines(raw)
        #
        # which is the identical VALUE and a different CLAIM: passing a list
        # records `Frames.stanza_source = 'declared'`, so a text printing no
        # blank line at all handed the five `frame="stanza"` schemas an
        # all-zero vector labelled as the caller's declaration, and they ran
        # over one frame and printed a number.  `relations_null._stream_of`
        # carried the same line and it is what collapsed the whole null panel.
        # `stanza_source` now names WHICH of the three answers happened on
        # this text -- `printed_breaks`, `none` (refused whole), or
        # `build_stream`'s own `blank_lines`/`none` -- and the verb prints it,
        # because a fallback nobody can see is the laundering this closed.
        st = RL.build_stream(raw, phon, sections=ground.sections,
                             stanzas=ground.stanzas,
                             stanza_source=ground.stanza_source,
                             line_status=ground.line_status,
                             exclude_status=ground.exclude_status)
        # --schema= IS A SUBSTRING FILTER OVER THE POPULATION THE TWO COUNTS
        # BELOW ARE TAKEN FROM, and an unmatched value used to filter all ~~77~~ ~~78~~ ~~80~~ 79
        # schemas out and print `schemas finding something: 0   refusing on a
        # capability eng does not have: 0` at exit 0 -- the SAME SHAPE as a
        # genuine null, wrapped in the two paragraphs about how to read these
        # counts, and reachable by no other flag (no filter gives ~~25/26~~
        # 23/31 on this repo's own fixture -- REPINNED 2026-08-22 by M-39's
        # second half, which found that `quality/fixtures/song.txt` prints
        # three marks `grid.MARK_OPENS_GROUP` does not declare, so its stanza
        # ground is now REFUSED WHOLE and the five `frame="stanza"` schemas
        # refuse on it. The superseded pair is kept in view because what the
        # sentence needs is a number no flag can produce, and both are).
        # Two changes, and they are different fixes:
        #
        #   * A FILTER THAT SELECTED NOTHING REFUSES. It is not a null and
        #     must not be printed in a null's shape.
        #   * THE FILTER IS DISCLOSED ON EVERY RUN, matched or not, because
        #     `found`/`refused` are counts over a POPULATION and a count
        #     whose denominator was silently changed is doctrine 91's defect
        #     exactly. The filter stays a substring match on purpose -- it is
        #     how `--schema=rhyme` reaches a family -- so saying HOW MANY of
        #     the ~~77~~ ~~78~~ ~~80~~ 79 it selected is the only way a reader can tell a narrow
        #     filter from a wide one.
        all_schemas = list(RL.all_schemas().values())
        selected = [s for s in all_schemas
                    if not want or want.lower() in s.name.lower()]
        if want and not selected:
            _refuse(
                f"--schema={want!r} matched 0 of {len(all_schemas)} relation "
                f"schemas. It is a SUBSTRING match on the schema NAME, not a "
                f"schema id, and a filter that selects nothing is refused "
                f"rather than reported as a null: `schemas finding "
                f"something: 0` would be the same sentence this verb prints "
                f"about a text that genuinely carries no named relation. The "
                f"vocabulary is:\n"
                + textwrap.fill(", ".join(sorted(s.name for s in all_schemas)),
                                width=74, initial_indent="      ",
                                subsequent_indent="      "))
        print(f"  phonology {lang}   lines {len(lines)}   "
              f"units {len(st.units)}   UNREADABLE tokens "
              f"{len(st.unreadable)}")
        # THE TWO COORDINATES THE PAGE SUPPLIED, SAID OUT LOUD (M-39). An
        # instrument that found nothing and one that never looked must not
        # print the same thing, and until 2026-08-22 this verb printed neither
        # -- it ground on blank lines it could not name and dropped the marks
        # before it looked.
        sup = st.supply("stanza")
        print(f"  section coordinate: {ground.marks} [MARK] row(s) and "
              f"{ground.breaks} `---` row(s) KEPT (excluded from the token "
              f"stream, not deleted), {ground.dropped} apparatus row(s) "
              f"dropped; {len({u.section for u in st.units})} distinct "
              f"Unit.section over the units")
        if ground.refused_marks:
            print(f"  stanza ground: REFUSED WHOLE — "
                  f"{', '.join(ground.refused_marks)} — the text prints a "
                  f"[MARK] `quality/grid.MARK_OPENS_GROUP` does not declare, "
                  f"and a ground built from the marks it CAN read would "
                  f"silently merge the groups that one opens. The five "
                  f"frame=\"stanza\" schemas REFUSE below rather than "
                  f"quantify over a frame that is wrong about a mark; the "
                  f"blank lines are NOT substituted, because nothing has "
                  f"checked that they agree with the marks (doctrine 45).")
        elif ground.marks and ground.stanza_source == "none":
            print(f"  stanza ground: NONE — the text prints "
                  f"{ground.marks} [MARK] row(s) and not one of them opens a "
                  f"group, so its own marks placed no boundary. The blank "
                  f"lines are not asked instead: that would answer a fact "
                  f"about the marks with a different instrument.")
        else:
            print(f"  stanza ground: {st.frames.stanza_source} — "
                  f"supply('stanza') {sup.state}, {sup.n} distinct stanza(s)"
                  + ("" if ground.stanza_source else
                     "  [FALLBACK: the page printed no break of any kind — "
                     "no [MARK] that opens a group, no `---` row and no "
                     "blank line between stanzas — so this reader declared "
                     "nothing and the name above is `build_stream`'s own "
                     "derivation]"))
        print(f"  schema filter: "
              + (f"{want!r} — {len(selected)} of {len(all_schemas)} "
                 f"schemas asked (SUBSTRING match on the name). The two "
                 f"counts below are over those {len(selected)}, not over the "
                 f"registry"
                 if want else
                 f"NONE DECLARED — all {len(all_schemas)} schemas asked"))
        if st.unreadable:
            print(f"    dropped: {[u for u in st.unreadable[:8]]}"
                  f"{' ...' if len(st.unreadable) > 8 else ''}")
        found = refused = 0
        scope = {}
        burdens = []            # (schema name, search_burden) for FIRING ones
        for sch in selected:
            out = RL.realise(sch, st)
            if isinstance(out, RL.Refusal):
                refused += 1
                if want:
                    print(f"  REFUSED {sch.name}: needs "
                          f"{out.capability} — {out.detail}")
                continue
            hits = [i for i in out if i.verdict is True]
            if hits:
                found += 1
                # M-15 CLOSED: the schema now declares which traditions cite
                # it, so the verb can say whether a hit is IN TRADITION or
                # only a rule-shape match (doctrine 43/45).
                sc = RL.tradition_scope(sch, lang)
                tag = {"in_tradition": "", "cell_cited": "[SOURCE SILENT] ",
                       "rule_shape": "[RULE SHAPE ONLY] ",
                       "unsourced": "[UNSOURCED SCHEMA] "}.get(sc, "")
                scope[sc] = scope.get(sc, 0) + 1
                # Doctrine 56, asked of the schemas that actually FIRED --
                # the burden behind THESE counts, not a whole-registry
                # average that no printed number was obtained under.
                burdens.append((sch.name, RL.search_burden(sch, st)))
                print(f"  {tag}{sch.name}  ({len(hits)} instance(s))")
                for t in getattr(sch, "traditions", ())[:2]:
                    print(f"      canon {getattr(t, 'source', '?')}: "
                          f"{getattr(t, 'name', t)}")
                for i in hits[:4]:
                    print(f"      {_rel_show(st, i)}")
        print(f"  schemas finding something: {found}   "
              f"refusing on a capability {lang} does not have: {refused}")
        print("  TWO THINGS THESE COUNTS ARE NOT:")
        # `RL.search_burden(schema, stream)` takes TWO arguments; this call
        # site passed ONE, inside a blanket `except Exception` that turned the
        # resulting TypeError into `burden = None` -- which renders as the
        # clause below simply not being there. So the doctrine 56 disclosure
        # this paragraph PROMISES ("`search_k` is now consumed") had never
        # once run, on any input, and nothing reported that. The handler is
        # GONE rather than narrowed: `search_burden` already catches the one
        # exception its own enumeration raises (`NoReferent`, per rule), and
        # every schema counted here has already had `realise` enumerate the
        # same spans without raising, so anything thrown from this line is a
        # programming error and belongs in the open. Doctrine 48 -- a
        # principle that lives only in prose gets followed exactly as often
        # as someone remembers it, and a handler that cannot tell a bug from
        # a capability gap is what let this one survive unnoticed.
        loci = sum(b["members"] for _, b in burdens)
        searched = sum(b["searched"] for _, b in burdens)
        worst = max(burdens, key=lambda t: t[1]["mean_k"], default=None)
        # loci and `searched` are the same kind of count and may be summed;
        # mean_k is NOT averaged across schemas (doctrine 79 -- never sum
        # what asks different things of a reader). The heaviest schema is
        # NAMED, because that is the one whose bare rate is quoting the null
        # back at itself.
        burden = (f"{loci} member span(s) over {len(burdens)} firing "
                  f"schema(s), {searched} of them reached by a search over "
                  f"more than one hypothesis; heaviest {worst[0]!r} at "
                  f"mean_k {worst[1]['mean_k']:.2f}, max_k "
                  f"{worst[1]['max_k']}") if burdens else ""
        print("   1. EVIDENCE. These are INSTANCES. `search_k` is now "
              "consumed — `search_burden()` reports the hypotheses per locus"
              + (f", here {burden}" if burden else "") + " — but a count "
              "obtained by search still needs a null under the SAME search "
              "(doctrines 56/61). `quality/relations_null.py` is that null, "
              "and it found `line_permutation` to be the IDENTITY MAP for "
              "every schema with no bounded line-distance placement, and "
              "`internal rhyme` to sit BELOW chance at lift 0.897.")
        print("   2. CLAIMS ABOUT A TRADITION — unless the row says so. "
              f"scope: {scope}. `traditions` is now sourced on "
              f"{sum(1 for _s in RL.REGISTRY.values() if _s.traditions)} of "
              f"{len(RL.REGISTRY)} schemas (M-15 closed), so a hit is labelled IN TRADITION, "
              "[RULE SHAPE ONLY], [SOURCE SILENT] where the citing canon "
              "entry names no tradition, or [UNSOURCED SCHEMA]. When 'Middle "
              "Chinese end rhyme (同用 group)' fires on English the RULE "
              "SHAPE matched and the tradition did not (doctrine 43); the "
              "row is printed and labelled, never hidden. NOTE: every "
              "citation resolves to RHYME_CANON.md inside this repo — the "
              "graph is closed, see quality/RESULTS_REGISTER_AUDIT.md.")

    elif cmd == "grid":
        from quality import grid as GR
        bp = _blueprint_or_refuse(lambda p: json.load(open(p)), args[1])
        song = _blueprint_or_refuse(_grid_song, GR, bp,
                                   _reraise=(GR.UnknownFunction,))
        secs, lines = song.sections, song.lines
        total = sum(s.bars for s in secs)
        print(f"  sections {len(secs)}  bars {total}  lines {len(lines)}")
        for s in secs:
            g = s.meter.groups or "none declared"
            print(f"    {s.name:<12} bars {s.bars:>3}  "
                  f"{s.meter.beats}/{s.meter.unit}  groups {g}")
        u = GR.uniformity(song)
        print(f"  uniformity: {u}")
        findings = GR.stanza_lock(song)
        if not findings:
            print("  STANZA LOCK: not fired — the song is not one shape "
                  "repeated")
        for f in findings:
            print(f"  [{f.code}] {f.message}")
            if f.evidence:
                print(f"      {f.evidence}")
        pp = GR.phrase_profile(song)
        print(f"  phrase profile: {pp}")
        from quality.tempo import report as timing_report
        print(_blueprint_or_refuse(timing_report, song))

    elif cmd == "fit":
        # `grid` says how many BARS a section has. This says whether the WORDS
        # go in them: MISSING.md G-1/G-2/G-3, and the first reader `Line.beat`
        # and `Line.duration` have ever had.
        #
        # --subdivision N is a DECLARED coordinate and there is no default.
        # Without it the slot questions REFUSE rather than assuming a
        # sixteenth-note grid -- the same refusal `meter.pulse_groups` makes
        # about an undeclared 7/8.
        #
        # --isochronous IS A MEASUREMENT SWITCH AND IT WAS REACHABLE BY LUCK.
        # It declares the assumption that the pulses are evenly spaced, which
        # is what lets the slot questions be asked at all; without it 16
        # placements on this repo's own fixture answer NO_SETTING. It is a
        # BARE presence flag standing between two flags that take values, so
        # `--isochronous=true` is the natural guess and `"--isochronous" in
        # args` is simply False for it. Measured on `fit quality/fixtures/
        # song.blueprint.json --subdivision 2`: `--isochronous=true` and the
        # one-letter typo `--isochronus` were each BYTE-IDENTICAL to omitting
        # the flag (md5 a5ae7335..., all three), exit 0, 16 NO_SETTING
        # refusals restored -- and the string "isochron" appeared NOWHERE in
        # the report either way, so there was nothing to read even for a
        # reader who went looking. Three fixes, and the third is the one that
        # matters: refuse the `=` spelling, refuse the typo, and STATE THE
        # COORDINATE unconditionally.
        from quality import fit as FT
        sub_arg = _flag_value(args, "--subdivision")
        sub = _subdivision_or_refuse(
            FT, sub_arg,
            "lyric_harness.py fit --subdivision, an explicit decision "
            "by whoever ran the command")
        isochronous = _bare_flag_or_refuse(
            args, "--isochronous", "that the pulses are evenly spaced in "
            "time (there is no audio and no tempo here, so isochrony is an "
            "ASSUMPTION and never a measurement)")
        _no_unknown_flags_or_refuse(
            _strip_flag(_strip_flag(
                [a for a in args[2:] if a != "-v"], "--subdivision"),
                "--isochronous", bare=True),
            ("--subdivision N", "--isochronous", "-v"), "fit")
        assume = FT.Isochrony(
            source="lyric_harness.py fit --isochronous, an explicit "
                   "assumption by whoever ran the command") \
            if isochronous else None
        song = _blueprint_or_refuse(FT.fit_song, args[1], subdivision=sub,
                                    assume=assume, strip_parens=not voices)
        print(f"  module: quality/fit.py — syllables against the pulses of "
              f"the bar they are declared in")
        print(f"  subdivision: "
              + (f"{sub.s} slot(s) per pulse, DECLARED" if sub else
                 "NONE DECLARED — the slot questions refuse rather than "
                 "assume one"))
        # THE SAME LINE THE SUBDIVISION HAS ALWAYS HAD, for the coordinate
        # standing next to it. Isochrony was named NOWHERE in this report, so
        # `--isochronous` silently taken and `--isochronous` silently dropped
        # printed the same header over different numbers.
        print(f"  isochrony: "
              + (f"ASSUMED, DECLARED at the command line — "
                 f"{assume.source}" if assume else
                 "NONE DECLARED — the placements that need an even pulse "
                 "answer NO_SETTING rather than assume one (there is no "
                 "audio and no declared tempo, so this is never a "
                 "measurement)"))
        print(FT.report(song, verbose="-v" in args))
        print("\n  WHAT THIS LAYER CANNOT BE ASKED, AND WHY")
        for q, why in FT.UNANSWERABLE:
            print(f"    X {q}")
            print(f"        {why}")

    elif cmd == "function":
        # SECTION FUNCTION, WHICH IS NOT SECTION NAME. "chorus2" and "verse1"
        # are strings; `Section.function` is the declared coordinate, and an
        # absent one REFUSES. The three CLI flags below are declarations by
        # whoever ran the command -- the same standing as `fit --subdivision`
        # -- and they exist because a blueprint that predates the coordinate
        # cannot be made to answer any other way without inferring, which is
        # the one thing this layer is built not to do.
        from quality import grid as GR
        bp = _blueprint_or_refuse(
            lambda path: json.load(open(path, encoding="utf-8")), args[1])
        decls = []
        fnspec = _flag_value(args, "--function", eq_only=True)
        if fnspec:
            byname = {}
            for pair in fnspec.split(","):
                if ":" not in pair:
                    # WAS `print(...); return` -- a refusal at EXIT 0, which
                    # a caller in a pipeline reads as a pass over a blueprint
                    # nothing was declared on. Same for the one below.
                    _refuse(f"--function wants SECTION:FUNCTION, got "
                            f"{pair!r}")
                k, v = pair.split(":", 1)
                byname[k.strip()] = v.strip()
            # THE VALUE, MEMBERSHIP-TESTED AT THE PARSE SITE. `grid.
            # as_function` already refuses an undeclared function and names
            # the whole 21-word vocabulary, and it did so from inside
            # `song_from_blueprint` as an `UnknownFunction` traceback at exit
            # 1. Asking it HERE separates the two cases
            # `_blueprint_or_refuse`'s `_reraise=` exists to keep apart: a
            # bad value TYPED ON THIS COMMAND LINE is a flag refusal like
            # `--fallback`'s, while a bad value DECLARED IN THE BLUEPRINT
            # FILE is a defect in that file's own coordinate and still
            # raises, uncaught, exactly as that helper's docstring requires.
            for k, v in sorted(byname.items()):
                try:
                    GR.as_function(v)
                except GR.UnknownFunction as e:
                    _refuse(f"--function={k}:{v} — {e}")
            for s in bp.get("sections", []):
                if s["name"] in byname:
                    s["function"] = byname[s["name"]]
            unknown = sorted(set(byname) - {s["name"]
                                            for s in bp.get("sections", [])})
            if unknown:
                _refuse(f"--function names no such section: {unknown}. The "
                        f"blueprint declares: "
                        f"{sorted(s['name'] for s in bp.get('sections', []))}")
            decls.append(f"function of {sorted(byname)} declared on the "
                         f"command line, not read from the blueprint")
        title = _flag_value(args, "--title", eq_only=True)
        if title:
            bp["title"] = title
            bp.pop("title_draw", None)   # a given title is not a drawn one
            decls.append("title declared on the command line")
        hooks = list(bp.get("hooks", ()))
        for a in args[2:]:
            if a.startswith("--hook="):
                hooks.append(a.split("=", 1)[1])
                decls.append("hook declared on the command line")
        song = _blueprint_or_refuse(_grid_song, GR, bp,
                                   _reraise=(GR.UnknownFunction,))
        key = GR.rime_cmudict(lex) if "--rhyme-key=cmudict" in args else None
        _bind_blueprint_catalog(lex, bp)
        rep = GR.song_function_report(song, hooks=hooks, rhyme_key=key,
                                      selected_roles=getattr(lex, "catalog_placement_roles", ()))
        p = rep["profile"]
        print("  module: quality/grid.py — Section.function, the returns, "
              "the hook")
        for d in decls:
            print(f"  DECLARED AT THE CLI: {d}")
        print(f"  rhyme key: "
              + (getattr(key, "declared_name", "cmudict") if key else
                 "NONE DECLARED — 'did the rhyme scheme survive the return' "
                 "stays CANNOT TELL (use --rhyme-key=cmudict)"))
        print(f"  form: {' -> '.join(x or 'UNDECLARED' for x in p['form'])}")
        for named in p.get("function_names", []):
            print(f"  function name: section {named['section_index'] + 1} "
                  f"{named['section']!r}: {named['tradition']}::{named['name']} "
                  f"-> {named['function']}"
                  + (f" ({named['specialised_as']})" if named['specialised_as'] else ""))
        print(f"  declared {p['declared']}/{len(song.sections)} sections   "
              f"bars until first chorus: {p['bars_until_first_chorus']}")
        print(f"  convention: {rep['convention']}")
        print(f"  asked {rep['asked']}  answered {rep['answered']}  "
              f"refused {rep['refused']}"
              + ("   (three counts, never one — doctrine 79)"
                 if rep["refused"] else ""))
        for f in rep["findings"]:
            print(f"  [{f.code}] {f.message}")
            if f.evidence:
                print(f"      {f.evidence}")
        for r in rep["refusals"]:
            print(f"  REFUSED {r.code}: {r.message}")
            if getattr(r, "evidence", ""):
                print(f"      {r.evidence}")
        for row in GR.contrast_lines(rep.get("contrast")):
            print(f"  {row}")
        # What the convention expects of these sections that nothing above
        # asked (#676): in none of the three counts, and said so here rather
        # than left for the reader to infer from a label.
        for gap in rep.get("not_asked", ()):
            print(f"  NOT ASKED {gap.code}: {gap.message}")
            print(f"      {gap.evidence}")
            if gap.code == "EFFECT_NOT_VERIFIED":
                from quality.function_disclosure import NOT_VERIFIED_FROM_TEXT
                print(f"      {NOT_VERIFIED_FROM_TEXT}")
        for fn, rets in rep["returns"].items():
            for a, b, ret in rets:
                print(f"  -- {fn}: {a.name} -> {b.name}")
                for row in ret.describe().splitlines():
                    print(f"     {row}")
        links = rep["line_relations"]
        print(f"  line relations: {links['state']} ({links['count']}); {links['basis']}")
        for link in links["rows"]:
            print(f"    {link['kind']}: L{link['call']} -> L{link['response']} "
                  f"[source: {link['source']}]")
            for role in ("call", "response"):
                voice = link[role + "_voice"]
                print(f"      {link[role + '_role']}" + (f" ({voice})" if voice else "")
                      + f": {link[role + '_text']}")

    elif cmd == "refrain":
        # The A-1 notation: a CAPITAL is a line that must come back VERBATIM,
        # a lowercase one only has to rhyme. A villanelle whose second refrain
        # drifted by one word passes the rhyme partition, passes the band, and
        # is a broken villanelle -- which this repo could not say until
        # `parse_refrain` existed, and could not ASK until now.
        from quality import schemes as SC
        if len(args) < 2:
            print("  refrain NOTATION|FORM [FILE]")
            print(f"  named forms: {', '.join(sorted(SC.REFRAIN_FORMS))}")
            return
        spec, how = _refrain_spec_or_refuse(args[1], SC.REFRAIN_FORMS)
        sch = SC.parse_refrain(spec)
        print("  module: quality/schemes.py — parse_refrain / RefrainScheme")
        print(f"  READ AS: {how}")
        if args[1] in SC.REFRAIN_FORMS:
            print(f"  named form: {args[1]!r}")
        print(f"  {sch.describe()}")
        pairs = sch.repeat_pairs()
        print(f"  REPEAT pairs the notation REQUIRES: {len(pairs)}"
              + ("   — inside a verse each of these is a band violation "
                 "(doctrine 3); here it is the requirement, which is why the "
                 "identity partition is kept separate from the rhyme one"
                 if pairs else " — this scheme states rhyme only"))
        for a, b, lab in pairs:
            print(f"    {lab}: L{a} == L{b}")
        if len(args) > 2:
            lines = read_input(args[2])
            print(f"  checked against {args[2]}: {len(lines)} line(s) vs "
                  f"{sch.n_lines} declared")
            bad = sch.check_identity(lines)
            if not bad:
                print("  every declared refrain returned VERBATIM")
            for lab, i, j, kind, msg in bad:
                print(f"  [{kind}] {msg}")

    elif cmd == "readability":
        from quality import readability as RD
        lines = RD.read_lines(args[1])
        rep = RD.report(lex, lines)
        for f in rep["findings"]:
            print(f"  [{f.severity.upper()}] {f.code}: {f.message}")
            if f.evidence:
                print(f"      {f.evidence}")
        # THREE COUNTS, and they were never being printed: this line read
        # `refusals {len(rep.get('refusals', []))}` and `report()` has no
        # `refusals` key, so the verb printed `refusals 0` on every text it
        # has ever been run on -- including a Barnes file where 2,401 of
        # 16,179 line ends are refusals. Doctrine 79's own rule broken in the
        # rendering of the module that exists to enforce it.
        n = rep["lines_countable"]
        ref = rep["lines_unreadable_final"]
        print(f"  countable line ends {n}   read {n - ref}   REFUSED {ref}"
              f"   ({ref / n:.2%})" if n else f"  countable line ends 0")
        print(f"    by cause: {rep['lines_unreadable_final_token']} the whole "
              f"end word, {rep['lines_unreadable_final_piece']} the LAST "
              f"piece of a compound")
        # AND WITH `--fallback` DECLARED, THE TWO LINES ABOVE ARE NOT ENOUGH.
        # "read" there means "the harness produced phones", and once a
        # fallback is consulted that silently becomes "produced OR INVENTED
        # phones". On corpus/song/eng_hall_william_barnes.txt the line-end
        # refusals fall 2298 -> 476 at `--fallback=low` and the word-token
        # refusal rate falls 18.29% -> 5.26%, and 8,784 of the readings that
        # bought that fall came from the LETTER layer, whose phones no
        # dictionary entry supplied -- which quality/test_g2p.py §10 measures
        # as answering Shakespeare's own real refusals wrong 50.0% of the
        # time against 5.1% for the derived layers, 9.8x, which is why `high`
        # is the shipped default. The falling rate is the only thing this
        # verb has ever printed. The middle column is what it cost, and
        # doctrine 79 says the two are never one number.
        #
        # WHY THE MIDDLE COLUMN IS THE DERIVATION, AND NOT AN ARTIFACT OF
        # WHICH SHIM `Fallback` HAPPENS TO BE BUILT OVER. `Lexicon.__init__`
        # wraps `_DictionaryOnlyLexicon` -- bare `entries`, none of
        # `transcribe_word`'s own `-s`/`'d`/`in'` reductions -- and it has to,
        # because `Fallback.read` calls back into `transcribe_word` and the
        # real object would recurse. Counting against THAT boundary would
        # charge every plural and every `crown'd` to the fallback: readings
        # this harness already had before anyone declared one, reported as
        # derivations, and the middle column would then be measuring the
        # recursion guard rather than the flag. `lexicon_three_counts` does
        # not use the shim. It counts against `quality.g2p._NoFallbackView`,
        # which runs THIS class's `transcribe_word` with `g2p_fallback` set
        # to None -- so column one is exactly what this Lexicon read before
        # the flag, and column two is exactly what the flag added to it.
        #
        # WORD TOKENS, NOT LINE ENDS -- A DIFFERENT POPULATION, WHICH IS WHY
        # THE LABEL SAYS SO AND WHY A SENTENCE IS PRINTED AHEAD OF THE
        # NUMBERS RATHER THAN GLUING THEM TO THE TWO ABOVE. Those two count
        # LINE ENDS as `line_readability` judges them, and it judges a
        # hyphenated compound on its LAST PIECE — `threshing-floor` is READ
        # there because `floor` reads, and `hill-zide` REFUSES there because
        # `zide` does not, neither of them on the token as a whole.
        # `transcribe_word` judges the whole token, so `a-bed` refuses to it
        # while the line ending in it reads above. Measured on the Barnes
        # file with the fallback OFF: 414 line ends are READABLE to the two
        # lines above and REFUSED to these three, every single one of the 414
        # hyphenated (`a-bed`, `Jack-daw`, `Year-clock`), and the reverse
        # direction is 0. So a reader who subtracted one from the other would
        # be measuring the hyphen rule and calling it a fallback effect.
        # AN EXACT REFINEMENT IS NOT AVAILABLE FROM THIS FILE: it needs
        # `quality/readability.py` to expose the LAYER each per-line record
        # was read at, which is that module's to add and is recorded as the
        # follow-up rather than reached across for here.
        if lex.g2p_fallback is not None:
            # `Lexicon.__init__` imported `quality.g2p` to build the very
            # `Fallback` this gate tests for, so passing the gate guarantees
            # the module is already in `sys.modules` and this import is a
            # dict lookup. With no `--fallback` the gate is False, nothing
            # here is imported, tokenized, counted or printed, and the verb
            # is byte-identical to what it was before this block existed.
            from quality.g2p import (format_three_counts,
                                     lexicon_three_counts)
            print("  A DIFFERENT POPULATION FROM THE TWO LINES ABOVE — DO "
                  "NOT SUBTRACT. Those count LINE ENDS, and a hyphenated "
                  "end word is READ there when its LAST PIECE reads; these "
                  "count EVERY WORD TOKEN, and refuse the token whole.")
            _words = [w for _l in lines
                      for w in line_tokens(_l, strip_parens=lex.strip_parens,
                                           scheme=_scheme_of(lex))]
            for _out in format_three_counts(
                    lexicon_three_counts(lex, _words), what="word tokens"):
                print(_out)

    elif cmd in ("brief", "verify", "revise", "song", "finish", "tryline"):
        from quality import loop as LP
        from quality.revise import Reviser
        from quality.schemes import NoMandate
        from quality import schemes as SC
        from quality.revise import (ReviseDeclaration, RHYME_FINDINGS,
                                    draft_fingerprint)

        # `finish DRAFT --seed=N` — THE WORKING ORDER'S LAST STEP AS ONE
        # DOOR (`MISSING.md` M-154, owner's directive 2026-08-28: "go,
        # start on the seam"). The failure it closes is not that any layer
        # was wrong — it is that the revise loop was a step a writer COULD
        # RUN, and every layer of enforcement downstream of that word
        # "could" was disclosure: M-150's gate makes an unconverged song
        # SAY SO when presented, and nothing made the loop run at all.
        # `finish` is the route with no such seam: the mandate, the
        # blueprint and the subdivision are read off the PLAN the seed
        # names (the one artifact that records what was asked for —
        # doctrine 1, the same read `lyric_grade` does), the revise loop
        # runs to a STOP CONDITION, and the rendered song exists ONLY past
        # one — a suspended run (exit 4) emits the writer's question and
        # no render, structurally, because the render call sits after the
        # loop's return. ~~The two-tier ban rides in for free: the loop's
        # MANDATORY_PURSUE holds banned-pair lines open, so a draft whose
        # rhymes are on the ban cannot converge onto them — the "banned
        # pairs are unskippable" stamp made mechanical.~~ ENDED 2026-10-04
        # (owner's ruling): MANDATORY_PURSUE is empty, banned pairs are
        # reported as notes and hold no line open.
        finish_plan = None
        finish_seed = None
        if cmd in ("finish", "tryline"):
            from quality import plan as PLN2
            # THE PLAN IS THE ONE STATEMENT OF THE METER LAYER AND OF THE
            # MANDATE, so a second spelling of either on this command line
            # is refused rather than reconciled — the same "this reader
            # will not choose between them" `_mandate_arg` gives two
            # mandate spellings of one cover.
            for _banned, _why in (
                    ("--blueprint", "the plan derives the blueprint from "
                                    "the draft (`fill_plan`)"),
                    ("--subdivision", "the plan declares its own"),
                    ("--isochronous", "a meter-layer assumption beside a "
                                      "plan-declared meter is a second "
                                      "statement of it"),
                    ("--groups", "the plan's rhyme web IS the mandate"),
                    ("--returns", "the plan's return classes ARE declared"),
                    ("--cliques", "a derived cover beside the plan's "
                                  "declared one grades a different song"),
                    ("--structures", "declare structures through `song`/"
                                     "`revise`; the planner samples its "
                                     "own"),
                    ("--relations", "the plan's per-group draw is carried; "
                                    "declare a group's kind with --group-types")):
                if any(a == _banned or a.startswith(_banned + "=")
                       for a in args):
                    _refuse(f"{_banned} on `finish` — {_why}",
                            detail=["`finish` re-derives the plan from "
                                    "--seed and the SAME declarations "
                                    "`plan` takes, then reads the mandate "
                                    "and the meter off that artifact "
                                    "(doctrine 1: one statement, read "
                                    "twice, never restated)",
                                    "declare a different shape by "
                                    "declaring a different plan — the "
                                    "flags are --form, --lines, "
                                    "--relation, --group-types, "
                                    "--functions, --title, --narrative"])
            _fseed = _flag_value(args, "--seed")
            _fform = _flag_value(args, "--form") or None
            _fnlines = _flag_value(args, "--lines")
            # `--relation` here is the PLAN declaration (it silences the
            # per-group draw), consumed before `_mandate_arg` can read the
            # same spelling as a mandate coordinate — it comes back through
            # the plan artifact, which is the point.
            _frel = _flag_value(args, "--relation", eq_only=True)
            _fgtypes = _flag_value(args, "--group-types")
            _ffuncs = _flag_value(args, "--functions")
            _ftitle = _flag_value(args, "--title")
            _fmelody = _flag_value(args, "--melody")
            args = _strip_flag(args, "--melody")
            _fnarr = _flag_value(args, "--narrative")
            _fwant = _flag_value(args, "--want")
            for _f in ("--seed", "--form", "--lines", "--relation",
                       "--group-types", "--functions", "--title",
                       "--narrative", "--want"):
                args = _strip_flag(args, _f)
            if _fseed is None:
                _refuse("finish requires --seed=N — the plan is the "
                        "mandate's one statement, and a plan is a pure "
                        "function of its seed",
                        detail=["usage: finish DRAFT --seed=N "
                                "[--form=NAME] [--lines=N] "
                                "[--group-types=JSON] "
                                "[--functions=a,b,c] [--title=TEXT] "
                                "[--narrative=off|ATOM,ATOM/JUNCTION,...] "
                                "[--propose=stub|replay:PATH|defer:PATH|"
                                "call:MODULE:FACTORY] [--pursue=CODE,CODE] "
                                "[--profile=NAME]",
                                "every declaration given to `plan` must be "
                                "given here too, or a DIFFERENT plan is "
                                "graded — the same contract lyric_grade "
                                "states"])
            try:
                finish_seed = int(_fseed)
                finish_plan = PLN2.make_plan(
                    seed=finish_seed,
                    **({"song_form": catalog_form} if catalog_form else {}),
                    form=_fform,
                    lines=int(_fnlines) if _fnlines is not None else None,
                    relation=_frel,
                    group_types=_parse_group_types_flag(_fgtypes),
                    title=_ftitle,
                    narrative=_parse_narrative_flag(_fnarr),
                    melody=_parse_melody_flag(_fmelody),
                    wants=[w for w in str(_fwant or "").split(";") if w.strip()],
                    functions=[x for x in (_ffuncs or "").split(",")
                               if x.strip()] or None)
            except PLN2.PlanRefused as e:
                _refuse(str(e))
            except ValueError:
                _refuse("finish --seed and --lines take integers")

        # `--pursue=CODE,CODE` — WHICH NOTES THE LOOP KEEPS WORKING ON.
        # Omitted, `pursue` is empty and every run reads exactly as it did
        # before this flag existed. `ReviseDeclaration.pursue` carries the
        # argument for why this is a declaration and not a re-typing of
        # `MODAL_RHYME` to a flag.
        _raw = _flag_value(args, "--pursue")
        args = _strip_flag(args, "--pursue")
        _pur = None
        if _raw is not None:
            _pur = [c.strip().upper() for c in _raw.split(",") if c.strip()]
            # A code this loop can never brief is a REFUSAL, not a no-op: a
            # silently-inert coordinate is what `--propose=bogus` and
            # `--fallback=bogus` already refuse to be, and a writer who
            # mistypes one would otherwise be told the draft is clean by a
            # loop that was never looking (doctrine 1/20).
            unknown = [c for c in _pur if c not in RHYME_FINDINGS]
            if unknown:
                _refuse(f"--pursue names {', '.join(unknown)}, which "
                        f"`brief()` cannot offer a candidate field for",
                        detail=["pursuable codes are the ones in "
                                "quality.revise.RHYME_FINDINGS, because those "
                                "are the findings a Brief answers with a "
                                "field: " + ", ".join(sorted(RHYME_FINDINGS)),
                                "a code outside that set would keep the loop "
                                "asking on a line it has no move for, and "
                                "spend every round reaching ROUND_LIMIT."])
        # ONLY `revise` RUNS A LOOP, so only `revise` can pursue anything —
        # FIXED 2026-08-15, and this was MY defect from the commit that added
        # the flag. `pursue` is read by `revise_loop` and by nothing else, so
        # on `brief`/`verify`/`song` it was inert. Worse than inert: the
        # disclosure below printed anyway, telling a caller "the loop keeps
        # asking on a line carrying one" on three verbs that run no loop at
        # all. A silent no-op is doctrine 1; a no-op that ANNOUNCES itself as
        # working is that plus a false statement in the report a writer reads.
        # `--propose` already had exactly this refusal one flag over — "only
        # `revise` runs a proposer" — so the shape was written, and this flag
        # was added to the shared block without it.
        if _pur and cmd not in ("revise", "finish"):
            _refuse(f"--pursue={','.join(_pur)} on `{cmd}` — only `revise` "
                    f"and `finish` run a loop, and `pursue` is read by "
                    f"`revise_loop` alone",
                    detail=["`brief` reports what it finds and asks for "
                            "nothing; `verify` grades one revision and its "
                            "gate is deliberately UNCHANGED by pursuit; "
                            "`song` runs no loop. On all three this flag "
                            "would change no output.",
                            "run `revise FILE MANDATE --pursue=...` instead."])
        # `--max-rounds=N` / `--attempts=N` — THE LOOP'S BUDGET, A DECLARED
        # CHOICE AND NOT A CONSTANT SOMEONE ELSE PICKED (2026-08-28, with
        # the `finish` verb). `ReviseDeclaration.max_rounds` and
        # `.attempts_per_line` have been declared coordinates since the
        # loop was written and reachable from this command line by NOTHING
        # — the `--blueprint`-before-2026-08-11 species, on the two knobs
        # that decide what a run COSTS. A chat-driven writer answering
        # questions one turn at a time wants small rounds; a CI check wants
        # the render path proven at one grade's price. `--attempts=0` is
        # legal ON PURPOSE: it is the "question never put at all" case the
        # tier-1 dead-end disclosure already names (a declared coordinate
        # with no floor), and a round that asks nothing reaches NO_PROGRESS
        # honestly — the loop still briefs, still stops, still refuses to
        # call the draft finished.
        _mr_raw = _flag_value(args, "--max-rounds")
        _at_raw = _flag_value(args, "--attempts")
        _bt_raw = _flag_value(args, "--backtrack")
        args = _strip_flag(args, "--max-rounds")
        args = _strip_flag(args, "--attempts")
        args = _strip_flag(args, "--backtrack")
        if (_mr_raw is not None or _at_raw is not None
                or _bt_raw is not None) \
                and cmd not in ("revise", "finish"):
            _which = ("--max-rounds" if _mr_raw is not None
                      else "--attempts" if _at_raw is not None
                      else "--backtrack")
            _refuse(f"{_which} on `{cmd}` — only `revise` and `finish` run "
                    f"a loop, and the budget is the loop's own coordinate",
                    detail=[f"`{cmd}` grades what it is handed in one pass; "
                            f"a round budget on it would change no output, "
                            f"and saying so is the point"])
        _rd_kw = {}
        if _pur:
            _rd_kw["pursue"] = frozenset(_pur)
        try:
            if _mr_raw is not None:
                _rd_kw["max_rounds"] = int(_mr_raw)
                if _rd_kw["max_rounds"] < 1:
                    _refuse(f"--max-rounds={_mr_raw} — a loop that may run "
                            f"no round at all is not a loop, it is `brief`",
                            detail=["1 is the smallest budget that still "
                                    "asks; `brief FILE MANDATE` is the verb "
                                    "that only reports"])
            if _at_raw is not None:
                _rd_kw["attempts_per_line"] = int(_at_raw)
                if _rd_kw["attempts_per_line"] < 0:
                    _refuse(f"--attempts={_at_raw} — a negative attempt "
                            f"count declares nothing")
            if _bt_raw is not None:
                _rd_kw["backtrack_width"] = int(_bt_raw)
                if _rd_kw["backtrack_width"] < 0:
                    _refuse(f"--backtrack={_bt_raw} — a negative width "
                            f"declares nothing")
        except ValueError:
            _refuse("--max-rounds, --attempts and --backtrack take "
                    "integers")
        rdecl = ReviseDeclaration(**_rd_kw) if _rd_kw else None
        rv = Reviser(lex=lex, decl=decl, rdecl=rdecl, writing=True)
        if _pur:
            print(f"  PURSUING {len(_pur)} note code(s) beyond the flags: "
                  f"{', '.join(sorted(_pur))} — the loop keeps asking on a "
                  f"line carrying one, and `verify()` is UNCHANGED: it still "
                  f"gates on new FLAGS alone, so a pursued note can ask for a "
                  f"revision and still cannot reject one (doctrine 7)")

        # `--blueprint=`/`--subdivision`/`--isochronous`: THE SAME THREE
        # DECLARED COORDINATES the `fit` verb already reads, wired here for
        # the first time. `Reviser.brief`/`.verify` and `revise_loop` have
        # taken `blueprint=`/`subdivision=`/`assume=` since the meter and
        # song-function layers were folded into their finding set -- but
        # nothing on this command line could ever hand them one, so every
        # run through here was rhyme-and-floor only, silently, no matter
        # what the Python API supported. Omit `--blueprint` and nothing
        # changes; these three verbs behave exactly as they did before this
        # existed.
        from quality import fit as FT
        bp_path = _flag_value(args, "--blueprint", eq_only=True)
        # `--profile` — THE COMPARATOR EVERY SCORE BELOW IS READ UNDER, and
        # it was reachable on `scheme` and on nothing else — WIRED 2026-08-15.
        # `Reviser.brief`, `.verify` and `revise_loop` have ALL taken
        # `profile=` since they were written, and `_matrix` forwards it to
        # `best_score` — the same parameter `scheme --profile` rebinds. No
        # CLI spelling reached any of the four verbs that grade a draft, so
        # the one flag that changes what every number MEANS was API-only.
        # `revise` printed the coordinate anyway (`COMPARATOR: profile=
        # declared default`), which is a report naming a setting its own
        # caller could not set. Same shape as `--blueprint` before
        # 2026-08-11: built, tested, and unreachable.
        rv_profile = _flag_value(args, "--profile")
        if rv_profile is not None:
            _value_in_vocabulary_or_refuse(
                "--profile", rv_profile, PROFILES,
                "The profile rebinds the CHANNEL WEIGHTS every score in this "
                "report is computed under, so an unrecognised name cannot "
                "fall through to the default ones -- that is a silent "
                "comparator substitution (doctrine 1).")
        sub_arg = _flag_value(args, "--subdivision")
        subdivision = _subdivision_or_refuse(
            FT, sub_arg,
            # On `song` and `finish` the connector sends the plan's own
            # subdivision (lyric_grade and a seeded lyric_revise take no
            # `subdivision` field), so the source says where it came from.
            ("the subdivision the plan declared"
             if cmd in ("song", "finish") else
             "the `subdivision` declared to lyric_check, lyric_verify or "
             "lyric_revise, an explicit decision by whoever made the call"))
        # THE SAME `=`-SPELLING HOLE `fit` HAD, on the same flag, three verbs
        # wide: `--isochronous=true` was stripped from `args` by the
        # `_FLAG_NAMES` pass below (its base matches) and then read by
        # `"--isochronous" in args` as absent, so the assumption was consumed
        # and dropped in one pass.
        assume = FT.Isochrony(
            source="lyric_harness.py brief/verify/revise --isochronous, an "
                   "explicit assumption by whoever ran the command") \
            if _bare_flag_or_refuse(
                args, "--isochronous",
                "that the pulses are evenly spaced in time (there is no "
                "audio and no tempo here, so isochrony is an ASSUMPTION and "
                "never a measurement)") else None

        # A METER COORDINATE DECLARED WITH NO METER TO CHECK — 2026-08-15.
        # `--subdivision`/`--isochronous` are coordinates OF THE METER LAYER,
        # and meter rides `--blueprint`. Given without one they were accepted,
        # consumed, and dropped: MEASURED byte-identical, md5 202b23ce64 for
        # `brief FILE --groups=...` with each of them and without. That is the
        # exact sentence `_no_unknown_flags_or_refuse` refuses on one line
        # up -- a flag silently not read leaves a report that looks like one
        # you never asked for -- so the answer is the same one.
        # AND `song` DECLARES ITS BLUEPRINT POSITIONALLY, so the predicate is
        # "no blueprint reaches the meter layer", NOT "no `--blueprint=` was
        # typed". Asking the narrower question refused `song BP LYRIC
        # --subdivision N` -- a command whose blueprint is sitting in
        # `args[1]` -- on the one verb of the four that always has one. Caught
        # by the battery, not by the check that shipped with the guard: §29
        # tested `song --blueprint=` and never tested `song --subdivision`,
        # which is the same "a check that cannot fail" this lane is about,
        # one layer up.
        if (bp_path is None and cmd != "song"
                and (sub_arg is not None or assume is not None)):
            _which = "--subdivision" if sub_arg is not None else "--isochronous"
            _refuse(f"{_which} was declared and no --blueprint was",
                    detail=["it is a coordinate of the METER check, and meter "
                            "is only asked when a blueprint is declared "
                            "(omitting one drops meter AND song-function).",
                            "declare `--blueprint=B` too, or drop the flag: "
                            "leaving it in produces a rhyme-and-floor report "
                            "byte-identical to one that never carried it."])

        # `--propose=stub|replay:PATH|defer:PATH|call:MODULE:FACTORY` — read here with
        # the other three flags and RESOLVED inside the `revise` branch, so a
        # spelling that cannot be honoured refuses AFTER the mandate refusal
        # rather than ahead of it (doctrine 20 again: `revise FILE` with no
        # mandate must
        # print the missing-mandate refusal first, and `quality/test_verbs.py`
        # §6 pins the refusal to line 1).
        #
        # `eq_only`, the same reasoning `--fallback` records: `stub`,
        # `replay:PATH` and `call:M:F` are all bare words and `--propose
        # replay:x FILE.txt` would give a following-token reader nothing to
        # distinguish a value from a filename.
        #
        # REFUSED ON THE OTHER THREE VERBS RATHER THAN IGNORED. `brief`,
        # `verify` and `song` do not run a proposer at all — they grade a
        # draft that already exists — so accepting the flag there and doing
        # nothing with it would be a silent no-op on a flag whose entire
        # subject is who wrote the words. That is the "silent downgrade"
        # this flag's own shape exists to refuse.
        propose_spec = _flag_value(args, "--propose", eq_only=True)
        if (propose_spec is not None and cmd == "tryline"
                and not propose_spec.startswith("defer:")):
            _refuse(f"--propose={propose_spec} on `tryline` — a pre-flight "
                    f"runs no proposer; the one value it takes is defer:PATH",
                    detail=["`--propose=defer:PATH` names the deferred state "
                            "whose CURRENT draft the question is asked "
                            "against — the draft the loop's open brief was "
                            "issued on — which is the only way a pre-flight "
                            "stays truthful past the loop's first accepted "
                            "answer (`MISSING.md` M-303)",
                            "stub, replay: and call: are proposers, and "
                            "nothing in this verb writes a line"])
        if propose_spec is not None and cmd not in ("revise", "finish",
                                                    "tryline"):
            _refuse(f"--propose={propose_spec} on `{cmd}` — only `revise` "
                    f"and `finish` run a proposer",
                    detail=[f"`{cmd}` grades a draft it is handed; nothing in it "
                     f"writes a line, so this flag would have had no effect "
                     f"and saying so is the point (it is not ignored)",
                     "`revise FILE MANDATE --propose=...` is the verb that "
                     "drives quality/loop.py"])
        propose_spec = propose_spec or "stub"
        song_counts = None

        # WHICH FILE IS WHICH — doctrine 79, and the half of the refusal only
        # this frame can supply. `quality/revise.py`'s message carries both
        # COUNTS ("blueprint declares 16 line(s), 4 were handed to the loop")
        # and neither PATH, correctly: it is a library, it was handed a list
        # of strings and a blueprint object, and it was never told what the
        # command line called them. A caller fixes a count mismatch by editing
        # one of two files and has to be told WHICH TWO, so the paths are
        # collected here as each verb reads its own arguments and printed
        # under the refusal. Order matters and is the message's own: the side
        # that DECLARES first, the side that was HANDED IN after it.
        sides = []
        if bp_path:
            sides.append(("DECLARED  `blueprint`", bp_path))

        def _say_blueprint():
            """Printed only once a mandate spec is known to be present —
            with NO mandate this verb REFUSES immediately (doctrine 20) and
            that refusal has to be the FIRST thing printed, not buried under
            a disclosure about a layer that was never going to run either
            way (`quality/test_verbs.py` pins the refusal to line 1)."""
            if bp_path:
                # BOTH METER COORDINATES, NOT ONE — 2026-08-16. This banner
                # named `subdivision` in both states (declared, or refusing to
                # assume one) and said NOTHING about isochrony in either, so a
                # reader saw one meter coordinate disclosed and reasonably
                # read that as the set. It is not: `--isochronous` is the
                # OTHER one, and it moves the finding set. MEASURED on
                # `brief` over `quality/fixtures/song.txt` + the shipped
                # blueprint at subdivision 2 — it REMOVES the `NO_SETTING`
                # refusal and ADDS `EVEN_DIVISION_LANDINGS` and four
                # `TUPLET_REQUIRED`.
                #
                # AND `verify` IS WHY THIS IS A DISCLOSURE AND NOT A LOG LINE.
                # `verify` prints a verdict plus fixed/broken/untargeted/
                # modal_taken — a SET DIFFERENCE — and this flag moves the
                # BEFORE and AFTER drafts identically, so every finding it
                # adds or removes cancels. Measured byte-identical with and
                # without on a real pair where `--subdivision 2` DOES change
                # the verdict body, which is the positive control that the
                # plumbing works. So on this one verb the coordinate was READ,
                # was CHANGING the analysis, and could not be seen at all in
                # the output: not inert, and not visible either. Naming it
                # here is what makes the two runs distinguishable, and it is
                # doctrine 1 — an analysis states the coordinates it was run
                # under, including the ones whose effect cancels.
                # THE SUBDIVISION IN FORCE, NOT THE ONE SPELLED HERE
                # (`MISSING.md` M-203, 2026-09-03). This read `sub_arg` —
                # the `--subdivision` FLAG — and `finish` does not take that
                # flag: it builds the coordinate from the plan artifact two
                # dozen lines below, so every `finish` run printed "NO
                # SUBDIVISION DECLARED — the slot questions refuse rather
                # than assume one" while the loop graded under
                # `Subdivision(1)` and the slot questions were ANSWERED. The
                # same output carried both sentences: the MANDATE line one
                # line up says "the subdivision is the plan's own", and this
                # one said there wasn't one. Doctrine 1 — one fact, one
                # statement — and the wrong half was the one a reader takes
                # for the coordinate the analysis ran under.
                #
                # READ OFF THE OBJECT the loop is actually handed, which is
                # the same object on every path: `brief`/`verify`/`revise`
                # build it from `sub_arg` through `_subdivision_or_refuse`,
                # so this is byte-identical there, and `finish` builds it
                # from the artifact, which is the case this repairs. The
                # SOURCE travels with it (`_Sourced`), so the banner can say
                # where the number came from instead of implying the command
                # line.
                _sub_said = (f", subdivision={subdivision.s} "
                             f"({subdivision.source})" if subdivision
                             else ", NO SUBDIVISION DECLARED — the slot "
                                  "questions refuse rather than assume one")
                print(f"  BLUEPRINT: {bp_path} — meter and song-function "
                      f"join the rhyme/floor finding set"
                      + _sub_said
                      + (", ISOCHRONY ASSUMED — units evenly spaced across "
                         "the span, a declared assumption and never a "
                         "measurement (doctrine 4); every setting verdict "
                         "below is conditional on it"
                         if assume is not None else
                         ", no isochrony assumed — the setting questions "
                         "refuse (`NO_SETTING`) rather than divide the span "
                         "evenly on their own"))
            else:
                print("  BLUEPRINT: none declared — meter and song-function "
                      "are NOT asked; only rhyme and the slop floor are "
                      "(doctrine 20: this is a refusal on those two layers, "
                      "not evidence they are clean)")

        # `verify`'s [MANDATE] [lines] are POSITIONAL (`args[3]`, `args[4]`),
        # so a trailing `--blueprint=...` has to be pulled out of `args`
        # before that indexing runs, or it would be read as the targeted-
        # line spec instead of a flag. Consumed here, once, for all four
        # verbs sharing this branch. (`song`'s own blueprint is its OWN
        # positional argument, not `--blueprint=` -- see its branch below --
        # but it can still take `--subdivision`/`--isochronous` as trailing
        # flags, so it shares this same stripping pass.)
        _FLAG_NAMES = ("--blueprint", "--profile", "--subdivision",
                       "--isochronous", "--propose", "--unbriefed")
        #: The flags with NO following value to eat. `--isochronous` is a bare
        #: presence flag; `--propose` is `=`-only for the reason `--fallback`
        #: records (its values are bare words a following-token reader could
        #: not tell from a filename), so a space-separated `--propose stub`
        #: must not silently swallow `stub` and leave the default standing.
        _NO_VALUE = ("--isochronous", "--propose", "--unbriefed")
        if "--propose" in args:
            _refuse("--propose wants the `=` spelling: --propose=stub, "
                    "--propose=replay:PATH, --propose=defer:PATH, "
                    "--propose=call:MODULE:FACTORY",
                    detail=["a space-separated `--propose stub` cannot be told from "
                     "a positional argument that happens to be that word — "
                     "the same reason `--fallback` is `=`-only, and it is a "
                     "refusal rather than a swallowed token because the "
                     "swallowed token would leave the DEFAULT proposer "
                     "running under a command line that asked for another"])
        # CAPTURED BEFORE THE STRIP, because the loop below CONSUMES these
        # flags and a reader downstream would see an empty argument list and
        # conclude nobody declared anything (M-200's escape, and the first
        # draft of it read the cleaned list and silently found no reason).
        _unbriefed_reason = ""
        for _a in args:
            if _a == "--unbriefed":
                _refuse("--unbriefed wants the `=` spelling and a REASON: "
                        "--unbriefed='why this line was written by hand'",
                        detail=["a bare switch would let a run past the "
                                "brief gate with nobody's name on it, which "
                                "is the shape `fit.AssumedMeter` exists to "
                                "refuse"])
            if _a.startswith("--unbriefed="):
                _unbriefed_reason = _a.split("=", 1)[1].strip()
                if not _unbriefed_reason:
                    _refuse("--unbriefed= was given an EMPTY reason",
                            detail=["the reason is carried into the report "
                                    "and the ledger; an empty one is a bare "
                                    "switch wearing an `=`"])
        args, _skip = list(args), False
        cleaned = []
        for a in args:
            if _skip:
                _skip = False
                continue
            base = a.split("=", 1)[0]
            if base in _FLAG_NAMES:
                if "=" not in a and base not in _NO_VALUE:
                    _skip = True          # space-separated form: eat the value
                continue
            cleaned.append(a)
        args = cleaned

        # AND NOW REFUSE WHAT IS LEFT — 2026-08-15. Everything these four
        # verbs declare has been consumed above (`--blueprint`,
        # `--subdivision`, `--isochronous`, `--propose` here; `--pursue`
        # earlier; `--fallback`/`--voices` before any verb dispatched), so any
        # token still starting with `-` and not a mandate spelling is a flag
        # nobody read.
        #
        # `_no_unknown_flags_or_refuse` HAS EXISTED SINCE `--isochronus` was
        # caught in `fit`, and `fit` was its ONLY caller — one verb of 28.
        # Import reachability is not invocation reachability, at the guard
        # written for exactly this. What it cost on these four, MEASURED at
        # a3536ce by md5-ing the reports:
        #
        #   revise ... --propse=defer:PATH   BYTE-IDENTICAL to no flag at all,
        #     exit 0, no pending file, and THE STUB WROTE THE SONG. The
        #     deferred loop is the gate that refuses to advance without a
        #     writer; one missing letter selected a word-splicer instead, and
        #     nothing in the output said which had run.
        #   brief ... --blueprnt=BP          BYTE-IDENTICAL to no blueprint:
        #     meter AND song-function silently not asked, while the report's
        #     own disclosure line printed "BLUEPRINT: none declared".
        #   song ... --isochronus            BYTE-IDENTICAL, exit 3, on the
        #     verb a pipeline gates on.
        #
        # A near-miss spelling producing the SAME BYTES as omitting the flag
        # is the worst available shape: there is nothing to notice, and the
        # disclosure that would have told you goes on to deny the flag was
        # ever there.
        _no_unknown_flags_or_refuse(
            [a for a in args
             if a.split("=", 1)[0] not in ("--groups", "--returns",
                                           "--cliques", "--structures",
                                           "--relations", "--relation",
                                           "--group-types")],
            ("--blueprint=B", "--profile=" + "|".join(sorted(PROFILES)),
             "--subdivision N", "--isochronous",
             "--propose=stub|replay:PATH|defer:PATH|call:MODULE:FACTORY",
             "--pursue=CODE,CODE", "--groups=", "--returns=", "--cliques",
             "--structures=LABEL:NAME,...", "--relations=LABEL:NAME,...",
             "--group-types=JSON", "--relation=NAME"),
            cmd)

        def _mandate_arg(args, at, lines):
            """CLI spelling(s) -> anything `quality.schemes.mandate` accepts.

            `brief FILE ABAB` could only ever name a PARTITION, and the song
            in examples/ has no letter scheme at all — its cliques overlap,
            which doctrine 2 says is a structure with no letter
            representation. These two spellings are the ones a letter string
            cannot express.

            A THIRD GAP, FOUND BY USE RATHER THAN BY READING THE CODE —
            FIXED 2026-08-12. `quality.schemes.mandate`'s `returns=` parameter
            has, since it was written, been the ONLY way to say "these lines
            are the SAME LINE" — REQUIRE_RETURN, identity required, REPEAT is
            the requirement, not a violation (doctrine 3's second half).
            Nothing on this command line could ever reach it: `--groups=`
            builds a bare Cover, which defaults every pair to REQUIRE_RHYME
            (identity FORBIDDEN, REPEAT a violation), and `--cliques` derives
            its groups from OBSERVED rhyme rather than the writer's own
            declared repeat. A song with a verbatim chorus, declared either
            way from the CLI, had its own returning hook charged
            SCHEME_VIOLATION for being exactly identical — the one thing it
            was SUPPOSED to be. `examples/the_well_is_running_dry` hit this
            for real: `song ... --cliques` flagged its three-times-repeated
            chorus, and the fix could only be reached by dropping to the
            Python API and calling `SC.mandate(groups, returns=groups)`
            directly. `--returns=` closes that: same syntax as `--groups=`,
            same 1-based/';'-separated groups, but every group becomes a
            RETURN CLASS instead of a plain rhyme requirement.

            A FOURTH GAP, IN THE READER RATHER THAN IN THE VOCABULARY —
            FOUND BY WRITING A SONG THROUGH THE LOOP, FIXED 2026-08-15. The
            three spellings above were all reachable and only ONE OF THEM WAS
            EVER READ: the mandate came out of a single positional slot, so a
            second spelling on the same command line was never looked at.
            A song with ABAB verses AND a verbatim chorus needs both at once —
            `--groups=` cannot say "identity required" and `--returns=` cannot
            say "these merely rhyme" — and that is the ordinary shape of a
            popular song, not a corner case.

            IT FAILED TWO DIFFERENT WAYS, and the quiet one is the bad one.
            `song`/`brief`/`revise` read slot N and DROPPED the rest without a
            word: `song ... --groups=A --returns=B` was measured
            BYTE-IDENTICAL to `song ... --groups=A`, so a declared chorus was
            silently ungraded and the report said nothing. `verify` has a
            trailing line-number positional, so the unread flag reached
            `int()` instead and it refused with `invalid literal for int()
            with base 10: '--returns=1'` — the same defect wearing a crash.
            One coordinate, dropped in silence by three verbs and mis-blamed
            by the fourth; doctrine 1 says a declared coordinate is not
            silently outranked, and doctrine 20 says a refusal has to name its
            own cause.

            NOT COMBINABLE, and these REFUSE rather than pick a winner:
            `--cliques` with anything (it DERIVES its groups from observed
            rhyme, so what a writer additionally declared cannot be layered on
            a cover that was not declared at all — doctrine 14), a letter
            string with anything (a letter is a property of a LINE and cannot
            carry an overlapping return class — doctrine 2), and the same
            spelling handed in twice.

            -> (scheme, tail), where `tail` is the positionals that FOLLOW the
            mandate. It is returned rather than recomputed because removing a
            flag MOVES every positional after it, and `verify`'s targeted line
            numbers are one of them.
            """
            flags, tail = [], []
            for tok in args[at:]:
                if tok == "--cliques":
                    flags.append(("--cliques", None))
                elif tok.startswith("--groups="):
                    flags.append(("--groups=", tok.split("=", 1)[1]))
                elif tok.startswith("--returns="):
                    flags.append(("--returns=", tok.split("=", 1)[1]))
                elif tok.startswith("--structures="):
                    flags.append(("--structures=", tok.split("=", 1)[1]))
                elif tok.startswith("--relations="):
                    flags.append(("--relations=", tok.split("=", 1)[1]))
                elif tok.startswith("--group-types="):
                    flags.append(("--group-types=", tok.split("=", 1)[1]))
                elif tok.startswith("--relation="):
                    flags.append(("--relation=", tok.split("=", 1)[1]))
                else:
                    tail.append(tok)

            names = [n for n, _ in flags]
            if len(names) != len(set(names)):
                _refuse("the same mandate spelling was handed in more than "
                        "once, and this reader will not choose between them",
                        detail=[f"handed in: {' '.join(names)}"])
            # `--relation=` IS NOT A MANDATE SPELLING. It says nothing about
            # which lines answer which — it names the RELATION every group
            # is judged under — so it is split out here, after the duplicate
            # check has seen it and before the mutual-exclusion rules below,
            # which are about spellings that each declare a whole cover.
            # Leaving it in `flags` made `brief FILE AABB --relation=...`
            # refuse as "a letter scheme beside a flag", which is the rule
            # working on the wrong member.
            dflt = next((v for n, v in flags if n == "--relation="), None)
            flags = [(n, v) for n, v in flags if n != "--relation="]
            names = [n for n, _ in flags]
            if "--cliques" in names and len(flags) > 1:
                _refuse("--cliques cannot be combined with another mandate "
                        "spelling",
                        detail=["--cliques DERIVES its groups from the song's "
                                "own rhyme graph (source=derived, doctrine "
                                "14), so it is not a declaration another one "
                                "can be layered onto.",
                                "declare the whole mandate with --groups= "
                                "and/or --returns=, or hand in --cliques "
                                "alone."])
            if flags and not names:              # unreachable; keeps the pair honest
                _refuse("mandate flags were found and none was named")

            def _groups(raw, field):
                # 1-based, ';'-separated, MAY OVERLAP.
                #
                # MEMBERS ARE LEFT AS STRINGS since 2026-08-23 and the `int()`
                # that stood here is gone: a member may now name WHERE in its
                # line the requirement binds (`3.head`, `3.T2` —
                # `quality/slots.py`), and `int()` refused those in the
                # CLI's own words rather than the slot layer's. `mandate()`
                # is the one definition of what a member may be — it parses
                # a bare number and a placement alike, and refuses an unknown
                # placement by name — so parsing here would be a second
                # statement of it (doctrine 1). A bare number reaches
                # `_normalise_groups` and is int()ed there exactly as before.
                groups = [[x.strip() for x in g.split(",") if x.strip()]
                          for g in raw.split(";") if g.strip()]
                if reader_scheme == 'v2' or numbering is not None:
                    from quality.pronunciation import numbered_groups
                    try:
                        start_notices = len(lex._numbering_notices)
                        # A place past the end of its line is kept in a
                        # group, for the grade to flag, and refused in a
                        # return (`numbered_groups`).
                        groups = numbered_groups(groups, lines, lex, numbering,
                                                 returns=field == "returns")
                        if (numbering is not None or len(lex._numbering_notices) > start_notices) and any(
                                re.fullmatch(r'\d+\.T[1-9]\d*', str(m))
                                for g in groups for m in g):
                            numbered_mandate[field] = ';'.join(','.join(g) for g in groups)
                        for notice in lex._numbering_notices[start_notices:]:
                            print(notice)
                    except ValueError as e:
                        _refuse(f"{field}: {e}")
                return groups

            def _structs(raw):
                # --structures=B:kalevala-alliteration,A:qafiya — a group
                # LABEL (A, B, ...) or a 1-based group index, a colon, and
                # a catalog row name or world alias. SHIPPED BY THE
                # KALEVALA ADOPTION (2026-08-18): the registration deferred
                # this spelling to the first calibration on purpose, and
                # that calibration adopted. Validation is the catalog's —
                # an unknown name refuses through `_normalise_structures`
                # as NoMandate, naming the vocabulary's size.
                #
                # SPLIT ON A COMMA THAT STARTS A NEW ENTRY, NOT ON EVERY
                # COMMA (2026-08-24, `MISSING.md` M-103). TWO catalog rows
                # carry a comma INSIDE the name --
                # `Kalevala-alliteration-(strong,-closed-syllable)` and
                # `Kalevala-alliteration-(weak,-framed)` -- so a bare
                # `raw.split(",")` tore them in half and this flag refused a
                # row the catalog declares, naming the FRAGMENT:
                # `--structures entry '-closed-syllable)' has no ':'`. Two of
                # 58 rows were unreachable through the only spelling that
                # reaches them, and the refusal blamed the caller's syntax.
                #
                # A LABEL is a letter or a 1-3 digit index and is ALWAYS
                # followed by ':', so a comma that begins an entry is one
                # followed by `LABEL:`. Inside a row name a comma is followed
                # by '-' in both cases. CHECKED, not assumed: no row name in
                # the catalog contains the pattern this splits on
                # (`test_verbs.py` §45 asserts that over all 58).
                out = {}
                for part in re.split(r",(?=[A-Za-z0-9]{1,3}:)", raw):
                    part = part.strip()
                    if not part:
                        continue
                    if ":" not in part:
                        _refuse(f"`structures` entry {part!r} has no ':' — "
                                f"the spelling is LABEL:NAME (group label "
                                f"or 1-based index, then a catalog row "
                                f"name or alias)")
                    key, name = part.split(":", 1)
                    key = key.strip()
                    out[int(key) - 1 if key.isdigit() else key] = name.strip()
                return out

            def _rels(raw):
                # --relations=B:cynghanedd lusg,A:type:qafiya — a group
                # LABEL (A, B, ...) or a 1-based group index, a colon, and a
                # relation NAME. The name may itself carry a namespace
                # (`type:` / `schema:` / `class:`), which is why the split is
                # on the FIRST colon only: 26 of the 131 declarable names
                # live in two namespaces and M-37 made saying which one
                # mandatory, so `A:type:qafiya` has to survive the parse.
                # Validation is the vocabulary's — an unknown name refuses
                # through `_normalise_relations` as NoMandate.
                out = {}
                for part in raw.split(","):
                    part = part.strip()
                    if not part:
                        continue
                    if ":" not in part:
                        _refuse(f"--relations entry {part!r} has no ':' — "
                                f"the spelling is LABEL:NAME (group label "
                                f"or 1-based index, then a relation name, "
                                f"which may itself be namespaced as "
                                f"type:NAME / schema:NAME / class:NAME)")
                    key, name = part.split(":", 1)
                    key = key.strip()
                    out[int(key) - 1 if key.isdigit() else key] = name.strip()
                return out

            by = dict(flags)
            # THE MANDATE-LEVEL RELATION, declared ONCE for the whole song
            # (owner's instruction 2026-08-22, "wire Mandate.relations as
            # the default route"). It is not a fifth mandate SPELLING — it
            # declares nothing about which lines answer which — so it does
            # not join the mutual-exclusion rules above and instead rides
            # whatever cover the other flags built. `_finish` is the one
            # place it is applied, because every branch below returns a
            # different SHAPE and applying it per branch is four chances to
            # forget one (which is exactly how `relations=` came to be
            # dropped on the re-open path, `MISSING.md` M-50).

            def _finish(spec, rest):
                if dflt is None:
                    return spec, rest
                if spec is None:
                    # No mandate at all. The refusal that fires downstream is
                    # about the MANDATE, and it is the right one — a relation
                    # with no groups to speak about declares nothing.
                    return spec, rest
                return (SC.mandate(spec, n_lines=len(lines),
                                   default_relation=dflt),
                        rest)

            if not flags:
                # No mandate SPELLING: the mandate is the FIRST positional,
                # as it always was — a letter string, or None so the refusal
                # can fire. `_finish` is a no-op when no `--relation=` was
                # declared, so this path stays byte-identical.
                spec = tail[0] if tail else None
                return _finish(spec, tail[1:])
            if "--cliques" in by:
                # The song's OWN structure. `mandate_from_graph` marks it
                # source="derived", so the brief says out loud that its groups
                # band-pass BY CONSTRUCTION (doctrine 14).
                return _finish(rv.mandate_from_graph(lines), tail)
            st = _structs(by["--structures="]) if "--structures=" in by \
                else None
            rl = _rels(by["--relations="]) if "--relations=" in by else None
            gt = None
            if "--group-types=" in by:
                # THE WEBSITE'S PER-LINK TYPES: group N, the N-th group
                # `--groups=` writes (a repeated group counted again, as the
                # page numbers its links), is judged by registry type `type`
                # alone. The index is read by the planner's own definition,
                # which refuses a bad entry by name. The type rides ON its
                # group (M-35's edge label) below, before the mandate
                # collapses a repeated group: a label keyed after that
                # collapse refused a later type or moved it onto the next
                # surviving group (3PO, #519).
                from quality import plan as _PLN
                _gt = _parse_group_types_flag(by["--group-types="])
                try:
                    _by_label = _PLN.group_types_to_relations(_gt)
                except _PLN.PlanRefused as e:
                    _refuse(str(e))
                gt = {e["group"]: _by_label[SC.label((e["group"] - 1,))]
                      for e in _gt}
            if tail and not tail[0].lstrip("-").replace(",", "").isdigit():
                if set(by) <= {"--structures=", "--relations="} and set(by):
                    # A letter string WITH --structures= is expressible and
                    # NOT the conflict the refusal below closes: the letter
                    # fully determines the cover and its labels, and
                    # `structures` ANNOTATES those groups rather than
                    # declaring new ones. Built here because
                    # `Reviser.mandate()` forwards no structures= of its own
                    # — the same reason the returns spelling builds early.
                    # `--relations=` annotates the same way and joins the
                    # same branch (2026-08-22).
                    return _finish(SC.mandate(tail[0], n_lines=len(lines),
                                              structures=st, relations=rl),
                                   tail[1:])
                # A letter string BESIDE a flag. Refused rather than ignored:
                # silently dropping it is the very defect this block closes.
                _refuse(f"mandate {tail[0]!r} was handed in beside "
                        f"{' '.join(_as_field(n) for n in names)}, and a letter scheme cannot be "
                        f"combined with either",
                        detail=["a letter is a property of a LINE (doctrine "
                                "2), so it cannot carry an overlapping group "
                                "or a return class.",
                                "declare the whole mandate as `groups` and/or "
                                "`returns`."])

            g = _groups(by["--groups="], "groups") if "--groups=" in by else []
            r = _groups(by["--returns="], "returns") if "--returns=" in by else []
            for flag, val in (("--structures=", st), ("--relations=", rl)):
                if val is not None and not (g or r):
                    _refuse(f"{_as_field(flag)} was handed in with no groups to "
                            f"annotate — declare the mandate it speaks about "
                            f"(a letter scheme, `groups` and/or `returns`)")
            if gt is not None:
                far = sorted(k for k in gt if k > len(g))
                if far:
                    _refuse(f"`group_types` names group "
                            f"{', '.join(map(str, far))}, and `groups` "
                            f"sends {len(g)} group(s)",
                            detail=["a group is numbered by its place in "
                                    "`groups`, a repeated group counted "
                                    "again"])
                # A group on fewer than two lines mandates nothing, and
                # `_normalise_groups` lets it go FREE without a word -- which
                # took a chosen type with it (3PO, #519). A type someone chose
                # is refused by name, never discarded.
                lone = [k for k in sorted(gt)
                        if len({str(m).split(".")[0] for m in g[k - 1]}) < 2]
                if lone:
                    _refuse("`group_types` chooses a type for "
                            + "; ".join(f"group {k} ({','.join(g[k - 1])})"
                                        for k in lone)
                            + ", which names fewer than two lines",
                            detail=["a group binds two or more lines; a "
                                    "group on one line is free and carries "
                                    "no type"])
                g = [{"members": grp, "relation": gt[k + 1]} if k + 1 in gt
                     else grp for k, grp in enumerate(g)]
            # `--returns=` groups are REQUIRE_RETURN — identity REQUIRED,
            # REPEAT is the requirement and not a violation (doctrine 3's
            # second half). `--groups=` groups are plain REQUIRE_RHYME. Both
            # remain independent obligations: returns add no phantom rhyme
            # group, and may be the only declared requirement. A Mandate can
            # hold two different requirement kinds at once, and
            # `Reviser.mandate()` forwards no `returns=` of its own.
            if r:
                return _finish(SC.mandate(g, n_lines=len(lines),
                                          returns=r, structures=st,
                                          relations=rl),
                               tail)
            if st is not None or rl is not None or gt is not None:
                # --groups= with --structures= / --relations=: built here for
                # the same reason the returns branch builds here.
                return _finish(SC.mandate(g, n_lines=len(lines),
                                          structures=st, relations=rl), tail)
            return _finish(g, tail)              # --groups= alone, as before

        def _refuse_extra_positionals(verb, tail):
            """A positional after the mandate names nothing for brief/revise,
            and dropping it silently grades a mandate the writer did not
            state (`--groups=1,3 2,4` for `1,3;2,4`; `ABAB AABB`)."""
            if tail:
                _refuse(f"{verb} takes one mandate; unexpected positional "
                        f"argument(s) after it: {tail!r}",
                        detail=["join groups with ';' inside one "
                                "--groups= (quote it), and hand in one "
                                "letter scheme."])

        def _say_derived(m, n_lines=None, src=None):
            """Doctrine 14, out loud. A cover read off the rhyme graph is
            mutually band-passing BY CONSTRUCTION, so a clean rhyme result
            against it is an identity and not a verdict. `Mandate.describe`
            has said so since it was written; nothing printed it.

            THE `MANDATE:` LINE IS NO LONGER GATED ON DERIVED-NESS, AND THAT
            IS THE FIX OF 2026-08-22. It sat inside the `independent()`
            guard, so a DECLARED mandate — the ordinary case, `--groups=` —
            printed nothing at all about itself, and the only place a
            declared group's LABEL reached the page was inside a violation
            message about it. Measured on `quality/fixtures/song.txt`:
            `brief --groups=2,4` named `group A` exactly once, in
            `SCHEME_VIOLATION: ... group A ... ASSONANCE not rhyme`. When
            the default admit set widened to all four relations that pair
            began to SATISFY, the violation vanished, and with it every
            mention that a group had been declared — so a clean graded
            group and an ignored flag became the same page. That is
            doctrine 20 exactly: the report could not tell "asked and clean"
            from "never asked", and it was `quality/test_verbs.py` §6 going
            red that surfaced it, because that check was asserting on the
            violation text as its only evidence the group existed.

            What is gated on derived-ness is the WARNING below it, which is
            the only part that was ever about doctrine 14."""
            # BOTH SHAPES, because `--groups=` alone hands a bare LIST of
            # line-lists down this path and only grows a `Mandate` when
            # `--structures=` / `--relations=` is also given. Disclosing one
            # shape and not the other would leave the plainest call — the
            # one a writer actually types — as the silent one.
            #
            # AND FOR TWO DAYS IT DID, ONE FIELD IN (`MISSING.md` M-108).
            # The sentence above is about whether a mandate is MENTIONED and
            # both shapes mentioned one; what the bare-list branch never
            # said is HOW MUCH it declared. Measured on a four-line fixture:
            # `--groups=1,3;2,4` printed `2 group(s) declared` while the
            # identical cover with a `--returns=` beside it printed `2
            # group(s) over 4 lines, 2 mandated pair(s)`. So the mandated
            # PAIR COUNT — the numerator of doctrine 79's own triple, and
            # the only one of the three a report can state before grading —
            # was disclosed for the decorated call and withheld from the
            # plain one. It is ONE SHAPE now.
            if isinstance(m, (str, type(None))):
                return                     # a letter scheme: the page has it
            if hasattr(m, "groups"):
                _grps = list(m.groups)
                _lab = list(getattr(m, "labels", ()))
                _n, _src = m.n_lines, f"{m.source} ({m.origin})"
                _prs = m.pairs()
            elif isinstance(m, list) and m and isinstance(m[0], list):
                _grps, _lab = list(m), []
                _n, _src = n_lines, ("declared by the plan"
                                     if cmd in ("song", "finish")
                                     else "declared (`groups`)")
                # `Mandate.pairs` CALLED, never respelled. It is a pure
                # function of `.groups` and a bare cover has those, so the
                # count here and the count on the decorated call move
                # together by construction rather than by agreement
                # (doctrine 1) — a second spelling of "the pairs of a cover"
                # is how one report starts disagreeing with the other.
                _prs = SC.Mandate.pairs(types.SimpleNamespace(groups=_grps))
            else:
                return
            # A caller that did not hand the line count down gets the count
            # REFUSED by name rather than a zero, which would read as a
            # four-line song (doctrine 20).
            _over = f"{_n} lines" if _n is not None else "UNDECLARED lines"
            _head = (f"  MANDATE: {len(_grps)} group(s) over {_over}, "
                     f"{len(_prs)} mandated pair(s), source={_src}")
            while len(_lab) < len(_grps):          # A, B, C ... as the
                _lab.append(chr(65 + len(_lab)))   # report letters them
            # `group A`, UNQUOTED — the house spelling everywhere a group is
            # named in prose (`quality/loop.py`, `quality/propose.py`, the
            # violation messages), so a reader and a grep both find one form.
            _named = ", ".join(
                f"group {_lab[k]} = lines "
                f"{','.join(str(x) for x in sorted(grp))}"
                for k, grp in enumerate(_grps)) or "no groups"
            print(_head)
            print(f"           {_named} — GRADED WHETHER OR NOT ANYTHING IS "
                  f"SAID ABOUT THEM BELOW; silence here is a clean group, "
                  f"not an unasked question (doctrine 20)")
            if not (hasattr(m, "independent") and not m.independent()):
                return
            print("  NOT INDEPENDENT of the grader (doctrine 14): this cover "
                  "was read off the rhyme graph, so every group band-passes "
                  "BY CONSTRUCTION and a clean rhyme result here is an "
                  "identity. What it can still say is everything the band did "
                  "not decide — unreadable lines, REPEAT, the slop floor, and "
                  "the joint field at a pivot.")
            # THE PRINTING AS A CONTROL ON THE DERIVED COVER (M-28). The
            # compositor's indent ladder predicts a shared spelled rime at
            # 6.19x corpus-wide and is INDEPENDENT of the grader — the one
            # property `--cliques` cannot have — so whether the derived
            # cover reproduces the printing is worth a line whenever the
            # draft prints one. A disclosure about the CALL, never a
            # Finding: an indent can mark the rhyme GROUP or the rhyme
            # BEARER (opposite conventions in one typography), so a low
            # same-rate is a fact about the printing, not a defect.
            if src is not None:
                try:
                    _rows = read_input(src, with_indent=True)
                except (OSError, UndecodableLyricFile):
                    # best-effort re-read for a DISCLOSURE: a vanished or
                    # undecodable file cannot break the report that is
                    # already printing. Narrow on purpose — test_verbs §12
                    # pins the spine to exactly ONE broad handler, and this
                    # is not it.
                    _rows = []
                _ia = indent_agreement(getattr(m, "groups", []),
                                       [d for d, _t in _rows]) \
                    if _rows else None
                if _ia is not None:
                    _sr, _dr, _ns, _nd = _ia
                    print(f"  THE PRINTING (M-28): same-group pairs share "
                          f"the printed indent depth at {_sr:.0%} "
                          f"({_ns} pair(s)), cross-group at {_dr:.0%} "
                          f"({_nd}) — an independent channel the derived "
                          f"cover {'reproduces' if _sr > _dr else 'does not reproduce'}, "
                          f"disclosed and never graded (an indent can mark "
                          f"the group or the bearer).")
            if not m.is_partition():
                print(f"  NO LETTER SCHEME EXISTS: lines "
                      f"{m.overlapping_lines()} are in more than one group, "
                      f"and a letter is a property of a LINE (doctrine 2).")

        def _say_relation(m):
            """THE DECLARED RELATION, OUT LOUD (2026-08-22).

            MEASURED before this existed: `brief FILE --groups=1,2` and
            `brief FILE --groups=1,2 --relation=type:rime riche` on a draft
            the relation is SATISFIED by are BYTE-IDENTICAL, md5
            `9e8f3f418504`. That is the worst available shape and this file
            says so about `--isochronus` twelve hundred lines up: a caller
            who typed the flag and got a clean report cannot tell it was
            read from it being dropped, and the only run that would tell
            them is one where the draft happens to FAIL.

            So the coordinate is announced whenever one is declared, on the
            same argument `_say_blueprint` is: the disclosure is about the
            CALL, not about the draft, so it is a printed line and never a
            `Finding` (a caller scans `whole` for things wrong with the
            song). Nothing is printed when nothing was declared — judging
            every group against every relation is the default and announcing
            a default on every run buries the line that matters."""
            if m is None or isinstance(m, (str, list)):
                return                     # a bare spec: no relation on it
            dflt_ = getattr(m, "default_relation", "")
            per = [(m.labels[k], r)
                   for k, r in enumerate(getattr(m, "relations", ()) or ())
                   if r]
            if not (dflt_ or per):
                return
            if dflt_:
                print(f"  RELATION: every group is judged under "
                      f"{dflt_!r} unless it declares its own — the named "
                      f"relation's own judge, which narrows the default "
                      f"of every relation.")
            for lab, rel in per:
                print(f"  RELATION: group {lab!r} is judged under {rel!r}.")
            if not dflt_:
                print(f"  ...and every OTHER group is judged against "
                      f"EVERY relation — each coarse relation at its cut "
                      f"and every registry schema — and is satisfied by any "
                      f"one its pairs stand in.")

        def _print_brief_report(lines, scheme, blueprint):
            """`brief`'s own report, factored out so `song` can print the
            identical thing after its own structural pre-check — one report
            format for "what to revise and what is forbidden", not two that
            could drift apart from each other.

            -> {"flags": n, "notes": n, "flagged_lines": [...], ...}. The
            counts are what `song` gates its EXIT CODE on, and they are
            computed from `rv.brief()`'s finding set BEFORE any of the
            rendering below runs: a rollup, an ordering or a heading may
            never move a verdict (doctrine 91 — a count is a coordinate of
            the rendering, so the rendering must not be a coordinate of the
            count).

            THREE SECTIONS, IN THIS ORDER, AND THE ORDER IS THE FIX. A real
            16-line run printed 91 findings over 208 lines with the three
            actionable `REPEAT_IN_VERSE` flags at output lines 45, 61 and
            177 — scattered through 48 correct, long, near-identical
            evidence paragraphs about a declared grid being one fact too
            tight. Nothing here drops a finding; what changes is which of
            them a reader reaches first (measured after: all four flag
            decisions inside one six-line block at output line 19).

              ROLLED UP     the codes that fire on (nearly) every line, one
                            row each, with their own count and every line
                            named (`rollup_findings`, above).
              WHAT TO CHANGE  the FLAG inventory, one line per decision, no
                            evidence. This is the part a writer acts on.
              THE EVIDENCE  everything not rolled up, in full, flagged lines
                            first — the paragraphs that used to be first.
            """
            inspect_for_report = _report_inspector(rv)
            briefs = rv.brief(lines, scheme, blueprint=blueprint,
                              subdivision=subdivision, assume=assume,
                              profile=rv_profile, include_offers=(cmd == "brief"),
                              _inspect=inspect_for_report)
            if cmd != "brief":
                print("  ASSESSMENT: all declared findings and coverage are measured; "
                      "repair candidate menus are generated when a writer question is requested.")
            # WHAT WAS GRADED, printed the moment the grader has read it and
            # BEFORE any render path forks — the early returns below include
            # `nothing flagged`, which is precisely the report a wrong draft
            # must not produce anonymously. A run that REFUSES never reaches
            # this line, and that is right: a refusal names its own cause,
            # while a successful report used to name nothing about its
            # input, so a same-length wrong draft was indistinguishable on
            # the page (`quality.revise.draft_fingerprint`'s docstring
            # records the day that cost a false repin).
            print(f"  draft: {len(lines)} line(s), md5 "
                  f"{draft_fingerprint(lines)}")
            # THE WHOLE-DRAFT HALF OF THE SAME FINDING SET. `inspect()`
            # returns `per_line` AND `whole`; `brief()` is built from
            # `per_line` only, because a `Brief` carries a `line_no`,
            # `candidates` and `must_answer` and a finding that names no
            # line does not fit inside one. So every whole-draft finding
            # this run computed was DISCARDED HERE, silently, on `brief`
            # and on `song` both -- including the only FLAG the
            # song-function layer has (`HOOK_ABSENT`), the six
            # `grid.stanza_lock` shape codes, and `LEXICAL_MONOTONY`
            # (removed 2026-11-22; `FUNCTION_WORD_HEAVY`, its successor as
            # the floor's whole-draft flag, was removed 2026-12-07).
            # Measured on `quality/fixtures/song.txt` with a blueprint
            # declaring an absent hook: `inspect()` put 10 findings in
            # `whole` and this report printed 0 of them, while the banner
            # above said "meter and song-function join the rhyme/floor
            # finding set" -- true of the SET, false of the report.
            #
            # THE FIX IS IN THE REPORT, NOT IN `brief()`, and the
            # precedent is `quality/loop.py`'s: `revise_loop` has the
            # identical problem one layer up (its stop conditions read
            # `brief()` and so cannot see a whole-draft flag either) and
            # does NOT fabricate a line number to smuggle one into a
            # `Brief` -- it SURFACES them separately, as
            # `LoopResult.whole`/`.whole_flags`, printed under the stop
            # reason by `LoopResult.disclosure()`. Same move here, on the
            # same grounds: the per-line half stays per-line, and the
            # thing that names no line is printed as what it is.
            #
            found = inspect_for_report(lines, scheme, profile=rv_profile,
                                       blueprint=blueprint, subdivision=subdivision,
                                       assume=assume)
            whole = dedupe_findings(found["whole"])
            from dataclasses import asdict as _finding_dict
            _machine_findings = [_finding_dict(f)
                                 for fs in found["per_line"].values() for f in fs]
            _machine_findings.extend(_finding_dict(f) for f in whole)
            _ban_scope = _ban_bindings(found, _machine_findings, writing=rv.writing)
            # Keep legacy v1 machine records frozen; instance evidence is v2-only.
            from quality.schema_instance_evidence import for_grade as _report_instances
            _machine = {"version": 1, "status": "graded", "command": cmd,
                        "transport_token": os.environ.get("LYRIC_CONTROL_TOKEN"),
                        "final_draft": list(lines), "coverage": found["coverage"],
                        **({"schema_instance_evidence": _report_instances(
                            rv, lines, found["mandate"], blueprint=blueprint,
                            provenance={**_lexicon_kw(), "voices": not lex.strip_parens})}
                           if resolve_reader_scheme(None) == "v2"
                           and _REPORT["instance_evidence"] else {}),
                        "pronunciations": lex.pronunciations,
                        **_numbering_kw(),
                        "pronunciation_options": reading_options(lex, lines, found["coverage"]),
                        "findings": _machine_findings,
                        "ban_scope": _ban_scope,
                        "lexicon": dict(_LEXICON_IDENTITY),
                        "reader_scheme": resolve_reader_scheme(None)}
            print("  lyric result: " + json.dumps(_machine, ensure_ascii=False,
                                                  separators=(",", ":")), flush=True)
            # Rhyme groups and full-line returns are distinct obligations.
            # A returns-only mandate has zero rhyme pairs; disclose its own
            # measured results without manufacturing a rhyme group or
            # treating an answered violation as a satisfied return.
            _return_pairs = list(found["mandate"].return_pairs())
            if _return_pairs:
                _return_status = {row["id"]: row["status"]
                                  for row in found["coverage"]["obligations"]
                                  if row["layer"] == "return"}
                # EACH PAIR IS ANSWERED BY THE MANDATE'S OWN CHECK
                # (2026-11-18). ~~Read off the findings' locations alone~~:
                # a class of three or more now carries one flag for each
                # changed line, naming one pair, so that line's other pairs
                # read SATISFIED. A placed return has no pair in
                # `returns_check` and keeps the finding's own locations.
                _return_failures = {tuple(f["locations"])
                                    for f in _machine_findings
                                    if f["code"] == "RETURN_NOT_VERBATIM"
                                    and f["severity"] == "flag"}
                _return_failures |= {
                    (_i, _j) for _l, _i, _j, _kind, _m
                    in found["mandate"].returns_check(lines)
                    if _i is not None and _kind != "OUT_OF_RANGE"}
                print(f"  DECLARED RETURNS: {len(_return_pairs)} full-line obligation(s)")
                for _i, _j, _ret in _return_pairs:
                    if _return_status.get(f"return:{_i}:{_j}") != "answered":
                        _answer = "UNJUDGED — verbatim requirement is undeclared"
                    elif _ret.verbatim is not True:
                        _answer = "VARIATION PERMITTED — exact repetition is not required"
                    elif (_i, _j) in _return_failures:
                        _answer = "VIOLATED — required verbatim return changed"
                    else:
                        _answer = "SATISFIED — required verbatim return"
                    print(f"    L{_i}~L{_j}: {_answer}")
            # THE WHOLE VOCABULARY, DISCLOSED (M-116). Every mandated pair
            # is judged against every relation; the SCHEMA RELATIONS line
            # names every schema each pair stands in (laziness at them is
            # UNCALIBRATED), and NEAR ONLY names satisfied pairs standing
            # in a near relation and no rhyme relation. The text lives in
            # `schema_default_disclosure` / `near_relation_default_disclosure`
            # so a test can pin it; each carries its family's PINNED chance
            # rate (M-138 / M-140). Neither line gates anything.
            _g = found.get("grade") or {}
            _sd = schema_default_disclosure(
                _g.get("pairs_schema_satisfied") or [])
            if _sd:
                print(_sd)
            _nd = near_relation_default_disclosure(
                _g.get("verdicts") or [], rv.decl.theta_rhyme,
                default_groups={k for k in range(len(found["mandate"].groups))
                                if rv.schema_route_open(found["mandate"], k)},
                cuts=rv.decl.theta_by_relation)
            if _nd:
                print(_nd)
            # A GROUP THAT MIXES SPAN KINDS, SAID OUT LOUD (M-114).
            # `endword`/`head` read the FRONT of a word, `end`/`headrime`/
            # `T<n>` read its RIME, and a scalar-judged family mixing the
            # two was accepted in silence — measured at 22 scheme
            # violations of which respelling the loci alone removed 19
            # with zero word changes. A disclosure about the DECLARATION,
            # never a Finding and never a refusal: a monosyllable at
            # `head` is byte-identical to `T1`, so a gate here has a
            # false positive by construction. Groups declaring a relation
            # are not named — the pair judge binds each member at its own
            # slot there, and crossing kinds is the schema's vocabulary.
            for _lab, _kinds in found.get("mixed_span_groups") or ():
                print(f"  MIXED SPANS: group {_lab!r} binds front-of-word "
                      f"span(s) ({', '.join(_kinds.get('front', []))}) "
                      f"beside rime span(s) "
                      f"({', '.join(_kinds.get('rime', []))}) in one "
                      f"scalar-judged family — a non-initial-stress "
                      f"polysyllable's front span cannot answer a rime "
                      f"family (a monosyllable's can). Check the words at "
                      f"the front spans, or respell the locus (M-114).")
            # THE ADJACENCY ROLLUP (M-115). Written for the prominence band,
            # a COUNT whose two evasions were audible (padding function words
            # down into it, clotting the stresses inside it). The band was
            # deleted 2026-10-01 (owner ruling); the runs are still read off
            # the draft and printed as a disclosure. The extremes are
            # printed, never per line (noise) and never charged (whether a
            # run is a defect needs its own corpus measurement, stated as an
            # FPR — doctrine 22).
            _runs = found.get("prominence_runs") or {}
            if _runs:
                _lp = max(_runs, key=lambda l: _runs[l][0])
                _lw = max(_runs, key=lambda l: _runs[l][1])
                print(f"  ADJACENCY: longest stress run "
                      f"{_runs[_lp][0]} (L{_lp}), longest weak run "
                      f"{_runs[_lw][1]} (L{_lw}) — disclosed, uncalibrated, "
                      f"never charged (M-115).")
            # THE SPANS THAT PRODUCED EACH FAILING NUMBER, beside it.
            # BACKLOG 1.2's acceptance names `brief` as well as
            # `check_scheme`, and a brief is where the misattribution
            # costs most: it tells a writer WHICH WORD to change, and if
            # the number came from `enjoys it` the word to change is not
            # `it`. ~~Read off `grade`'s own cached matrix -- the same
            # `Scored` objects it graded, never a second comparison. The
            # proper home for this is a `spans` field on the verdict
            # dict, which lives in `quality/revise.py` and is filed as a
            # patch~~ — THE PATCH LANDED 2026-09-06 (`MISSING.md` M-253),
            # AND THE MATRIX HAD BECOME THE WRONG OBJECT. The matrix is the
            # END-WORD comparison; a group that binds a line at its T1 or
            # T2 word is judged by `_slot_score` on the declared span, and
            # `grade()` had been putting THAT verdict's slot words beside
            # the matrix cell's end-word spans. `report_pair`'s attribution
            # check then said, correctly, `left is \`lies\`, not \`Gauge\``
            # — a renderer contradiction that read as a grader defect and
            # was reported as one. The verdict now carries the `Scored`
            # that judged it; this reads that object rather than
            # recomputing anything, so the two cannot disagree, and it
            # degrades to silence rather than raising if that file is
            # refactored underneath it. A default-slot verdict's object IS
            # the matrix cell, so the mosaic disclosures `test_verbs.py`
            # §27 pins are byte-identical.
            span_by_pair = {}
            try:
                graded = rv.grade(lines, scheme)
                for v in graded["violations"]:
                    i, j = v["lines"]
                    s = {"total": v["score"],
                         "relations": v.get("relations", ()),
                         "spans": v.get("spans")}
                    span_by_pair[(i, j)] = (v, s)
            except Exception:                # pragma: no cover
                span_by_pair = {}
            whole_flags = [f for f in whole
                           if getattr(f, "severity", "") == "flag"]
            # THE COUNTS ARE TAKEN HERE, off the finding set, BEFORE a single
            # line of the rendering below runs. `song` gates its exit code on
            # them, and a rollup that collapsed 48 findings into 3 rows must
            # not move a verdict by one (doctrine 91: a count is a coordinate
            # of the rendering, so the rendering may not be a coordinate of
            # the count).
            groups, rolled = rollup_findings(briefs)
            n_flag = sum(len(v) for (_c, sev), v in groups.items()
                         if sev == "flag")
            n_note = sum(len(v) for (_c, sev), v in groups.items()
                         if sev != "flag")
            rolled_n = sum(len(groups[k]) for k in rolled)
            flagged_lines = sorted({ln for (_c, sev), items in groups.items()
                                    if sev == "flag" for ln, _f in items})

            def _counts():
                """The report's own arithmetic, handed to the caller.

                `flags` and `whole_flags` are SEPARATE and are never added
                together here (doctrine 79): one names lines and one cannot,
                and `song` says both out loud rather than a sum when it
                chooses its exit code.
                """
                # THE LENGTH GATE, counted APART from flags and notes
                # (doctrine 79 — three counts, never a sum). A draft whose
                # length reaches no calibrated profile has had every
                # length-sensitive check SKIPPED, and before 2026-08-23 that
                # was a NOTE beside an exit 0, so "nothing could be checked"
                # and "nothing was wrong" were the same answer to a caller
                # reading the code. It is not promoted to a flag: a whole-
                # draft flag would spend every round of the revise loop on a
                # defect the loop has no move for and then report
                # ROUND_LIMIT (the failure mode CLAUDE.md records for
                # exactly three codes). It moves the EXIT CODE instead.
                # LAZY, like every other `quality` import in this file: the
                # quality package imports THIS module, so a top-level import
                # here is a cycle.
                from quality.floor import LENGTH_GATE_CODES
                ungraded = [f for f in whole
                            if f.code in LENGTH_GATE_CODES]
                # The two writing rhyme bans (`quality.revise.WRITING_BAN_CODES`)
                # are raised as FLAGS on this writing path, so the flag gate
                # below counts them; they need no gate of their own.
                return {"briefed": len(briefs), "flags": n_flag,
                        "notes": n_note, "flagged_lines": flagged_lines,
                        "rolled_codes": len(rolled),
                        "rolled_findings": rolled_n,
                        "whole": len(whole), "whole_flags": len(whole_flags),
                        "ungraded_length": len(ungraded),
                        "coverage": found["coverage"]}

            def _print_whole():
                """BELOW the per-line half on purpose: `inspect()`'s own
                NEAR_COLLISION evidence ends "See the whole-draft note
                below", and until now there was no below to see.

                A closure rather than a block at the end of the function
                because three paths reach it — no briefs at all, briefs with
                nothing left to print, and the ordinary report — and a fourth
                copy of the same paragraph is what doctrine 1 forbids.
                """
                if not whole:
                    return
                print(f"\n  WHOLE DRAFT — {len(whole)} finding(s) that name "
                      f"no single line, {len(whole_flags)} of them FLAG(S)")
                print("      These findings measure the complete draft or its "
                      "declarations and assign no single target line. A "
                      "permitted local edit can improve a text-dependent "
                      "finding, and the declared whole-draft writer can be "
                      "asked for a wider repair. `verify()` reads these "
                      "findings alongside per-line findings. Rewriting "
                      "words cannot repair an unchanged grid declaration.")
                for f in whole:
                    loc = (f" (lines {', '.join(map(str, f.locations))})"
                           if f.locations else "")
                    print(f"      FINDING [{f.severity.upper():4}] "
                          f"{f.code}: {f.message}{loc}")
                    print(f"         {f.evidence}")

            # "nothing flagged" is now gated on BOTH halves. It used to be
            # printed on a draft carrying a whole-draft FLAG, which is the
            # worst reading this report can give: not a missing line, an
            # affirmative all-clear over a defect the same run had found.
            if not briefs and not whole:
                print("  nothing flagged — every mandated pair passes the "
                      "band on the lines the harness could read")
                return _counts()
            if not briefs:
                print("  no LINE is flagged — every mandated pair passes the "
                      "band on the lines the harness could read. The "
                      "whole-draft findings below are not about one line and "
                      "are not covered by that sentence")
                _print_whole()
                return _counts()

            # THE HEADLINE, AND IT IS COUNTS BY KIND RATHER THAN ONE TOTAL.
            # Flags and notes are not added together anywhere in this report:
            # they ask different things of a writer (a flag is a defect, a
            # note is a measurement handed back), and doctrine 79's whole
            # subject is what a summed numerator hides. The whole-draft half
            # is a THIRD count and is not folded into either — it names no
            # line, so it cannot be a per-line total.
            print(f"  REPORT: {len(briefs)} line(s) briefed — "
                  f"{n_flag} FLAG, {n_note} NOTE (two counts, never summed: "
                  f"doctrine 79)"
                  + (f"; {len(whole)} WHOLE-DRAFT finding(s), "
                     f"{len(whole_flags)} of them FLAG(S), below"
                     if whole else ""))
            if rolled:
                print(f"          {len(rolled)} code(s) covering "
                      f"{rolled_n} finding(s) are ROLLED UP below, and "
                      f"{n_flag + n_note - rolled_n} print in full. Nothing "
                      f"is dropped — a rolled code names every line it "
                      f"fired on and carries its own count")
                print(f"          ROLLUP RULE (declared: "
                      f"lyric_harness.ROLLUP_SATURATION"
                      f"/ROLLUP_MIN_LINES): a code on >= "
                      f"{ROLLUP_SATURATION:.0%} of the briefed lines, or one "
                      f"whose text is IDENTICAL everywhere it fires; either "
                      f"way >= {ROLLUP_MIN_LINES} lines")

                print("\n  ROLLED UP — one fact about the DRAFT, said once")
                for key in groups:
                    if key not in rolled:
                        continue
                    code, sev = key
                    items = groups[key]
                    ls = sorted({ln for ln, _ in items})
                    f0 = items[0][1]
                    print(f"    [{sev.upper():4}] {code}  x{len(items)} on "
                          f"{line_range(ls)} ({len(ls)} of {len(briefs)} "
                          f"briefed line(s), {rolled[key]}): "
                          f"{getattr(f0, 'message', '')}")
                    ev = getattr(f0, "evidence", "")
                    if ev and rolled[key] == "identical":
                        print(f"           the SAME text on every one, so it "
                              f"is one measurement: {ev}")
                    elif ev:
                        print(f"           L{items[0][0]}, as the sample "
                              f"(the other {len(ls) - 1} differ only in "
                              f"their numbers): {ev}")

            # WHAT A WRITER ACTS ON, AHEAD OF WHY. Flags only, one row each,
            # no evidence — the evidence is correct and long and was what
            # buried this. A rolled-up code is ONE decision here however many
            # lines it fired on, which is the honest count: a grid that is
            # too tight for all sixteen lines is one thing to change.
            #
            # THE WHOLE-DRAFT FLAGS ARE IN THIS INVENTORY TOO, and marked as
            # naming no line. They are the half `brief()` structurally cannot
            # carry, and `verify()` reads them — a whole-draft flag can
            # REJECT a revision — so leaving them out of the one list headed
            # "what to change" would be the same silence this section was
            # written to end, one layer over.
            decisions = []
            for key in groups:
                code, sev = key
                if sev != "flag":
                    continue
                items = groups[key]
                ls = sorted({ln for ln, _ in items})
                if key in rolled:
                    decisions.append(f"{code} — {line_range(ls)} "
                                     f"(x{len(items)}, rolled up above)")
                else:
                    for ln in ls:
                        decisions.append(f"{code} — L{ln}")
            from quality.fit import TIMING_ONLY as _timing_only
            for f in whole_flags:
                if getattr(f, "code", None) in _timing_only:
                    # Bug hunt F8: its lines are named, and it is the
                    # TIMING that must change there, not their words.
                    decisions.append(
                        f"{f.code} — THE TIMING of "
                        f"{line_range(sorted(f.locations))} (no change "
                        f"to the words clears it; see below)")
                    continue
                decisions.append(f"{getattr(f, 'code', '?')} — WHOLE DRAFT "
                                 f"(names no line; see below)")
            print(f"\n  WHAT TO CHANGE — {len(decisions)} decision(s). "
                  f"Flags only; the notes below are measurements handed "
                  f"back, not defects (doctrine 96)")
            if not decisions:
                print("    nothing on any line, and nothing about the draft "
                      "as a whole, carries a flag. The notes below still say "
                      "what the draft is doing")
            for i, d in enumerate(decisions, 1):
                print(f"    {i}. {d}")

            # THE EVIDENCE, LAST AND UNABRIDGED. Ordered by the lines that
            # carry a flag THIS SECTION still prints — not by `flagged_lines`,
            # which on the measured run is every line in the draft (the
            # saturated `SLOTS_EXCEEDED` is on all sixteen) and would have
            # made "flagged first" mean nothing at all. Inside a line, flags
            # before notes, so the ordering is the same claim at every scale.
            lead = {ln for key, items in groups.items()
                    if key[1] == "flag" and key not in rolled
                    for ln, _f in items}
            order = sorted(briefs,
                           key=lambda b: (b.line_no not in lead, b.line_no))
            blocks = []
            for b in order:
                keep = [f for f in dedupe_findings(b.findings)
                        if (getattr(f, "code", "?"),
                            getattr(f, "severity", "note")) not in rolled]
                keep.sort(key=lambda f: getattr(f, "severity", "") != "flag")
                spans = [(i, j) for (i, j) in span_by_pair
                         if b.line_no in (i, j)]
                apparatus = (b.must_answer or b.joint_conflict
                             or b.must_rhyme_with or b.forbidden_modal
                             or b.forbidden_incumbent or b.candidates)
                if not (keep or spans or apparatus):
                    # Every finding on this line is in a rollup row above,
                    # which named it. Printing the line again with nothing
                    # under it would be the noise this section is fixing.
                    continue
                blocks.append((b, keep, spans))
            if not blocks:
                print("\n  THE EVIDENCE — nothing to print: every finding on "
                      "every briefed line is in a ROLLED UP row above, and "
                      "no line carries a candidate field")
            else:
                print("\n  THE EVIDENCE — every finding not rolled up, in "
                      "full; the lines carrying an un-rolled flag first")
            for b, keep, spans in blocks:
                print(f"  L{b.line_no}: {b.text}")
                for f in keep:
                    print(f"      FINDING {f}")
                for (i, j) in sorted(spans):
                    v, s = span_by_pair[(i, j)]
                    head, *rest = report_pair(
                        s, v["endwords"][0], v["endwords"][1],
                        indent="          ")
                    print(f"      FAILS L{i}-L{j} {head}  — {v['why']}")
                    for ln in rest:
                        print(ln)
                # WHERE EACH GROUP BINDS THIS LINE, AND WHETHER IT HOLDS
                # (`MISSING.md` M-184): a line bound at two places is two
                # questions, and a group that holds is one the writer is
                # told to leave alone. `Brief.__str__` and
                # `quality/propose.py` say the same in their own renderings.
                _gs = dict(getattr(b, "group_slots", {}) or {})
                _viol = set(getattr(b, "violated_groups", ()) or ())
                _unjudged = set(getattr(b, "unjudged_groups", ()) or ())
                # A HOLDING PAIR WITH A PURSUED NOTE IS NOT "VIOLATED"
                # (2026-10-02): it was, on read/bed, under "0 FLAG, 1 NOTE".
                _noted = dict(getattr(b, "noted_groups", {}) or {})
                from quality.revise import held_note_standing  # noqa: PLC0415
                for lab, mem, calls in b.must_answer:
                    shown = ", ".join(f"L{n} ({w!r})" for n, w in calls)
                    _place = (f" at {_gs[lab]}" if _gs.get(lab) is not None
                              else "")
                    _stand = ((" — VIOLATED; also UNJUDGED"
                               if lab in _viol and lab not in _noted
                               else " — UNJUDGED") if lab in _unjudged else
                              held_note_standing(_noted[lab]) if lab in _noted
                              else
                              ((" — VIOLATED" if lab in _viol else " — HOLDS")
                               if _viol else ""))
                    print(f"      must answer group {lab} {mem}{_place}: "
                          f"{shown}{_stand}")
                if len(b.must_answer) > 1:
                    _places = ({_gs.get(lab) for lab, _m, _c in b.must_answer}
                               if _gs else {None})
                    if len(_places) > 1:
                        print(f"      L{b.line_no} binds at {len(_places)} "
                              f"PLACES — each place is its own word "
                              f"answering its own group(s); the field below "
                              f"is for the violated place (M-184)")
                    else:
                        print(f"      L{b.line_no} is a PIVOT — in "
                              f"{len(b.must_answer)} groups, and must answer "
                              f"every one (conjunctive; doctrine 2)")
                if b.joint_conflict:
                    # THE SAME SENTENCE `Brief.__str__` PRINTS, strike and
                    # all (M-253, 2026-09-06). This renderer had kept the
                    # pre-M-202 sentence UNSTRUCK, so a connector reader saw
                    # "the MANDATE is what needs revising" here and, lines
                    # below it, the brief's own copy struck through with the
                    # note that it was fixed on 2026-09-03 — two renderers
                    # of one fact, one of them stale (doctrine 1). The
                    # strike stays visible (doctrine 17); what changed is
                    # that both renderers now say the same thing.
                    print("      NO JOINT CANDIDATE: nothing in the "
                          "lexicon answers all of the groups bound at this "
                          "place at once. ~~The MANDATE is what needs "
                          "revising, not the line.~~ STRUCK 2026-09-03 "
                          "(M-202) — the grader flags PAIRS, so a word "
                          "answering the VIOLATED one is accepted; see the "
                          "per-call lists in the brief.")
                if not b.must_answer and b.must_rhyme_with:
                    n, w = b.must_rhyme_with
                    print(f"      must rhyme with L{n} ({w!r})")
                # TWO RULES, TWO LINES — split 2026-08-16. This label used to
                # sit over a list that also carried the INCUMBENT, so the word
                # already on the line was announced to a writer as a modal
                # candidate. The `FORBIDDEN (modal` prefix is deliberately
                # byte-identical to what it has always been: `quality/
                # test_verbs.py` §22 scrapes this exact line and compares it
                # to `candidates W n --modal`, and the second line below must
                # NOT match that substring or it would be compared as if it
                # were the modal head.
                if b.forbidden_modal:
                    print(f"      FORBIDDEN (modal — doctrine 9): "
                          f"{', '.join(b.forbidden_modal)}")
                if b.forbidden_incumbent:
                    print(f"      ALREADY THERE (a different rule — "
                          f"re-proposing the end word that is already on "
                          f"this line is not a revision): "
                          f"{b.forbidden_incumbent}")
                # M-246: an offer the BAN emptied says so and names the
                # move — the group backtrack — where it used to print the
                # FORBIDDEN list and then nothing.
                for _l in (getattr(b, "offer_emptied_by_ban", "") or
                           "").split("\n"):
                    if _l:
                        print(f"      {_l}")
                if b.candidates:
                    print(f"      offered: {', '.join(b.candidates[:12])}")
                    # (The schema-route note rendered here was the 77-schema
                    # RESCUE's disclosure; every pair is judged against the
                    # whole vocabulary now, so `Brief` carries no such note.)
            _print_whole()
            return _counts()

        try:
            if cmd in ("brief", "revise", "verify") and bp_path:
                with open(bp_path, encoding="utf-8") as fh:
                    _bind_blueprint_catalog(lex, json.load(fh))
            if cmd == "brief":
                sides.append(("HANDED IN brief's FILE", args[1]))
                lines = read_input(args[1])
                scheme, _tail = _mandate_arg(args, 2, lines)
                _refuse_extra_positionals(cmd, _tail)
                _say_derived(scheme, len(lines), src=args[1])
                _say_relation(scheme)
                if scheme is not None:
                    _say_blueprint()
                _print_brief_report(lines, scheme, bp_path)
            elif cmd == "song":
                # `song BLUEPRINT LYRIC [MANDATE]` -- RETIRED the old
                # per-section {"lines","scheme","ref"} schema 2026-08-12.
                # Every blueprint shipped in this repo had already moved to
                # the bar-grid shape (bars/start_bar/meter/function, per-line
                # bar/beat/duration), which that schema could not read at
                # all -- `song` refused by name on every real blueprint in
                # `examples/`, silently, since the rewrite. It now reads the
                # SAME shape and runs the SAME Reviser pipeline `brief` does,
                # plus one thing `brief` has no reason to do: cross-check the
                # LYRIC'S OWN `[Section]` markers against what the blueprint
                # declares. The two can drift independently -- a verse added
                # to the words and not the blueprint, or the reverse.
                from quality import grid as GR
                # `song --blueprint=X` WAS ACCEPTED AND NEVER OPENED —
                # 2026-08-15. This verb's blueprint is its FIRST POSITIONAL,
                # so the flag spelling has nothing to bind to: `bp_path` is
                # parsed above, stripped from `args` by the shared
                # `_FLAG_NAMES` pass, and never read here. MEASURED, with a
                # path that does not exist: byte-identical to omitting the
                # flag, exit 3 either way. A caller who names a blueprint and
                # is graded against a different one is the worst available
                # outcome for a declared coordinate (doctrine 1).
                if bp_path is not None:
                    _refuse(f"song takes its blueprint as the FIRST "
                            f"POSITIONAL, not as --blueprint=; got "
                            f"{bp_path!r} beside {args[1]!r}",
                            sides=[("DECLARED by --blueprint=", bp_path),
                                   ("DECLARED positionally", args[1])],
                            detail=["usage: song BLUEPRINT LYRIC [MANDATE] "
                                    "[--subdivision N] [--isochronous]",
                                    "the flag was accepted and never opened, "
                                    "so the two spellings disagreeing was "
                                    "silent."])
                song_bp_path = args[1]
                sides.append(("DECLARED  song's BLUEPRINT", song_bp_path))
                sides.append(("HANDED IN song's LYRIC", args[2]))
                # Same locale-dependent decode as the `relations`
                # reader above; this one keeps apparatus on purpose,
                # because `parse_lyric_sections` is looking for the
                # `[Section]` markers `is_apparatus_line` would drop.
                lyric_text = open(args[2], encoding="utf-8").read()
                if input_format == "pasted":
                    from quality.pasted_reader import pasted_sections
                    marked = pasted_sections(args[2])
                else:
                    marked = (parse_lyric_sections(lyric_text)
                              if input_format == "source" else [])
                with open(song_bp_path, encoding="utf-8") as fh:
                    blueprint = json.load(fh)
                song_obj, _hooks = GR.song_from_blueprint(blueprint)
                _bind_blueprint_catalog(lex, blueprint)
                # A `--- TITLE:` LINE IN THE LYRIC WAS DROPPED IN SILENCE —
                # 2026-08-15. It is this repo's own item convention:
                # `grid.read_marked_songs` parses it, `audit_corpus` counts
                # `--- TITLE:` blocks as the unit every staged file writes, and
                # `verify_entries` reads it as the rule for what a song IS. On
                # this verb it is apparatus, so `load_lyric_lines` drops it —
                # correctly, it is not sung — and NOTHING ELSE LOOKED AT IT.
                # The title `hook_findings` grades comes from the blueprint's
                # own `"title"` key alone, so a writer who named their song the
                # way the corpus does was graded against a title they never
                # gave. MEASURED: byte-identical, md5 d3ca7fb536, with and
                # without the line. `TITLE_NOT_IN_HOOK` is a real check that
                # fires correctly on a blueprint title — what was broken is
                # which declaration reaches it. `song` hands the blueprint
                # PATH down and the title is re-read from that file, so there
                # is no seam to carry a second one; this REFUSES and names both
                # spellings rather than inventing plumbing or dropping the
                # coordinate, the same answer `song --blueprint=` gets.
                _lyric_title = next(
                    (l[len("--- TITLE:"):].strip()
                     for l in lyric_text.splitlines()
                     if l.startswith("--- TITLE:")), None)
                if _lyric_title and input_format == "source":
                    _bp_title = song_obj.title or ""
                    if _bp_title.strip().lower() != _lyric_title.lower():
                        _refuse(
                            f"song grades the title the BLUEPRINT declares, "
                            f"and the lyric declares a different one",
                            sides=[("DECLARED in the lyric  --- TITLE:",
                                    _lyric_title),
                                   ("DECLARED in the blueprint \"title\"",
                                    _bp_title or "(absent)")],
                            detail=["the `--- TITLE:` line is APPARATUS here "
                                    "and is dropped before grading, so it "
                                    "reached no check; put the title in the "
                                    "blueprint's \"title\" key, or drop the "
                                    "line.",
                                    "TITLE_NOT_IN_HOOK reads the blueprint's "
                                    "title only — a second spelling that "
                                    "never arrives is worse than none."])
                # `lines_in(s)` MATCHES BY BAR RANGE, and the section OBJECT is
                # passed rather than its name for the reason that accessor
                # refuses a repeated name in as many words: two sections may
                # share one, and verse/chorus/bridge/chorus is the commonest
                # song form there is. This counted `l.section == s.name` until
                # then, so EACH chorus was charged with BOTH choruses' lines
                # and `chorus: 4 lyric line(s), blueprint places 8` printed
                # TWICE — a cross-check inventing a defect in a blueprint that
                # was right, on the one verb whose job is to compare the two
                # declarations against each other.
                bp_sections = [(s.name, len(song_obj.lines_in(s)))
                               for s in song_obj.sections]
                if len(marked) != len(bp_sections):
                    print(f"  STRUCTURE: lyric has {len(marked)} marked "
                          f"section(s), blueprint declares "
                          f"{len(bp_sections)}")
                else:
                    for (mname, mlines), (bname, bn) in zip(marked,
                                                            bp_sections):
                        if mname.lower() != bname.lower():
                            print(f"  STRUCTURE: marked {mname!r}, "
                                  f"blueprint section is {bname!r}")
                        if len(mlines) != bn:
                            print(f"  STRUCTURE: {mname}: {len(mlines)} "
                                  f"lyric line(s), blueprint places {bn}")
                lines = read_input(args[2])
                scheme, _tail = _mandate_arg(args, 3, lines)
                _say_derived(scheme, len(lines), src=args[2])
                _say_relation(scheme)
                if scheme is not None:
                    print(f"  BLUEPRINT: {song_bp_path} — meter and "
                          f"song-function join the rhyme/floor finding set"
                          + (f", subdivision={sub_arg}" if sub_arg else
                             ", NO SUBDIVISION DECLARED — the slot "
                             "questions refuse rather than assume one"))
                # NO `except ValueError` OF ITS OWN — MOVED OUT 2026-08-13.
                # This call used to be wrapped in a private copy of the
                # refusal that now sits on the shared handler below, and a
                # second copy is exactly what "do not invent a second refusal
                # shape" forbids: `brief`, `verify` and `revise` reach the
                # SAME `Reviser._meter_findings` through the SAME
                # `_print_brief_report`, and three of the four verbs printed
                # a raw traceback where the fourth refused. The private copy
                # was also strictly narrower than it looked — it started
                # AFTER `GR.song_from_blueprint` above, so a blueprint this
                # verb could not parse at all (`Invalid literal for
                # Fraction`, a JSON syntax error) escaped `song` too. One
                # handler, on the try every verb on this branch already
                # shares, covers both.
                song_counts = _print_brief_report(lines, scheme,
                                                  song_bp_path)
            elif cmd == "verify":
                sides.append(("HANDED IN verify's BEFORE", args[1]))
                sides.append(("HANDED IN verify's AFTER", args[2]))
                before = read_input(args[1])
                after = read_input(args[2])
                scheme, tail = _mandate_arg(args, 3, before)
                _say_derived(scheme, len(before), src=args[1])
                _say_relation(scheme)
                if scheme is not None:
                    _say_blueprint()
                    # BOTH SIDES, BEFORE THE VERDICT THAT COMPARES THEM.
                    # `verify` is the one verb whose whole output is a SET
                    # DIFFERENCE, so it is the verb least able to show which
                    # drafts it read — two wrong inputs of the right length
                    # produce a complete verdict block naming neither. The
                    # `HANDED IN` sides above carry the PATHS, and a path is
                    # not an identity: the false collisions-69 repin was made
                    # from a right-shaped run on the wrong content.
                    #
                    # THE GATE IS "A MANDATE WAS DECLARED", NOT "IT BOUND" —
                    # stated precisely because the first draft of this
                    # comment overclaimed. With NO mandate this verb refuses
                    # before reaching here and the refusal is the first
                    # thing printed. With a DECLARED mandate that then fails
                    # to BIND (wrong arity, say), these two lines print and
                    # THEN the refusal — measured: `verify b.txt a.txt AAB`
                    # on 2-line drafts prints BEFORE/AFTER above `REFUSED —
                    # the scheme 'AAB' is 3 characters and the draft is 2
                    # lines`. That ordering is KEPT, not tolerated: an arity
                    # refusal is a claim ABOUT these drafts (3 letters
                    # against THESE 2 lines), so the identity of the drafts
                    # it was measured on belongs above it. `brief` prints no
                    # fingerprint on the identical refusal — its draft line
                    # sits after `rv.brief()`, which raises first — and that
                    # asymmetry is the two verbs' report shapes, not a
                    # drifted rule: `brief`'s refusal names its one draft's
                    # line count itself, while an arity refusal here names a
                    # count from EACH side's file and would otherwise name
                    # neither identity.
                    print(f"  BEFORE: {len(before)} line(s), md5 "
                          f"{draft_fingerprint(before)}")
                    print(f"  AFTER : {len(after)} line(s), md5 "
                          f"{draft_fingerprint(after)}")
                # `tail` and NOT `args[4]`: pulling a mandate flag out moves
                # every positional behind it, and this one is the targeted
                # line list. Reading the raw index is what met `--returns=1`
                # at `int()` and refused in the wrong layer's words.
                if len(tail) > 1:
                    raise ValueError("verify accepts one comma-separated target list; "
                                     "unexpected positional arguments: " + repr(tail[1:]))
                targeted = ({int(x) for x in tail[0].split(",")}
                            if tail else None)
                v = rv.verify(before, after, scheme, targeted=targeted,
                              blueprint=bp_path, subdivision=subdivision,
                              assume=assume, profile=rv_profile)
                print("  lyric result: " + json.dumps({
                    "version": 1, "status": "verified", "command": "verify",
                    "pronunciations": lex.pronunciations,
                    **_numbering_kw(),
                    "lexicon": dict(_LEXICON_IDENTITY),
                    "reader_scheme": resolve_reader_scheme(None),
                    "transport_token": os.environ.get("LYRIC_CONTROL_TOKEN"),
                    "before_draft": list(before), "final_draft": list(after),
                    "accepted": bool(v.get("accepted")), "reasons": v.get("reasons", []),
                    "coverage": v.get("coverage_after", {}),
                    "coverage_before": v.get("coverage_before", {}),
                    "coverage_regressions": v.get("coverage_regressions", []),
                    "layer_coverage_regressions": v.get("layer_coverage_regressions", []),
                    "fixed": v.get("fixed", []), "new": v.get("new", []),
                    "new_flags": v.get("new_flags", [])}, ensure_ascii=False,
                    separators=(",", ":")), flush=True)
                print(f"  VERDICT: "
                      f"{'ACCEPTED' if v.get('accepted') else 'REJECTED'}")
                for r in v.get("reasons", []):
                    print(f"    {r}")
                # THE KEYS `verify()` ACTUALLY RETURNS — corrected
                # 2026-08-16. This tuple asked for `untargeted` and
                # `modal_taken`, and `Reviser.verify` has never set either:
                # the untargeted case returns early with only a `reasons`
                # string, and the modal list has been `modal_violations`
                # since it was written. So the STRUCTURED half of RULE 3's
                # disclosure was unreachable from the command line while
                # `revise.py`'s own comment argued it was "DISCLOSED, NOT
                # SWALLOWED (doctrine 20)" — true at the API and false here.
                # Found while splitting the modal field, because
                # `modal_endword_unchanged` would have been dropped in
                # exactly the same silence.
                for k in ("fixed", "broken", "new_flags", "new_notes",
                          "modal_violations", "modal_endword_unchanged",
                          "new_findings", "coverage_regressions"):
                    if v.get(k):
                        print(f"    {k}: {v[k]}")

            else:
                # `revise` — quality/loop.py driven end to end. WHO WRITES
                # THE LINE IS `--propose=`, DEFAULTING TO `stub`: the same
                # mechanical single-word splice this verb has always run
                # (quality/loop.py's own docstring — it proves the loop's
                # accept/reject/retry/backtrack/stop control flow and is not
                # a way to get a good line), now one of three declared
                # spellings rather than the only reachable one. See
                # `_resolve_proposer` for why the default may not reach
                # anything outside this process, and why a `call:` that
                # cannot be honoured refuses instead of quietly becoming
                # this.
                sides.append((f"HANDED IN {cmd}'s FILE", args[1]))
                lines = read_input(args[1])
                from quality import brief_provenance as BPROV
                # THE DEFERRED LOOP IS THE FRONT DOOR FOR A REVISION, and
                # this is where that stops being advice (`MISSING.md` M-200,
                # owner's ruling 2026-09-02). The loop computes a COMPLETE
                # legal field per bound position with both ban tiers already
                # excluded; a writer who hand-edits a line the loop had open
                # re-runs that search worse, and `finish` could not tell the
                # edited draft from a first one. The ledger beside the draft
                # is the memory that lets it: a revised line must carry a
                # brief ISSUED AGAINST THE DRAFT IT MOVED FROM. Refused at
                # exit 2 — a gate that is WAITING is not a gate that failed,
                # and nothing has been graded yet.
                # READ FROM `propose_spec`, the value the flag pass already
                # parsed — `args` here has had every known flag STRIPPED, so
                # re-reading it finds no `--propose=defer:` and refuses a
                # revision the writer did brief. That false refusal is worse
                # than the gap this gate closes, and it is why the state path
                # comes off the parsed coordinate and not off the leftovers.
                _bp_states = ([propose_spec.split(":", 1)[1]]
                              if propose_spec.startswith("defer:") else [])
                _bp_ok, _bp_say = BPROV.admit(
                    args[1], lines, _bp_states, _unbriefed_reason)
                if not _bp_ok:
                    _refuse(
                        _bp_say,
                        detail=["the offered field for those positions was "
                                "already computed, complete, and stripped of "
                                "both ban tiers — guessing past it re-runs "
                                "that search by hand and worse (five of five "
                                "guesses came back BANNED on the run that "
                                "earned this gate)",
                                "answer through `--propose=defer:PATH`, which "
                                "issues a brief per open line and folds your "
                                "answer",
                                "or declare why not: `--unbriefed=REASON` "
                                "admits the revision and PRINTS the reason "
                                "into the report and the ledger, on the "
                                "`fit.AssumedMeter` precedent — reachable, "
                                "never reachable with nobody's name on it"])
                if _bp_say:
                    print(_bp_say)
                BPROV.write_ledger(args[1], lines, _bp_states)
                if cmd in ("finish", "tryline"):
                    # THE MANDATE AND THE METER COME OFF THE PLAN, spelled
                    # exactly as its own GRADE IT line spells them
                    # (`quality/plan.py:grading_command` — doctrine 1: one
                    # statement of the mandate, read here and never
                    # restated) and handed to the SAME `_mandate_arg` every
                    # hand-typed mandate goes through, so `finish` cannot
                    # come to parse a spelling differently from `revise`.
                    _pos_from = 4 if cmd == "tryline" else 2
                    if [a for a in args[_pos_from:] if not a.startswith("-")]:
                        _refuse(f"{cmd} does not take a mandate argument "
                                f"— got {args[_pos_from]!r}",
                                detail=["the plan the seed names IS the "
                                        "mandate; a second spelling beside "
                                        "it would be two statements of one "
                                        "cover"])
                    from quality import plan as PLN2
                    import tempfile
                    try:
                        _bp = PLN2.fill_plan(finish_plan, lines)
                    except PLN2.PlanRefused as e:
                        _refuse(str(e))
                    _fd, bp_path = tempfile.mkstemp(
                        prefix="finish_bp_", suffix=".json")
                    with os.fdopen(_fd, "w", encoding="utf-8") as fh:
                        json.dump(_bp, fh)
                    _synth = []
                    if finish_plan["groups"]:
                        _synth.append(f"--groups={finish_plan['groups']}")
                    if finish_plan["returns"]:
                        _synth.append(f"--returns={finish_plan['returns']}")
                    if finish_plan.get("relation"):
                        _synth.append(
                            f"--relation={finish_plan['relation']}")
                    # Only DECLARED relations are carried: the planner
                    # draws none, so a plan with no declaration grades
                    # every group against every relation.
                    if finish_plan.get("relations"):
                        _synth.append("--relations=" + ",".join(
                            f"{k}:{v}" for k, v in
                            sorted(finish_plan["relations"].items())))
                    scheme, _tail = _mandate_arg(_synth, 0, lines)
                    subdivision = FT.Subdivision(
                        int(finish_plan["subdivision"]),
                        source=f"the plan's own declared subdivision "
                               f"(seed {finish_seed}), read off the "
                               f"artifact `finish` derived the mandate "
                               f"from")
                    print(f"  MANDATE: read from the plan (seed "
                          f"{finish_seed}) — groups, returns and relations "
                          f"as its own GRADE IT line spells them; the "
                          f"blueprint is the plan filled with THIS draft "
                          f"and the subdivision is the plan's own. Nothing "
                          f"on this command line restates any of it.")
                else:
                    scheme, _tail = _mandate_arg(args, 2, lines)
                    _refuse_extra_positionals(cmd, _tail)
                _say_derived(scheme, len(lines), src=args[1])
                _say_relation(scheme)
                if scheme is not None:
                    _say_blueprint()
                # THE ONE LINE LIMIT (LINE_CHARS; 200 until issue #851,
                # 2026-11-12), the same on `revise`, `finish` and `tryline`
                # and the same for the draft and for every answer: a line
                # the program will read is a line the writer may write. No
                # word count is checked.
                if any(len(line) > LINE_CHARS for line in lines):
                    _refuse(f"RESOURCE_LIMIT: writer execution admits at most "
                            f"{LINE_CHARS} characters per sung line, the "
                            f"connector's declared text capacity; no writer "
                            f"was started.")
                if cmd == "tryline":
                    # `tryline DRAFT N "line" --seed=S` — THE PRE-FLIGHT
                    # (`MISSING.md` M-302). It answers ONE question, the one
                    # a writer holding a candidate actually has: WOULD THIS
                    # LINE BE ACCEPTED? Before it existed the only way to
                    # find out was to answer the loop and pay a full grading
                    # cycle for the verdict.
                    #
                    # MEASURED 2026-09-19, which is the whole argument for
                    # the verb: a `finish` cycle on the seed-1000 case ran
                    # 8, 11 then 15 minutes and lengthening; the acceptance
                    # decision alone runs in 31 s. A rejected answer cost a
                    # cycle, so two independent agent writers driving
                    # `--propose=defer:` did the rational thing and built
                    # their own pre-flight rigs — a syllable counter, a
                    # density/prominence band checker, a schema prober and a
                    # shell wrapper around this very verdict — 1,495 tool
                    # calls between them. STANDING RULE 3 NAMES THAT EXACTLY:
                    # "an improvised script used twice is a defect report,
                    # not a convenience." Two writers improvised four apiece,
                    # and neither had read the rule. This verb is the defect
                    # report answered.
                    #
                    # IT IS A FRONT DOOR, NOT A SECOND OPINION. The verdict
                    # is `Reviser.verify` — the same call, with the same
                    # arguments, that `quality/loop.py` makes to decide
                    # whether to keep an answer — and what the answer CHANGES
                    # is `loop.apply_candidate`, the one definition extracted
                    # in this same lot so that a pre-flight cannot mirror a
                    # declared return differently from the loop and then
                    # answer confidently about a draft the loop never builds
                    # (doctrine 1). Nothing about acceptance is decided here.
                    try:
                        _target = int(args[2])
                    except (IndexError, ValueError):
                        _refuse(
                            "tryline requires a LINE NUMBER as its second "
                            "argument",
                            detail=["usage: tryline DRAFT LINE \"the new "
                                    "line\" --seed=N [the same plan flags "
                                    "`finish` takes]",
                                    "the line number is 1-based, as every "
                                    "brief and every finding in this "
                                    "repository spells it"])
                    if not 1 <= _target <= len(lines):
                        _refuse(
                            f"tryline was asked about L{_target} of a "
                            f"{len(lines)}-line draft",
                            detail=["a line number outside the draft is a "
                                    "question about a line that does not "
                                    "exist, not a rejected candidate — so "
                                    "it REFUSES rather than answering no "
                                    "(doctrine 20)"])
                    _cand = args[3] if len(args) > 3 else ""
                    if not _cand.strip():
                        _refuse(
                            "tryline requires the candidate line as its "
                            "third argument",
                            detail=["an empty candidate is not a revision; "
                                    "pass the whole new line as one quoted "
                                    "argument"])
                    # WHAT THE ANSWER MOVES, asked of the loop's own
                    # definition: the line, PLUS every member of its
                    # declared verbatim return. A caller who edits one
                    # member by hand earns `RETURN_NOT_VERBATIM` ~~on its
                    # mates~~ — measured on this very case while building the
                    # verb, editing L7 of the seed-1000 draft without its
                    # return class put the finding on L10. (2026-11-18: one
                    # flag now, on the changed line where the rest of its
                    # class agrees, on the later line of a class of two.)
                    # WHICH DRAFT THE QUESTION IS ASKED AGAINST (M-303).
                    # The loop's current draft lives in the deferred state
                    # and in no file: `finish` never writes the draft back,
                    # and the ledger beside the file refuses a hand-edit of
                    # it (M-200). So past the loop's first accepted answer
                    # the file is a draft the loop no longer holds, and a
                    # verdict read against it is a stale one — measured on
                    # the first song written through this verb, 2026-09-19:
                    # L5 accepted, applied by hand, and the very next
                    # question refused as an unbriefed revision. Asked WITH
                    # `--propose=defer:PATH`, the question is read against
                    # that state's `accepted_lines`, which is by
                    # construction the draft the open brief was issued on
                    # (its pending record carries that draft's fingerprint
                    # and this checks it). Asked WITHOUT, against the file —
                    # and if a deferred state on the ledger has moved past
                    # the file, that REFUSES rather than answers, naming the
                    # state to ask instead (doctrine 20).
                    from quality.revise import draft_fingerprint as _dfp3
                    _against, _st_path, _st = lines, None, None
                    _open_q, _moved_in = [], []
                    if propose_spec.startswith("defer:"):
                        _st_path = propose_spec.split(":", 1)[1]
                        if not os.path.exists(_st_path):
                            _refuse(
                                f"--propose=defer:{_st_path} — no deferred "
                                f"state there; nothing has been briefed",
                                detail=["a pre-flight against a state the "
                                        "loop has not written is a question "
                                        "about a draft that does not exist "
                                        "yet — run `finish ... "
                                        "--propose=defer:PATH` first, then "
                                        "ask here"])
                        _st = _defer_state(_st_path)
                        # The state's lines are read under the scheme the
                        # run recorded, on the resume's own rule and with
                        # its words (`_defer_scheme_check`, read-only).
                        _defer_scheme_check(_st_path, _st)
                        _check_run_catalog(_st, _catalog_run_basis(lex))
                        if not _st.get("input_draft"):
                            _refuse(
                                f"--propose=defer:{_st_path} — the state "
                                f"was never started by `finish` (no "
                                f"input_draft)")
                        if list(_st["input_draft"]) != list(lines):
                            _refuse(
                                f"--propose=defer:{_st_path} — that state "
                                f"was started on a DIFFERENT handed-in "
                                f"draft than {args[1]}",
                                detail=["the file `finish` was handed never "
                                        "moves; the loop's answers live in "
                                        "the state — hand this verb the same "
                                        "file `finish` was given, and ask "
                                        "about the state's current draft "
                                        "through it"])
                        _cur = list(_st.get("accepted_lines") or lines)
                        if len(_cur) != len(lines):
                            _refuse(
                                f"--propose=defer:{_st_path} — the state's "
                                f"current draft has {len(_cur)} line(s) "
                                f"against the handed-in {len(lines)}")
                        _pend = _st.get("pending") or None
                        if _pend:
                            _prec = _pend.get("record") or {}
                            _precs = list(_prec.get("records") or ())
                            _open_q = ([int(r["line"]) for r in _precs]
                                       if _precs else
                                       [int(x) for x in
                                        (_prec.get("members") or
                                         ([_prec["line"]] if "line" in _prec
                                          else ()))])
                            # A GROUP RECORD NAMES ITS DRAFT BY THE MEMBERS'
                            # TEXTS, not by a fingerprint — that is what its
                            # replay matches on — so it is checked the way it
                            # is spelled: a tamper OUTSIDE the members is not
                            # detectable from a group question, and this
                            # does not pretend otherwise.
                            _gm = list(_prec.get("members") or ())
                            _gt = list(_prec.get("texts") or ())
                            if (_gm and _gt and not _precs
                                    and "line" not in _prec):
                                _now = [_cur[int(m) - 1] for m in _gm
                                        if 1 <= int(m) <= len(_cur)]
                                if _now != _gt:
                                    _refuse(
                                        f"--propose=defer:{_st_path} — the "
                                        f"open question was asked on draft "
                                        f"lines {_gm} reading {_gt!r} but "
                                        f"the state's current draft reads "
                                        f"{_now!r}",
                                        detail=["a state whose pending brief "
                                                "and current draft disagree "
                                                "is not one this verb can "
                                                "read a verdict off; it was "
                                                "written by `finish` and only "
                                                "`pending.answer` is the "
                                                "writer's to edit"])
                            _pfp = ((_precs[0] if _precs else _prec)
                                    .get("draft"))
                            if _pfp and _pfp != _dfp3(_cur):
                                _refuse(
                                    f"--propose=defer:{_st_path} — the "
                                    f"open question was asked on draft "
                                    f"{_pfp} but the state's current draft "
                                    f"is {_dfp3(_cur)}",
                                    detail=["a state whose pending brief and "
                                            "current draft disagree is not "
                                            "one this verb can read a verdict "
                                            "off; it was written by `finish` "
                                            "and only `pending.answer` is "
                                            "the writer's to edit"])
                        _against = _cur
                        _moved_in = [i + 1 for i, (a, b)
                                     in enumerate(zip(lines, _cur)) if a != b]
                        print(f"  AGAINST: the loop's CURRENT draft from "
                              f"{_st_path} — round "
                              f"{_st.get('round')}, status "
                              f"{_st.get('status')!s}; "
                              f"{len(_moved_in)} line(s) moved since the "
                              f"handed-in file"
                              + (f" {_moved_in}" if _moved_in else ""))
                        if _open_q:
                            print(f"  OPEN   : the loop's open question is "
                                  f"{', '.join(f'L{n}' for n in _open_q)}"
                                  f" ({_pend.get('kind')})"
                                  + ("" if _target in _open_q else
                                     f" — L{_target} is NOT among them; the "
                                     f"answer slot will not take it, this "
                                     f"is a verdict and not an answer"))
                            if (_pend.get("kind") == "propose_batch"
                                    and len(_open_q) > 1):
                                print("           a batch's rows are verified "
                                      "in order with each ACCEPTED row folded "
                                      "before the next; its members are "
                                      "independent by the loop's own test, "
                                      "so only a whole-draft finding could "
                                      "read differently there than here")
                    else:
                        _led = BPROV.read_ledger(args[1]) or {}
                        for _sp in list(_led.get("states") or ()):
                            if not os.path.exists(_sp):
                                continue
                            try:
                                with open(_sp, encoding="utf-8") as _fh:
                                    _sj = json.load(_fh)
                            except (OSError, ValueError):
                                continue
                            if not isinstance(_sj, dict):
                                continue
                            _sc = list(_sj.get("accepted_lines") or ())
                            _mv = [i + 1 for i, (a, b)
                                   in enumerate(zip(lines, _sc)) if a != b]
                            if _sc and _mv:
                                _refuse(
                                    f"the loop's current draft is "
                                    f"{len(_mv)} line(s) past this file — "
                                    f"{_mv} moved in the deferred state "
                                    f"{_sp}",
                                    detail=["a verdict read against a draft "
                                            "the loop no longer holds is a "
                                            "stale one, not a pre-flight",
                                            f"ask the same question with "
                                            f"--propose=defer:{_sp}"])
                        print("  AGAINST: the handed-in file (no deferred "
                              "state has moved past it)")
                    _after, _targets = LP.apply_candidate(
                        rv, _against, scheme, _target, _cand)
                    _res = rv.verify(_against, _after, scheme,
                                     targeted=set(_targets),
                                     profile=rv_profile, blueprint=bp_path,
                                     subdivision=subdivision, assume=assume)
                    _ok = bool(_res.get("accepted"))
                    _moved = ", ".join(f"L{n}" for n in sorted(_targets))
                    print()
                    print(f"  VERDICT: {'ACCEPTED' if _ok else 'REJECTED'} "
                          f"— L{_target}")
                    print(f"  MOVES  : {_moved}"
                          + ("" if len(_targets) == 1 else
                             "  (a declared verbatim return moves as a "
                             "class — the loop mirrors it and so does this)"))
                    for _r in _res.get("reasons") or ():
                        print(f"  WHY    : {_r}")
                    _fx = _res.get("fixed") or []
                    _nf = _res.get("new_flags") or []
                    _nn = [c for c in (_res.get("new") or []) if c not in _nf]
                    print(f"  FIXED  : {len(_fx)}"
                          + ("" if not _fx else "  " + ", ".join(
                              f"L{a}:{b}" for a, b in _fx)))
                    # THREE COUNTS, NEVER SUMMED (doctrine 79). A new FLAG
                    # rejects; a new NOTE does not; a coverage regression is
                    # a third thing again — a pair that was JUDGED and is
                    # now REFUSED, which is neither a fix nor a new finding.
                    print(f"  NEW FLAG: {len(_nf)}"
                          + ("" if not _nf else "  " + ", ".join(
                              f"L{a}:{b}" for a, b in _nf))
                          + ("" if _nf else "  (a new flag is what rejects)"))
                    print(f"  NEW NOTE: {len(_nn)}"
                          + ("" if not _nn else "  " + ", ".join(
                              f"L{a}:{b}" for a, b in _nn))
                          + "  (notes never reject — doctrine 7)")
                    _cr = list(_res.get("coverage_regressions") or ())
                    print(f"  COVERAGE LOST: {len(_cr)}"
                          + ("" if not _cr else "  " + ", ".join(map(str, _cr))
                             + "  (previously JUDGED, now REFUSED — not a "
                               "new finding and not a fix)"))
                    _lyric_result(**_lexicon_kw(), version=1, status="tryline",
                                  command="tryline", line=_target,
                                  moves=sorted(_targets), candidate=_cand,
                                  accepted=_ok,
                                  reasons=list(_res.get("reasons") or ()),
                                  fixed=[list(x) for x in _fx],
                                  new_flags=[list(x) for x in _nf],
                                  new_notes=[list(x) for x in _nn],
                                  coverage_regressions=[str(x) for x in _cr],
                                  against="state" if _st is not None
                                  else "file",
                                  state=_st_path,
                                  state_round=(_st or {}).get("round"),
                                  state_status=(_st or {}).get("status"),
                                  moved_since_handed_in=list(_moved_in),
                                  open_question=list(_open_q),
                                  transport_token=None)
                    # EXIT 3 ON A REJECTION, matching `revise`/`song`'s "a
                    # gate said no" code rather than 2, which this file
                    # reserves for a question the harness could not answer.
                    # A rejected candidate IS an answer.
                    sys.exit(0 if _ok else 3)

                from quality import replay_memo as RM
                # Alternate CLI/connector spellings of the same resolved selector
                # identify the same journal. Keep ordinary pre-catalog keys intact.
                _catalog = getattr(lex, "catalog_selection", None)
                _replay_argv = sys.argv[1:]
                if _catalog is not None:
                    for flag in _CATALOG_FLAGS:
                        _replay_argv = _strip_flag(_replay_argv, flag)
                    _replay_argv.append("--catalog-selection=" + json.dumps(
                        _catalog, sort_keys=True, separators=(",", ":")))
                _rm_key = RM.run_key([*_replay_argv, f"writing-policy:{rv.writing_policy}"],
                                     input_paths=(args[1], bp_path),
                                     reader_scheme=resolve_reader_scheme(None))
                # Recognize the exact pre-policy checkpoint only to preserve
                # its accepted draft in a typed new-run park, never for replay.
                _legacy_checkpoint_key = RM.run_key(
                    sys.argv[1:], input_paths=(args[1], bp_path),
                    reader_scheme=resolve_reader_scheme(None))
                from quality.propose import ProposerUnavailable
                try:
                    propose, propose_group, say_proposer = _resolve_proposer(
                        propose_spec, lines=lines, checkpoint_key=_rm_key,
                        legacy_checkpoint_key=_legacy_checkpoint_key,
                        catalog_selection=_catalog_run_basis(lex))
                except _JournalCapacity as e:
                    _journal_stop(e, plan=finish_plan if cmd == "finish" else None)
                except ProposerUnavailable as e:
                    _refuse(f"the declared proposer cannot resume: {e}")
                # DISCLOSED BEFORE THE RUN AS WELL AS AFTER IT, and the two
                # are the same callable. Which proposer wrote the draft is
                # the first thing a reader of this output needs and the last
                # thing they can reconstruct from it — the same argument
                # `_say_blueprint()` already makes one flag over.
                print(say_proposer())
                # THE REPLAY MEMO (M-167). A deferred run is RESUMED by
                # replaying its whole prefix, and the cost was never the
                # answers (the defer proposer replays those instantly) — it
                # is re-grading drafts this process already judged. The memo
                # is a delegating proxy over the SAME reviser, keyed on the
                # run's frozen inputs, module-level so the connector's warm
                # worker (M-155) keeps it across resumes; a miss IS the old
                # behaviour, and quality/replay_memo.py carries the argument.
                from quality import replay_memo as RM
                try:
                    from quality.propose import ProposerUnavailable as _PR_unavailable
                except ImportError:                       # pragma: no cover
                    class _PR_unavailable(Exception):     # never raised
                        pass

                def _R_pm():
                    from quality import relations as _RPM
                    return _RPM
                from quality import revise as _RV_mod
                rv_loop, say_memo = RM.wrap(rv, _rm_key, len(lines))
                # THE SAVED POSITION (LOOP_REDESIGN.md §2.0): a deferred run
                # resumes where its last call stopped when the cursor was
                # taken under this run and this scorer; otherwise it replays
                # from round 1 and says why. A cursor that does not reproduce
                # (`CursorMismatch`) is dropped and the run replays.
                _bind = getattr(say_proposer, "bind", None)
                _resume_at = (_bind(_rm_key, _scorer_identity())
                              if _bind is not None and _rm_key is not None
                              else None)
                # THE SAFE POINT (LOOP_REDESIGN.md §2.3b; exit 5, owner
                # ruling Q3, 2026-10-02). A deferred run that knows when its
                # call will be killed stops BETWEEN two steps instead. The
                # deadline is the one the connector already sets for every
                # call; nothing here declares a limit of its own.
                _deadline = None
                _dl_env = os.environ.get("LYRIC_REQUEST_DEADLINE_MS")
                if _dl_env and propose_spec.startswith("defer:"):
                    try:
                        _dl_at = float(_dl_env) / 1000
                    except ValueError:
                        _dl_at = math.nan
                    if math.isfinite(_dl_at):
                        _deadline = LP.Deadline(_dl_at)

                def _arm(proposer):
                    _set = getattr(proposer, "set_deadline", None)
                    if _set is not None and _deadline is not None:
                        _set(_deadline)
                _arm(say_proposer)
                try:
                    try:
                        result = LP.revise_loop(rv_loop, lines, scheme,
                                                blueprint=bp_path,
                                                subdivision=subdivision,
                                                assume=assume,
                                                profile=rv_profile,
                                                propose=propose,
                                                propose_group=propose_group,
                                                resume=_resume_at,
                                                deadline=_deadline)
                    except LP.CursorMismatch:
                        propose, propose_group, say_proposer = _resolve_proposer(
                            propose_spec, lines=lines, checkpoint_key=_rm_key,
                            legacy_checkpoint_key=_legacy_checkpoint_key,
                            catalog_selection=_catalog_run_basis(lex))
                        _b2 = getattr(say_proposer, "bind", None)
                        if _b2 is not None:
                            _b2(_rm_key, _scorer_identity(), use=False,
                                strip="mismatch")
                        _arm(say_proposer)
                        result = LP.revise_loop(rv_loop, lines, scheme,
                                                blueprint=bp_path,
                                                subdivision=subdivision,
                                                assume=assume,
                                                profile=rv_profile,
                                                propose=propose,
                                                propose_group=propose_group,
                                                deadline=_deadline)
                except _JournalCapacity as e:
                    _journal_stop(e, machine=_lyric_run_record(say_memo, say_proposer,
                                  finish_plan if cmd == "finish" else None),
                                  plan=finish_plan if cmd == "finish" else None)
                except _NeedProposal as need:
                    # EXIT 4 — SUSPENDED, and it is a fourth code for the same
                    # reason `song`'s flag verdict needed a third: 0 is "the
                    # draft is clean", 2 is "the harness could not answer", 1
                    # is Python's own uncaught exception, and 3 is "answered,
                    # and a flag stands". None of those is "answered, and it
                    # is your turn" — a gate that is WAITING is not a gate
                    # that failed, and a caller in a pipeline has to tell a
                    # suspension from a verdict (doctrine 20, one code
                    # further out).
                    path = propose_spec.split(":", 1)[1]
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(say_proposer.state, fh, indent=2)
                        fh.write("\n")
                    print(f"\n  SUSPENDED — the loop asked for a "
                          f"{need.kind} it has no answer for, and will not "
                          f"guess one.")
                    print(say_memo())
                    print(_R_pm().pair_memo_disclosure())
                    print(_RV_mod.memo_disclosure())
                    print(f"  Written to {path}. Fill `pending.answer`, then "
                          f"run the SAME command again.\n")
                    print(need.prompt)
                    _lyric_result(**_lexicon_kw(), status="suspended", exit=4,
                                  **_numbering_kw(),
                                  **({"pronunciations": lex.pronunciations} if any(
                                      "numbering" in row for row in lex.pronunciations) else {}),
                                  **_lyric_run_record(say_memo, say_proposer,
                                                     finish_plan if cmd == "finish" else None))
                    sys.exit(4)
                except LP.SafePointStop as stop:
                    # EXIT 5 — STOPPED AT A SAFE POINT. Not a 4: nothing is
                    # asked, and an answer sent to this state would be
                    # refused. Not a 2: the harness did not fail to answer,
                    # it ran out of time between two steps and kept
                    # everything it had done (LOOP_REDESIGN.md §2.3b).
                    say_proposer.stopped(stop.step)
                    path = propose_spec.split(":", 1)[1]
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(say_proposer.state, fh, indent=2)
                        fh.write("\n")
                    print(f"\n  STOPPED at a safe point — this call's time was "
                          f"nearly up, so the loop stopped before its next "
                          f"step ({stop.step}) instead of being killed in the "
                          f"middle of it. Nothing is lost: the saved "
                          f"position, the verdicts and the menus already "
                          f"built are in {path}.")
                    print(say_memo())
                    print(f"  Run the SAME command again with no answer to "
                          f"continue.\n")
                    _lyric_result(**_lexicon_kw(), status="stopped", exit=5,
                                  **_numbering_kw(),
                                  **({"pronunciations": lex.pronunciations} if any(
                                      "numbering" in row for row in lex.pronunciations) else {}),
                                  stopped_before=stop.step,
                                  final_draft=list(say_proposer.state.get(
                                      "accepted_lines") or ()),
                                  **_lyric_run_record(say_memo, say_proposer,
                                                     finish_plan if cmd == "finish" else None))
                    sys.exit(5)
                except _PR_unavailable as e:
                    # THE FAR SIDE OF THE `call:` SEAM COULD NOT BE REACHED
                    # (M-254). Not a line the writer declined — that parses
                    # to None and costs an attempt inside the loop — but no
                    # writer at all: no credential, no model, transport
                    # exhausted after the proposer's own bounded retries.
                    # A REFUSED at exit 2, naming the seam, rather than
                    # Python's exit 1 and a traceback the connector can
                    # only report as "subprocess failure" (doctrine 20).
                    _refuse(f"the declared proposer could not answer: {e}",
                            detail=[f"--propose={propose_spec}: the harness "
                                    f"imported the module it was told to and "
                                    f"the module could not reach its writer",
                                    "nothing about the DRAFT is decided by "
                                    "this — the loop was interrupted, no "
                                    "verdict stands, and the same command "
                                    "answers once the far side is reachable",
                                    "a malformed reply is NOT this refusal: "
                                    "it parses to None and the loop moves on"],
                            machine=_lyric_run_record(say_memo, say_proposer,
                                                      finish_plan if cmd == "finish" else None))
                print(result)
                print(say_memo())
                # THE PAIR MEMO'S OWN LINE (M-217's remainder): the schema
                # judge remembers each line pair's verdict per declaration,
                # so a candidate draft re-judges only the pairs its changed
                # line touches; what was served and what was judged, apart.
                print(_R_pm().pair_memo_disclosure())
                print(_RV_mod.memo_disclosure())
                print(say_proposer(done=True))
                # THE VERDICT'S CODE, COMPUTED ONCE and read by the stamp,
                # the state file and the exit below (doctrine 1). `revise`
                # used to exit 0 on NO_PROGRESS with unresolved lines, so
                # "the loop gave up" was indistinguishable from "the draft
                # is clean" to any caller reading the code and not the
                # prose; 3 already means "answered, and a finding stands"
                # on `song`/`brief`, and `result.unresolved` is the union
                # of flagged and pursued, so a pursued note held open to
                # the end is a 3 exactly like a flag (2026-08-17, the
                # owner's order made a pipeline fact).
                _open = sorted(b.line_no for b in result.unresolved)
                # THE FLAGGED SUBSET OF `_open`, published beside it
                # (2026-11-16, Refs #665): `_open` also holds lines kept open
                # by a pursued note or an unjudged check, which carry no
                # flag. Read off `result.unresolved_flagged`, the split the
                # exit code below reads too. Neither the exit code nor
                # `_open` changes.
                _flagged_open = sorted({b.line_no
                                        for b in result.unresolved_flagged})
                # AND THE WHOLE-DRAFT FLAGS (M-186, 2026-09-01). `song` exits
                # 3 on a whole-draft FLAG — STACKED_DRAFT, TITLE_NOT_IN_HOOK,
                # HOOK_ABSENT name no line and are a SEPARATE count from the
                # open lines (doctrine 79) — and this block read
                # `result.unresolved` alone, so `finish` stamped a draft
                # `song` refuses to pass as `exit 0 — no flag stands`.
                # CLAUDE.md promised the 3; probed on a TITLE_NOT_IN_HOOK
                # draft, the stamp said 0.
                _whole_codes = [f.code for f in result.whole_flags]
                # An unresolved reading now gets a repair question too.
                # Its exhausted budget remains exit 2 (unknown), not a
                # manufactured lyric rejection at exit 3.
                _code = (3 if (result.unresolved_flagged or result.unresolved_pursued
                               or _whole_codes) else
                         0 if result.coverage_certified else 2)
                _coverage = result.coverage or {
                    "pairs_mandated": result.pairs_mandated,
                    "pairs_judged": result.pairs_judged,
                    "pairs_refused": result.pairs_refused,
                    "scope": "requested_layers", "certified": result.coverage_certified}
                from dataclasses import asdict as _finding_dict
                _stamp_subject = (f"seed {finish_seed}" if cmd == "finish"
                                  else "declared mandate")
                _stamp = (f"[FINISHED — {_stamp_subject} — exit {_code} — "
                          f"{result.stop_reason.upper()} after {len(result.rounds)} round(s) — "
                          + ("UNRESOLVED: " + ", ".join(f"L{n}" for n in _open)
                             if _open else "no line flag stands")
                          + (" — WHOLE-DRAFT FLAG: " + ", ".join(_whole_codes)
                             if _whole_codes else "")
                          + (" — COVERAGE UNCERTIFIED: " + ", ".join(
                              _coverage.get("refused_obligations", ()))
                             if not result.coverage_certified else "") + "]")
                if cmd == "finish":
                    from quality import plan as _presentation_plan
                    _song_text = _presentation_plan.render_song(finish_plan, result.lines).rstrip()
                elif bp_path:
                    from quality.plan import render_blueprint_song
                    _song_text = render_blueprint_song(bp_path, result.lines).rstrip()
                else:
                    _song_text = "\n".join(result.lines)
                _presentation_text = _song_text + "\n\n" + _stamp
                print("  COVERAGE: " + json.dumps(_coverage, sort_keys=True))
                _cp = getattr(propose, "checkpoint", None)
                if _cp is not None:
                    try:
                        _complete = ({"complete": {
                            "stop": result.stop_reason, "exit": _code,
                            "draft": draft_fingerprint(lines),
                            "final": draft_fingerprint(result.lines),
                            "unresolved": _open, "flagged_lines": _flagged_open,
                            "whole_flags": list(_whole_codes)}}
                            if propose_spec.startswith("defer:") else {})
                        _cp(result.lines, len(result.rounds), "finished",
                            final_draft=list(result.lines), coverage=_coverage,
                            stop=result.stop_reason, exit=_code, **_complete)
                    except _JournalCapacity as e:
                        _journal_stop(e, machine=_lyric_run_record(say_memo, say_proposer,
                                      finish_plan if cmd == "finish" else None),
                                      plan=finish_plan if cmd == "finish" else None)
                # A legacy resume must not gain fields absent from its frozen record.
                from quality.schema_instance_evidence import for_grade as _finished_instances
                print("  lyric result: " + json.dumps({
                    "version": 1, "status": "finished", "input_draft": list(lines),
                    "transport_token": os.environ.get("LYRIC_CONTROL_TOKEN"),
                    "lexicon": dict(_LEXICON_IDENTITY),
                    "reader_scheme": resolve_reader_scheme(None),
                    "accepted_lines": list(result.lines),
                    "final_draft": list(result.lines), "coverage": _coverage,
                    **({"schema_instance_evidence": _finished_instances(
                        rv, result.lines, rv.mandate(result.lines, scheme),
                        blueprint=bp_path, provenance={**_lexicon_kw(), "voices": not lex.strip_parens})}
                       if resolve_reader_scheme(None) == "v2"
                       and _REPORT["instance_evidence"] else {}),
                    "pronunciations": lex.pronunciations,
                    **_numbering_kw(),
                    "pronunciation_options": reading_options(lex, result.lines, _coverage),
                    "stop": result.stop_reason, "stop_reason": result.stop_reason.upper(),
                    "rounds": len(result.rounds), "unresolved_lines": _open,
                    "flagged_lines": _flagged_open,
                    "whole_flags": _whole_codes,
                    "findings": [_finding_dict(f) for f in result.findings],
                    "presentation_text": _presentation_text,
                    "shape_status": "performance_order" if cmd == "finish" or bp_path else "declared_line_order",
                    **_lyric_run_record(say_memo, say_proposer,
                                       finish_plan if cmd == "finish" else None),
                    "exit": _code},
                    ensure_ascii=False, separators=(",", ":")), flush=True)
                # THE FINDINGS STANDING AT THE STOP, in the report's own
                # `FINDING [SEV] CODE: …` spelling (M-186): the pursued
                # notes (HOMEOTELEUTON/MODAL_RHYME) and the flags on the
                # open lines, and the whole-draft flags. `LoopResult`'s own
                # text names the LINES and the RULE; it never printed the
                # findings, so the connector's `extractBannedPairs` read []
                # off every `lyric_revise` result and the chat surface's ban
                # chip could not fire on the finishing verb — round 10's
                # drift into night/light/sight/might was countable nowhere.
                if result.unresolved or _whole_codes:
                    print("\n  STANDING AT THE STOP — the findings the open "
                          "lines and the whole draft still carry, in the "
                          "report's own spelling:")
                    for _b in result.unresolved:
                        for _f in _b.findings:
                            if _f.severity == "flag" or _f.code in (
                                    LP.MANDATORY_PURSUE
                                    | frozenset(getattr(rv.rdecl, "pursue",
                                                        ()) or ())):
                                print(f"    L{_b.line_no}: FINDING {_f}")
                    for _f in result.whole_flags:
                        print(f"    WHOLE-DRAFT: FINDING {_f}")
                if propose_spec.startswith("defer:"):
                    # The run reached a stop condition, so `pending` is empty
                    # and `answered` is now a COMPLETE record. Written on the
                    # way out for the same reason it is written on suspension:
                    # a state file that only exists while a run is unfinished
                    # would make the replayable artefact the one thing a
                    # finished run does not leave behind.
                    # AND IT SAYS IT IS COMPLETE (M-183): the stop, the code,
                    # the draft it stopped on and the lines left open, so the
                    # next run of the same command can tell a writer it is
                    # replaying a finished run rather than resuming one, and
                    # the chat driver can decline to carry it forward.
                    # `draft` is the INPUT's fingerprint — the file a re-run
                    # hands in again — and `final` the loop's output, which
                    # differs from it whenever a line was fixed.
                    say_proposer.state["complete"] = {
                        "stop": result.stop_reason, "exit": _code,
                        "draft": draft_fingerprint(lines),
                        "final": draft_fingerprint(result.lines),
                        "unresolved": _open,
                        "flagged_lines": _flagged_open,
                        # the whole-draft flags that made a 3 with no line
                        # open (M-186; carried since 2026-09-02 so the
                        # COMPLETE notice can name the cause)
                        "whole_flags": list(_whole_codes)}
                    with open(propose_spec.split(":", 1)[1], "w",
                              encoding="utf-8") as fh:
                        json.dump(say_proposer.state, fh, indent=2)
                        fh.write("\n")
                if result.lines != lines:
                    print("\n  FINAL DRAFT:")
                    for i, l in enumerate(result.lines, 1):
                        mark = "*" if l != lines[i - 1] else " "
                        print(f"  {mark} L{i}: {l}")
                if cmd == "finish" or propose_spec.startswith(("defer:", "call:")):
                    print("\n  THE SONG, PERFORMANCE ORDER:\n")
                    print(_presentation_text)
                # EXIT 3 WHEN ANYTHING ACTIONABLE STANDS — `_code` above
                # carries the argument, and this is its one reader.
                if _code:
                    sys.exit(_code)
        except NoMandate as e:
            # Exit 2, not 0. A refusal is not a pass and a caller in a
            # pipeline has to be able to tell them apart; the traceback this
            # replaces said the same thing in six frames of noise.
            #
            # FIRST, and not merely by luck: `NoMandate` IS-A `ValueError`,
            # so this clause has to sit ahead of the one below or every
            # missing mandate would print the generic refusal instead of the
            # one that names what is missing.
            #
            # TWO REFUSALS UNDER ONE NAME, AND ONE HEADLINE OVER BOTH WAS
            # FALSE FOR THE SECOND (2026-08-24, `MISSING.md` M-102).
            # `NoMandate` is raised both when NOTHING was declared and when
            # something WAS and this reader refused it -- an unknown structure
            # row, a label naming no group, a song-wide relation standing
            # beside a structure. Printing "given nothing to check against" at
            # a caller who handed in groups, a structure and a relation names
            # the wrong cause in the loudest line of the report, which is the
            # shape doctrine 20 is about. `empty` is set at the one raise site
            # that means it.
            if getattr(e, "empty", False):
                print("  REFUSED — this verb was given nothing to check "
                      "against.")
            else:
                print("  REFUSED — the mandate was not accepted.")
            for ln in str(e).splitlines():
                print(f"  {ln}")
            _lyric_result(**_lexicon_kw(), status="refused", exit=2, refusal=str(e))
            sys.exit(2)
        except ValueError as e:
            # THE SAME REFUSAL, FOR ALL FOUR VERBS — FIXED 2026-08-13. A
            # blueprint whose line count does not match the draft is a
            # DECLARATION MISMATCH, not a crash: `Reviser._meter_findings`
            # correlates blueprint placements to draft lines BY POSITION and
            # raises rather than silently misaligning every line after the
            # first difference, which is the right call and is deliberately
            # worded. Only `song` routed it — it had a private copy of this
            # handler — so `brief FILE MANDATE --blueprint=BP`, `verify` and
            # `revise` printed a raw traceback and exited 1 on the identical
            # user mistake that `song` answered with `REFUSED` and exit 2.
            # Same family as the `candidates` KeyError fixed earlier the same
            # day (a user-facing verb tracebacking where its sibling refuses)
            # except loud rather than silent, and the same remedy: ONE
            # refusal shape, reached by every verb that can provoke it.
            #
            # BROAD ON `ValueError` AND NOT WIDER, ON PURPOSE. It catches the
            # rest of the blueprint-reading family a wrong file provokes —
            # `pulses must be positive`, `groups (3, 3) sum to 6, not 4`,
            # `Invalid literal for Fraction`, and `json.JSONDecodeError`,
            # which is a `ValueError` subclass — all of which are a statement
            # about the FILE the caller named. It deliberately does NOT catch
            # `KeyError`: `KeyError: 'bars'` from a section missing a
            # required field looks identical, at this frame, to
            # `KeyError: 'anchor_syllables'`, which was a REAL defect in this
            # spine and was found precisely because it escaped. Swallowing
            # that class here would hide the next one (doctrine 48's own
            # failure mode, and §12's argument against broad handlers).
            # `_refuse` and not a fourth `print(f"  REFUSED — ...")`: this
            # clause and the `grid`/`fit`/`function` branches above have to
            # print the SAME refusal about the SAME file, and the only way
            # that is guaranteed rather than believed is one printer.
            _refuse(e, sides)

        # ---------------------------------------------------------------
        # `song`'S EXIT CODE — A FLAG IS NOT A REFUSAL AND IT IS NOT A PASS
        #
        # THE DEFECT: a real run reported 19 FLAG findings on 16 lines and
        # exited 0, so nothing in a pipeline could gate on it. `song` is the
        # WHOLE-SONG verb — the one a build step runs — and it answered
        # "there are nineteen things wrong with this" in the same byte a
        # clean song answers with.
        #
        # WHAT THE OTHER VERBS DO, checked before choosing rather than
        # asserted: `brief`, `verify`, `revise` and `song` all exit 2 on a
        # refusal (`NoMandate`, a blueprint/draft length mismatch, an
        # unparseable blueprint) and 0 on absolutely everything else —
        # `verify` prints `VERDICT: REJECTED` and exits 0, `revise` prints
        # `no_progress` and exits 0, `candidates` exits 2 on a word it
        # cannot read, `--fallback=bogus` exits 2. So 2 in this project
        # already means ONE thing, consistently: THE HARNESS DID NOT ANSWER.
        #
        # WHICH IS WHY A FLAG MAY NOT BE 2. A flag is the harness answering
        # — it read the song and found a defect. Charging that to the
        # refusal code would make "sixteen lines overflow their bars"
        # indistinguishable from "no mandate was declared", which is
        # doctrine 20's own collapse ("inconclusive by construction" is not
        # a result) run backwards. And it may not stay 0, because that is
        # the defect. So it is a THIRD code.
        #
        #   0  answered, and nothing carries a flag
        #   1  NOT USED HERE — an uncaught exception is Python's own 1, and
        #      a gate that read 1 as "flags found" would pass a crash
        #   2  REFUSED (doctrine 20): could not answer
        #   3  answered, and at least one FLAG stands
        #
        # BOTH HALVES OF THE FINDING SET COUNT, and the whole-draft half is
        # the one a gate would most easily have lost. `brief()` is built
        # from `inspect()`'s `per_line` half, so a finding that names no
        # line is in no `Brief` — `HOOK_ABSENT` (the song-function layer's
        # ONLY flag) and the floor's `STACKED_DRAFT` (`FUNCTION_WORD_HEAVY`
        # until 2026-12-07, `LEXICAL_MONOTONY` until 2026-11-22). `verify()`
        # already reads them and a whole-draft flag can REJECT a revision,
        # so a `song` that exited 0 over one would be certifying a draft the
        # very same run refuses to accept a revision of. THE TWO COUNTS ARE
        # NOT SUMMED (doctrine 79): the message states them separately,
        # because one names lines and the other structurally cannot.
        #
        # SCOPED TO `song`, ON PURPOSE. `brief` is the interactive "what do
        # I fix next" verb and every one of its useful runs has flags; a
        # gate wants the whole-song verb, and moving `brief` in the same
        # commit would silently change an exit code four other cases in
        # `quality/test_verbs.py` assert on. NOTES NEVER MOVE IT: a note is
        # a measurement handed back and doctrine 96 says a convention a
        # writer may depart from cannot be the thing that fails a check.
        # Computed from the finding set, never from the rendering — the
        # rollup above collapses 48 findings into 3 rows and does not move
        # this by one (`quality/test_verbs.py` §15).
        # THE LENGTH GATE IS CHECKED FIRST AND EXITS 2, not 3. Exit 3 means
        # "answered, and a finding stands"; this is the harness saying it
        # COULD NOT ANSWER about a whole layer, which is exit 2's meaning and
        # the code `NoMandate` and an undecodable file already take. A caller
        # in a pipeline can tell "your song has a defect" from "I cannot
        # grade a song this length" — which is the distinction doctrine 20
        # exists for, and which a note beside exit 0 destroyed.
        if cmd == "song" and song_counts and not song_counts.get("coverage", {}).get("certified", True):
            print("\n  EXIT 2 — required checks remain unjudged: " + ", ".join(
                  song_counts["coverage"].get("refused_obligations", ())))
            sys.exit(2)
        if cmd == "song" and song_counts and song_counts.get(
                "ungraded_length"):
            print(f"\n  EXIT 2 — this draft's length reaches no calibrated "
                  f"profile, so every length-sensitive check was SKIPPED. "
                  f"The rhyme, meter and structure layers above DID report "
                  f"and their findings stand; what is missing is the floor, "
                  f"and a run that cannot certify may not exit 0 (doctrine "
                  f"20). Write inside a calibrated length, calibrate this "
                  f"one, or declare "
                  f"`FloorDeclaration(uncalibrated_length='note')`.")
            sys.exit(2)
        if cmd == "song" and song_counts and (song_counts["flags"]
                                              or song_counts["whole_flags"]):
            per_line = (f"{song_counts['flags']} FLAG finding(s) on "
                        f"{len(song_counts['flagged_lines'])} line(s) "
                        f"{line_range(song_counts['flagged_lines'])}"
                        if song_counts["flags"] else "no per-line FLAG")
            whole_part = (f"{song_counts['whole_flags']} WHOLE-DRAFT FLAG(S) "
                          f"naming no line"
                          if song_counts["whole_flags"] else
                          "no whole-draft FLAG")
            print(f"\n  EXIT 3 — {per_line}; {whole_part}. Two counts, not a "
                  f"sum (doctrine 79): one names lines and the other cannot. "
                  f"Not a refusal (2, doctrine 20: the harness answered) and "
                  f"not a pass (0). {song_counts['notes']} NOTE(s) are "
                  f"reported above and are NOT counted here — a note is a "
                  f"measurement handed back, never a defect (doctrine 96/79)")
            sys.exit(3)

    else:
        # WAS EXIT 0. An unrecognised verb printed one line and returned
        # SUCCESS, so a pipeline could not tell `lyric_harness.py schme ...`
        # (a typo) from a clean run of a real verb that found nothing -- the
        # same shape of defect the flag values on every verb above had, at
        # the verb level. `--voices=true` reached here too, since the global
        # bare-presence parse did not consume it and it became `cmd`.
        _refuse(f"unknown command {cmd!r}. Run with --help for the verb "
                f"list; `wiring` prints which verb runs on which layer.")


def cli():
    """`main()` under the script's own refusal handlers — ONE dispatch,
    TWO entrances (`MISSING.md` M-155).

    Extracted from the `__main__` block the day the warm worker's
    byte-equality battery caught the seam it closes: `mcp/worker.py`
    called `main()` directly, so a missing file answered exit 1 with a
    traceback through the worker and `REFUSED` exit 2 through the
    script — the same command, two different answers, which is the
    drift a second copy of these handlers would have made permanent
    (doctrine 1). Both entrances call THIS function now; the
    `__main__` block keeps only what is script-only (the module-alias
    line, which an import-entrance never needs).
    """
    # THE LAST TWO SHAPES THAT STILL REACHED A USER AS A TRACEBACK — FIXED
    # 2026-08-15. Every verb in this file was given ONE refusal shape
    # (`REFUSED — ...`, exit 2) a piece at a time — `candidates` on an OOV
    # word, `--fallback=bogus`, a blueprint/draft length mismatch, `song`'s
    # private handler, `--propose`'s vocabulary — and TWO whole classes were
    # never covered, on any verb, because no single verb owned them.
    # MEASURED at a3536ce, on the shipped file:
    #     $ python3 lyric_harness.py brief                    -> IndexError, 1
    #     $ python3 lyric_harness.py brief missing.txt ABAB   -> FileNotFound, 1
    # Exit 1 is Python's own uncaught exception, so a caller in a pipeline
    # reading 1 as "the harness crashed" was right, and reading it as "my
    # arguments were wrong" had no way to tell (doctrine 20).
    #
    # THEY ARE CAUGHT SEPARATELY AND SAID DIFFERENTLY, because they are not
    # the same fact. A named file that is not there is ALWAYS the caller's —
    # `OSError` carries the filename and the OS's own reason, so the refusal
    # can name both. A missing positional is NOT always the caller's: an
    # `IndexError` from four frames inside a grader is a DEFECT in this file,
    # and a handler that reported it as "you left out an argument" would be
    # collapsing two different things into one message, which is the error
    # doctrine 20 is about. So that refusal states the argument count it
    # actually received AND says plainly that a complete-looking command line
    # reaching it is a bug to report, with the exception carried through.
    #
    # AND `UnicodeDecodeError` IS NEITHER OF THOSE, WHICH IS WHY IT ESCAPED
    # BOTH — added 2026-08-15, after the sweep above was re-run against the
    # file the sweep itself produced. It is a `ValueError`, so `except
    # OSError` never saw it, and it carries no filename, so a clause here
    # could not have named the file even if it had. `UndecodableLyricFile`
    # is raised at `read_lyric_text`, where the path is in scope, and this
    # handler just prints what it was already told.
    try:
        main()
    except RuntimeError as e:
        # THE SCHEMA DOOR'S PAIR GUARD (`MISSING.md` M-240, 2026-09-04). The
        # 77-schema default door builds every candidate pair over the whole
        # draft and refuses past `relations.realise`'s `max_pairs`; the
        # planner's envelope reaches lengths past that wall since M-239
        # (measured: 108 lines grade in 330 s, 144 lines refuse). A wall
        # reached is a REFUSAL with its reason, not a traceback — and it is
        # NOT caught inside the grader, because a draft graded on the
        # narrow door alone while the report reads like the default would
        # be a verdict wearing the wrong coordinate (doctrine 1).
        if "candidate explosion" not in str(e):
            raise
        _refuse(f"the whole-vocabulary judgment refused this draft: {e}",
                detail=["judging every pair against every registry schema "
                        "considers every candidate pair "
                        "over the whole draft, so its cost grows with the "
                        "SQUARE of the line count and it stops at a declared "
                        "pair guard (`relations.realise`, max_pairs). "
                        "MEASURED on the planner's fixture draft: 53 lines "
                        "56 s, 108 lines 330 s, 144 lines refused.",
                        "declare `relation` (one for every group), or "
                        "with a `groups` mandate `group_types` (one per "
                        "group), so the registry is not searched "
                        "song-wide; the song keeps the length it was asked "
                        "for. A whole-vocabulary judgment that scales "
                        "is `MISSING.md` M-240, open."])
    except LexicalAssetUnavailable as e:
        _refuse(str(e))
    except UndecodableLyricFile as e:
        _refuse(str(e),
                detail=["this harness reads lyrics and corpora as UTF-8 and "
                        "does NOT substitute a replacement character for a "
                        "byte it cannot decode — a file read that way grades "
                        "as text and reports nothing wrong (doctrine 20).",
                        "if the file is in another encoding, convert it: "
                        "`iconv -f latin1 -t utf-8 FILE > FILE.utf8`."])
    except OSError as e:
        _refuse(f"{e.filename or 'a file this verb was given'} — "
                f"{e.strerror or e}",
                detail=["the path is read relative to the working directory, "
                        "not to any file already handed in."])
    except IndexError as e:
        # The verb is the first argument that is not a global flag
        # (`--input-format=`, `--fallback=`, ... ride ahead of it).
        _pos = [i for i, a in enumerate(sys.argv[1:], 1)
                if not a.startswith("--")]
        verb = sys.argv[_pos[0]] if _pos else "(no verb)"
        n = max(0, len(sys.argv) - 1 - _pos[0]) if _pos else 0
        _refuse(f"{verb} — ran out of arguments at {n} given",
                detail=["`--help` prints every verb's usage line; `wiring` "
                        "prints which verb runs on which layer.",
                        f"IF THE COMMAND LINE WAS COMPLETE this is a DEFECT "
                        f"in lyric_harness.py and not your mistake — the "
                        f"exception was {e!r}. Please report it with the "
                        f"command you ran."])


if __name__ == "__main__":
    # ONE FILE, TWO MODULE OBJECTS — and the first thing this branch has to
    # do is stop being two, because an `except` clause below cannot catch a
    # class raised by the other copy.
    #
    # Run as a script this file is `__main__`. Every module under `quality/`
    # does `from lyric_harness import ...`, which finds no `lyric_harness` in
    # `sys.modules`, RE-EXECUTES this whole file under that name, and binds a
    # SECOND, unrelated set of every class and function in it. Two
    # `Lexicon`s, two `Declaration`s, two of everything, differing by
    # identity and by nothing else — which is invisible until identity is
    # what a statement rests on. It rests on it here: `read_lyric_text`
    # reached through `quality/readability.py` raises
    # `lyric_harness.UndecodableLyricFile` and this block catches
    # `__main__.UndecodableLyricFile`, so the refusal added in this same
    # commit was caught for seven verbs and MISSED for the eighth —
    # `readability`, which kept exiting 1 with a traceback whose last line
    # reads `lyric_harness.UndecodableLyricFile: ... not valid UTF-8`. The
    # message was right, the handler was right, and they were about two
    # different classes.
    #
    # `setdefault` rather than assignment, and BEFORE `main()`, which is
    # where every `from quality import ...` happens: any importer arriving
    # afterwards is handed this module instead of re-running the file. It
    # also stops the double execution (47.9ms, `-X importtime`) and collapses
    # the two copies of every module-level cache into the one the CLI is
    # actually using. `setdefault` is not paranoia about a race — it says
    # that if something has ALREADY imported this file under its own name,
    # that copy wins and this branch does not swap it out underneath it.
    sys.modules.setdefault("lyric_harness", sys.modules["__main__"])

    cli()
