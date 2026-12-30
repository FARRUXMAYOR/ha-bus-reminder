"""Everything the reminder says and shows, in each supported language."""

import re

LANGUAGES = {"uz": "Oʻzbekcha", "ru": "Русский", "en": "English"}
VOICES = {"uz": "uz-UZ-MadinaNeural", "ru": "ru-RU-SvetlanaNeural", "en": "en-US-JennyNeural"}

KIND = {
    "uz": {"bus": "avtobus", "tramway": "tramvay", "trolleybus": "trolleybus", "minibus": "marshrutka", "suburban": "elektrichka", "underground": "metro"},
    "ru": {"bus": "Автобус", "tramway": "Трамвай", "trolleybus": "Троллейбус", "minibus": "Маршрутка", "suburban": "Электричка", "underground": "Метро"},
    "en": {"bus": "Bus", "tramway": "Tram", "trolleybus": "Trolleybus", "minibus": "Minibus", "suburban": "Train", "underground": "Metro"},
}

TEXT = {
    "uz": {
        "title": "{line}-{kind} → {dest}", "at": "{stop}: {time} da keladi", "min": "{n} daqiqa", "now": "Kelyapti",
        "ok": "Tushunarli", "ok_hint": "bugun boshqa eslatilmaydi", "next": "Keyingisini kutaman",
        "next_at": "keyingisi {time} da", "next_late": "soat {time} dan keyin eslatilmaydi", "next_unknown": "keyingisi hali noma'lum",
        "test": "Bu sinov", "sound": "Ovoz uchun ekranga bosing",
        "silent": "Avtobus vaqti olinmayapti, eslatma chiqmasligi mumkin", "no_line": "{line}: kelish vaqti ko'rinmayapti",
        "offline": "Eslatma chiqmadi, qurilma ulanmagan: {names}. O'sha qurilmada Home Assistant'ni oching.",
    },
    "ru": {
        "title": "{kind} {line} → {dest}", "at": "{stop}: прибудет в {time}", "min": "{n} мин", "now": "Подъезжает",
        "ok": "Понятно", "ok_hint": "сегодня больше не напоминать", "next": "Жду следующий",
        "next_at": "следующий в {time}", "next_late": "после {time} не напоминаем", "next_unknown": "следующий пока неизвестен",
        "test": "Это проверка", "sound": "Нажмите на экран, чтобы включить звук",
        "silent": "Нет данных о прибытии, напоминание может не сработать", "no_line": "{line}: время прибытия неизвестно",
        "offline": "Напоминание не показано, устройство не подключено: {names}. Откройте на нём Home Assistant.",
    },
    "en": {
        "title": "{kind} {line} → {dest}", "at": "{stop}: arrives at {time}", "min": "{n} min", "now": "Arriving",
        "ok": "Got it", "ok_hint": "no more reminders today", "next": "Wait for the next",
        "next_at": "next one at {time}", "next_late": "no reminders after {time}", "next_unknown": "next one not known yet",
        "test": "This is a test", "sound": "Tap the screen to enable sound",
        "silent": "Arrival times are unavailable, the reminder may not work", "no_line": "{line}: arrival time is unknown",
        "offline": "The reminder was not shown, device not connected: {names}. Open Home Assistant on it.",
    },
}

ONES = ["", "bir", "ikki", "uch", "toʻrt", "besh", "olti", "yetti", "sakkiz", "toʻqqiz"]
TENS = ["", "oʻn", "yigirma", "oʻttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "toʻqson"]


def uz_number(n):
    """39 -> oʻttiz toʻqqiz."""
    parts = [ONES[n // 100] + " yuz" if n >= 100 else "", TENS[n % 100 // 10], ONES[n % 10]]
    return " ".join(p for p in parts if p)


def uz_ordinal(line):
    if not line.isdigit() or not 0 < int(line) < 1000:
        return f"{line} raqamli"
    s = uz_number(int(line))
    return s + ("nchi" if s[-1] in "aiou" else "inchi")


def uz_to(name):
    """Qoʻyliq -> Qoʻyliqqa, Aviasozlar -> Aviasozlarga."""
    return name + {"q": "qa", "k": "ka"}.get(name[-1:].lower(), "ga")


def short(dest):
    """Aviasozlar 1-daha -> Aviasozlar."""
    return re.sub(r"\s+\d.*$", "", dest) or dest


def ru_minutes(n):
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} минуту"
    return f"{n} минуты" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} минут"


def speech(lang, kind, line, dest, minutes):
    """Full sentence for the voice."""
    dest = short(dest)
    if lang == "uz":
        return f"Diqqat! {uz_to(dest)} ketadigan {uz_ordinal(line)} {KIND['uz'][kind]} {uz_number(minutes)} daqiqadan keyin keladi."
    if lang == "ru":
        return f"Внимание! {KIND['ru'][kind]} номер {line}, до остановки {dest}, прибудет через {ru_minutes(minutes)}."
    return f"Attention! {KIND['en'][kind]} {line} to {dest} arrives in {minutes} minute{'' if minutes == 1 else 's'}."


def generic_speech(lang, minutes):
    """Sentence that is shipped with the integration and used when the voice service is unavailable."""
    return {
        "uz": f"Diqqat! Kutayotgan transportingiz {uz_number(minutes)} daqiqadan keyin keladi.",
        "ru": f"Внимание! Ваш транспорт прибудет через {ru_minutes(minutes)}.",
        "en": f"Attention! Your ride arrives in {minutes} minute{'' if minutes == 1 else 's'}.",
    }[lang]


def pick_language(code):
    """Best supported language for a Home Assistant language code."""
    code = (code or "en").split("-")[0].lower()
    return code if code in LANGUAGES else "en"
