"""
Telegram text formatting utilities for safe Markdown V2 parsing and link handling
"""

import re
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)


class TelegramFormatter:
    """
    Utility class for formatting text safely for Telegram Markdown V2 parsing

    Simplified approach that focuses on reliability over complex features.
    """

    # Simplified regex patterns - more maintainable
    URL_IN_BRACKETS_PATTERN = re.compile(r'<(https?://[^>]+)>')
    URL_PATTERN = re.compile(r'https?://[^\s\[\](){}]+')
    MARKDOWN_LINK_PATTERN = re.compile(r'\[([^\]]*)\]\(([^)]*)\)')

    # Characters that need to be escaped in Telegram Markdown V2
    # Simplified list focusing on the most problematic characters
    ESCAPE_CHARS = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    
    @classmethod
    def sanitize_for_telegram(cls, text: str) -> str:
        """
        Sanitize text for safe Telegram Markdown V2 parsing

        Simplified approach that focuses on reliability and maintainability.
        Handles URL conversion, special character escaping, and preserves existing markdown links.

        Args:
            text: Raw text that may contain Markdown V2 formatting and URLs

        Returns:
            Sanitized text safe for Telegram Markdown V2 parsing

        Examples:
            >>> TelegramFormatter.sanitize_for_telegram("Check this: https://example.com")
            'Check this: [example.com](https://example.com)'

            >>> TelegramFormatter.sanitize_for_telegram("Visit <https://google.com> for search")
            'Visit [google.com](https://google.com) for search'

            >>> TelegramFormatter.sanitize_for_telegram("Already formatted [Google](https://google.com) link")
            'Already formatted [Google](https://google.com) link'

            >>> TelegramFormatter.sanitize_for_telegram("Special chars: _bold_ *italic*")
            'Special chars: \\_bold\\_ \\*italic\\*'
        """
        if not text:
            return text

        try:
            # Step 1: Protect existing markdown links from modification
            protected_text, links = cls._protect_markdown_links(text)

            # Step 2: Convert URLs to markdown links
            protected_text = cls._convert_urls_to_links(protected_text)

            # Step 3: Restore protected links before escaping
            protected_text = cls._restore_markdown_links(protected_text, links)

            # Step 4: Escape special characters (but preserve markdown links)
            final_text = cls._escape_special_chars_preserve_links(protected_text)

            return final_text

        except Exception as e:
            logger.error(f"Error sanitizing text for Telegram: {e}")
            # Fallback: escape all special characters and return plain text
            return cls._escape_all_chars(text)
    
    @classmethod
    def _escape_markdown_v2_chars_safely(cls, text: str) -> str:
        """
        Escape special characters for Telegram Markdown V2, but preserve valid formatting

        Args:
            text: Text that may contain special Markdown V2 characters

        Returns:
            Text with special characters escaped outside of valid formatting
        """
        # For now, implement a simple approach - escape characters that are not part of valid formatting
        # This is a simplified version - in production you might want more sophisticated parsing

        # Protect existing Markdown links [text](url) from escaping
        link_pattern = r'\[([^\]]*)\]\(([^)]*)\)'
        links = []

        def protect_link(match):
            links.append(match.group(0))
            return f"PROTECTEDLINK{len(links)-1}PROTECTEDLINK"

        text = re.sub(link_pattern, protect_link, text)

        # Escape special characters
        for char in cls.ESCAPE_CHARS:
            text = text.replace(char, f'\\{char}')

        # Restore protected links
        for i, link in enumerate(links):
            text = text.replace(f"PROTECTEDLINK{i}PROTECTEDLINK", link)

        return text

    @classmethod
    def _escape_all_markdown_chars(cls, text: str) -> str:
        """
        Escape all special Markdown V2 characters (fallback method)

        Args:
            text: Text that may contain special Markdown V2 characters

        Returns:
            Text with all special characters escaped
        """
        # Escape each special character with a backslash
        for char in cls.ESCAPE_CHARS:
            text = text.replace(char, f'\\{char}')

        return text

    @classmethod
    def _convert_bracketed_urls_to_markdown_links(cls, text: str) -> str:
        """
        Convert URLs in angle brackets <https://...> to Telegram Markdown V2 links

        Args:
            text: Text containing URLs in angle brackets

        Returns:
            Text with bracketed URLs converted to Markdown V2 links
        """
        def replace_bracketed_url(match):
            url = match.group(1)
            # Create a shortened display text for long URLs
            display_text = cls._create_display_text_for_url(url)
            return f'[{display_text}]({url})'

        return re.sub(cls.URL_IN_BRACKETS_PATTERN, replace_bracketed_url, text)
    
    @classmethod
    def _convert_standalone_urls_to_markdown_links(cls, text: str) -> str:
        """
        Convert standalone URLs to Telegram Markdown V2 links

        Args:
            text: Text that may contain standalone URLs

        Returns:
            Text with standalone URLs converted to Markdown V2 links
        """
        def replace_standalone_url(match):
            url = match.group(0)
            # Skip if URL is already inside a Markdown link
            if cls._is_url_in_markdown_link(text, match.start(), match.end()):
                return url

            display_text = cls._create_display_text_for_url(url)
            return f'[{display_text}]({url})'

        return re.sub(cls.URL_PATTERN, replace_standalone_url, text)

    @classmethod
    def _is_url_in_markdown_link(cls, text: str, start: int, end: int) -> bool:
        """
        Check if a URL is already inside a Markdown link [text](url)

        Args:
            text: Full text
            start: Start position of URL
            end: End position of URL

        Returns:
            True if URL is inside a Markdown link
        """
        # Look for opening bracket before the URL and closing parenthesis after
        before = text[:start]
        after = text[end:]

        # Check if we're inside parentheses that follow a closing bracket
        # Pattern: [text](url_here)
        bracket_match = re.search(r'\]\s*\(\s*$', before)
        paren_match = re.search(r'^\s*\)', after)

        return bracket_match is not None and paren_match is not None
    
    @classmethod
    def _create_display_text_for_url(cls, url: str) -> str:
        """
        Create a user-friendly display text for a URL
        
        Args:
            url: The full URL
            
        Returns:
            Shortened display text
        """
        # Remove protocol
        display = re.sub(r'^https?://', '', url)
        
        # Remove www.
        display = re.sub(r'^www\.', '', display)
        
        # Truncate if too long
        if len(display) > 50:
            display = display[:47] + "..."
        
        return display
    
    @classmethod
    def escape_markdown_v2(cls, text: str) -> str:
        """
        Escape any text to be safe for Telegram Markdown V2 parsing.
        This is a utility function for escaping plain text that should not contain any formatting.

        Args:
            text: Plain text that needs to be escaped for Markdown V2

        Returns:
            Text with all special Markdown V2 characters escaped
        """
        if not text:
            return text

        # Escape all special characters for Markdown V2
        for char in cls.ESCAPE_CHARS:
            text = text.replace(char, f'\\{char}')

        return text

    @classmethod
    def prepare_for_telegram(cls, text: str, escape_variables: bool = True) -> str:
        """
        Prepare any text for safe Telegram MarkdownV2 sending.
        This is the main function that should be used for all user-facing messages.

        Args:
            text: Text that may contain formatting and variables
            escape_variables: Whether to escape variables inserted into the text

        Returns:
            Text ready for Telegram MarkdownV2 parsing
        """
        if not text:
            return text

        try:
            # If escape_variables is True, this means the text contains variables
            # that need to be escaped (like timezone names, URLs, etc.)
            if escape_variables:
                # For messages with variables, we need to be more careful
                # The base message should already have proper escaping for static content
                # We just need to handle the sanitization for dynamic content
                return cls.sanitize_for_telegram(text)
            else:
                # For static messages that are already properly escaped
                return text

        except Exception as e:
            logger.error(f"Error preparing text for Telegram: {e}")
            # Fallback: escape everything
            return cls.escape_markdown_v2(text)

    @classmethod
    def format_event_response(cls, llm_response: str) -> str:
        """
        Format LLM response containing event information for safe Telegram display

        Args:
            llm_response: Raw LLM response

        Returns:
            Formatted response safe for Telegram Markdown V2 parsing
        """
        return cls.sanitize_for_telegram(llm_response)

    # Simplified helper methods for the new sanitization approach

    @classmethod
    def _protect_markdown_links(cls, text: str) -> Tuple[str, List[str]]:
        """
        Protect existing markdown links from modification

        Returns:
            Tuple of (protected_text, list_of_original_links)
        """
        links = []

        def replace_link(match):
            links.append(match.group(0))
            return f"__PROTECTED_LINK_{len(links)-1}__"

        protected_text = cls.MARKDOWN_LINK_PATTERN.sub(replace_link, text)
        return protected_text, links

    @classmethod
    def _convert_urls_to_links(cls, text: str) -> str:
        """Convert URLs to markdown links"""
        # Convert <url> format first
        def replace_bracketed_url(match):
            url = match.group(1)
            display = url.replace('https://', '').replace('http://', '')
            if len(display) > 30:
                display = display[:27] + '...'
            return f'[{display}]({url})'

        text = cls.URL_IN_BRACKETS_PATTERN.sub(replace_bracketed_url, text)

        # Convert standalone URLs (simple approach)
        def replace_standalone_url(match):
            url = match.group(0)
            # Create shortened display text
            display = url.replace('https://', '').replace('http://', '')
            if len(display) > 30:
                display = display[:27] + '...'
            return f'[{display}]({url})'

        text = cls.URL_PATTERN.sub(replace_standalone_url, text)
        return text

    @classmethod
    def _escape_special_chars(cls, text: str) -> str:
        """Escape special characters for Telegram Markdown V2"""
        for char in cls.ESCAPE_CHARS:
            text = text.replace(char, f'\\{char}')
        return text

    @classmethod
    def _escape_special_chars_preserve_links(cls, text: str) -> str:
        """Escape special characters but preserve markdown links"""
        # Split text into parts: text outside links and links themselves
        parts = []
        last_end = 0

        for match in cls.MARKDOWN_LINK_PATTERN.finditer(text):
            # Add text before the link (escaped)
            before_link = text[last_end:match.start()]
            if before_link:
                escaped_before = cls._escape_special_chars(before_link)
                parts.append(escaped_before)

            # Add the link itself (unescaped)
            parts.append(match.group(0))
            last_end = match.end()

        # Add remaining text after last link (escaped)
        remaining = text[last_end:]
        if remaining:
            escaped_remaining = cls._escape_special_chars(remaining)
            parts.append(escaped_remaining)

        return ''.join(parts)

    @classmethod
    def _restore_markdown_links(cls, text: str, links: List[str]) -> str:
        """Restore protected markdown links"""
        for i, link in enumerate(links):
            text = text.replace(f"__PROTECTED_LINK_{i}__", link)
        return text

    @classmethod
    def _escape_all_chars(cls, text: str) -> str:
        """Fallback: escape all special characters"""
        for char in cls.ESCAPE_CHARS:
            text = text.replace(char, f'\\{char}')
        return text
