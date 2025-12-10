"""
Inline keyboards for the Telegram bot
"""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from .messages import Messages, CallbackData


class Keyboards:
    """
    Factory class for creating inline keyboards
    """
    
    @staticmethod
    def timezone_selection() -> InlineKeyboardMarkup:
        """
        Create an inline keyboard for timezone selection
        
        Returns:
            InlineKeyboardMarkup with timezone options
        """
        keyboard = []
        
        # Add timezone buttons in rows of 2
        for i in range(0, len(Messages.COMMON_TIMEZONES), 2):
            row = []
            
            # First timezone in the row
            display_name, timezone_value = Messages.COMMON_TIMEZONES[i]
            row.append(InlineKeyboardButton(
                text=display_name,
                callback_data=CallbackData.timezone_callback(timezone_value)
            ))
            
            # Second timezone in the row (if exists)
            if i + 1 < len(Messages.COMMON_TIMEZONES):
                display_name, timezone_value = Messages.COMMON_TIMEZONES[i + 1]
                row.append(InlineKeyboardButton(
                    text=display_name,
                    callback_data=CallbackData.timezone_callback(timezone_value)
                ))
            
            keyboard.append(row)
        
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    @staticmethod
    def timezone_selection_compact() -> InlineKeyboardMarkup:
        """
        Create a more compact timezone selection keyboard with major timezones only

        Returns:
            InlineKeyboardMarkup with major timezone options
        """
        # Select only the most common timezones with IANA identifiers
        major_timezones = [
            ("🇺🇸 US Eastern (UTC-5)", "America/New_York"),
            ("🇺🇸 US Pacific (UTC-8)", "America/Los_Angeles"),
            ("🇬🇧 London (UTC+0)", "Europe/London"),
            ("🇩🇪 Berlin (UTC+1)", "Europe/Berlin"),
            ("🇯🇵 Tokyo (UTC+9)", "Asia/Tokyo"),
            ("🇨🇳 Shanghai (UTC+8)", "Asia/Shanghai"),
            ("🇮🇳 Mumbai (UTC+5:30)", "Asia/Kolkata"),
            ("🇦🇺 Sydney (UTC+10)", "Australia/Sydney"),
            ("🌍 UTC", "UTC"),
        ]
        
        keyboard = []
        
        # Add timezone buttons in rows of 2
        for i in range(0, len(major_timezones), 2):
            row = []
            
            # First timezone in the row
            display_name, timezone_value = major_timezones[i]
            row.append(InlineKeyboardButton(
                text=display_name,
                callback_data=CallbackData.timezone_callback(timezone_value)
            ))
            
            # Second timezone in the row (if exists)
            if i + 1 < len(major_timezones):
                display_name, timezone_value = major_timezones[i + 1]
                row.append(InlineKeyboardButton(
                    text=display_name,
                    callback_data=CallbackData.timezone_callback(timezone_value)
                ))
            
            keyboard.append(row)
        
        # Add "More options" button
        keyboard.append([
            InlineKeyboardButton(
                text="🌍 More timezones...",
                callback_data=CallbackData.timezone_callback("more_options")
            )
        ])

        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    @staticmethod
    def confirmation_keyboard(confirm_data: str, cancel_data: str) -> InlineKeyboardMarkup:
        """
        Create a simple confirmation keyboard with Yes/No buttons
        
        Args:
            confirm_data: Callback data for confirmation
            cancel_data: Callback data for cancellation
            
        Returns:
            InlineKeyboardMarkup with confirmation options
        """
        keyboard = [
            [
                InlineKeyboardButton(text="✅ Yes", callback_data=confirm_data),
                InlineKeyboardButton(text="❌ No", callback_data=cancel_data)
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=keyboard)
    
    @staticmethod
    def back_to_timezone_selection() -> InlineKeyboardMarkup:
        """
        Create a keyboard with just a back button to return to timezone selection
        
        Returns:
            InlineKeyboardMarkup with back button
        """
        keyboard = [
            [
                InlineKeyboardButton(
                    text="⬅️ Back to timezone selection",
                    callback_data=CallbackData.timezone_callback("back_to_selection")
                )
            ]
        ]

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    @staticmethod
    def google_calendar_setup() -> InlineKeyboardMarkup:
        """
        Create keyboard for Google Calendar setup prompt

        Returns:
            InlineKeyboardMarkup with Google Calendar setup options
        """
        keyboard = [
            [
                InlineKeyboardButton(
                    text="🔗 Connect Google Calendar",
                    callback_data=CallbackData.google_calendar_callback("connect")
                )
            ]
        ]

        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    @staticmethod
    def google_calendar_management() -> InlineKeyboardMarkup:
        """
        Create keyboard for Google Calendar management

        Returns:
            InlineKeyboardMarkup with Google Calendar management options
        """
        keyboard = [
            [
                InlineKeyboardButton(
                    text="🔗 Connect Google Calendar",
                    callback_data=CallbackData.google_calendar_callback("connect")
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔓 Disconnect Google Calendar",
                    callback_data=CallbackData.google_calendar_callback("disconnect")
                )
            ]
        ]

        return InlineKeyboardMarkup(inline_keyboard=keyboard)
