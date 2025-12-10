"""
User preferences domain

NOTE: PreferencesRepository has been removed - preferences operations are now handled directly in DBSpire.
UserService still uses preferences but will be refactored to use EventBus in the future.
"""

from .preferences_model import UserPreferences

__all__ = [
    "UserPreferences",
]
