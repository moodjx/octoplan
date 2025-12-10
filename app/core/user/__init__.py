"""
User domain

NOTE: Repository and Service have been moved to app-level modules
Import UserRepository from app.repositories.user_repository
Import UserService from app.services.user_service
"""

from .user_model import TlgUser
from .user_profile_model import UserProfile

__all__ = [
    "TlgUser",
    "UserProfile",
]
