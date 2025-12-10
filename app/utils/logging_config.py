"""
Global logging configuration with colored output and file/line information
"""
import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output and file/line information"""

    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[90m',     # Gray
        'INFO': '\033[94m',      # Blue
        'WARNING': '\033[93m',   # Yellow
        'ERROR': '\033[91m',     # Red
        'CRITICAL': '\033[91m',  # Red
    }

    RESET = '\033[0m'  # Reset color

    def __init__(self, include_colors: bool = True):
        """
        Initialize the colored formatter

        Args:
            include_colors: Whether to include colors in output
        """
        self.include_colors = include_colors
        super().__init__()

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record with colors"""
        # Extract filename from pathname
        filename = record.pathname.split('/')[-1] if record.pathname else record.name

        # Create the log message
        timestamp = self.formatTime(record, '%Y-%m-%d %H:%M:%S')
        level = record.levelname
        location = f"{filename}:{record.lineno}"
        message = record.getMessage()

        if self.include_colors:
            color = self.COLORS.get(level, '')
            formatted = f"{timestamp} - {color}{level}{self.RESET}: {location} - {color}{message}{self.RESET}"
        else:
            formatted = f"{timestamp} - {level}: {location} - {message}"

        # Add exception info if present
        if record.exc_info:
            if not record.exc_text:
                record.exc_text = self.formatException(record.exc_info)
            if record.exc_text:
                if formatted[-1:] != "\n":
                    formatted = formatted + "\n"
                formatted = formatted + record.exc_text

        return formatted


class FileFormatter(logging.Formatter):
    """Formatter for file output without colors"""

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record for file output"""
        # Extract filename from pathname
        filename = record.pathname.split('/')[-1] if record.pathname else record.name

        # Create the log message
        timestamp = self.formatTime(record, '%Y-%m-%d %H:%M:%S')
        level = record.levelname
        location = f"{filename}:{record.lineno}"
        message = record.getMessage()

        formatted = f"{timestamp} - {level}: {location} - {message}"

        # Add exception info if present
        if record.exc_info:
            if not record.exc_text:
                record.exc_text = self.formatException(record.exc_info)
            if record.exc_text:
                if formatted[-1:] != "\n":
                    formatted = formatted + "\n"
                formatted = formatted + record.exc_text

        return formatted


def setup_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    log_file_path: str = None,
    console_colors: bool = True,
    max_file_size: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> None:
    """
    Set up global logging configuration

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_to_file: Whether to log to file
        log_file_path: Path to log file (if None, creates timestamped file)
        console_colors: Whether to use colors in console output
        max_file_size: Maximum log file size in bytes before rotation
        backup_count: Number of backup files to keep
    """
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Create timestamped log file path if not provided
    if log_to_file and log_file_path is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file_path = f"logs/octoplan_{timestamp}.log"

    # Create logs directory if it doesn't exist
    if log_to_file:
        log_path = Path(log_file_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Clear any existing handlers
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    
    # Set root logger level
    root_logger.setLevel(numeric_level)
    
    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_formatter = ColoredFormatter(include_colors=console_colors)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)
    
    # File handler (if enabled)
    if log_to_file:
        file_handler = RotatingFileHandler(
            log_file_path,
            maxBytes=max_file_size,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(numeric_level)
        file_formatter = FileFormatter()
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    
    # Configure specific loggers to reduce noise
    configure_third_party_loggers()


def configure_third_party_loggers() -> None:
    """Configure third-party library loggers to reduce noise"""
    # Reduce uvicorn access log noise
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    # Reduce aiogram noise in production
    logging.getLogger("aiogram.dispatcher").setLevel(logging.WARNING)
    logging.getLogger("aiogram.event").setLevel(logging.INFO)

    # Reduce aiohttp noise
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    # Reduce pymongo debug noise - this is the main culprit
    logging.getLogger("pymongo").setLevel(logging.WARNING)
    logging.getLogger("pymongo.command").setLevel(logging.WARNING)
    logging.getLogger("pymongo.connection").setLevel(logging.WARNING)
    logging.getLogger("pymongo.pool").setLevel(logging.WARNING)
    logging.getLogger("pymongo.topology").setLevel(logging.WARNING)
    logging.getLogger("pymongo.server").setLevel(logging.WARNING)
    logging.getLogger("pymongo.serverSelection").setLevel(logging.WARNING)

    # Reduce motor noise (if used)
    logging.getLogger("motor").setLevel(logging.WARNING)

    # Reduce asyncio noise
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    # Reduce other common third-party library noise
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    # Reduce FastMCP noise while keeping important messages
    logging.getLogger("fastmcp").setLevel(logging.INFO)

    # Keep our app logs at the configured level
    logging.getLogger("app").setLevel(logging.DEBUG)


# Example usage and testing
if __name__ == "__main__":
    # Test the logging configuration
    setup_logging(level="DEBUG", console_colors=True, log_to_file=False)

    logger = logging.getLogger(__name__)

    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")
    logger.critical("This is a critical message")
