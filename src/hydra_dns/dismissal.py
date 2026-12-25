from __future__ import annotations

import datetime as dt

from . import schedule


class AttentionDismissal:
    def __init__(self) -> None:
        self._day: dt.date | None = None

    def dismiss(self, now: dt.datetime | None = None) -> float:
        moment = now or schedule.now()
        self._day = moment.date()
        return self._midnight_after(moment)

    def until(self, now: dt.datetime | None = None) -> float | None:
        moment = now or schedule.now()
        if self._day != moment.date():
            self._day = None
            return None
        return self._midnight_after(moment)

    @staticmethod
    def _midnight_after(moment: dt.datetime) -> float:
        tomorrow = moment.date() + dt.timedelta(days=1)
        return dt.datetime.combine(tomorrow, dt.time(), tzinfo=moment.tzinfo).timestamp()
