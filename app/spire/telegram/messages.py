"""
Message templates and text constants for the Telegram bot
"""

from app.utils.telegram_formatter import TelegramFormatter


class Messages:
    """
    Container for all bot message templates and text constants
    """
    
    # Welcome and timezone setup messages
    WELCOME_NEW_USER = (
        "👋 Welcome\\! I'm OctoPlan, your AI assistant\\.\n\n"
        "To provide you with the best experience, I need to know your timezone\\. "
        "This helps me understand when you're active and provide time\\-relevant responses\\.\n\n"
        "Please select your timezone from the options below:"
    )

    TIMEZONE_REQUEST = (
        "🌍 I need to know your timezone to provide better assistance\\.\n\n"
        "Please select your timezone from the options below:"
    )

    TIMEZONE_COMMAND_RESPONSE = (
        "🌍 Let's set up your timezone\\!\n\n"
        "Please select your timezone from the options below\\. "
        "This helps me provide time\\-relevant responses and better assistance\\."
    )
    
    TIMEZONE_UPDATED = (
        "✅ Great\\! Your timezone has been set to *{timezone}*\\.\n\n"
        "You can change this anytime by typing /timezone"
    )

    TIMEZONE_UPDATE_ERROR = (
        "❌ Sorry, there was an error updating your timezone\\. Please try again\\."
    )

    # Google Calendar OAuth messages
    GOOGLE_CALENDAR_SETUP_REQUEST = (
        "🗓️ *Google Calendar Integration*\n\n"
        "Great\\! Your timezone is now set up\\. To provide you with the best calendar experience, "
        "I can connect to your Google Calendar\\. This will allow me to:\n\n"
        "• Create events directly in your calendar\n"
        "• Check your existing events and schedule\n"
        "• Set up smart reminders and notifications\n"
        "• Sync across all your devices\n\n"
        "Would you like to connect your Google Calendar?"
    )

    GOOGLE_CALENDAR_SETUP_REQUEST_REQUIRED = (
        "🗓️ *Connect Your Google Calendar*\n\n"
        "Let's connect your Google Calendar so I can help you with:\n\n"
        "• Creating events directly in your calendar\n"
        "• Checking your existing events and schedule\n"
        "• Setting up smart reminders and notifications\n"
        "• Syncing across all your devices\n\n"
        "Ready to connect your calendar?"
    )

    GOOGLE_CALENDAR_OAUTH_INSTRUCTIONS = (
        "🔗 *Connect Google Calendar*\n\n"
        "To connect your Google Calendar:\n\n"
        "1\\. Click the link below to open Google's authorization page\n"
        "2\\. Sign in to your Google account\n"
        "3\\. Grant permission to access your calendar\n"
        "4\\. You'll be automatically redirected back to this bot\n\n"
        "*Authorization Link:*\n{auth_url}\n\n"
        "After granting permission, I'll automatically receive your authorization and send you a confirmation message\\."
    )

    GOOGLE_CALENDAR_CONNECTED = (
        "✅ *Google Calendar Connected Successfully\\!*\n\n"
        "Great\\! I can now help you manage your calendar more effectively\\. I can:\n\n"
        "• Create events and reminders\n"
        "• Check your schedule\n"
        "• Find free time slots\n"
        "• Set up recurring events\n\n"
        "Try asking me something like:\n"
        "• \"Schedule a meeting tomorrow at 2pm\"\n"
        "• \"What do I have today?\"\n"
        "• \"Set a reminder for lunch at noon\"\n\n"
        "What would you like me to help you with?"
    )

    GOOGLE_CALENDAR_CONNECTION_ERROR = (
        "❌ *Google Calendar Connection Failed*\n\n"
        "I wasn't able to connect to your Google Calendar right now\\. This might be due to:\n\n"
        "• Invalid authorization code\n"
        "• Network connectivity issues\n"
        "• Temporary Google service issues\n\n"
        "You can try connecting again later, or continue using me for other tasks\\. "
        "I'll still be able to help you with scheduling by creating simple reminders\\.\n\n"
        "Is there anything else I can help you with?"
    )

    GOOGLE_CALENDAR_ALREADY_CONNECTED = (
        "✅ *Google Calendar Already Connected*\n\n"
        "Your Google Calendar is already connected and working properly\\. "
        "I can help you with all calendar operations\\.\n\n"
        "What would you like me to help you with?"
    )
    
    # General responses
    MESSAGE_RECEIVED = (
        "📝 I've received your message and I'm processing it\\.\\.\\."
    )

    ERROR_PROCESSING = (
        "❌ Sorry, I encountered an error processing your message\\. Please try again\\."
    )

    UNKNOWN_COMMAND = (
        "🤔 I don't understand that command\\. Type /help to see available commands\\."
    )
    
    # Help messages
    HELP_MESSAGE = (
        "🤖 *OctoPlan Bot Commands*\n\n"
        "/start \\- Start the bot and set up your preferences\n"
        "/timezone \\- Change your timezone setting\n"
        "/calendar \\- Manage Google Calendar integration\n"
        "/help \\- Show this help message\n\n"
        "Just send me any message and I'll do my best to help you\\!"
    )
    
    # Command responses
    START_COMMAND = (
        "👋 Hello\\! I'm OctoPlan, your AI assistant\\.\n\n"
        "I'm here to help you with various tasks\\. "
        "Send me any message and I'll do my best to assist you\\!\n\n"
        "Type /help to see available commands\\."
    )
    
    # Timezone selection options with IANA timezone identifiers
    COMMON_TIMEZONES = [
        ("🇺🇸 Eastern Time (UTC-5/-4)", "America/New_York"),    # EST/EDT
        ("🇺🇸 Central Time (UTC-6/-5)", "America/Chicago"),     # CST/CDT
        ("🇺🇸 Mountain Time (UTC-7/-6)", "America/Denver"),     # MST/MDT
        ("🇺🇸 Pacific Time (UTC-8/-7)", "America/Los_Angeles"), # PST/PDT
        ("🇬🇧 London (UTC+0/+1)", "Europe/London"),             # GMT/BST
        ("🇩🇪 Berlin (UTC+1/+2)", "Europe/Berlin"),             # CET/CEST
        ("🇫🇷 Paris (UTC+1/+2)", "Europe/Paris"),               # CET/CEST
        ("🇮🇹 Rome (UTC+1/+2)", "Europe/Rome"),                 # CET/CEST
        ("🇪🇸 Madrid (UTC+1/+2)", "Europe/Madrid"),             # CET/CEST
        ("🇷🇺 Moscow (UTC+3)", "Europe/Moscow"),                # MSK
        ("🇯🇵 Tokyo (UTC+9)", "Asia/Tokyo"),                    # JST
        ("🇨🇳 Shanghai (UTC+8)", "Asia/Shanghai"),               # CST
        ("🇮🇳 Mumbai (UTC+5:30)", "Asia/Kolkata"),               # IST
        ("🇦🇺 Sydney (UTC+10/+11)", "Australia/Sydney"),        # AEST/AEDT
        ("🇧🇷 São Paulo (UTC-3)", "America/Sao_Paulo"),         # BRT
        ("🇦🇷 Buenos Aires (UTC-3)", "America/Argentina/Buenos_Aires"), # ART
        ("🇿🇦 Johannesburg (UTC+2)", "Africa/Johannesburg"),    # SAST
        ("🇪🇬 Cairo (UTC+2)", "Africa/Cairo"),                  # EET
        ("🌍 UTC (UTC+0)", "UTC"),                               # UTC
    ]
    
    @staticmethod
    def format_timezone_updated(timezone: str) -> str:
        """
        Format the timezone updated message with the specific timezone

        Args:
            timezone: The timezone string that was set

        Returns:
            Formatted message string with timezone properly escaped for Markdown V2
        """
        escaped_timezone = TelegramFormatter.escape_markdown_v2(timezone)
        return Messages.TIMEZONE_UPDATED.format(timezone=escaped_timezone)

    @staticmethod
    def format_google_calendar_oauth_instructions(auth_url: str) -> str:
        """
        Format the Google Calendar OAuth instructions with the authorization URL

        Args:
            auth_url: The OAuth authorization URL

        Returns:
            Formatted message string with URL properly escaped for Markdown V2
        """
        escaped_url = TelegramFormatter.escape_markdown_v2(auth_url)
        return Messages.GOOGLE_CALENDAR_OAUTH_INSTRUCTIONS.format(auth_url=escaped_url)

    @staticmethod
    def safe_format(template: str, **kwargs) -> str:
        """
        Safely format a message template with automatic variable escaping

        Args:
            template: Message template string
            **kwargs: Variables to insert (will be automatically escaped)

        Returns:
            Formatted message with escaped variables
        """
        # Escape all variables
        escaped_kwargs = {}
        for key, value in kwargs.items():
            if isinstance(value, str):
                escaped_kwargs[key] = TelegramFormatter.escape_markdown_v2(value)
            else:
                escaped_kwargs[key] = value

        return template.format(**escaped_kwargs)
    



# Callback data constants for inline keyboards
class CallbackData:
    """
    Constants for callback data used in inline keyboards
    """

    TIMEZONE_PREFIX = "tz:"
    GOOGLE_CALENDAR_PREFIX = "gcal:"
    
    @staticmethod
    def timezone_callback(timezone: str) -> str:
        """
        Create callback data for timezone selection
        
        Args:
            timezone: The timezone string
            
        Returns:
            Callback data string
        """
        return f"{CallbackData.TIMEZONE_PREFIX}{timezone}"
    
    @staticmethod
    def parse_timezone_callback(callback_data: str) -> str:
        """
        Parse timezone from callback data

        Args:
            callback_data: The callback data string

        Returns:
            Timezone string
        """
        if callback_data.startswith(CallbackData.TIMEZONE_PREFIX):
            return callback_data[len(CallbackData.TIMEZONE_PREFIX):]
        return callback_data

    @staticmethod
    def google_calendar_callback(action: str) -> str:
        """
        Create callback data for Google Calendar actions

        Args:
            action: The action string (e.g., "connect", "skip", "disconnect")

        Returns:
            Callback data string
        """
        return f"{CallbackData.GOOGLE_CALENDAR_PREFIX}{action}"

    @staticmethod
    def parse_google_calendar_callback(callback_data: str) -> str:
        """
        Parse Google Calendar action from callback data

        Args:
            callback_data: The callback data string

        Returns:
            Action string
        """
        if callback_data.startswith(CallbackData.GOOGLE_CALENDAR_PREFIX):
            return callback_data[len(CallbackData.GOOGLE_CALENDAR_PREFIX):]
        return callback_data
