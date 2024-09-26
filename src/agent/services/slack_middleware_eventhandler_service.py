"""
This module provides middleware event handler services for handling Slack events.

The SlackMiddlewareEventHandlerService class processes specific Slack events, such as app mentions,
and responds within the same thread using the `say` function.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Any, Optional

from langgraph.graph.state import CompiledStateGraph
from psycopg_pool import AsyncConnectionPool
from slack_bolt.async_app import AsyncBoltContext, AsyncSay

from config import Settings

from ..utils.logger import AppLogger
from .slack_graph_eventhandler import SlackGraphEventHandler


class SlackMiddlewareEventHandlerService:
    """Handles event-based interactions for Slack.

    This service is designed to manage event handlers for specific Slack events,
    particularly app mentions. It processes the event data and responds appropriately
    within the context of the mentioned thread.
    """

    @staticmethod
    async def app_mention(body: dict[str, Any], say: AsyncSay, context: AsyncBoltContext):
        """
        Event handler for app mentions in Slack.

        This method processes app mention events in Slack, retrieves the appropriate thread,
        and sends a response within the same thread.

        Args:
            body (dict[str, Any]): Slack event body. This contains the event data, including the
                                message, thread information, and user details.
            say (AsyncSay): A function to send a message back to the Slack user. The message can
                        include plain text or rich content blocks.
            context (AsyncBoltContext): Slack context object.
        """

        try:
            # Retrieve thread identifier
            event = body["event"]
            thread_ts = event.get("thread_ts", event.get("ts"))

            AppLogger.info(
                f"Received app mention event from user: {event.get('user')} in thread: {thread_ts}"
            )

            # Retrieve settings and graphs from the context
            settings: Optional[Settings] = context.get("settings")  # type: ignore
            graphs: Optional[dict[str, CompiledStateGraph]] = context.get("graphs")  # type: ignore
            db_pool: Optional[AsyncConnectionPool] = context.get("db_pool")  # type: ignore

            if settings is None:
                AppLogger.error("Settings not found in context")
                await say(text="Configuration error: settings not available.", thread_ts=thread_ts)
                return

            if graphs is None:
                AppLogger.error("Graphs not found in context")
                await say(text="Configuration error: graphs not available.", thread_ts=thread_ts)
                return

            if db_pool is None:
                AppLogger.error("DB connection pool not found in context")
                await say(text="Configuration error: store not available.", thread_ts=thread_ts)
                return

            # Handle event using the service to handel events instance
            await SlackGraphEventHandler.handle_event(
                db_pool=db_pool,
                settings=settings,
                graphs=graphs,
                body=body,
                thread_ts=thread_ts,
                say=say,
            )
        except KeyError as e:
            # Log missing keys in event body
            AppLogger.error(f"Missing key in event body: {str(e)}")
            await say(text="An error occurred while processing your request.")
        except (ValueError, TypeError, RuntimeError) as e:
            # Log and handle specific unexpected errors
            AppLogger.exception(f"Error in app_mention handler: {str(e)}")
            await say(text="An unexpected error occurred.")
