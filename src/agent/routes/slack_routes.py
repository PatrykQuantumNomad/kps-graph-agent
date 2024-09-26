"""
This module provides routes that handle Slack events and interactions.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

import logging
from typing import Any, Callable

from fastapi import APIRouter, FastAPI, HTTPException, Request
from slack_bolt.adapter.fastapi.async_handler import AsyncSlackRequestHandler
from slack_bolt.async_app import AsyncApp


class SlackRoutes:
    """Encapsulates routes for Slack interactions and events.

    Attributes:
        state (dict): FastAPI app state.
        settings (Settings): FastAPI app settings.
        slack_app (AsyncApp): The Slack app instance.
        app_handler (AsyncSlackRequestHandler): Slack request handler.
        router (APIRouter): The FastAPI router for these routes.
    """

    REQUIRED_STATE_ATTRS: list[str] = ["db_pool", "graphs", "checkpointer"]
    EVENTS_ENDPOINT: str = "/slack/events"
    INTERACTIONS_ENDPOINT: str = "/slack/interactions"

    def __init__(self, app: FastAPI, logger: logging.Logger):
        """Initializes a new SlackRoutes instance.

        Args:
            app (FastAPI): The main FastAPI app instance.
            logger (logging.Logger): Logger instance for logging errors.

        Raises:
            ValueError: If app settings are missing or Slack credentials are not set.
        """
        self.logger = logger
        self._validate_app_settings(app)
        self.state = app.state
        self.settings = app.state.settings

        self._validate_slack_credentials()

        self.slack_app = AsyncApp(
            token=self.settings.slack_bot_token,
            signing_secret=self.settings.slack_signing_secret,
            logger=logger,
        )

        self.app_handler = AsyncSlackRequestHandler(self.slack_app)

        self.router = APIRouter()
        self._configure_routes()

    def _validate_app_settings(self, app: FastAPI) -> None:
        """Validates that the app has the necessary settings.

        Args:
            app (FastAPI): The FastAPI app instance.

        Raises:
            ValueError: If the app settings are missing.
        """
        if not hasattr(app, "state") or not hasattr(app.state, "settings"):
            self.logger.error("App settings are missing")
            raise ValueError("The app settings are not set.")

    def _validate_slack_credentials(self) -> None:
        """Validates that Slack credentials are present in settings.

        Raises:
            ValueError: If Slack bot token or signing secret is missing.
        """
        if not self.settings.slack_bot_token or not self.settings.slack_signing_secret:
            self.logger.error("Slack bot token and signing secret are required.")
            raise ValueError("Slack bot token and signing secret must be set.")

    def _configure_routes(self) -> None:
        """Configures the Slack routes and attaches them to the router."""
        self.logger.info("Configuring Slack routes...")

        self.router.post(self.EVENTS_ENDPOINT)(self._create_endpoint_handler("events"))
        self.router.post(self.INTERACTIONS_ENDPOINT)(self._create_endpoint_handler("interactions"))

    def _create_endpoint_handler(self, endpoint_type: str) -> Callable[[Request], Any]:
        """
        Creates an endpoint handler for a given Slack endpoint type.

        Args:
            endpoint_type (str): The type of Slack endpoint (e.g., 'events', 'interactions').

        Returns:
            Callable[[Request], Any]: The endpoint handler function.
        """

        async def handler(req: Request) -> Any:
            """
            Endpoint handler for Slack interactions and events.

            Args:
                req (Request): The incoming request from FastAPI.

            Returns:
                Any: The result from the Slack request handler.

            Raises:
                HTTPException: If required state attributes are missing.
            """
            context = self._prepare_context()

            return await self.app_handler.handle(req, context)

        handler.__name__ = f"endpoint_{endpoint_type}"
        handler.__doc__ = f"""
        Endpoint for Slack {endpoint_type}.

        Args:
            req (Request): The incoming request from FastAPI.

        Returns:
            Any: The result from the Slack request handler.
        """
        return handler

    def _prepare_context(self) -> dict[str, Any]:
        """
        Prepares the context dictionary for the Slack handler by validating and
        extracting required state attributes.

        Returns:
            dict[str, Any]: The context dictionary containing settings
                and required state attributes.

        Raises:
            HTTPException: If required state attributes are missing.
        """
        missing_attrs = [
            attr for attr in self.REQUIRED_STATE_ATTRS if not hasattr(self.state, attr)
        ]

        if missing_attrs:
            error_msg = f"Missing attributes in app state: {', '.join(missing_attrs)}"
            self.logger.error(error_msg)
            raise HTTPException(status_code=500, detail=error_msg)

        context = {
            "settings": self.settings,
            "db_pool": self.state.db_pool,
            "graphs": self.state.graphs,
            "checkpointer": self.state.checkpointer,
        }
        return context

    def get_router(self) -> APIRouter:
        """
        Retrieves the router configured with the Slack routes.

        Returns:
            APIRouter: The router configured with Slack routes.
        """
        return self.router

    def get_slack_app(self) -> AsyncApp:
        """
        Retrieves the Slack app instance.

        Returns:
            AsyncApp: The Slack app instance.
        """
        return self.slack_app
