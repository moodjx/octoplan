"""
Enhanced prompt service for building context-aware prompts with UserProfile support
"""

from app.utils.logger import get_logger

from datetime import datetime, timezone

from app.core.message.message_model import TlgMessage
from app.core.user.user_profile_model import UserProfile
from app.utils.timezone_utils import TimezoneUtils
from .prompt_templates import (
    SYSTEM_PROMPT,
    BEHAVIORAL_INSTRUCTIONS,
    RESPONSE_INSTRUCTIONS,
    GOOGLE_CALENDAR_SETUP_PROMPT,
    GOOGLE_CALENDAR_CONNECTED_CONFIRMATION,
    GOOGLE_CALENDAR_CONNECTION_ERROR
)

logger = get_logger(__name__)


class PromptService:
    """
    Enhanced service for building context-aware prompts with UserProfile support
    
    SECURITY NOTE: This service receives UserProfile but only uses LLM-safe context.
    OAuth credentials are never included in prompts sent to LLM.
    """

    def build_context_aware_prompt(
        self, 
        user_message: TlgMessage, 
        user_profile: UserProfile
    ) -> str:
        """
        Build a comprehensive context-aware prompt for the LLM using UserProfile
        
        Args:
            user_message: The user's message
            user_profile: Complete user profile with safe context extraction
            
        Returns:
            Formatted prompt string with full context (LLM-safe)
        """
        # Get current time in user's timezone
        current_time_info = self._get_current_time_context(user_profile)
        
        # Build user context (LLM-safe only)
        user_context = self._build_user_context(user_profile)
        
        # Build Google Calendar context
        calendar_context = self._build_calendar_context(user_profile)
        
        # Combine all parts
        prompt_parts = [
            SYSTEM_PROMPT,
            "",
            "=== CURRENT CONTEXT ===",
            current_time_info,
            "",
            "=== USER CONTEXT ===",
            user_context,
            "",
            "=== CALENDAR CONTEXT ===",
            calendar_context,
            "",
            "=== BEHAVIORAL INSTRUCTIONS ===",
            BEHAVIORAL_INSTRUCTIONS,
            "",
            "=== USER MESSAGE ===",
            f"User says: {user_message.text}",
            "",
            "=== RESPONSE INSTRUCTIONS ===",
            RESPONSE_INSTRUCTIONS
        ]
        
        return "\n".join(prompt_parts)

    def build_google_calendar_setup_prompt(self) -> str:
        """
        Build prompt for Google Calendar setup
        
        Returns:
            Google Calendar setup prompt
        """
        return GOOGLE_CALENDAR_SETUP_PROMPT

    def build_google_calendar_connected_prompt(self) -> str:
        """
        Build confirmation prompt for successful Google Calendar connection
        
        Returns:
            Google Calendar connected confirmation prompt
        """
        return GOOGLE_CALENDAR_CONNECTED_CONFIRMATION

    def build_google_calendar_error_prompt(self) -> str:
        """
        Build error prompt for Google Calendar connection failure
        
        Returns:
            Google Calendar connection error prompt
        """
        return GOOGLE_CALENDAR_CONNECTION_ERROR

    def _build_user_context(self, user_profile: UserProfile) -> str:
        """
        Build user-specific context information from UserProfile
        
        SECURITY: Only uses LLM-safe context, no OAuth credentials
        
        Args:
            user_profile: Complete user profile
            
        Returns:
            LLM-safe user context string
        """
        # Get LLM-safe context from UserProfile
        safe_context = user_profile.to_llm_safe_context()
        
        context_parts = [
            f"User Name: {safe_context['first_name']}",
            f"Full Name: {safe_context['first_name']} {safe_context.get('last_name', '')}".strip(),
        ]
        
        if safe_context.get('username'):
            context_parts.append(f"Username: @{safe_context['username']}")
        
        context_parts.append(f"Language: {safe_context['language']}")
        
        if safe_context['has_timezone_set']:
            timezone_name = TimezoneUtils.get_display_name_for_iana(safe_context['timezone'])
            context_parts.extend([
                f"Timezone: {safe_context['timezone']} ({timezone_name})",
                "Timezone Set: Yes"
            ])
        else:
            context_parts.append("Timezone: Not set (using UTC)")
        
        return "\n".join(context_parts)

    def _build_calendar_context(self, user_profile: UserProfile) -> str:
        """
        Build calendar-specific context information
        
        SECURITY: Only includes connection status, no OAuth credentials
        
        Args:
            user_profile: Complete user profile
            
        Returns:
            Calendar context string
        """
        if user_profile.has_google_calendar:
            return """Google Calendar: Connected ✅
Calendar operations available:
- Create events and reminders
- Check existing events
- Update and delete events
- Smart scheduling assistance"""
        else:
            if user_profile.has_timezone_set:
                return """Google Calendar: Not connected ❌
Limited calendar functionality available.
Suggest connecting Google Calendar for full features."""
            else:
                return """Google Calendar: Not connected ❌
Timezone setup required before calendar integration."""

    def _get_current_time_context(self, user_profile: UserProfile) -> str:
        """
        Get current time context in user's timezone
        
        Args:
            user_profile: Complete user profile
        
        Returns:
            Current time context string with explicit date information
        """
        utc_now = datetime.now(timezone.utc)
        
        if user_profile.has_timezone_set:
            user_time = TimezoneUtils.convert_utc_to_iana_timezone(
                utc_now,
                user_profile.timezone
            )
            if user_time:
                timezone_name = TimezoneUtils.get_display_name_for_iana(user_profile.timezone)
                return (
                    f"Current Date: {user_time.strftime('%Y-%m-%d')} ({user_time.strftime('%A, %B %d, %Y')})\n"
                    f"Current Time: {user_time.strftime('%H:%M:%S')} ({timezone_name})\n"
                    f"Full DateTime: {user_time.strftime('%Y-%m-%d %H:%M:%S')} ({timezone_name})"
                )
        
        return (
            f"Current Date: {utc_now.strftime('%Y-%m-%d')} ({utc_now.strftime('%A, %B %d, %Y')})\n"
            f"Current Time: {utc_now.strftime('%H:%M:%S')} (UTC)\n"
            f"Full DateTime: {utc_now.strftime('%Y-%m-%d %H:%M:%S')} (UTC)"
        )


