"""
Temporal context service for generating comprehensive date/time context for LLM prompts
"""

import json
from app.utils.logger import get_logger
from datetime import datetime, timezone, timedelta
from calendar import monthrange
from typing import Dict, Any, TYPE_CHECKING

from app.core.user.user_profile_model import UserProfile

from app.utils.timezone_utils import TimezoneUtils

if TYPE_CHECKING:
    from app.spire.event_messages import LLMConversationProcessRequest

logger = get_logger(__name__)


class TemporalContextService:
    """
    Service for generating concise temporal context for LLM prompts with ISO datetime formatting

    This service provides structured temporal information including:
    - Current date/time in user's timezone with ISO format
    - Basic relative dates with start/end times (today, tomorrow, yesterday)
    - Week-based references (this week, next week, last week)
    - Month-based references (this month, next month, last month)
    - Weekend references (this weekend, next weekend)
    - Next weekday occurrences
    - All datetime values in ISO format (YYYY-MM-DDTHH:MM:SS) for precise LLM tool calls
    """

    def get_temporal_context(self, user_profile: "UserProfile") -> str:
        """
        Get comprehensive temporal context for the user's timezone
        
        Args:
            user_profile: Complete user profile with timezone information
            
        Returns:
            Formatted temporal context string with both human-readable and JSON formats
        """
        utc_now = datetime.now(timezone.utc)

        if user_profile.has_timezone_set:
            user_time = TimezoneUtils.convert_utc_to_iana_timezone(
                utc_now,
                user_profile.timezone
            )
            if user_time:
                timezone_name = TimezoneUtils.get_display_name_for_iana(user_profile.timezone)
                return self._build_temporal_context(user_time, timezone_name)

        return self._build_temporal_context(utc_now, "UTC")

    def get_temporal_context_json(self, user_profile: UserProfile) -> Dict[str, Any]:
        """
        Get temporal context as structured JSON data

        Args:
            user_profile: Complete user profile with timezone information

        Returns:
            Dictionary containing structured temporal context data
        """
        utc_now = datetime.now(timezone.utc)

        if user_profile.has_timezone_set:
            user_time = TimezoneUtils.convert_utc_to_iana_timezone(
                utc_now,
                user_profile.timezone
            )
            if user_time:
                timezone_name = TimezoneUtils.get_display_name_for_iana(user_profile.timezone)
                return self._build_temporal_context_json(user_time, timezone_name)

        return self._build_temporal_context_json(utc_now, "UTC")

    def get_temporal_context_json_from_request(
        self,
        request: "LLMConversationProcessRequest"
    ) -> Dict[str, Any]:
        """
        Get temporal context as structured JSON data from LLMConversationProcessRequest.

        This method works directly with the lightweight event message without requiring
        full UserProfile reconstruction.

        Args:
            request: LLMConversationProcessRequest containing timezone information

        Returns:
            Dictionary containing structured temporal context data
        """
        utc_now = datetime.now(timezone.utc)

        # Request always has timezone set (validated before sending)
        user_time = TimezoneUtils.convert_utc_to_iana_timezone(
            utc_now,
            request.user_timezone
        )
        if user_time:
            timezone_name = TimezoneUtils.get_display_name_for_iana(request.user_timezone)
            return self._build_temporal_context_json(user_time, timezone_name)

        # Fallback to UTC if conversion fails
        return self._build_temporal_context_json(utc_now, "UTC")

    def _build_temporal_context(self, current_time: datetime, timezone_name: str) -> str:
        """
        Build comprehensive temporal context with reference points including JSON structure

        Args:
            current_time: Current datetime in user's timezone
            timezone_name: Display name for the timezone

        Returns:
            Formatted temporal context string with both human-readable and JSON formats
        """
        temporal_data = self._calculate_temporal_data(current_time)
        temporal_context_json = self._build_temporal_context_json_data(
            current_time, timezone_name, temporal_data
        )

        return self._format_temporal_context_string(
            current_time, timezone_name, temporal_context_json
        )

    def _build_temporal_context_json(self, current_time: datetime, timezone_name: str) -> Dict[str, Any]:
        """
        Build temporal context as JSON data only
        
        Args:
            current_time: Current datetime in user's timezone
            timezone_name: Display name for the timezone
            
        Returns:
            Dictionary containing structured temporal context data
        """
        temporal_data = self._calculate_temporal_data(current_time)
        return self._build_temporal_context_json_data(current_time, timezone_name, temporal_data)

    def _calculate_temporal_data(self, current_time: datetime) -> Dict[str, Any]:
        """
        Calculate all temporal reference points
        
        Args:
            current_time: Current datetime in user's timezone
            
        Returns:
            Dictionary containing all calculated temporal data
        """
        # Calculate key dates
        today = current_time.date()
        tomorrow = today + timedelta(days=1)
        yesterday = today - timedelta(days=1)

        # Calculate week boundaries (Monday = 0, Sunday = 6)
        current_weekday = current_time.weekday()
        week_start = today - timedelta(days=current_weekday)  # This Monday
        week_end = week_start + timedelta(days=6)  # This Sunday
        next_week_start = week_start + timedelta(days=7)  # Next Monday
        next_week_end = next_week_start + timedelta(days=6)  # Next Sunday
        last_week_start = week_start - timedelta(days=7)  # Last Monday
        last_week_end = last_week_start + timedelta(days=6)  # Last Sunday

        # Calculate month boundaries
        current_year = current_time.year
        current_month = current_time.month
        
        # This month
        this_month_start = current_time.replace(day=1).date()
        _, last_day = monthrange(current_year, current_month)
        this_month_end = current_time.replace(day=last_day).date()
        
        # Next month
        if current_month == 12:
            next_month_year = current_year + 1
            next_month_num = 1
        else:
            next_month_year = current_year
            next_month_num = current_month + 1
        
        next_month_start = current_time.replace(year=next_month_year, month=next_month_num, day=1).date()
        _, next_month_last_day = monthrange(next_month_year, next_month_num)
        next_month_end = current_time.replace(year=next_month_year, month=next_month_num, day=next_month_last_day).date()
        
        # Last month
        if current_month == 1:
            last_month_year = current_year - 1
            last_month_num = 12
        else:
            last_month_year = current_year
            last_month_num = current_month - 1
        
        last_month_start = current_time.replace(year=last_month_year, month=last_month_num, day=1).date()
        _, last_month_last_day = monthrange(last_month_year, last_month_num)
        last_month_end = current_time.replace(year=last_month_year, month=last_month_num, day=last_month_last_day).date()

        # Find next occurrence of each weekday
        weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        next_weekdays = {}
        for i, day_name in enumerate(weekdays):
            days_ahead = i - current_weekday
            if days_ahead <= 0:  # Target day already happened this week
                days_ahead += 7
            next_date = today + timedelta(days=days_ahead)
            next_weekdays[day_name.lower()] = next_date

        # Calculate weekend references
        # This weekend (Saturday-Sunday of current week)
        days_to_saturday = (5 - current_weekday) % 7  # Saturday is weekday 5
        if days_to_saturday == 0 and current_time.weekday() == 5:  # Today is Saturday
            this_weekend_start = today
        elif days_to_saturday == 0:  # Today is Sunday
            this_weekend_start = today - timedelta(days=1)  # Yesterday was Saturday
        else:
            this_weekend_start = today + timedelta(days=days_to_saturday)
        this_weekend_end = this_weekend_start + timedelta(days=1)  # Sunday
        
        # Next weekend
        next_weekend_start = this_weekend_start + timedelta(days=7)
        next_weekend_end = next_weekend_start + timedelta(days=1)



        return {
            "today": today,
            "tomorrow": tomorrow,
            "yesterday": yesterday,
            "week_start": week_start,
            "week_end": week_end,
            "next_week_start": next_week_start,
            "next_week_end": next_week_end,
            "last_week_start": last_week_start,
            "last_week_end": last_week_end,
            "this_month_start": this_month_start,
            "this_month_end": this_month_end,
            "next_month_start": next_month_start,
            "next_month_end": next_month_end,
            "last_month_start": last_month_start,
            "last_month_end": last_month_end,
            "this_weekend_start": this_weekend_start,
            "this_weekend_end": this_weekend_end,
            "next_weekend_start": next_weekend_start,
            "next_weekend_end": next_weekend_end,
            "next_weekdays": next_weekdays,
            "weekdays": weekdays,
            "current_year": current_year
        }

    def _build_temporal_context_json_data(
        self,
        current_time: datetime,
        timezone_name: str,
        temporal_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Build structured JSON context for LLM parsing with ISO datetime formats

        Args:
            current_time: Current datetime in user's timezone
            timezone_name: Display name for the timezone
            temporal_data: Pre-calculated temporal data

        Returns:
            Dictionary containing structured temporal context data with ISO datetimes
        """
        def _get_day_start_end(date_obj):
            """Get start (00:00:00) and end (23:59:59) times for a date in clean ISO format"""
            start_time = datetime.combine(date_obj, datetime.min.time()).replace(tzinfo=current_time.tzinfo)
            end_time = datetime.combine(date_obj, datetime.max.time()).replace(tzinfo=current_time.tzinfo)
            # Format as clean ISO without timezone info and microseconds
            start_iso = start_time.strftime('%Y-%m-%dT%H:%M:%S')
            end_iso = end_time.strftime('%Y-%m-%dT%H:%M:%S')
            return start_iso, end_iso

        today_start, today_end = _get_day_start_end(temporal_data["today"])
        tomorrow_start, tomorrow_end = _get_day_start_end(temporal_data["tomorrow"])
        yesterday_start, yesterday_end = _get_day_start_end(temporal_data["yesterday"])

        return {
            "current": {
                "iso_datetime": current_time.strftime('%Y-%m-%dT%H:%M:%S'),
                "timezone": timezone_name,
                "weekday": current_time.strftime('%A')
            },
            "basic_references": {
                "today": {
                    "start_datetime": today_start,
                    "end_datetime": today_end,
                    "date": temporal_data["today"].strftime('%Y-%m-%d')
                },
                "tomorrow": {
                    "start_datetime": tomorrow_start,
                    "end_datetime": tomorrow_end,
                    "date": temporal_data["tomorrow"].strftime('%Y-%m-%d')
                },
                "yesterday": {
                    "start_datetime": yesterday_start,
                    "end_datetime": yesterday_end,
                    "date": temporal_data["yesterday"].strftime('%Y-%m-%d')
                }
            },
            "week_references": {
                "this_week": {
                    "start_datetime": _get_day_start_end(temporal_data["week_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["week_end"])[1]
                },
                "next_week": {
                    "start_datetime": _get_day_start_end(temporal_data["next_week_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["next_week_end"])[1]
                },
                "last_week": {
                    "start_datetime": _get_day_start_end(temporal_data["last_week_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["last_week_end"])[1]
                }
            },
            "month_references": {
                "this_month": {
                    "start_datetime": _get_day_start_end(temporal_data["this_month_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["this_month_end"])[1],
                    "name": current_time.strftime('%B %Y')
                },
                "next_month": {
                    "start_datetime": _get_day_start_end(temporal_data["next_month_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["next_month_end"])[1],
                    "name": temporal_data["next_month_start"].strftime('%B %Y')
                },
                "last_month": {
                    "start_datetime": _get_day_start_end(temporal_data["last_month_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["last_month_end"])[1],
                    "name": temporal_data["last_month_start"].strftime('%B %Y')
                }
            },
            "weekend_references": {
                "this_weekend": {
                    "start_datetime": _get_day_start_end(temporal_data["this_weekend_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["this_weekend_end"])[1]
                },
                "next_weekend": {
                    "start_datetime": _get_day_start_end(temporal_data["next_weekend_start"])[0],
                    "end_datetime": _get_day_start_end(temporal_data["next_weekend_end"])[1]
                }
            },
            "next_weekdays": {
                day_name.lower(): {
                    "start_datetime": _get_day_start_end(temporal_data["next_weekdays"][day_name.lower()])[0],
                    "end_datetime": _get_day_start_end(temporal_data["next_weekdays"][day_name.lower()])[1],
                    "date": temporal_data["next_weekdays"][day_name.lower()].strftime('%Y-%m-%d')
                }
                for day_name in temporal_data["weekdays"]
            }
        }

    def _format_temporal_context_string(
        self,
        current_time: datetime,
        timezone_name: str,
        temporal_context_json: Dict[str, Any]
    ) -> str:
        """
        Format the temporal context as a concise string with JSON data and ISO datetime examples

        Args:
            current_time: Current datetime in user's timezone
            timezone_name: Display name for the timezone
            temporal_context_json: JSON structure for LLM parsing

        Returns:
            Formatted temporal context string with ISO datetime examples
        """
        # Get ISO datetime examples from JSON
        today_start = temporal_context_json["basic_references"]["today"]["start_datetime"]
        today_end = temporal_context_json["basic_references"]["today"]["end_datetime"]
        tomorrow_start = temporal_context_json["basic_references"]["tomorrow"]["start_datetime"]

        return f"""Current Time: {current_time.strftime('%Y-%m-%dT%H:%M:%S')} ({timezone_name})
Current Day: {current_time.strftime('%A, %B %d, %Y')}

STRUCTURED TEMPORAL CONTEXT (JSON):
{json.dumps(temporal_context_json, indent=2)}

CRITICAL DATETIME FORMAT REQUIREMENTS:
- ALL datetime parameters MUST use ISO format: YYYY-MM-DDTHH:MM:SS
- Example: '{today_start}' (start of day) or '{tomorrow_start}' (start of tomorrow)
- NEVER use date-only format like '2025-07-24' - always include time component

TEMPORAL INTERPRETATION RULES WITH ISO EXAMPLES:
- "today" → start: {today_start}, end: {today_end}
- "tomorrow" → start: {tomorrow_start}, end: {temporal_context_json["basic_references"]["tomorrow"]["end_datetime"]}
- "yesterday" → start: {temporal_context_json["basic_references"]["yesterday"]["start_datetime"]}, end: {temporal_context_json["basic_references"]["yesterday"]["end_datetime"]}
- "this week" → start: {temporal_context_json["week_references"]["this_week"]["start_datetime"]}, end: {temporal_context_json["week_references"]["this_week"]["end_datetime"]}
- "next week" → start: {temporal_context_json["week_references"]["next_week"]["start_datetime"]}, end: {temporal_context_json["week_references"]["next_week"]["end_datetime"]}
- "this month" → start: {temporal_context_json["month_references"]["this_month"]["start_datetime"]}, end: {temporal_context_json["month_references"]["this_month"]["end_datetime"]}
- "this weekend" → start: {temporal_context_json["weekend_references"]["this_weekend"]["start_datetime"]}, end: {temporal_context_json["weekend_references"]["this_weekend"]["end_datetime"]}

IMPORTANT: When calling functions that require datetime parameters, use the exact ISO format shown above."""
