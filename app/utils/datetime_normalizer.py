"""
Datetime normalization utilities for converting natural language keywords
like 'today'/'tomorrow' into ISO 8601 strings expected by tools.

This module is intentionally conservative and only normalizes for tools
that operate on ranges (e.g., get_events_range, check_availability).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Tuple
import logging

# ZoneInfo is available in Python 3.9+ but may not be available in all environments
# This try/except is necessary for cross-platform compatibility (Windows may lack tzdata)
# Performance impact is negligible as this is a one-time module-level import
try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - fallback for environments without zoneinfo
    ZoneInfo = None  # type: ignore

logger = logging.getLogger(__name__)

DATE_ONLY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DateTimeArgNormalizer:
    """
    Normalize datetime-related arguments for tool calls.
    Produces ISO strings without timezone (YYYY-MM-DDTHH:MM:SS).
    """

    RANGE_TOOLS = {"get_events_range", "check_availability"}

    @classmethod
    def normalize_tool_args(cls, tool_name: str, args: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """
        Normalize known datetime parameters for supported tools.

        Args:
            tool_name: Name of the tool.
            args: Original arguments (will not be mutated).

        Returns:
            (new_args, changed) where new_args contains normalized datetimes
            and changed indicates whether any modifications were applied.
        """
        new_args = dict(args) if args else {}
        changed = False

        tz = new_args.get("timezone") or "UTC"
        now = cls._now_in_timezone(tz)

        if tool_name in cls.RANGE_TOOLS:
            changed |= cls._normalize_range_args(new_args, now)

        return new_args, changed

    @staticmethod
    def _now_in_timezone(iana_tz: str) -> datetime:
        try:
            if ZoneInfo is None:
                # Fallback to UTC timezone-aware datetime
                return datetime.now(timezone.utc)
            return datetime.now(ZoneInfo(iana_tz))
        except Exception:
            return datetime.now(timezone.utc)

    @classmethod
    def _normalize_range_args(cls, args: Dict[str, Any], now: datetime) -> bool:
        changed = False
        start_val = args.get("start_datetime")
        end_val = args.get("end_datetime")

        # Helper to build start/end for a given date
        def day_bounds(d: datetime) -> tuple[str, str]:
            start = d.replace(hour=0, minute=0, second=0, microsecond=0)
            end = d.replace(hour=23, minute=59, second=59, microsecond=0)
            return start.strftime("%Y-%m-%dT%H:%M:%S"), end.strftime("%Y-%m-%dT%H:%M:%S")

        def week_bounds(cur: datetime) -> tuple[str, str]:
            # Monday (0) to Sunday (6)
            monday = (cur - timedelta(days=cur.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            sunday = (monday + timedelta(days=6)).replace(hour=23, minute=59, second=59, microsecond=0)
            return monday.strftime("%Y-%m-%dT%H:%M:%S"), sunday.strftime("%Y-%m-%dT%H:%M:%S")

        def weekend_bounds(cur: datetime) -> tuple[str, str]:
            # Saturday (5) and Sunday (6)
            days_to_saturday = (5 - cur.weekday()) % 7
            saturday = (cur + timedelta(days=days_to_saturday)).replace(hour=0, minute=0, second=0, microsecond=0)
            sunday = (saturday + timedelta(days=1)).replace(hour=23, minute=59, second=59, microsecond=0)
            return saturday.strftime("%Y-%m-%dT%H:%M:%S"), sunday.strftime("%Y-%m-%dT%H:%M:%S")

        def next_week_bounds(cur: datetime) -> tuple[str, str]:
            monday = (cur - timedelta(days=cur.weekday()) + timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
            sunday = (monday + timedelta(days=6)).replace(hour=23, minute=59, second=59, microsecond=0)
            return monday.strftime("%Y-%m-%dT%H:%M:%S"), sunday.strftime("%Y-%m-%dT%H:%M:%S")

        def last_week_bounds(cur: datetime) -> tuple[str, str]:
            monday = (cur - timedelta(days=cur.weekday()) - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
            sunday = (monday + timedelta(days=6)).replace(hour=23, minute=59, second=59, microsecond=0)
            return monday.strftime("%Y-%m-%dT%H:%M:%S"), sunday.strftime("%Y-%m-%dT%H:%M:%S")

        keyword_to_bounds = {
            "today": day_bounds(now),
            "tomorrow": day_bounds(now + timedelta(days=1)),
            "yesterday": day_bounds(now - timedelta(days=1)),
            "this week": week_bounds(now),
            "next week": next_week_bounds(now),
            "last week": last_week_bounds(now),
            "this weekend": weekend_bounds(now),
            "next weekend": weekend_bounds(now + timedelta(days=7)),
        }

        def resolve(value: Any, is_start: bool) -> tuple[str | Any, bool]:
            if not isinstance(value, str):
                return value, False
            v = value.strip().lower()
            if v in keyword_to_bounds:
                resolved = keyword_to_bounds[v][0 if is_start else 1]
                return resolved, True
            # Date-only: expand to start/end of day
            if DATE_ONLY_PATTERN.match(v):
                if is_start:
                    return f"{v}T00:00:00", True
                return f"{v}T23:59:59", True
            return value, False

        if start_val is not None:
            new_start, start_changed = resolve(start_val, True)
            if start_changed:
                args["start_datetime"] = new_start
                changed = True

        if end_val is not None:
            new_end, end_changed = resolve(end_val, False)
            if end_changed:
                args["end_datetime"] = new_end
                changed = True

        if changed:
            logger.info("Normalized datetime range args to ISO format for tool call")
        return changed

