"""Теория (лады, аккорды, последовательности) и настроения-палитры."""
from __future__ import annotations

from dataclasses import dataclass, field

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10], "lydian": [0, 2, 4, 6, 7, 9, 11], "harmonic": [0, 2, 3, 5, 7, 8, 11],
    "phrygian": [0, 1, 3, 5, 7, 8, 10], "penta": [0, 2, 4, 7, 9], "minpenta": [0, 3, 5, 7, 10],
}

Q = {
    "maj": [0, 4, 7], "min": [0, 3, 7], "dim": [0, 3, 6], "aug": [0, 4, 8], "sus2": [0, 2, 7], "sus4": [0, 5, 7],
    "maj7": [0, 4, 7, 11], "min7": [0, 3, 7, 10], "dom7": [0, 4, 7, 10], "hdim": [0, 3, 6, 10], "dim7": [0, 3, 6, 9],
    "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14], "maj9": [0, 4, 7, 11, 14], "min9": [0, 3, 7, 10, 14],
    "dom9": [0, 4, 7, 10, 14], "min11": [0, 3, 7, 10, 17], "six9": [0, 4, 9, 14], "mmaj7": [0, 3, 7, 11],
    "b9": [0, 4, 7, 10, 13], "six": [0, 4, 7, 9],
}

# Последовательности: [сдвиг корня от тоники, качество]. Каждая — четыре такта.
PROG = {
    "pop": [
        [(0, "maj"), (7, "maj"), (9, "min"), (5, "maj")], [(9, "min"), (5, "maj"), (0, "maj"), (7, "maj")],
        [(0, "add9"), (9, "min7"), (5, "maj7"), (7, "sus4")], [(5, "maj"), (0, "maj"), (7, "maj"), (9, "min")],
        [(0, "maj"), (4, "min"), (5, "maj"), (7, "dom7")],
    ],
    "jazzy": [
        [(2, "min9"), (7, "dom9"), (0, "maj9"), (9, "min7")], [(5, "maj7"), (4, "min7"), (2, "min7"), (0, "maj7")],
        [(0, "maj9"), (9, "min9"), (2, "min9"), (7, "dom9")], [(5, "maj9"), (7, "dom7"), (4, "min7"), (9, "min9")],
        [(4, "min7"), (9, "dom7"), (2, "min9"), (7, "dom9")],
    ],
    "minor": [
        [(0, "min"), (8, "maj"), (3, "maj"), (10, "maj")], [(0, "min"), (10, "maj"), (8, "maj"), (7, "maj")],
        [(0, "min9"), (5, "min7"), (10, "dom7"), (3, "maj7")], [(0, "min"), (5, "min"), (8, "maj"), (7, "sus4")],
        [(8, "maj7"), (10, "maj"), (0, "min"), (0, "min")],
    ],
    "noir": [
        [(0, "min9"), (5, "min9"), (2, "hdim"), (7, "b9")], [(0, "mmaj7"), (0, "min7"), (8, "maj7"), (7, "b9")],
        [(0, "min7"), (8, "dom7"), (7, "b9"), (0, "min9")],
    ],
    "horror": [
        [(0, "min"), (1, "maj"), (0, "min"), (6, "dim")], [(0, "mmaj7"), (8, "aug"), (5, "min"), (6, "dim7")],
        [(0, "min"), (3, "dim"), (8, "maj"), (7, "aug")], [(0, "sus2"), (1, "maj"), (11, "dim"), (0, "min")],
    ],
    "heroic": [
        [(0, "min"), (8, "maj"), (3, "maj"), (10, "maj")], [(0, "min"), (3, "maj"), (10, "maj"), (5, "min")],
        [(8, "maj"), (10, "maj"), (0, "min"), (7, "maj")],
    ],
    "bright": [
        [(0, "maj"), (2, "maj"), (5, "maj"), (0, "maj")], [(0, "six9"), (5, "maj9"), (9, "min7"), (7, "sus4")],
        [(0, "maj"), (7, "maj"), (5, "maj"), (7, "maj")],
    ],
    # --- шоу «Угадайка» ---
    "quiz": [  # задорные телевизионные обороты
        [(0, "maj7"), (9, "min7"), (2, "min7"), (7, "dom7")],      # I–vi–ii–V
        [(0, "maj"), (4, "dom7"), (5, "maj"), (5, "min")],         # I–III7–IV–iv
        [(0, "six"), (5, "maj7"), (2, "min7"), (7, "sus4")],
        [(5, "maj7"), (7, "dom7"), (4, "min7"), (9, "min7")],
        [(0, "maj"), (10, "maj"), (5, "maj"), (7, "dom7")],        # I–bVII–IV–V
        [(0, "maj"), (2, "dom7"), (5, "maj"), (7, "dom7")],        # I–II7–IV–V
    ],
    "think": [  # «часики тикают»: интрига без страха
        [(0, "min9"), (5, "min7"), (0, "min9"), (7, "sus4")],
        [(0, "min7"), (10, "maj7"), (8, "maj7"), (7, "sus4")],
        [(0, "madd9"), (3, "maj7"), (5, "min7"), (7, "dom7")],
        [(0, "min9"), (8, "maj7"), (5, "min9"), (7, "b9")],
    ],
    "anthem": [  # финал: победные, мажорные
        [(0, "maj"), (5, "maj"), (9, "min"), (7, "maj")], [(0, "maj"), (7, "maj"), (5, "maj"), (7, "sus4")],
        [(5, "maj"), (7, "maj"), (0, "maj"), (0, "maj")], [(0, "maj"), (8, "maj"), (10, "maj"), (0, "maj")],
    ],
}


@dataclass(frozen=True)
class Mood:
    id: str
    name: str
    hint: str
    emoji: str
    color: str
    group: str
    bpm: tuple
    scale: tuple
    prog: tuple
    chords: tuple
    chord_style: tuple
    lead: tuple
    mel_scale: str
    bass: tuple
    bass_style: tuple
    drums: str
    swing: tuple = (0.0, 0.0)
    verb: float = 0.25
    vinyl: bool = False
    lofi_tone: bool = False
    detune: bool = False
    sparse: bool = False
    extras: tuple = field(default_factory=tuple)


SHOW = "Шоу «Угадайка»"
MOODS_GROUP = "Настроения"

MOODS: dict[str, Mood] = {m.id: m for m in [
    # ---------- шоу ----------
    Mood("show", "Угадайка: игра", "квиз-фанк, тикают часы", "🎤", "#FFB020", SHOW,
         bpm=(112, 128), scale=("major", "mixolydian"), prog=("quiz",), chords=("piano", "brass", "epiano"),
         chord_style=("stabs", "bounce", "arp"), lead=("xylo", "marimba", "whistle", "vibes", "glock"),
         mel_scale="major", bass=("synthbass", "bass", "upright"), bass_style=("octaves", "bounce", "walking"),
         drums="quiz", swing=(0.0, 0.14), verb=0.2, extras=("ding",)),
    Mood("think", "Угадайка: раздумье", "таймер, интрига, «кто же угадает?»", "⏳", "#8B6CFF", SHOW,
         bpm=(90, 104), scale=("minor", "dorian"), prog=("think",), chords=("epiano", "vibes", "pizz"),
         chord_style=("comp", "lazy", "ostinato"), lead=("pizz", "vibes", "marimba", None),
         mel_scale="minpenta", bass=("upright", "sub"), bass_style=("roots", "walking"), drums="clock",
         swing=(0.0, 0.18), verb=0.28),
    Mood("finale", "Угадайка: финал", "фанфары, победа, аплодисменты", "🏆", "#FF4D6D", SHOW,
         bpm=(118, 132), scale=("major",), prog=("anthem", "bright"), chords=("brass", "strings"),
         chord_style=("stabs", "ostinato"), lead=("brass", "glock", "whistle"), mel_scale="major",
         bass=("synthbass", "bass"), bass_style=("octaves",), drums="news", verb=0.28, extras=("ding",)),
    # ---------- настроения из мини-студии ----------
    Mood("playful", "Игривая", "наклейки, детский задор", "🧸", "#FF8FB1", MOODS_GROUP,
         bpm=(108, 126), scale=("major",), prog=("pop", "bright"), chords=("pizz", "string", "piano"),
         chord_style=("bounce", "arp"), lead=("kalimba", "marimba", "musicbox", "whistle"), mel_scale="penta",
         bass=("bass", "upright"), bass_style=("bounce",), drums="playful", swing=(0, 0.12), verb=0.25),
    Mood("comic", "Бодрая", "комикс, движ", "💥", "#FF6B35", MOODS_GROUP,
         bpm=(124, 140), scale=("major", "mixolydian"), prog=("pop", "bright"), chords=("piano", "brass", "string"),
         chord_style=("stabs", "bounce"), lead=("chip", "whistle", "marimba"), mel_scale="major",
         bass=("synthbass", "bass"), bass_style=("octaves",), drums="pop", swing=(0, 0.05), verb=0.18),
    Mood("lofi", "Лоуфай", "чат, уют, пластинка", "☕", "#C9A27E", MOODS_GROUP,
         bpm=(70, 86), scale=("major", "dorian"), prog=("jazzy",), chords=("epiano", "piano"), chord_style=("lazy",),
         lead=("vibes", "epiano", "string", "kalimba"), mel_scale="penta", bass=("sub", "upright"),
         bass_style=("roots",), drums="boombap", swing=(0.16, 0.28), verb=0.3, vinyl=True, lofi_tone=True),
    Mood("noir", "Нуар-джаз", "детектив, дым, щётки", "🕵️", "#5B8DEF", MOODS_GROUP,
         bpm=(88, 108), scale=("minor", "harmonic"), prog=("noir",), chords=("epiano", "vibes", "piano"),
         chord_style=("comp",), lead=("vibes", "piano", "whistle"), mel_scale="harmonic", bass=("upright",),
         bass_style=("walking",), drums="brushes", swing=(0.25, 0.33), verb=0.32),
    Mood("trap", "Трэп / фонк", "POV, 808, тёмный вайб", "😎", "#B04DFF", MOODS_GROUP,
         bpm=(130, 148), scale=("minor", "phrygian"), prog=("minor",), chords=("pad", "strings", "choir"),
         chord_style=("long",), lead=("musicbox", "kalimba", "string"), mel_scale="minpenta", bass=("808",),
         bass_style=("trap",), drums="trap", swing=(0, 0.06), verb=0.3),
    Mood("horror", "Хоррор", "ночная плёнка, шкатулка", "🕯️", "#8A1C1C", MOODS_GROUP,
         bpm=(58, 72), scale=("harmonic", "phrygian"), prog=("horror",), chords=("strings", "choir", "pad"),
         chord_style=("long",), lead=("musicbox", "piano"), mel_scale="harmonic", bass=("drone",),
         bass_style=("drone",), drums="horror", verb=0.5, detune=True, sparse=True),
    Mood("sitcom", "Ситком", "жиза, лёгкий свинг", "🛋️", "#3CC5A0", MOODS_GROUP,
         bpm=(100, 118), scale=("major",), prog=("jazzy", "pop"), chords=("piano", "epiano"),
         chord_style=("bounce", "comp"), lead=("pizz", "whistle", "vibes"), mel_scale="major",
         bass=("upright", "bass"), bass_style=("walking",), drums="brushes", swing=(0.12, 0.22), verb=0.2),
    Mood("news", "Новости / спорт", "прямой эфир, напор", "📺", "#2E7DFF", MOODS_GROUP,
         bpm=(118, 128), scale=("minor",), prog=("heroic",), chords=("brass", "strings"),
         chord_style=("stabs", "ostinato"), lead=("brass", "chip", None), mel_scale="minor",
         bass=("synthbass", "sub"), bass_style=("octaves",), drums="news", verb=0.25),
    Mood("chiptune", "Чиптюн", "видеоигра, 8 бит", "👾", "#4DE36B", MOODS_GROUP,
         bpm=(132, 150), scale=("major", "minor"), prog=("pop", "minor"), chords=("chip",), chord_style=("arp",),
         lead=("chip",), mel_scale="major", bass=("chip",), bass_style=("octaves",), drums="chip", verb=0.12),
    Mood("bright", "Светлая", "солнечно, легко", "☀️", "#FFD84D", MOODS_GROUP,
         bpm=(110, 122), scale=("major", "lydian"), prog=("bright", "pop"), chords=("string", "piano", "pad"),
         chord_style=("arp", "bounce"), lead=("kalimba", "musicbox", "vibes", None), mel_scale="penta",
         bass=("bass", "sub"), bass_style=("roots",), drums="pop", swing=(0, 0.08), verb=0.25),
]}

NOTE_NAMES = ["До", "До♯", "Ре", "Ми♭", "Ми", "Фа", "Фа♯", "Соль", "Ля♭", "Ля", "Си♭", "Си"]
SCALE_NAMES = {"major": "мажор", "minor": "минор", "dorian": "дорийский", "mixolydian": "миксолидийский",
               "lydian": "лидийский", "harmonic": "гарм. минор", "phrygian": "фригийский"}
INST_NAMES = {
    "string": "гитара", "epiano": "электропиано", "piano": "пианино", "musicbox": "шкатулка", "kalimba": "калимба",
    "marimba": "маримба", "xylo": "ксилофон", "glock": "колокольчики", "vibes": "вибрафон", "pizz": "пиццикато",
    "strings": "струнные", "pad": "подушка", "choir": "хор", "organ": "орган", "chip": "8-бит", "brass": "медь",
    "whistle": "свист", "sub": "саб-бас", "bass": "бас", "upright": "контрабас", "synthbass": "синт-бас",
    "808": "808", "drone": "гул",
}
