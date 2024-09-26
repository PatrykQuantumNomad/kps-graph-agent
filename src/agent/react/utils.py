"""
This module provides utility functions for interacting with language models and processing messages
within the system. It includes functions to extract text content from messages and to initialize
chat models from a given provider.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Any, cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from ..utils.logger import AppLogger


def get_message_text(msg: BaseMessage) -> str:
    """Extracts and concatenates the text content from a `BaseMessage` object.

    This method handles different types of content that may be present in a `BaseMessage`.
    If the content is a string, it returns it directly.
    If the content is a list, it processes each element:
        - If the element is a string, it appends it to the result.
        - If the element is a dictionary with a 'text' key, it appends the value of
          'text' to the result.

    Args:
        msg (BaseMessage): The message object containing the content.

    Returns:
        str: The concatenated text content of the message.
    """
    content = msg.content  # type: ignore
    if isinstance(content, str):
        return content
    else:
        texts: list[str] = []
        for c in content:  # type: ignore
            if isinstance(c, str):
                texts.append(c)
            else:
                c_dist = cast(dict[str, Any], c)
                text_value = c_dist.get("text", "")
                if isinstance(text_value, str):
                    texts.append(text_value)
                else:
                    # Handle non-string text_value
                    pass
        return "".join(texts).strip()


def load_chat_model(fully_specified_name: str, api_key: str) -> BaseChatModel:
    """Loads a chat model from a fully specified name.

    This function initializes a chat model based on a provider and model name
    in the format `provider/model`. The model API key is also provided as an argument
    to authenticate with the language model provider.

    Args:
        fully_specified_name (str): String in the format 'provider/model'.
        api_key (str): The API key for the language model.

    Returns:
        BaseChatModel: The initialized chat model instance.
    """
    provider, model = fully_specified_name.split("/", maxsplit=1)
    AppLogger.info("Fetching chat model from provider: " + provider + " and model: " + model)
    return init_chat_model(model, model_provider=provider, temperature=0, api_key=api_key)
