"""
Smart Telegram message sender with automatic MarkdownV2 formatting
"""

import logging
from typing import Optional, Union, Any
from aiogram import Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from app.utils.telegram_formatter import TelegramFormatter

logger = logging.getLogger(__name__)


class TelegramMessageSender:
    """
    Smart message sender that automatically handles MarkdownV2 formatting for all outgoing messages
    """

    @staticmethod
    async def send_message(
        target: Union[Message, CallbackQuery],
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        escape_content: bool = True,
        **kwargs
    ) -> Optional[Message]:
        """
        Send a message with automatic MarkdownV2 formatting

        Args:
            target: Message or CallbackQuery object to respond to
            text: Message text (will be automatically formatted for MarkdownV2)
            reply_markup: Optional inline keyboard
            escape_content: Whether to escape the content for MarkdownV2
            **kwargs: Additional arguments passed to the send method

        Returns:
            Sent message object or None if failed
        """
        try:
            # Prepare text for Telegram MarkdownV2
            if escape_content:
                formatted_text = TelegramFormatter.prepare_for_telegram(text, escape_variables=True)
            else:
                formatted_text = text

            # Determine the appropriate send method
            if isinstance(target, Message):
                return await target.answer(
                    formatted_text,
                    parse_mode="MarkdownV2",
                    reply_markup=reply_markup,
                    **kwargs
                )
            elif isinstance(target, CallbackQuery) and target.message:
                return await target.message.answer(
                    formatted_text,
                    parse_mode="MarkdownV2",
                    reply_markup=reply_markup,
                    **kwargs
                )
            else:
                logger.error(f"Unsupported target type: {type(target)}")
                return None
        except Exception as e:
            logger.error(f"Error sending message: {e}")
            # Fallback: try sending with escaped text
            try:
                fallback_text = TelegramFormatter.escape_markdown_v2(text)
                if isinstance(target, Message):
                    return await target.answer(
                        fallback_text,
                        parse_mode="MarkdownV2",
                        reply_markup=reply_markup,
                        **kwargs
                    )
                elif isinstance(target, CallbackQuery) and target.message:
                    return await target.message.answer(
                        fallback_text,
                        parse_mode="MarkdownV2",
                        reply_markup=reply_markup,
                        **kwargs
                    )
            except Exception as fallback_error:
                logger.error(f"Fallback message sending also failed: {fallback_error}")
                return None

    @staticmethod
    async def send_to_chat(
        bot: "Bot",
        chat_id: int,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        escape_content: bool = True,
        **kwargs
    ) -> Optional[Message]:
        """
        Send a message directly using a Bot instance and chat_id with MarkdownV2 formatting

        Args:
            bot: Aiogram Bot instance
            chat_id: Target chat ID
            text: Message text
            reply_markup: Optional inline keyboard
            escape_content: Whether to escape the content for MarkdownV2
            **kwargs: Additional arguments passed to bot.send_message

        Returns:
            Sent message object or None if failed
        """
        try:
            # Prepare text for Telegram MarkdownV2
            if escape_content:
                formatted_text = TelegramFormatter.prepare_for_telegram(text, escape_variables=True)
            else:
                formatted_text = text

            return await bot.send_message(
                chat_id,
                formatted_text,
                parse_mode="MarkdownV2",
                reply_markup=reply_markup,
                **kwargs
            )
        except Exception as e:
            logger.error(f"Error sending direct chat message: {e}")
            try:
                fallback_text = TelegramFormatter.escape_markdown_v2(text)
                return await bot.send_message(
                    chat_id,
                    fallback_text,
                    parse_mode="MarkdownV2",
                    reply_markup=reply_markup,
                    **kwargs
                )
            except Exception as fallback_error:
                logger.error(f"Fallback direct chat message sending failed: {fallback_error}")
                return None


    @staticmethod
    async def edit_message(
        callback_query: CallbackQuery,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        escape_content: bool = True,
        **kwargs
    ) -> bool:
        """
        Edit a message with automatic MarkdownV2 formatting

        Args:
            callback_query: CallbackQuery object
            text: New message text (will be automatically formatted for MarkdownV2)
            reply_markup: Optional inline keyboard
            escape_content: Whether to escape the content for MarkdownV2
            **kwargs: Additional arguments passed to the edit method

        Returns:
            True if successful, False otherwise
        """
        try:
            # Prepare text for Telegram MarkdownV2
            if escape_content:
                formatted_text = TelegramFormatter.prepare_for_telegram(text, escape_variables=True)
            else:
                formatted_text = text

            if callback_query.message:
                await callback_query.message.edit_text(
                    formatted_text,
                    parse_mode="MarkdownV2",
                    reply_markup=reply_markup,
                    **kwargs
                )
                return True
            return False

        except Exception as e:
            logger.error(f"Error editing message: {e}")
            # Fallback: try editing with escaped text
            try:
                fallback_text = TelegramFormatter.escape_markdown_v2(text)
                if callback_query.message:
                    await callback_query.message.edit_text(
                        fallback_text,
                        parse_mode="MarkdownV2",
                        reply_markup=reply_markup,
                        **kwargs
                    )
                    return True
                return False
            except Exception as fallback_error:
                logger.error(f"Fallback message editing also failed: {fallback_error}")
                return False

    @staticmethod
    async def answer_callback(
        callback_query: CallbackQuery,
        text: Optional[str] = None,
        show_alert: bool = False,
        **kwargs
    ) -> bool:
        """
        Answer a callback query with automatic text escaping if provided

        Args:
            callback_query: CallbackQuery object
            text: Optional text to show (will be escaped for safety)
            show_alert: Whether to show as alert
            **kwargs: Additional arguments

        Returns:
            True if successful, False otherwise
        """
        try:
            # Escape text if provided (callback answers don't use MarkdownV2 but may need escaping)
            if text:
                # For callback answers, we just need basic escaping, not full MarkdownV2
                escaped_text = text  # Callback answers don't support formatting
            else:
                escaped_text = None

            await callback_query.answer(
                text=escaped_text,
                show_alert=show_alert,
                **kwargs
            )
            return True

        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
            return False
