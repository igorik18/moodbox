<p align="center">
  <img src="docs/en/banner.png" alt="Moodbox — endless music by mood" width="100%">
</p>

<p align="center">
  <a href="https://github.com/igorik18/moodbox/actions/workflows/build.yml"><img src="https://github.com/igorik18/moodbox/actions/workflows/build.yml/badge.svg" alt="Build"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/UI-English%20%7C%20Русский-8B6CFF" alt="English, Russian">
</p>

<p align="center">
  <b>Pick a mood, press ▶, and the music never stops.</b><br>
  Every track is composed on the spot by code on your computer: no AI, no internet, no loops repeating.
</p>

<p align="center">
  <a href="https://github.com/igorik18/moodbox/releases/latest"><b>⬇ Download Moodbox.exe</b></a>
  &nbsp;·&nbsp;
  <a href="#-instrument-packs">🎻 Instrument packs</a>
  &nbsp;·&nbsp;
  <a href="#-listen">🎧 Listen</a>
  &nbsp;·&nbsp;
  <a href="README.ru.md">🇷🇺 По-русски</a>
</p>

---

## 🎤 Word-guessing show

Three modes made for a word-guessing game show, one for each stage of a round.

<p align="center">
  <img src="docs/en/show-modes.png" alt="Show modes: game, thinking, finale" width="100%">
</p>

| | Mode | Sound |
|---|---|---|
| 🎤 | **Game** | Perky quiz funk with a ticking clock and a bright "ding" at phrase changes |
| ⏳ | **Thinking** | A quiet timer and suspense while the players think |
| 🏆 | **Finale** | Fanfares, brass and timpani: someone won |

## 🎨 Ten more moods

<p align="center">
  <img src="docs/en/moods.png" alt="Lo-fi, horror, chiptune" width="100%">
</p>

🧸 Playful · 💥 Upbeat · ☕ Lo-fi · 🕵️ Noir jazz · 😎 Trap / phonk · 🕯️ Horror · 🛋️ Sitcom · 📺 News / sports · 👾 Chiptune · ☀️ Sunny

The window colour, visualiser and buttons follow the selected mood.

## ✨ Features

- **Endless and random.** Each track lasts about a minute and has its own key, tempo, harmony, instruments
  and melody. The next one is composed while the current one plays, and they crossfade.
- **🎲 New track** right away if you don't like this one.
- **🔤 Music from a word.** Type a word or a nickname and press Enter: its letters become the melody, and the word
  itself is the seed. The same word in the same mood, with the same intensity and instruments, gives the same track.
- **💬 Orders from chat.** Connected to the [chat-bridge.fun](https://chat-bridge.fun) word-guessing game, the player
  takes words from viewers: an order cuts the random music off at once, further orders wait in a queue.
- **🌙 Intensity ⚡** from "calm, almost no drums" to "drive".
- **🎚 Instruments.** Choose which instruments each mood may use, per part: chords, melody, bass,
  percussion, effects. Add more with [instrument packs](#-instrument-packs).
- **💾 WAV** of the current track, e.g. for a video edit.
- **🎼 MIDI** of the current track: one track per instrument, drums on channel 10, the right tempo.
  Open it in any DAW and replay it with your own plugins.
- **History.** Every track has a *seed* (like `K7Q2X`); double-click a history line to hear that track again.
- **English and Russian.** The `EN` / `RU` button in the corner switches the language.
- Remembers volume, intensity, the last mood, language and instrument choices.

### 🎻 Instrument packs

Out of the box every sound is synthesised. Packs add real recorded instruments; they are published
next to the exe in every [release](https://github.com/igorik18/moodbox/releases/latest):

| Pack | What's inside | License |
|---|---|---|
| `moodbox-pack-vsco2.zip` · 31 MB | Orchestra from [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE): violins, cellos, double bass, harp, French horn, trumpet, tuba, flute, clarinet, oboe, glockenspiel, xylophone, marimba, timpani, tubular bells, gong, cymbals and Latin percussion | CC0 |
| `moodbox-pack-fluidr3.zip` · 50 MB | 33 instruments from the FluidR3 GM SoundFont: celesta, music box, Rhodes, harpsichord, clavinet, accordion, harmonica, nylon / steel / jazz / electric guitars, five basses, choir, brass section, sax, pan flute, ocarina, banjo, kalimba, steel drums, synth leads and pads | MIT |
| `moodbox-pack-freesound.zip` · 2 MB | Effects from [Freesound](https://freesound.org): dark gong, wind chimes, singing bowl, crystal bell, harp glissando, reverse cymbal, drum roll, applause, crowd cheer | CC0 |

**Installing:** in the player press **🎚 Instruments → Add pack…** and pick the zip. Or unzip it into an
`instruments` folder next to `Moodbox.exe`. Every pack instrument is tagged with the moods it suits and
joins them automatically; tick **Show all instruments** to put, say, a banjo into the finale.

<p align="center">
  <img src="docs/en/instruments.png" alt="Instruments dialog and track history" width="80%">
</p>

The packs are built by [`tools/build_packs.py`](tools/build_packs.py) straight from the original sources,
so you can rebuild them or add your own: a pack is a folder of FLAC files with a small JSON description
(see [`moodbox/engine/sampler.py`](moodbox/engine/sampler.py)).

<details>
<summary><b>🖼 More screenshots</b></summary>
<br>
<p align="center">
  <img src="docs/en/screen-show.png" width="32%">
  <img src="docs/en/screen-finale.png" width="32%">
  <img src="docs/en/screen-history.png" width="32%">
</p>
</details>

### ⌨ Hotkeys

| Key | Action |
|---|---|
| <kbd>Space</kbd> | play / pause |
| <kbd>N</kbd> or <kbd>→</kbd> | new track |
| <kbd>1</kbd> … <kbd>9</kbd> | pick a mood (1–3 are the show modes) |
| <kbd>I</kbd> | instruments |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | save as WAV |
| <kbd>Ctrl</kbd>+<kbd>M</kbd> | save as MIDI |

## 🎧 Listen

45-second examples made by the player itself (built-in synths, no packs):

- 🎤 [Show: game](docs/audio/ugadayka-igra.mp3)
- ⏳ [Show: thinking](docs/audio/ugadayka-razdumye.mp3)
- 🏆 [Show: finale](docs/audio/ugadayka-final.mp3)

With the instrument packs:

- 🏆 [Show: finale](docs/audio/finale-packs.mp3) — staccato trumpets, French horn, tuba, harp glissando
- ⏳ [Show: thinking](docs/audio/think-packs.mp3) — tremolo violins, oboe, pizzicato cellos, claves
- ☕ [Lo-fi](docs/audio/lofi-packs.mp3) — marimba, tenor sax, acoustic bass, singing bowl

## 🚀 Running on Windows

**Ready-made exe.** Download `Moodbox.exe` from the [latest release](https://github.com/igorik18/moodbox/releases/latest)
and run it; nothing to install. The first start takes a few seconds while the exe unpacks. Windows SmartScreen
may warn about an unsigned app: click **More info → Run anyway**.

**From source.** You need [Python 3.10+](https://www.python.org/downloads/); tick "Add python.exe to PATH"
when installing.

| File | What it does |
|---|---|
| `run.bat` | starts the player; creates `.venv` and installs the dependencies when needed |
| `build.bat` | builds a single `dist\Moodbox.exe` |

Or by hand:

```bat
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

It also runs on Linux and macOS from source (`python main.py`).

### Builds on GitHub

[`.github/workflows/build.yml`](.github/workflows/build.yml):

- every push to `main` builds `Moodbox.exe` on `windows-latest`, tests it, and builds the instrument packs;
  both are in the run's **Artifacts**;
- a `v*` tag also publishes a **Release** with the exe and the three packs:

```bash
git tag v1.1.0
git push --tags
```

## 🛠 Command line

Render a track to WAV (and MIDI) without the window. The same seed, mood, intensity and instruments always give
the same track.

```bash
python main.py --list                                   # moods and installed instruments
python main.py --render show --seed K7Q2X --out show.wav --midi show.mid
python main.py --render think --seed test1 --seconds 40 --intensity 0.8 --out think.wav
python main.py --render show --word watermelon --out word.wav   # music from a word
python main.py --render finale --no-packs --out synth-only.wav
```

## 🎼 How it works

A mood is not a playlist but a **palette**: a tempo range, scales, a set of chord progressions, instruments,
an accompaniment style and a drum groove. A random seed turns the palette into a track:

1. **Harmony.** A 4- or 8-bar progression; each chord is voiced to move the voices as little as possible.
2. **Accompaniment.** Arpeggios, bounce, jazz comping, stabs or ostinato.
3. **Bass.** Roots, octaves, walking bass or 808.
4. **Melody.** A 2-bar motif, its repeat, a variation and an answer (AABA'); strong beats land on chord tones.
   In a track from a word every letter is a fixed step of the scale and vowels are twice as long as consonants, so
   the word keeps nearly the same tune in every mood ([`words.py`](moodbox/engine/words.py)).
5. **Drums.** Each mood has its own groove, from brushes to trap hats and a ticking clock. Packs add a
   percussion layer (triangle, congas, tambourine…).
6. **Form.** Energy follows a curve: an arc, a build-up, or a break in the middle. Pack effects mark the
   phrase starts: a gong, a riser into the downbeat, applause at the end of a finale.
7. **Mix.** Tempo-synced echo, Freeverb reverb, a soft limiter and loudness matching.

The built-in instruments are all synthesised: a plucked string (Karplus–Strong), FM electric piano, piano,
marimba, xylophone, vibraphone, music box, kalimba, strings, choir, brass, 8-bit, sub bass, 808 and drums.
A minute of music takes about 1–2 seconds to compute in a background process, so the UI and audio never stutter.

### Your own mood

Everything is in [`moodbox/engine/moods.py`](moodbox/engine/moods.py). Copy any `Mood(...)`, change the `id`,
emoji, colour and ingredients, add its names to [`moodbox/i18n.py`](moodbox/i18n.py), and the tile appears in
the player.

- A new drum groove goes into [`composer.py`](moodbox/engine/composer.py), in the drums section.
- A new synth instrument is an `i_<name>` method in [`instruments.py`](moodbox/engine/instruments.py).
- A new sampled instrument is a folder in a pack.

## 📁 Layout

```
main.py                    entry point: player or CLI
moodbox/
├─ engine/
│  ├─ dsp.py               filters, echo, reverb
│  ├─ instruments.py       synth instruments and drums
│  ├─ sampler.py           sampled instruments from packs
│  ├─ moods.py             scales, chords, progressions, moods
│  ├─ words.py             a word or a nickname → melody
│  └─ composer.py          building a track from a seed
├─ audio.py                mixer with crossfades and audio output
├─ orders.py               connection to the chat order queue
├─ worker.py               composing in background processes
├─ export.py               WAV and MIDI
├─ midi.py                 tiny MIDI file writer
├─ i18n.py                 English and Russian texts
├─ ui/                     window, instruments dialog, painted widgets (PySide6)
└─ cli.py                  command line
tools/                     instrument packs, screenshots, icon and README pictures
```

Audio goes out through [`sounddevice`](https://python-sounddevice.readthedocs.io/) (PortAudio ships with the
package on Windows). If it is unavailable the player falls back to Qt Multimedia, which needs the full `PySide6`
package instead of `PySide6-Essentials`. Samples are read with [`soundfile`](https://python-soundfile.readthedocs.io/).

## 📜 License notes

The instrument packs keep their own licenses, which are included in each zip: VSCO 2 CE and the Freesound
effects are CC0 (public domain), FluidR3 GM is MIT.
