"""
This module provides middleware configuration for the Slack application.

The middleware is responsible for setting up request logging, error handling, event
handlers, and interactions for Slack. This configuration helps streamline communication
between Slack and the FastAPI application.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

import logging

from slack_bolt.async_app import AsyncApp

from .slack_middleware_common_service import MiddlewareCommonService
from .slack_middleware_eventhandler_service import SlackMiddlewareEventHandlerService
from .slack_middleware_interactions_service import SlackMiddlewareInteractionsService


class SlackMiddleware:
    """Encapsulates middleware configuration for Slack interactions and events.

    Attributes:
        slack_app (AsyncApp): The Slack app instance responsible for handling
                            Slack requests, events, and interactions.

    Methods:
        __init__(slack_app: AsyncApp): Initializes the middleware configuration for the Slack app.
        _configure_middleware(): Configures middleware services like request logging.
        _configure_global_error_handler(): Configures a global error handler for Slack app errors.
        _configure_event_handlers(): Configures Slack event handlers (e.g., app mentions).
        _configure_interactions(): Configures button click interactions for the Slack app.
    """

    def __init__(self, slack_app: AsyncApp, logger: logging.Logger):
        """
        Initializes a new instance of SlackMiddleware and sets up middleware,
        error handlers, event handlers, and interactions for Slack.

        Args:
            slack_app (AsyncApp): The Slack app instance from `SlackRoutes`, responsible
                                for managing interactions with Slack.
            logger (logging.Logger): Logger instance for logging errors.
        """
        self.logger = logger
        self.slack_app = slack_app
        self._configure_middleware()
        self._configure_global_error_handler()
        self._configure_event_handlers()
        self._configure_interactions()

    def _configure_middleware(self):
        """
        Configures middleware services for the Slack app.

        This middleware logs incoming requests to help with debugging and
        monitoring of Slack requests.
        """
        self.slack_app.middleware(MiddlewareCommonService.log_request_middleware)  # type: ignore
        self.logger.info("Slack middleware configured")

    def _configure_global_error_handler(self):
        """
        Configures the global error handler for the Slack app.

        The error handler catches exceptions raised during event or interaction
        processing and ensures that they are logged and handled gracefully.
        """
        self.slack_app.error(MiddlewareCommonService.global_error_handler)
        self.logger.info("Global error handler configured for Slack.")

    def _configure_event_handlers(self):
        """
        Configures event handlers for Slack events.

        This handler listens for specific events like 'app_mention' and executes
        appropriate actions. Additional event handlers can be configured similarly.
        """
        self.slack_app.event("app_mention")(SlackMiddlewareEventHandlerService.app_mention)
        self.logger.info("Slack event handlers configured for 'app_mention'")

    def _configure_interactions(self):
        """
        Configures Slack interactions, such as button clicks.

        This handler processes interactions for specific actions like button
        clicks (e.g., "good" or "bad").
        The action IDs are used to map user interactions to specific callback functions.
        """
        self.slack_app.action("good")(SlackMiddlewareInteractionsService.action_good_button_click)
        self.slack_app.action("bad")(SlackMiddlewareInteractionsService.action_bad_button_click)
        self.logger.info(
            "Slack interaction handlers configured for 'good' and 'bad' button clicks."
        )
