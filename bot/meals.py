"""Время приёма пищи по Москве и пересчёт данных с упаковки."""
import math
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MSK = ZoneInfo("Europe/Moscow")
MEALS = ("завтрак", "обед", "ужин", "перекус")
CLOCK = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
LABEL_QUESTION = ("Пришли ответом фото этикетки с КБЖУ или напиши цифры и вес порции. "
                  "Если упаковки нет, могу оставить оценку.")
SKIP_LABEL = "Оставить оценку"


def as_moscow(stamp):
    return datetime.strptime(stamp[:16], "%Y-%m-%d %H:%M").replace(tzinfo=MSK)


def meal_time(sent, item):
    """Относительное время всегда считаем от отправки, даже после повторного запуска."""
    minutes = item.get("minutes_ago")
    if type(minutes) is int and 0 <= minutes <= 7 * 24 * 60:
        return sent - timedelta(minutes=minutes)
    day = sent - timedelta(days=1) if item.get("yesterday") else sent
    clock = CLOCK.fullmatch(str(item.get("eaten_at") or "").strip())
    if not clock:
        return day
    at = day.replace(hour=int(clock[1]), minute=int(clock[2]))
    # В 01:00 «в 23:00» относится к прошедшему вечеру.
    if at > sent and not item.get("today"):
        at -= timedelta(days=1)
    return at


def time_reply(text):
    m = re.fullmatch(r"(?:(вчера|сегодня)\s+)?(?:в\s+)?(\d{1,2}:\d\d)[.!]?", text.lower().strip())
    if m and CLOCK.fullmatch(m[2]):
        return dict(eaten_at=m[2], yesterday=m[1] == "вчера", today=m[1] == "сегодня",
                    explicit_date=bool(m[1]))


def read_label(raw, grams):
    """КБЖУ на съеденный вес. Не принимаем неполную этикетку или нули вместо пропусков."""
    if not isinstance(raw, dict) or not grams or grams <= 0 or not math.isfinite(grams):
        return None
    try:
        values = {k: float(str(raw[k]).replace(",", "."))
                  for k in ("basis", "kcal", "protein", "fat", "carbs")}
    except (KeyError, ValueError, TypeError):
        return None
    basis = values.pop("basis")
    if not math.isfinite(basis) or not 0 < basis <= 100000:
        return None
    if any(not math.isfinite(n) or n < 0 for n in values.values()):
        return None
    if values["kcal"] > basis * 10 or sum(values[k] for k in ("protein", "fat", "carbs")) > basis * 1.1:
        return None
    return {k: round(v * grams / basis, 1) for k, v in values.items()}
