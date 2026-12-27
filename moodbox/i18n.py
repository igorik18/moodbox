"""Interface languages: English and Russian. tr("key") returns the text in the current language."""
from __future__ import annotations

import locale
import os

LANGS = ("en", "ru")
_lang = "en"

STRINGS = {
    "app_title": ("Moodbox — music by mood", "Moodbox — музыка по настроению"),
    "press_play": ("Press ▶ and the music will play forever", "Нажми ▶ — музыка будет играть бесконечно"),
    "building": ("Composing a “{name}” track…", "Собираю трек «{name}»…"),
    "gen_error": ("Generation error: {e}", "Ошибка генерации: {e}"),
    "track_n": ("Track {n} · seed {seed}", "Трек {n} · зерно {seed}"),
    "track_word": ("Track {n} · from the word “{word}”", "Трек {n} · из слова «{word}»"),
    "building_word": ("Composing from the word “{word}”…", "Собираю трек из слова «{word}»…"),
    "word_hint": ("A word or a nickname", "Слово или ник"),
    "word_play": ("Play", "Сыграть"),
    "word_empty": ("type at least one letter or digit", "нужна хотя бы одна буква или цифра"),
    "tip_word": ("Music from a word: its letters become the melody. The same word in the same mood\n"
                 "gives the same track. Enter plays it, then the random music goes on. (W)",
                 "Музыка из слова: его буквы становятся мелодией. То же слово в том же настроении\n"
                 "даёт тот же трек. Enter — сыграть, потом снова пойдёт рандом. (W)"),
    "coming": ("A new track is on its way…", "Сейчас будет новый трек…"),
    "no_sound": ("⚠ no sound", "⚠ нет звука"),
    "status_tip": ("Audio: {backend} · generation: {kind}", "Звук: {backend} · генерация: {kind}"),
    "processes": ("processes", "процессы"),
    "threads": ("threads", "потоки"),
    "intensity_later": ("intensity applies from the next track", "напор применится со следующего трека"),
    "lineup_later": ("instruments apply from the next track", "состав применится со следующего трека"),
    "nothing_to_save": ("nothing to save — start the music first", "нечего сохранять — включи музыку"),
    "saved": ("saved: {name}", "сохранено: {name}"),
    "tip_save": ("Save the current track as WAV (Ctrl+S)", "Сохранить текущий трек в WAV (Ctrl+S)"),
    "tip_midi": ("Save the notes as MIDI for your DAW (Ctrl+M)", "Сохранить ноты в MIDI для DAW (Ctrl+M)"),
    "tip_play": ("Play / pause (Space)", "Играть / пауза (пробел)"),
    "tip_next": ("New random track (N or →)", "Новый случайный трек (N или →)"),
    "tip_lineup": ("Instruments for this mood (I)", "Состав инструментов для этого настроения (I)"),
    "tip_lang": ("Language: English → Русский", "Язык: Русский → English"),
    "tip_energy": ("How busy the music is: lower is calmer with fewer drums, higher drives harder.\n"
                   "Applies from the next track.",
                   "Насколько активно играет: меньше — тише и без ударных, больше — драйв.\n"
                   "Применяется со следующего трека."),
    "track_order": ("🎵 “{word}” — ordered by {user}", "🎵 «{word}» — заказ {user}"),
    "mood_later": ("the new mood starts after the order", "настроение сменится после заказа"),
    "section_orders": ("Orders from chat", "Заказы из чата"),
    "orders_off": ("Viewers can order music with a word from the chat.",
                   "Зрители могут заказывать музыку словом из чата."),
    "orders_connecting": ("Connecting…", "Подключаюсь…"),
    "orders_lost": ("No connection, trying again…", "Нет связи, пробую снова…"),
    "orders_denied": ("The token does not work — paste a new one", "Токен не подходит — вставь новый"),
    "orders_replaced": ("Orders went to another open Moodbox", "Заказы забрал другой открытый Moodbox"),
    "orders_online": ("Accepting orders · {price} pts", "Принимаю заказы · {price} б."),
    "orders_paused": ("On pause: orders are not accepted", "На паузе: заказы не принимаются"),
    "orders_closed": ("Orders are off", "Заказы выключены"),
    "orders_on_btn": ("Turn on", "Включить"),
    "orders_off_btn": ("Turn off", "Выключить"),
    "orders_connect": ("Connect chat…", "Подключить чат…"),
    "orders_settings": ("Settings", "Настройки"),
    "orders_skip": ("Skip", "Пропустить"),
    "orders_skip_tip": ("Go on to the next track. The points are not returned.",
                        "Перейти к следующему треку. Баллы не возвращаются."),
    "orders_remove_tip": ("Remove from the queue and return the points", "Убрать из очереди и вернуть баллы"),
    "orders_failed": ("the orders server did not accept the command", "сервер заказов не принял команду"),
    "orders_failed_test": ("the test order was not accepted", "тестовый заказ не принят"),
    "orders_title": ("Orders from chat", "Заказы из чата"),
    "orders_hint": ("Paste the control token of the word-guessing game, or the whole control panel link with it. "
                    "It is stored on this computer; do not show it on stream.",
                    "Вставь токен пульта угадайки (control) или целиком ссылку на пульт с ним. "
                    "Он хранится на этом компьютере, не показывай его на стриме."),
    "orders_token": ("Control token or link", "Токен или ссылка пульта"),
    "orders_price": ("Price, points", "Цена, баллов"),
    "orders_cdMin": ("One order per viewer every, min", "Один заказ на зрителя раз в, мин"),
    "orders_queueMax": ("Orders in the queue, at most", "Заказов в очереди, не больше"),
    "orders_shortSec": ("Play an order for, s, if others wait", "Сколько играет заказ, если другие ждут, с"),
    "orders_test": ("Test order", "Тестовый заказ"),
    "orders_test_tip": ("Connect, turn orders on and press play first",
                        "Сначала подключись, включи заказы и нажми ▶"),
    "orders_test_word": ("test", "проверка"),
    "orders_test_user": ("Test", "Тест"),
    "orders_link": ("Copy OBS widget link", "Ссылка виджета для OBS"),
    "orders_copied": ("Copied", "Скопировано"),
    "orders_save": ("Save", "Сохранить"),
    "section_show": ("Word-guessing show", "Шоу «Угадайка»"),
    "section_moods": ("Moods", "Настроения"),
    "section_history": ("History — double-click to bring a track back",
                        "История — двойной клик, чтобы вернуть трек"),
    "save_track": ("Save track", "Сохранить трек"),
    "save_midi": ("Save MIDI", "Сохранить MIDI"),
    "lineup": ("Instruments", "Состав"),
    # lineup dialog
    "lineup_title": ("Instruments — {mood}", "Состав — {mood}"),
    "lineup_hint": ("The player picks one instrument per part for every new track. "
                    "Untick what you don't want to hear. ∿ marks the built-in synths.",
                    "Для каждого нового трека плеер выбирает по инструменту на партию. "
                    "Сними галочки с того, что не хочешь слышать. ∿ — встроенные синтезаторы."),
    "role_chords": ("Chords", "Аккорды"),
    "role_lead": ("Melody", "Мелодия"),
    "role_bass": ("Bass", "Бас"),
    "role_perc": ("Percussion", "Перкуссия"),
    "role_fx": ("Effects", "Эффекты"),
    "no_melody": ("no melody", "без мелодии"),
    "builtin": ("built-in synth", "встроенный синтезатор"),
    "show_all": ("Show all instruments", "Показать все инструменты"),
    "reset": ("Reset", "По умолчанию"),
    "done": ("Done", "Готово"),
    "add_pack": ("Add pack…", "Добавить набор…"),
    "get_packs": ("Download packs", "Скачать наборы"),
    "packs_none": ("No instrument packs installed. Download moodbox-pack-*.zip from the release page "
                   "and add it here — orchestra, guitars, sax, choir and effects.",
                   "Наборы инструментов не установлены. Скачай moodbox-pack-*.zip со страницы релиза "
                   "и добавь сюда: оркестр, гитары, саксофон, хор и эффекты."),
    "packs_installed": ("Installed packs: {packs}", "Установлены наборы: {packs}"),
    "pack_added": ("Pack added: {name}", "Набор добавлен: {name}"),
    "pack_error": ("Could not add the pack: {e}", "Не получилось добавить набор: {e}"),
    "choose_pack": ("Choose an instrument pack", "Выбери набор инструментов"),
    "empty_role": ("nothing here yet — add a pack", "пока пусто — добавь набор"),
}

MOOD_TEXT = {
    "show": (("Quiz: game", "quiz funk, ticking clock"), ("Угадайка: игра", "квиз-фанк, тикают часы")),
    "think": (("Quiz: thinking", "timer, suspense, who will get it?"),
              ("Угадайка: раздумье", "таймер, интрига, «кто же угадает?»")),
    "finale": (("Quiz: finale", "fanfares, victory, applause"), ("Угадайка: финал", "фанфары, победа, аплодисменты")),
    "playful": (("Playful", "stickers, kids' mischief"), ("Игривая", "наклейки, детский задор")),
    "comic": (("Upbeat", "comics, action"), ("Бодрая", "комикс, движ")),
    "lofi": (("Lo-fi", "chat, cozy, vinyl"), ("Лоуфай", "чат, уют, пластинка")),
    "noir": (("Noir jazz", "detective, smoke, brushes"), ("Нуар-джаз", "детектив, дым, щётки")),
    "trap": (("Trap / phonk", "POV, 808, dark vibe"), ("Трэп / фонк", "POV, 808, тёмный вайб")),
    "horror": (("Horror", "night tape, music box"), ("Хоррор", "ночная плёнка, шкатулка")),
    "sitcom": (("Sitcom", "relatable, light swing"), ("Ситком", "жиза, лёгкий свинг")),
    "news": (("News / sports", "live on air, pressure"), ("Новости / спорт", "прямой эфир, напор")),
    "chiptune": (("Chiptune", "video game, 8-bit"), ("Чиптюн", "видеоигра, 8 бит")),
    "bright": (("Sunny", "bright and easy"), ("Светлая", "солнечно, легко")),
}
SHOW_PREFIX = ("Quiz: ", "Угадайка: ")

INST = {
    "string": ("guitar", "гитара"), "epiano": ("electric piano", "электропиано"), "piano": ("piano", "пианино"),
    "musicbox": ("music box", "шкатулка"), "kalimba": ("kalimba", "калимба"), "marimba": ("marimba", "маримба"),
    "xylo": ("xylophone", "ксилофон"), "glock": ("glockenspiel", "колокольчики"), "vibes": ("vibraphone", "вибрафон"),
    "pizz": ("pizzicato", "пиццикато"), "strings": ("strings", "струнные"), "pad": ("pad", "подушка"),
    "choir": ("choir", "хор"), "organ": ("organ", "орган"), "chip": ("8-bit", "8-бит"), "brass": ("brass", "медь"),
    "whistle": ("whistle", "свист"), "sub": ("sub bass", "саб-бас"), "bass": ("bass", "бас"),
    "upright": ("double bass", "контрабас"), "synthbass": ("synth bass", "синт-бас"), "808": ("808", "808"),
    "drone": ("drone", "гул"),
}
NOTES = (["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"],
         ["До", "До♯", "Ре", "Ми♭", "Ми", "Фа", "Фа♯", "Соль", "Ля♭", "Ля", "Си♭", "Си"])
SCALES = {
    "major": ("major", "мажор"), "minor": ("minor", "минор"), "dorian": ("Dorian", "дорийский"),
    "mixolydian": ("Mixolydian", "миксолидийский"), "lydian": ("Lydian", "лидийский"),
    "harmonic": ("harmonic minor", "гарм. минор"), "phrygian": ("Phrygian", "фригийский"),
}


def _i() -> int:
    return LANGS.index(_lang)


def detect() -> str:
    """Russian for a Russian system, English otherwise."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        if v:
            return "ru" if v.lower().startswith("ru") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    if not loc and os.name == "nt":
        try:
            import ctypes
            loc = "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"
        except Exception:  # noqa: BLE001
            loc = ""
    return "ru" if loc.lower().startswith(("ru", "russian")) else "en"


def set_lang(lang: str):
    global _lang
    _lang = lang if lang in LANGS else "en"


def lang() -> str:
    return _lang


def tr(key: str, **kw) -> str:
    text = STRINGS[key][_i()]
    return text.format(**kw) if kw else text


def mood_name(mid: str, short: bool = False) -> str:
    name = MOOD_TEXT[mid][_i()][0]
    if short:
        name = name.replace(SHOW_PREFIX[_i()], "")
        name = name[:1].upper() + name[1:]
    return name


def mood_hint(mid: str) -> str:
    return MOOD_TEXT[mid][_i()][1]


def inst_name(iid, lang: str | None = None) -> str:
    lang = lang or _lang
    if iid is None:
        return STRINGS["no_melody"][LANGS.index(lang)]
    if "." in iid:
        from .engine import sampler
        inst = sampler.registry().get(iid)
        return inst.name(lang) if inst else iid.split(".", 1)[1].replace("_", " ")
    name = INST.get(iid, (iid, iid))[LANGS.index(lang)]
    return name[:1].upper() + name[1:]


def key_name(info: dict) -> str:
    return f"{NOTES[_i()][info['tonic']]} · {SCALES.get(info['scale'], (info['scale'],) * 2)[_i()]}"
