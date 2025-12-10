"""
Enhanced prompt service for building context-aware prompts with UserProfile support
"""

import json
import logging
from typing import TYPE_CHECKING

from app.core.temporal.temporal_context_service import TemporalContextService
from app.utils.timezone_utils import TimezoneUtils
from .prompt_templates import (
    SYSTEM_PROMPT,
    BEHAVIORAL_INSTRUCTIONS,
    RESPONSE_INSTRUCTIONS,
    GOOGLE_CALENDAR_SETUP_PROMPT,
    GOOGLE_CALENDAR_CONNECTED_CONFIRMATION,
    GOOGLE_CALENDAR_CONNECTION_ERROR
)

if TYPE_CHECKING:
    from app.spire.event_messages import LLMConversationProcessRequest

logger = logging.getLogger(__name__)


class PromptService:
    """
    Enhanced service for building context-aware prompts with UserProfile support

    SECURITY NOTE: This service receives UserProfile but only uses LLM-safe context.
    OAuth credentials are never included in prompts sent to LLM.
    """

    def __init__(self):
        """Initialize the prompt service with temporal context service"""
        self.temporal_service = TemporalContextService()

    def build_context_aware_prompt_from_request(
        self,
        request: "LLMConversationProcessRequest"
    ) -> str:
        """
        Build a comprehensive context-aware prompt from LLMConversationProcessRequest.

        This method works directly with the lightweight event message without requiring
        full model reconstruction.

        Args:
            request: LLMConversationProcessRequest containing all necessary context

        Returns:
            Formatted prompt string with consolidated context (LLM-safe)
        """
        # Build consolidated context from request fields
        context = self._build_consolidated_context_from_request(request)

        # Prepare resolved temporal interpretation rules (filled with actual dates)
        temporal_context_json = self.temporal_service.get_temporal_context_json_from_request(request)
        temporal_rules_filled = self._build_resolved_temporal_rules(temporal_context_json)

        # Remove temporal block from context shown to the LLM (we provide resolved rules instead)
        context.pop("temporal", None)

        # Format as JSON string for LLM
        context_json = json.dumps(context, indent=2)

        # Combine all parts with reordered, Markdown-structured sections
        prompt_parts = [
            SYSTEM_PROMPT,
            "",
            BEHAVIORAL_INSTRUCTIONS,
            "",
            temporal_rules_filled,
            "",
            "## Context",
            context_json,
            "",
            "## User Message",
            request.text,
            "",
            RESPONSE_INSTRUCTIONS,
        ]

        return "\n".join(prompt_parts)

    def _build_consolidated_context_from_request(
        self,
        request: "LLMConversationProcessRequest"
    ) -> dict:
        """
        Build consolidated context from LLMConversationProcessRequest.

        This method extracts context directly from the request without requiring
        full UserProfile reconstruction.

        Args:
            request: LLMConversationProcessRequest containing user context

        Returns:
            Dictionary with all context data for LLM
        """
        # Build user context from request fields
        user_context = {
            "name": request.user_first_name,
            "full_name": f"{request.user_first_name} {request.user_last_name or ''}".strip(),
            "username": request.user_username,
            "language": request.user_language,
            "timezone": {
                "iana": request.user_timezone,
                "display_name": TimezoneUtils.get_display_name_for_iana(request.user_timezone),
                "is_set": True  # Always true in request (validated before sending)
            }
        }

        # Build calendar context
        calendar_connected = request.has_google_calendar

        return {
            "user": user_context,
            "calendar": {
                "google_connected": calendar_connected,
                "operations_available": calendar_connected
            }
        }

    def _build_consolidated_context(self, user_profile) -> dict:
        """
        Build consolidated context combining user, temporal, and calendar data

        Args:
            user_profile: Complete user profile

        Returns:
            Dictionary with all context data for LLM
        """
        # Get temporal context as JSON
        temporal_context = self.temporal_service.get_temporal_context_json(user_profile)

        # Get user context (LLM-safe)
        user_safe_context = user_profile.to_llm_safe_context()

        # Build calendar context
        calendar_connected = user_profile.has_google_calendar

        return {
            "user": {
                "name": user_safe_context['first_name'],
                "full_name": f"{user_safe_context['first_name']} {user_safe_context.get('last_name', '')}".strip(),
                "username": user_safe_context.get('username'),
                "language": user_safe_context['language'],
                "timezone": {
                    "iana": user_safe_context.get('timezone') if user_safe_context['has_timezone_set'] else None,
                    "display_name": TimezoneUtils.get_display_name_for_iana(user_safe_context['timezone']) if user_safe_context['has_timezone_set'] else None,
                    "is_set": user_safe_context['has_timezone_set']
                }
            },
            "temporal": temporal_context,
            "calendar": {
                "google_connected": calendar_connected,
                "operations_available": calendar_connected
            }
        }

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
    def _build_resolved_temporal_rules(self, temporal_ctx: dict) -> str:
        """
        Build a concise Markdown section with temporal rules resolved to actual dates/times.

        Args:
            temporal_ctx: JSON from TemporalContextService.get_temporal_context_json

        Returns:
            Markdown string to include in the prompt before the Context block
        """
        try:
            cur = temporal_ctx.get("current", {})
            basic = temporal_ctx.get("basic_references", {})
            week = temporal_ctx.get("week_references", {})
            month = temporal_ctx.get("month_references", {})
            weekend = temporal_ctx.get("weekend_references", {})
            next_weekdays = temporal_ctx.get("next_weekdays", {})

            def fmt_basic(name: str) -> str:
                v = basic.get(name, {})
                return f"{v.get('date','?')} (start: {v.get('start_datetime','?')}, end: {v.get('end_datetime','?')})"

            def fmt_range(d: dict) -> str:
                return f"{d.get('start_datetime','?')} → {d.get('end_datetime','?')}"

            # Build weekday lines compactly (Mon–Sun)
            weekday_order = [
                ("monday", "Mon"), ("tuesday", "Tue"), ("wednesday", "Wed"),
                ("thursday", "Thu"), ("friday", "Fri"), ("saturday", "Sat"), ("sunday", "Sun"),
            ]
            wd_parts = []
            for key, label in weekday_order:
                d = next_weekdays.get(key, {})
                wd_parts.append(f"{label}: {d.get('date','?')}")
            weekdays_line = ", ".join(wd_parts)

            lines = [
                "## Temporal Interpretation Rules (Resolved)",
                f"- Current: {cur.get('iso_datetime','?')} ({cur.get('timezone','?')}, {cur.get('weekday','?')})",
                f"- Today: {fmt_basic('today')}",
                f"- Tomorrow: {fmt_basic('tomorrow')}",
                f"- Yesterday: {fmt_basic('yesterday')}",
                f"- This week: {fmt_range(week.get('this_week', {}))}",
                f"- Next week: {fmt_range(week.get('next_week', {}))}",
                f"- This month ({month.get('this_month', {}).get('name','?')}): {fmt_range(month.get('this_month', {}))}",
                f"- Next month ({month.get('next_month', {}).get('name','?')}): {fmt_range(month.get('next_month', {}))}",
                f"- This weekend: {fmt_range(weekend.get('this_weekend', {}))}",
                f"- Next weekend: {fmt_range(weekend.get('next_weekend', {}))}",
                f"- Next weekdays: {weekdays_line}",
            ]
            return "\n".join(lines)
        except Exception:
            # Fail safe: return empty section to avoid breaking prompt assembly
            return "## Temporal Interpretation Rules (Resolved)\n- Unavailable"


    def build_google_calendar_error_prompt(self) -> str:
        """
        Build error prompt for Google Calendar connection failure

        Returns:
            Google Calendar connection error prompt
        """
        return GOOGLE_CALENDAR_CONNECTION_ERROR




