from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from html import escape

from app.utils.datetime_utils import format_dt


def h(value) -> str:
    return escape("" if value is None else str(value), quote=False)


def notice_body(title: str, deadline_at: datetime | None) -> str:
    return f"{title}\nСрок — {format_dt(deadline_at)}"


def minutes_label(minutes: int | None) -> str:
    if not minutes:
        return "не указано"
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} ч {rest} мин"
    return f"{hours} ч" if hours else f"{rest} мин"


DURATION = re.compile(
    r"(?:(?P<hours>[0-9]{1,8}(?:[.,][0-9]{1,3})?)\s*ч(?:ас(?:а|ов)?)?\.?\s*)?"
    r"(?:(?P<minutes>[0-9]{1,10})\s*(?:м(?:ин(?:ут(?:а|ы)?)?)?\.?)?)?",
    re.IGNORECASE,
)


def parse_minutes(text: str) -> int | None:
    match = DURATION.fullmatch(text.strip())
    if not match:
        return None
    hours = Decimal((match["hours"] or "0").replace(",", "."))
    total = int(hours * 60) + int(match["minutes"] or 0)
    return total if 0 < total <= 2_147_483_647 else None
