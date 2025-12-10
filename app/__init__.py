"""
OctoPlan Telegram Bot Application Package

This package contains the core application logic for the OctoPlan Telegram Bot,
including API handlers, business logic services, and infrastructure components.
"""

__version__ = "0.1.0"
__author__ = "OctoPlan Team"
__description__ = "AI-powered Telegram bot for calendar management and planning"

# Package-level imports for convenience
from app.utils.config import get_config, reload_config, ConfigManager
from app.core.application import run_application

__all__ = [
    "get_config",
    "reload_config",
    "ConfigManager",
    "run_application",
]
