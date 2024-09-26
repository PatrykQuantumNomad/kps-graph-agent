"""
This module provides middleware interactions service.


Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from slack_bolt.async_app import AsyncAck, AsyncRespond

from .slack_graph_eventhandler import SlackGraphEventHandler


class SlackMiddlewareInteractionsService:
    """Handles middleware interactions for Slack.

    This service is responsible for managing action handlers for button clicks
    in Slack, specifically for "good" and "bad" actions. It acknowledges
    these actions and triggers appropriate responses based on the user's choice.
    """

    @staticmethod
    async def action_good_button_click(ack: AsyncAck, respond: AsyncRespond):
        """
        Action handler for the "good" button click in Slack.

        Args:
            ack (AsyncAck): Slack ack function to acknowledge actions.
            respond (AsyncRespond): Slack respond function to send responses.
            context (AsyncBoltContext): Slack context object.
        """

        # Return immediate response to make Slack happy
        await ack("Thanks!")

        # Create return block
        blocks = await SlackGraphEventHandler.handle_good_interaction()

        # Respond with the block
        await respond(blocks=blocks)

    @staticmethod
    async def action_bad_button_click(ack: AsyncAck, respond: AsyncRespond):
        """
        Action handler for the "bad" button click in Slack.

        Args:
            ack (AsyncAck): Slack ack function to acknowledge actions.
            respond (AsyncRespond): Slack respond function to send responses.
            context (AsyncBoltContext): Slack context object.
        """

        # Return immediate response to make Slack happy
        await ack("Thanks!")

        # Create return block
        blocks = await SlackGraphEventHandler.handle_bad_interaction()

        # Respond with the block
        await respond(blocks=blocks)
