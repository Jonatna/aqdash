"""Anonymous usage logging.

Only the event name and the selected filter values are stored, one JSON object
per line. No IP addresses, user names or other personal data are recorded.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aqdash import config


def log_event(event: str, details: dict[str, Any] | None = None, path: Path | None = None) -> None:
    """Append one usage event to the log file. Logging errors never break the app.

    Args:
        event: short event name, e.g. ``"filters_changed"``.
        details: extra non-personal fields (selected filters, row counts).
        path: log file, defaults to ``config.LOG_PATH``.
    """
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": event,
        **(details or {}),
    }
    target = path or config.LOG_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, default=str) + "\n")
    except OSError:
        pass
