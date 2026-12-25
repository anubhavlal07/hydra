from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import schedule
from .config import settings

FOREVER = -1.0
MAX_BLACKOUT_MINUTES = 7 * 24 * 60


@dataclass(frozen=True)
class Blackout:
    tag: str
    manual_until: float = 0.0
    skip_until: float = 0.0
    days: tuple[int, ...] = ()
    starts_at: str = ""
    ends_at: str = ""

    @property
    def window(self) -> schedule.Window:
        return schedule.Window(days=self.days, starts_at=self.starts_at, ends_at=self.ends_at)

    @property
    def scheduled(self) -> bool:
        start, end = schedule.minutes(self.starts_at), schedule.minutes(self.ends_at)
        return start is not None and end is not None and start != end

    def manual(self, stamp: float) -> bool:
        return self.manual_until == FOREVER or self.manual_until > stamp

    def window_end(self, moment: dt.datetime) -> float:
        end = schedule.minutes(self.ends_at) or 0
        closes = moment.replace(hour=end // 60, minute=end % 60, second=0, microsecond=0)
        if closes <= moment:
            closes += dt.timedelta(days=1)
        return closes.timestamp()

    def in_window(self, moment: dt.datetime) -> bool:
        return (
            self.scheduled and moment.timestamp() >= self.skip_until and self.window.covers(moment)
        )

    def active(self, moment: dt.datetime | None = None) -> bool:
        if self.manual(time.time() if moment is None else moment.timestamp()):
            return True
        return self.scheduled and self.in_window(moment or schedule.now())

    def lasts(self, stamp: float) -> bool:
        return self.scheduled or self.manual(stamp)

    def as_row(self) -> dict:
        return {
            "tag": self.tag,
            "manual_until": self.manual_until,
            "skip_until": self.skip_until,
            "days": list(self.days),
            "starts_at": self.starts_at,
            "ends_at": self.ends_at,
        }

    def as_dict(self, moment: dt.datetime | None = None) -> dict:
        moment = moment or schedule.now()
        manual = self.manual(moment.timestamp())
        windowed = self.in_window(moment)
        until = None
        if self.manual_until != FOREVER:
            ends = [self.manual_until] if manual else []
            if windowed:
                ends.append(self.window_end(moment))
            until = max(ends, default=None)
        return {
            **self.as_row(),
            "active": manual or windowed,
            "source": "manual" if manual else "schedule" if windowed else "",
            "until": until,
            "scheduled": self.scheduled,
            "when": self.window.describe() if self.scheduled else "",
        }


def _number(value: object) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def from_rows(rows: object) -> dict[str, Blackout]:
    if not isinstance(rows, list):
        return {}
    found: dict[str, Blackout] = {}
    for row in rows:
        if not isinstance(row, dict) or not row.get("tag"):
            continue
        tag = str(row["tag"])
        found[tag] = Blackout(
            tag=tag,
            manual_until=_number(row.get("manual_until")),
            skip_until=_number(row.get("skip_until")),
            days=schedule.normalise_days(row.get("days")),
            starts_at=str(row.get("starts_at") or ""),
            ends_at=str(row.get("ends_at") or ""),
        )
    return found


def keeps_resolving(name: str) -> bool:
    base = settings.dot_base_domain
    if base and (name == base or name.endswith(f".{base}")):
        return True
    return name in {
        urlsplit(url).hostname for url in (settings.public_api_base, *settings.cors_origins)
    }
