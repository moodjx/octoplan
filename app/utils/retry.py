"""
Retry utilities for database and external API operations
"""

import logging
import asyncio
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)
from pymongo.errors import (
    ConnectionFailure,
    ServerSelectionTimeoutError,
    NetworkTimeout,
    OperationFailure,
    DuplicateKeyError
)

# aiohttp is an optional dependency used for external API retry exceptions
# This try/except is necessary because aiohttp may not be installed in all environments
# Performance impact is negligible as this is a one-time module-level import
try:
    import aiohttp
except ImportError:  # pragma: no cover - optional dependency
    aiohttp = None  # type: ignore

logger = logging.getLogger(__name__)

# Define retryable exceptions for database operations
DB_RETRYABLE_EXCEPTIONS = (
    ConnectionFailure,
    ServerSelectionTimeoutError,
    NetworkTimeout,
    OperationFailure
)

# Define non-retryable exceptions (business logic errors)
NON_RETRYABLE_EXCEPTIONS = (
    DuplicateKeyError,
    ValueError,
    TypeError
)

# Retryable exceptions for external API calls (HTTP clients, timeouts)
EXTERNAL_API_RETRYABLE_EXCEPTIONS = tuple(
    e for e in (
        getattr(aiohttp, "ClientError", None),
        asyncio.TimeoutError,
        TimeoutError,
    ) if e is not None
)

# Pre-configured retry decorators for common use cases
# Use these directly instead of creating nested decorators

# Standard database retry - for most database operations
db_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10, exp_base=2.0),
    retry=retry_if_exception_type(DB_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.WARNING)
)

# Critical database retry - for essential operations that must succeed
critical_db_retry = retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=30, exp_base=2.0),
    retry=retry_if_exception_type(DB_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.ERROR)
)

# Light database retry - for non-critical operations
light_db_retry = retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=5, exp_base=1.5),
    retry=retry_if_exception_type(DB_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.INFO)
)

# External API retries
external_api_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10, exp_base=2.0),
    retry=retry_if_exception_type(EXTERNAL_API_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.WARNING)
)

critical_external_api_retry = retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=30, exp_base=2.0),
    retry=retry_if_exception_type(EXTERNAL_API_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.ERROR)
)

light_external_api_retry = retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=5, exp_base=1.5),
    retry=retry_if_exception_type(EXTERNAL_API_RETRYABLE_EXCEPTIONS),
    before_sleep=before_sleep_log(logger, logging.INFO)
)
