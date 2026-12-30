"""Swahili clock. Swahili counts hours from sunrise, so 9am is "saa tatu" (hour three).
Mixing the two up books a visit six hours off, so the code does this conversion and hands
the model the finished phrase."""

from datetime import datetime

_HOURS = "kumi na mbili|moja|mbili|tatu|nne|tano|sita|saba|nane|tisa|kumi|kumi na moja".split("|")
_DAYS = "Jumatatu|Jumanne|Jumatano|Alhamisi|Ijumaa|Jumamosi|Jumapili".split("|")


def swahili_time(local: datetime) -> str:
    phrase = f"saa {_HOURS[(local.hour - 6) % 12]}"
    if local.minute == 30:
        phrase += " na nusu"
    elif local.minute:
        phrase += f" na dakika {local.minute}"
    if 5 <= local.hour < 12:
        period = "asubuhi"
    elif 12 <= local.hour < 16:
        period = "mchana"
    elif 16 <= local.hour < 19:
        period = "jioni"
    else:
        period = "usiku"
    return f"{phrase} {period}"


def describe(local: datetime) -> dict[str, str]:
    """One instant, in every form the model may need to say it."""
    return {
        "start_time": local.strftime("%Y-%m-%dT%H:%M"),
        "english": local.strftime("%A %d %B, %H:%M"),
        "swahili": f"{_DAYS[local.weekday()]} tarehe {local.day}, {swahili_time(local)}",
    }
