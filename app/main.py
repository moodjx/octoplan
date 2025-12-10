#!/usr/bin/env python3
"""
Main entry point for the OctoPlan Telegram Bot

Architecture:
- Single event loop using asyncio.run()
- Runtime owns Uvicorn + FastAPI
- HTTP is a feature, not the product
- All I/O (MongoDB, Memcached, HTTP) runs in ONE event loop
"""
import sys
import argparse
import asyncio
import logging

from app.utils.config import reload_config
from app.utils.logging_config import setup_logging
from app.core.application import run_application

logger = logging.getLogger(__name__)


def parse_arguments():
    parser = argparse.ArgumentParser(description="OctoPlan Telegram Bot")
    parser.add_argument(
        'environment',
        nargs='?',
        default='dev',
        choices=['dev', 'test', 'prod', 'development', 'testing', 'production'],
        help='Environment to run in (default: dev)'
    )
    return parser.parse_args()


def main():
    try:
        args = parse_arguments()
        config = reload_config(args.environment)

        setup_logging(
            level=config.logging.level.upper(),
            log_to_file=config.logging.log_to_file,
            log_file_path=config.logging.log_file_path,
            console_colors=config.logging.console_colors,
            max_file_size=config.logging.max_file_size,
            backup_count=config.logging.backup_count
        )

        logger.info(f"Starting OctoPlan in {args.environment} environment...")
        logger.info(f"Server: {config.server.host}:{config.server.port}")
        logger.info(f"Webhook URL: {config.bot.full_webhook_url}")

        # Run the application in a single event loop
        # This ensures MongoDB client is created in the same loop that handles requests
        asyncio.run(run_application(config))

    except KeyboardInterrupt:
        logger.info("Shutdown requested by user")
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        logger.error("Please check your .env file and environment variables")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Failed to start server: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
