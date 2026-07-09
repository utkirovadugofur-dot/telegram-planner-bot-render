from __future__ import annotations

from html import escape


def h(value) -> str:
    return escape("" if value is None else str(value), quote=False)


def minutes_label(minutes: int | None) -> str:
    if not minutes:
        return "не указано"
    if minutes < 60:
        return f"{minutes} мин"
    hours, rest = divmod(minutes, 60)
    if rest:
        return f"{hours} час {rest} мин"
    if hours == 1:
        return "1 час"
    if hours in {2, 3, 4}:
        return f"{hours} часа"
    return f"{hours} часов"


def parse_minutes(text: str) -> int | None:
    value = text.lower().replace(",", ".").strip()
    if not value:
        return None
    total = 0
    parts = value.split()
    for index, part in enumerate(parts):
        if not part.replace(".", "", 1).isdigit():
            continue
        number = float(part)
        next_word = parts[index + 1] if index + 1 < len(parts) else "мин"
        if next_word.startswith("час"):
            total += int(number * 60)
        else:
            total += int(number)
    return total or None
