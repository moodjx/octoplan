"""
OAuth module for handling Google Calendar authentication and credentials

NOTE: Repository and Service have been moved to app-level modules
Import GoogleCalendarCredentialsRepository from app.repositories.google_calendar_repository
Import GoogleCalendarOAuthService from app.services.google_calendar_service
"""

from .google_calendar_model import GoogleCalendarCredentials

__all__ = [
    "GoogleCalendarCredentials",
]
