"""
Configuration module for OctoPlan Telegram Bot
"""
import os
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, computed_field
from pydantic_settings import BaseSettings
from dotenv import load_dotenv


def load_environment_config(environment: Optional[str] = None) -> None:
    """
    Load environment configuration from appropriate .env file

    Args:
        environment: Environment name ('dev', 'test', 'prod').
                    If None, defaults to 'dev' or uses ENVIRONMENT env var.
    """
    # Get project root directory
    project_root = Path(__file__).parent.parent.parent

    # Determine environment
    if environment is None:
        environment = os.getenv('ENVIRONMENT', 'dev')

    # Map environment names to .env files
    env_files = {
        'dev': '.env',
        'development': '.env',
        'test': '.env.test',
        'testing': '.env.test',
        'prod': '.env.prod',
        'production': '.env.prod'
    }

    # Normalize environment name for consistency
    env_name_mapping = {
        'dev': 'development',
        'development': 'development',
        'test': 'testing',
        'testing': 'testing',
        'prod': 'production',
        'production': 'production'
    }

    env_file = env_files.get(environment.lower(), '.env')
    env_path = project_root / env_file

    if env_path.exists():
        load_dotenv(env_path, override=True)
    else:
        print(f"Warning: Environment file {env_file} not found, using system environment variables")

    # Set the normalized environment name
    normalized_env = env_name_mapping.get(environment.lower(), environment)
    os.environ['ENVIRONMENT'] = normalized_env


# Environment configuration will be loaded only when explicitly requested


class BotConfig(BaseModel):
    """Bot configuration settings"""
    token: str = Field(description="Telegram bot token")
    webhook_url: str = Field(description="Public webhook URL")
    webhook_path: str = Field(default="/webhook", description="Webhook endpoint path")

    @field_validator('token')
    @classmethod
    def validate_token(cls, v: str) -> str:
        if not v or v == "YOUR_BOT_TOKEN_HERE":
            raise ValueError("BOT_TOKEN must be set to a valid Telegram bot token")
        if not v[0].isdigit():
            raise ValueError("BOT_TOKEN appears to be invalid format")
        return v

    @field_validator('webhook_url')
    @classmethod
    def validate_webhook_url(cls, v: str) -> str:
        if not v or v == "https://your-domain.com":
            raise ValueError("WEBHOOK_URL must be set to a valid public URL")
        if not v.startswith(('http://', 'https://')):
            raise ValueError("WEBHOOK_URL must start with http:// or https://")
        return v.rstrip('/')  # Remove trailing slash

    @computed_field
    @property
    def full_webhook_url(self) -> str:
        """Get the complete webhook URL including path"""
        return f"{self.webhook_url}{self.webhook_path}"


class ServerConfig(BaseModel):
    """Server configuration settings"""
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, ge=1, le=65535, description="Server port")
    log_level: Literal['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG', 'TRACE', 'critical', 'error', 'warning', 'info', 'debug', 'trace'] = Field(
        default="info", description="Logging level"
    )


class LoggingConfig(BaseModel):
    """Logging configuration settings"""
    level: Literal['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG', 'critical', 'error', 'warning', 'info', 'debug'] = Field(
        default="info", description="Logging level"
    )
    console_colors: bool = Field(default=True, description="Enable colored console output")
    log_to_file: bool = Field(default=True, description="Enable file logging")
    log_file_path: str = Field(default="logs/app.log", description="Log file path")
    max_file_size: int = Field(default=10485760, description="Max log file size in bytes (10MB)")
    backup_count: int = Field(default=5, description="Number of backup log files to keep")


class MongoConfig(BaseModel):
    """MongoDB configuration settings"""
    uri: str = Field(description="MongoDB connection URI")
    database: str = Field(description="Database name")
    max_pool_size: int = Field(default=10, description="Maximum number of connections in the pool")
    min_pool_size: int = Field(default=1, description="Minimum number of connections in the pool")
    max_idle_time_ms: int = Field(default=30000, description="Maximum idle time for connections in milliseconds")

    @field_validator('uri')
    @classmethod
    def validate_uri(cls, v: str) -> str:
        if not v or v == "mongodb://localhost:27017":
            raise ValueError("MONGO_URI must be set to a valid MongoDB connection string")
        if not v.startswith(('mongodb://', 'mongodb+srv://')):
            raise ValueError("MONGO_URI must start with mongodb:// or mongodb+srv://")
        return v



class MemcachedConfig(BaseModel):
    """Memcached configuration settings"""
    host: str = Field(default="localhost", description="Memcached host")
    port: int = Field(default=11211, ge=1, le=65535, description="Memcached port")
    pool_size: int = Field(default=10, ge=1, le=100, description="Maximum number of connections in the pool")
    pool_minsize: int = Field(default=1, ge=1, le=10, description="Minimum number of connections in the pool")

    @field_validator('pool_minsize')
    @classmethod
    def validate_pool_minsize(cls, v: int, info) -> int:
        """Ensure pool_minsize is not greater than pool_size"""
        # Note: info.data contains other field values during validation
        pool_size = info.data.get('pool_size', 10)
        if v > pool_size:
            raise ValueError(f"pool_minsize ({v}) cannot be greater than pool_size ({pool_size})")
        return v



class SpireConfig(BaseModel):
    """Spire EventBus configuration settings"""
    db_request_timeout: float = Field(default=10.0, ge=1.0, le=60.0, description="Timeout for DB request operations in seconds")


class RetryConfig(BaseModel):
    """Retry and circuit breaker configuration settings"""
    # Retry configuration
    retry_attempts: int = Field(default=3, ge=1, le=10, description="Number of retry attempts for database operations")
    retry_backoff_factor: float = Field(default=2.0, ge=1.0, le=10.0, description="Exponential backoff factor for retries")

    # Circuit breaker configuration (simplified)
    circuit_breaker_failure_threshold: int = Field(default=5, ge=1, le=100, description="Number of failures before opening circuit")
    circuit_breaker_recovery_timeout: int = Field(default=60, ge=10, le=3600, description="Recovery timeout in seconds")
    circuit_breaker_expected_exception: str = Field(default="Exception", description="Expected exception type for circuit breaker")


class LLMConfig(BaseModel):
    """LLM configuration settings"""
    api_key: str = Field(description="Gemini API key")
    model: str = Field(default="gemini-1.5-flash", description="Gemini model to use")
    max_tokens: int = Field(default=1000, ge=1, le=8192, description="Maximum tokens in response")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Temperature for response generation")
    timeout: int = Field(default=30, ge=5, le=120, description="Request timeout in seconds")

    @field_validator('api_key')
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        if not v or v == "your_gemini_api_key_here":
            raise ValueError("GEMINI_API_KEY must be set to a valid Gemini API key")
        return v


class GoogleCalendarConfig(BaseModel):
    """Google Calendar API configuration settings"""
    base_url: str = Field(default="https://www.googleapis.com/calendar/v3", description="Base URL for Google Calendar API")
    timeout: int = Field(default=30, ge=5, le=120, description="Request timeout in seconds")


class MCPConfig(BaseModel):
    """MCP (Model Context Protocol) configuration settings"""
    enabled: bool = Field(default=True, description="Enable MCP client integration")
    server_command: str = Field(description="Command to run the MCP server")
    session_token: str = Field(description="Session token for MCP server authentication")
    connection_timeout: int = Field(default=30, ge=5, le=120, description="Connection timeout in seconds")
    request_timeout: int = Field(default=60, ge=10, le=300, description="Request timeout in seconds")
    max_retries: int = Field(default=3, ge=1, le=10, description="Maximum retry attempts for MCP operations")
    retry_backoff_factor: float = Field(default=2.0, ge=1.0, le=10.0, description="Exponential backoff factor for retries")

    @field_validator('session_token')
    @classmethod
    def validate_session_token(cls, v: str) -> str:
        if not v or len(v) < 32:
            raise ValueError("MCP_SESSION_TOKEN must be set to a valid session token (at least 32 characters)")
        return v

    @field_validator('server_command')
    @classmethod
    def validate_server_command(cls, v: str) -> str:
        if not v:
            raise ValueError("MCP_SERVER_COMMAND must be set to a valid server command")
        return v


class BotSettings(BaseModel):
    """Bot-specific configuration settings"""
    token: str
    webhook_url: str
    webhook_path: str = "/webhook"

    @field_validator('token')
    @classmethod
    def validate_token(cls, v: str) -> str:
        if not v or v == "YOUR_BOT_TOKEN_HERE":
            raise ValueError("BOT_TOKEN must be set to a valid Telegram bot token")
        if not v[0].isdigit():
            raise ValueError("BOT_TOKEN appears to be invalid format")
        return v

    @field_validator('webhook_url')
    @classmethod
    def validate_webhook_url(cls, v: str) -> str:
        if not v or v == "https://your-domain.com":
            raise ValueError("WEBHOOK_URL must be set to a valid public URL")
        if not v.startswith(('http://', 'https://')):
            raise ValueError("WEBHOOK_URL must start with http:// or https://")
        return v.rstrip('/')  # Remove trailing slash

    @computed_field
    @property
    def full_webhook_url(self) -> str:
        """Get the complete webhook URL including path"""
        return f"{self.webhook_url}{self.webhook_path}"


class ServerSettings(BaseModel):
    """Server-specific configuration settings"""
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: Literal['critical', 'error', 'warning', 'info', 'debug', 'trace'] = "info"


class LoggingSettings(BaseModel):
    """Logging-specific configuration settings"""
    level: Literal['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG', 'critical', 'error', 'warning', 'info', 'debug'] = "info"
    console_colors: bool = True
    log_to_file: bool = True
    log_file_path: str = "logs/octoplan.log"
    max_file_size: int = 10485760
    backup_count: int = 5


class AppConfig(BaseSettings):
    """Main application configuration - now using composition"""
    # Environment configuration
    environment: str = Field(default="development", alias="ENVIRONMENT")

    # Bot configuration (flattened for backward compatibility)
    bot_token: str = Field(alias="BOT_TOKEN")
    bot_webhook_url: str = Field(alias="WEBHOOK_URL")
    bot_webhook_path: str = Field(default="/webhook", alias="WEBHOOK_PATH")

    # Server configuration (flattened for backward compatibility)
    server_host: str = Field(default="0.0.0.0", alias="SERVER_HOST")
    server_port: int = Field(default=8000, ge=1, le=65535, alias="SERVER_PORT")
    server_log_level: Literal['critical', 'error', 'warning', 'info', 'debug', 'trace'] = Field(
        default="info", alias="SERVER_LOG_LEVEL"
    )

    # Logging configuration (flattened for backward compatibility)
    logging_level: Literal['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG', 'critical', 'error', 'warning', 'info', 'debug'] = Field(
        default="info", alias="LOG_LEVEL"
    )
    logging_console_colors: bool = Field(default=True, alias="LOG_CONSOLE_COLORS")
    logging_to_file: bool = Field(default=True, alias="LOG_TO_FILE")
    logging_file_path: str = Field(default="logs/octoplan.log", alias="LOG_FILE_PATH")
    logging_max_file_size: int = Field(default=10485760, alias="LOG_MAX_FILE_SIZE")
    logging_backup_count: int = Field(default=5, alias="LOG_BACKUP_COUNT")

    # MongoDB configuration (flattened for backward compatibility)
    mongo_uri: str = Field(alias="MONGO_URI")
    mongo_database: str = Field(alias="MONGO_DATABASE")
    mongo_max_pool_size: int = Field(default=10, alias="MONGO_MAX_POOL_SIZE")
    mongo_min_pool_size: int = Field(default=1, alias="MONGO_MIN_POOL_SIZE")
    mongo_max_idle_time_ms: int = Field(default=30000, alias="MONGO_MAX_IDLE_TIME_MS")

    # Memcached configuration
    memcached_host: str = Field(default="localhost", alias="MEMCACHED_HOST")
    memcached_port: int = Field(default=11211, alias="MEMCACHED_PORT")
    memcached_pool_size: int = Field(default=10, alias="MEMCACHED_POOL_SIZE")
    memcached_pool_minsize: int = Field(default=1, alias="MEMCACHED_POOL_MINSIZE")

    # Retry and circuit breaker configuration
    db_retry_attempts: int = Field(default=3, alias="DB_RETRY_ATTEMPTS")
    db_retry_backoff_factor: float = Field(default=2.0, alias="DB_RETRY_BACKOFF_FACTOR")
    db_circuit_breaker_failure_threshold: int = Field(default=5, alias="DB_CIRCUIT_BREAKER_FAILURE_THRESHOLD")
    db_circuit_breaker_recovery_timeout: int = Field(default=60, alias="DB_CIRCUIT_BREAKER_RECOVERY_TIMEOUT")
    db_circuit_breaker_expected_exception: str = Field(default="Exception", alias="DB_CIRCUIT_BREAKER_EXPECTED_EXCEPTION")

    # LLM configuration
    llm_api_key: str = Field(alias="GEMINI_API_KEY")
    llm_model: str = Field(default="gemini-1.5-flash", alias="GEMINI_MODEL")
    llm_max_tokens: int = Field(default=1000, alias="GEMINI_MAX_TOKENS")
    llm_temperature: float = Field(default=0.7, alias="GEMINI_TEMPERATURE")
    llm_timeout: int = Field(default=30, alias="GEMINI_TIMEOUT")

    # MCP configuration
    mcp_enabled: bool = Field(default=True, alias="MCP_ENABLED")
    mcp_server_command: str = Field(alias="MCP_SERVER_COMMAND")
    mcp_session_token: str = Field(alias="MCP_SESSION_TOKEN")
    mcp_connection_timeout: int = Field(default=30, alias="MCP_CONNECTION_TIMEOUT")
    mcp_request_timeout: int = Field(default=60, alias="MCP_REQUEST_TIMEOUT")
    mcp_max_retries: int = Field(default=3, alias="MCP_MAX_RETRIES")
    mcp_retry_backoff_factor: float = Field(default=2.0, alias="MCP_RETRY_BACKOFF_FACTOR")

    # OAuth Client Configuration
    mcp_calendar_service_account_oauth_client_id: str = Field(alias="MCP_CALENDAR_SERVICE_ACCOUNT_OAUTH_CLIENT_ID")
    mcp_calendar_service_account_oauth_client_secret: str = Field(alias="MCP_CALENDAR_SERVICE_ACCOUNT_OAUTH_CLIENT_SECRET")


    # Google Calendar API configuration
    google_calendar_base_url: str = Field(default="https://www.googleapis.com/calendar/v3", alias="GOOGLE_CALENDAR_BASE_URL")
    google_calendar_timeout: int = Field(default=30, alias="GOOGLE_CALENDAR_TIMEOUT")

    # Spire configuration
    spire_db_request_timeout: float = Field(default=10.0, alias="SPIRE_DB_REQUEST_TIMEOUT")

    # General configuration
    debug: bool = Field(default=False, alias="DEBUG")

    @computed_field
    @property
    def bot(self) -> BotConfig:
        """Get bot configuration using new BotSettings class"""
        return BotConfig(
            token=self.bot_token,
            webhook_url=self.bot_webhook_url,
            webhook_path=self.bot_webhook_path
        )

    @computed_field
    @property
    def server(self) -> ServerConfig:
        """Get server configuration using new ServerSettings class"""
        return ServerConfig(
            host=self.server_host,
            port=self.server_port,
            log_level=self.server_log_level
        )

    @computed_field
    @property
    def logging(self) -> LoggingConfig:
        """Get logging configuration using new LoggingSettings class"""
        return LoggingConfig(
            level=self.logging_level,
            console_colors=self.logging_console_colors,
            log_to_file=self.logging_to_file,
            log_file_path=self.logging_file_path,
            max_file_size=self.logging_max_file_size,
            backup_count=self.logging_backup_count
        )

    # New computed fields using the new settings classes
    @computed_field
    @property
    def bot_settings(self) -> BotSettings:
        """Get bot configuration using new BotSettings class"""
        return BotSettings(
            token=self.bot_token,
            webhook_url=self.bot_webhook_url,
            webhook_path=self.bot_webhook_path
        )

    @computed_field
    @property
    def server_settings(self) -> ServerSettings:
        """Get server configuration using new ServerSettings class"""
        return ServerSettings(
            host=self.server_host,
            port=self.server_port,
            log_level=self.server_log_level
        )

    @computed_field
    @property
    def logging_settings(self) -> LoggingSettings:
        """Get logging configuration using new LoggingSettings class"""
        return LoggingSettings(
            level=self.logging_level,
            console_colors=self.logging_console_colors,
            log_to_file=self.logging_to_file,
            log_file_path=self.logging_file_path,
            max_file_size=self.logging_max_file_size,
            backup_count=self.logging_backup_count
        )

    @computed_field
    @property
    def mongo(self) -> MongoConfig:
        """Get MongoDB configuration"""
        return MongoConfig(
            uri=self.mongo_uri,
            database=self.mongo_database,
            max_pool_size=self.mongo_max_pool_size,
            min_pool_size=self.mongo_min_pool_size,
            max_idle_time_ms=self.mongo_max_idle_time_ms
        )

    @computed_field
    @property
    def memcached(self) -> MemcachedConfig:
        """Get Memcached configuration"""
        return MemcachedConfig(
            host=self.memcached_host,
            port=self.memcached_port,
            pool_size=self.memcached_pool_size,
            pool_minsize=self.memcached_pool_minsize
        )

    @computed_field
    @property
    def retry(self) -> RetryConfig:
        """Get retry and circuit breaker configuration"""
        return RetryConfig(
            retry_attempts=self.db_retry_attempts,
            retry_backoff_factor=self.db_retry_backoff_factor,
            circuit_breaker_failure_threshold=self.db_circuit_breaker_failure_threshold,
            circuit_breaker_recovery_timeout=self.db_circuit_breaker_recovery_timeout,
            circuit_breaker_expected_exception=self.db_circuit_breaker_expected_exception
        )

    @computed_field
    @property
    def llm(self) -> LLMConfig:
        """Get LLM configuration"""
        return LLMConfig(
            api_key=self.llm_api_key,
            model=self.llm_model,
            max_tokens=self.llm_max_tokens,
            temperature=self.llm_temperature,
            timeout=self.llm_timeout
        )


    @computed_field
    @property
    def google_calendar(self) -> GoogleCalendarConfig:
        """Get Google Calendar API configuration"""
        return GoogleCalendarConfig(
            base_url=self.google_calendar_base_url,
            timeout=self.google_calendar_timeout
        )

    @computed_field
    @property
    def spire(self) -> SpireConfig:
        """Get Spire configuration"""
        return SpireConfig(
            db_request_timeout=self.spire_db_request_timeout
        )

    def mcp(self) -> MCPConfig:
        """Get MCP configuration"""
        return MCPConfig(
            enabled=self.mcp_enabled,
            server_command=self.mcp_server_command,
            session_token=self.mcp_session_token,
            connection_timeout=self.mcp_connection_timeout,
            request_timeout=self.mcp_request_timeout,
            max_retries=self.mcp_max_retries,
            retry_backoff_factor=self.mcp_retry_backoff_factor
        )


def create_config(environment: Optional[str] = None) -> AppConfig:
    """
    Create configuration for specific environment

    Args:
        environment: Environment name ('dev', 'test', 'prod')

    Returns:
        AppConfig: Configured application settings
    """
    # Load environment configuration
    load_environment_config(environment)

    # Create and return new config instance
    return AppConfig() # type: ignore[call-arg]


class ConfigManager:
    """
    Thread-safe singleton configuration manager
    """
    _instance: Optional['ConfigManager'] = None
    _config: Optional[AppConfig] = None

    def __new__(cls) -> 'ConfigManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_config(self, environment: Optional[str] = None) -> AppConfig:
        """
        Get configuration instance, creating it if necessary

        Args:
            environment: Environment name ('dev', 'test', 'prod')

        Returns:
            AppConfig: Configuration instance
        """
        if self._config is None:
            self._config = create_config(environment)
        return self._config

    def reload_config(self, environment: str) -> AppConfig:
        """
        Reload configuration for specific environment

        Args:
            environment: Environment name ('dev', 'test', 'prod')

        Returns:
            AppConfig: The reloaded configuration
        """
        self._config = create_config(environment)
        return self._config


def reload_config(environment: str) -> AppConfig:
    """
    Create configuration for specific environment (backward compatibility)

    Args:
        environment: Environment name ('dev', 'test', 'prod')

    Returns:
        AppConfig: The created configuration
    """
    manager = ConfigManager()
    return manager.reload_config(environment)


def get_config(environment: Optional[str] = None) -> AppConfig:
    """
    Get current configuration instance

    Args:
        environment: Environment name (only used if no config exists yet)

    Returns:
        AppConfig: Current configuration instance
    """
    manager = ConfigManager()
    return manager.get_config(environment)
