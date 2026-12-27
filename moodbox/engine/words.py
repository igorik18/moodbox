"""Music from a word or a nickname: the word is the seed of the track and its letters are the melody.

Every letter always gives the same scale degree; vowels are twice as long as consonants. So a word keeps
its tune in any mood — the mood only changes the scale, tempo, harmony and instruments around it."""
from __future__ import annotations

import unicodedata

MAX_WORD = 25  # the longest Twitch nickname
_CYR = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
_LAT = "abcdefghijklmnopqrstuvwxyz"
_VOWELS = set("аеиоуыэюяіїєaeiouy")
_SILENT = set("ъь")


def clean(text: str) -> str:
    """The word as it is shown: no control characters, no leading @, single spaces, limited length."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(" " if c.isspace() else c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(text.split()).lstrip("@ ")[:MAX_WORD].strip()


def normalize(text: str) -> str:
    """One spelling for the seed: «Арбуз», « арбуз » and «АРБУЗ» are the same word, ё = е.
    Empty if there is nothing to play (no letters or digits)."""
    word = clean(text).casefold().replace("ё", "е")
    return word if any(c.isalnum() for c in word) else ""


def _degree(ch: str) -> int:
    if ch.isdecimal():
        return int(ch) % 7
    if ch in _CYR:
        return _CYR.index(ch) % 7
    base = unicodedata.normalize("NFD", ch)[0]  # é → e
    return _LAT.index(base) % 7 if base in _LAT else ord(ch) % 7


def motif(word: str) -> tuple[list[tuple[int, int, int]], int]:
    """Letters → ([(start, length, scale degree 0–6)], total length); time is in consonant lengths.
    Spaces, underscores and other signs are rests."""
    word = normalize(word)
    if all(c in _SILENT for c in word if c.isalnum()):
        silent = set()
    else:
        silent = _SILENT
    notes, t = [], 0
    for ch in word:
        if ch in silent:
            continue
        if not ch.isalnum():
            t += 1
            continue
        base = unicodedata.normalize("NFD", ch)[0]
        n = 2 if ch in _VOWELS or base in _VOWELS else 1
        notes.append((t, n, _degree(ch)))
        t += n
    return notes, t
