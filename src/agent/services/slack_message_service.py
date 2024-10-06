"""
Module responsible processing slack messages.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2023 Translucent Computing Inc.
"""

import re
from typing import Sequence

from slack_sdk.models.blocks import Block, MarkdownTextObject, SectionBlock


class SlackMessageService:
    """
    Service class responsible for processing Slack messages and generating Slack blocks.
    """

    @staticmethod
    def split_text_into_blocks(text: str, max_chars: int) -> list[str]:
        """
        Splits the provided text into chunks, ensuring each chunk does not exceed max_chars length.

        Args:
            text (str): The string to split.
            max_chars (int): The maximum number of characters allowed in each chunk.

        Returns:
            list[str]: A list of text chunks, each with a length of max_chars or less.
        """
        return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]

    @staticmethod
    def convert_bold_to_slack_bold(text: str) -> str:
        """
        Converts double asterisks (**) used for bold in markdown to a
        single asterisk (*) used in Slack markdown.

        Args:
            text (str): The text with markdown formatting.

        Returns:
            str: The text with double asterisks replaced by single asterisks.
        """
        return re.sub(r"\*\*([^\*]+)\*\*", r"*\1*", text)

    @staticmethod
    def slack_message_blocks(response_text: str) -> Sequence[Block]:
        """
        Creates Slack message blocks from the provided response text.

        Args:
            response_text (str): The text to be split and converted into Slack blocks.

        Returns:
            Sequence[Block]: A sequence of Slack blocks.
        """
        blocks: Sequence[Block] = [
            SectionBlock(
                block_id="response_block_title", text=MarkdownTextObject(text="*Search Results*:")
            )
        ]

        # Split response_text into manageable chunks of up to 2900 characters
        response_blocks = SlackMessageService.split_text_into_blocks(response_text, 2900)

        # Convert each chunk into a Slack section block with markdown formatting
        for index, text_chunk in enumerate(response_blocks):
            formatted_text = SlackMessageService.convert_bold_to_slack_bold(text_chunk)
            blocks.append(
                SectionBlock(
                    block_id=f"response_block_{index}", text=MarkdownTextObject(text=formatted_text)
                )
            )

        return blocks
