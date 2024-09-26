"""
This module provides common middleware functions for Slack integration.

The MiddlewareCommonService handles request logging and global error handling
for Slack interactions. It ensures that every incoming Slack request is logged
for debugging, and any errors are appropriately handled and responded to.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

import json
from typing import Any, Awaitable, Callable

from slack_bolt.async_app import AsyncSay

from ..utils.logger import AppLogger


class MiddlewareCommonService:
    """Provides common middleware functionalities for Slack integration.

    This service offers middleware utilities including request logging and global error handling
    within a Slack application. It ensures that every incoming Slack request is logged for debugging
    and error analysis, and provides a unified approach to handling exceptions.
    """

    @staticmethod
    async def log_request_middleware(body: dict[str, Any], next_: Callable[[], Awaitable[None]]):
        """
        Middleware to log Slack requests.

        Logs the incoming Slack request body for debugging purposes. In production,
        this logging can be adjusted based on the logging level.

        Args:
            body (dict[str, Any]): Slack request body containing event or interaction details.
            next_ (Callable[[], Awaitable[None]]): Next middleware or handler to call.
        """
        AppLogger.debug(f"Incoming Slack request: {json.dumps(body)}")
        return await next_()

    @staticmethod
    async def global_error_handler(error: Exception, body: dict[str, Any], say: AsyncSay):
        """
        Global error handler for Slack events.

        Logs the exception, constructs a meaningful error message, and sends a response
        back to the user in the same thread on Slack.

        Args:
            error (Exception): The raised exception that needs to be handled.
            body (dict[str, Any]): The Slack event request body containing event details.
            say (AsyncSay): A function to send a response back to the Slack user.

        The function logs the error and sends a message back to the user in the same thread,
        providing feedback on what went wrong. Error messages can be customized based on
        the exception type or additional attributes like 'description' and 'status_code'.
        """
        # Log the full error including the traceback
        AppLogger.exception(f"Error occurred: {error}")

        # Retrieve event data and the thread ID
        event = body["event"]
        thread_ts = event.get("thread_ts", event.get("ts"))

        # Handle common exception types
        if isinstance(error, ValueError):
            error_message = "An invalid value was provided."
        elif hasattr(error, "description"):
            error_message = f"Something went wrong. Description: {getattr(error, 'description', 'No description available')}"
        else:
            error_type = type(error).__name__
            error_summary = str(error)
            error_message = (
                f"Something went wrong. Error type: {error_type}. Error details: {error_summary}."
            )

        # Response to a specific thread with the error message
        await say(text=error_message, thread_ts=thread_ts)
