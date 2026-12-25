from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from pathlib import Path

from ..config import settings

log = logging.getLogger(__name__)

SESSIONS_FILENAME = "adguard-sessions.json"


def sessions_path() -> Path | None:
    if settings.sessions_file:
        return Path(settings.sessions_file)
    if settings.accounts_file:
        return Path(settings.accounts_file).with_name(SESSIONS_FILENAME)
    return None


class SessionStore:
    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._tokens: dict[str, str] = {}
        self.last_error = ""
        self._load()

    @classmethod
    def from_settings(cls) -> SessionStore:
        return cls(sessions_path())

    def _load(self) -> None:
        path = self._path
        if path is None or not path.exists():
            return
        try:
            payload = json.loads(path.read_text())
            rows = payload.get("sessions") or {}
            self._tokens = {
                str(username): str(row["refresh_token"])
                for username, row in rows.items()
                if isinstance(row, dict) and row.get("refresh_token")
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.error(
                "AdGuard session file %s is unreadable (%s); every account will sign in "
                "with its password",
                path,
                self.last_error,
            )
            return
        log.info("AdGuard sessions: %s saved refresh token(s) from %s", len(self._tokens), path)

    def get(self, username: str) -> str:
        return self._tokens.get(username, "")

    def put(self, username: str, refresh_token: str) -> None:
        if not refresh_token or self._tokens.get(username) == refresh_token:
            return
        self._tokens[username] = refresh_token
        self._save()

    def drop(self, username: str) -> None:
        if self._tokens.pop(username, None) is not None:
            self._save()

    def _save(self) -> None:
        path = self._path
        if path is None:
            return
        now = time.time()
        payload = {
            "written_at": now,
            "sessions": {
                username: {"refresh_token": token, "saved_at": now}
                for username, token in self._tokens.items()
            },
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle_fd, temp_name = tempfile.mkstemp(
                dir=path.parent, prefix=".sessions-", suffix=".tmp"
            )
            temp = Path(temp_name)
            try:
                with os.fdopen(handle_fd, "w") as handle:
                    json.dump(payload, handle)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temp, 0o600)
                temp.replace(path)
            except OSError:
                temp.unlink(missing_ok=True)
                raise
        except OSError as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.error("could not save AdGuard sessions to %s: %s", path, exc)
            return
        self.last_error = ""
