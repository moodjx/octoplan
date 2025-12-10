"""
Timezone utilities for handling timezone conversions and operations
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Dict
import re
from zoneinfo import ZoneInfo


class TimezoneUtils:
    """
    Utility class for timezone operations and conversions
    """
    
    # Mapping of UTC offsets to common timezone names for display
    OFFSET_TO_TIMEZONE_NAME = {
        "+00:00": "UTC",
        "+01:00": "Central European Time",
        "+02:00": "Eastern European Time",
        "+03:00": "Moscow Time",
        "+05:30": "India Standard Time",
        "+08:00": "China Standard Time",
        "+09:00": "Japan Standard Time",
        "+10:00": "Australian Eastern Time",
        "-03:00": "Brazil Time",
        "-05:00": "Eastern Time",
        "-06:00": "Central Time",
        "-07:00": "Mountain Time",
        "-08:00": "Pacific Time",
    }

    # Mapping of UTC offsets to IANA timezone identifiers for MCP tools
    OFFSET_TO_IANA_TIMEZONE = {
        "+00:00": "UTC",
        "+01:00": "Europe/Berlin",
        "+02:00": "Europe/Helsinki",
        "+03:00": "Europe/Moscow",
        "+05:30": "Asia/Kolkata",
        "+08:00": "Asia/Shanghai",
        "+09:00": "Asia/Tokyo",
        "+10:00": "Australia/Sydney",
        "-03:00": "America/Sao_Paulo",
        "-05:00": "America/New_York",
        "-06:00": "America/Chicago",
        "-07:00": "America/Denver",
        "-08:00": "America/Los_Angeles",
    }
    
    @staticmethod
    def parse_utc_offset(offset_str: str) -> Optional[timedelta]:
        """
        Parse a UTC offset string (e.g., '+01:00', '-05:00') into a timedelta
        
        Args:
            offset_str: UTC offset string in format '+HH:MM' or '-HH:MM'
            
        Returns:
            timedelta object or None if invalid format
        """
        if not offset_str:
            return None
            
        # Match pattern like +01:00 or -05:30
        pattern = r'^([+-])(\d{2}):(\d{2})$'
        match = re.match(pattern, offset_str)
        
        if not match:
            return None
            
        sign, hours, minutes = match.groups()
        hours = int(hours)
        minutes = int(minutes)
        
        total_minutes = hours * 60 + minutes
        if sign == '-':
            total_minutes = -total_minutes
            
        return timedelta(minutes=total_minutes)
    
    @staticmethod
    def create_timezone_from_offset(offset_str: str) -> Optional[timezone]:
        """
        Create a timezone object from UTC offset string
        
        Args:
            offset_str: UTC offset string in format '+HH:MM' or '-HH:MM'
            
        Returns:
            timezone object or None if invalid
        """
        offset_delta = TimezoneUtils.parse_utc_offset(offset_str)
        if offset_delta is None:
            return None
            
        return timezone(offset_delta)
    
    @staticmethod
    def convert_utc_to_user_timezone(utc_datetime: datetime, user_offset: str) -> Optional[datetime]:
        """
        Convert UTC datetime to user's timezone
        
        Args:
            utc_datetime: UTC datetime object
            user_offset: User's timezone offset string
            
        Returns:
            Converted datetime or None if conversion fails
        """
        if not utc_datetime or not user_offset:
            return None
            
        user_tz = TimezoneUtils.create_timezone_from_offset(user_offset)
        if user_tz is None:
            return None
            
        # Ensure the UTC datetime has timezone info
        if utc_datetime.tzinfo is None:
            utc_datetime = utc_datetime.replace(tzinfo=timezone.utc)
        elif utc_datetime.tzinfo != timezone.utc:
            # Convert to UTC first if it's in a different timezone
            utc_datetime = utc_datetime.astimezone(timezone.utc)
            
        return utc_datetime.astimezone(user_tz)
    
    @staticmethod
    def get_timezone_display_name(offset_str: str) -> str:
        """
        Get a user-friendly display name for a timezone offset

        Args:
            offset_str: UTC offset string

        Returns:
            User-friendly timezone name
        """
        return TimezoneUtils.OFFSET_TO_TIMEZONE_NAME.get(offset_str, f"UTC{offset_str}")

    @staticmethod
    def get_iana_timezone(offset_str: str) -> str:
        """
        Get IANA timezone identifier for a UTC offset

        Args:
            offset_str: UTC offset string (e.g., '+01:00', '-05:00')
`
        Returns:
            IANA timezone identifier (e.g., 'Europe/Berlin', 'America/New_York')
        """
        return TimezoneUtils.OFFSET_TO_IANA_TIMEZONE.get(offset_str, "UTC")

    @staticmethod
    def get_display_name_for_iana(iana_timezone: str, include_current_offset: bool = True) -> str:
        """
        Get a user-friendly display name for an IANA timezone identifier

        Args:
            iana_timezone: IANA timezone identifier (e.g., 'Europe/Berlin', 'America/New_York')
            include_current_offset: Whether to include the current UTC offset in the display name

        Returns:
            User-friendly timezone name with optional current offset
        """
        # Create a reverse mapping from IANA to display names
        iana_to_display = {
            "UTC": "UTC",
            "Europe/Berlin": "Central European Time",
            "Europe/London": "Greenwich Mean Time",
            "Europe/Paris": "Central European Time",
            "Europe/Rome": "Central European Time",
            "Europe/Madrid": "Central European Time",
            "Europe/Moscow": "Moscow Time",
            "America/New_York": "Eastern Time",
            "America/Chicago": "Central Time",
            "America/Denver": "Mountain Time",
            "America/Los_Angeles": "Pacific Time",
            "America/Sao_Paulo": "Brazil Time",
            "America/Argentina/Buenos_Aires": "Argentina Time",
            "Asia/Tokyo": "Japan Standard Time",
            "Asia/Shanghai": "China Standard Time",
            "Asia/Kolkata": "India Standard Time",
            "Australia/Sydney": "Australian Eastern Time",
            "Africa/Johannesburg": "South Africa Standard Time",
            "Africa/Cairo": "Eastern European Time",
        }

        base_name = iana_to_display.get(iana_timezone, iana_timezone)

        if include_current_offset:
            current_offset = TimezoneUtils.get_current_offset_for_iana_timezone(iana_timezone)
            if current_offset:
                return f"{base_name} (UTC{current_offset})"

        return base_name

    @staticmethod
    def convert_utc_to_iana_timezone(utc_datetime: datetime, iana_timezone: str) -> Optional[datetime]:
        """
        Convert UTC datetime to IANA timezone with proper DST handling

        Args:
            utc_datetime: UTC datetime object
            iana_timezone: IANA timezone identifier (e.g., 'America/New_York', 'Europe/Berlin')

        Returns:
            Converted datetime or None if conversion fails
        """
        if not utc_datetime or not iana_timezone:
            return None

        try:
            # Ensure the UTC datetime has timezone info
            if utc_datetime.tzinfo is None:
                utc_datetime = utc_datetime.replace(tzinfo=timezone.utc)
            elif utc_datetime.tzinfo != timezone.utc:
                # Convert to UTC first if it's in a different timezone
                utc_datetime = utc_datetime.astimezone(timezone.utc)

            # Handle UTC timezone
            if iana_timezone == "UTC":
                return utc_datetime

            # Use zoneinfo for proper DST handling
            try:
                target_tz = ZoneInfo(iana_timezone)
                return utc_datetime.astimezone(target_tz)
            except Exception:
                # Return None if timezone is invalid
                return None

        except Exception:
            return None

    @staticmethod
    def get_current_offset_for_iana_timezone(iana_timezone: str) -> Optional[str]:
        """
        Get the current UTC offset for an IANA timezone (accounting for DST)

        Args:
            iana_timezone: IANA timezone identifier (e.g., 'Europe/Berlin')

        Returns:
            Current UTC offset string (e.g., '+02:00') or None if timezone is invalid
        """
        if not iana_timezone:
            return None

        try:
            utc_now = datetime.now(timezone.utc)

            # Handle UTC timezone
            if iana_timezone == "UTC":
                return "+00:00"

            # Use zoneinfo for proper DST handling
            try:
                target_tz = ZoneInfo(iana_timezone)
                local_time = utc_now.astimezone(target_tz)
                offset = local_time.utcoffset()
                if offset is not None:
                    total_seconds = int(offset.total_seconds())
                    hours, remainder = divmod(abs(total_seconds), 3600)
                    minutes = remainder // 60
                    sign = '+' if total_seconds >= 0 else '-'
                    return f"{sign}{hours:02d}:{minutes:02d}"
            except Exception:
                # Return None if timezone is invalid
                return None

        except Exception:
            return None

    @staticmethod
    def get_current_time_in_user_timezone(user_offset: str) -> Optional[datetime]:
        """
        Get current time in user's timezone
        
        Args:
            user_offset: User's timezone offset string
            
        Returns:
            Current datetime in user's timezone or None if invalid offset
        """
        utc_now = datetime.now(timezone.utc)
        return TimezoneUtils.convert_utc_to_user_timezone(utc_now, user_offset)
    
    @staticmethod
    def format_time_for_user(utc_datetime: datetime, user_offset: str, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
        """
        Format a UTC datetime for display in user's timezone
        
        Args:
            utc_datetime: UTC datetime to format
            user_offset: User's timezone offset
            format_str: Format string for datetime formatting
            
        Returns:
            Formatted datetime string
        """
        user_time = TimezoneUtils.convert_utc_to_user_timezone(utc_datetime, user_offset)
        if user_time is None:
            return utc_datetime.strftime(format_str) + " UTC"
            
        tz_name = TimezoneUtils.get_timezone_display_name(user_offset)
        return f"{user_time.strftime(format_str)} ({tz_name})"
    
    @staticmethod
    def is_valid_offset(offset_str: str) -> bool:
        """
        Check if a timezone offset string is valid
        
        Args:
            offset_str: UTC offset string to validate
            
        Returns:
            True if valid, False otherwise
        """
        return TimezoneUtils.parse_utc_offset(offset_str) is not None
