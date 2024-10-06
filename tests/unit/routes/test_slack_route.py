"""
Unit tests for the `slack_routes.py` module of the `src.agent` package.

This module tests the `SlackRoutes` class, ensuring that it correctly
manages Slack events and interactions, including initializing the Slack app,
setting up routes, and preparing the request context.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from slack_bolt.adapter.fastapi.async_handler import AsyncSlackRequestHandler
from slack_bolt.async_app import AsyncApp

from config import Settings
from src.agent.routes.slack_routes import SlackRoutes


@pytest.fixture(name="mock_settings")
def fixture_mock_settings() -> Settings:
    """
    Fixture to create a mock Settings instance with necessary configuration.

    Returns:
        Settings: The mocked Settings instance.
    """
    return Settings(
        slack_bot_token="test_bot_token",
        slack_signing_secret="test_signing_secret",
        db_host="localhost",
        db_port=5432,
        db_name="test_db",
        db_username="test_user",
        db_password="test_password",
    )


@pytest.fixture(name="mock_logger")
def fixture_mock_logger() -> MagicMock:
    """
    Fixture to create a mock logger instance.

    Returns:
        MagicMock: The mocked logger instance.
    """
    return MagicMock()


@pytest.fixture(name="app")
def fixture_app(mock_settings: Settings) -> FastAPI:
    """
    Fixture to create a FastAPI app instance with mock settings.

    Args:
        mock_settings (Settings): The mocked Settings instance.

    Returns:
        FastAPI: The FastAPI app instance.
    """
    app = FastAPI()
    app.state.settings = mock_settings
    app.state.db_pool = AsyncMock()
    app.state.graphs = AsyncMock()
    app.state.checkpointer = AsyncMock()
    return app


@pytest.fixture(name="slack_routes")
def fixture_slack_routes(app: FastAPI, mock_logger: MagicMock) -> SlackRoutes:
    """
    Fixture to create an instance of SlackRoutes.

    Args:
        app (FastAPI): The FastAPI app instance.
        mock_logger (MagicMock): The mocked logger instance.

    Returns:
        SlackRoutes: The instance of SlackRoutes.
    """
    return SlackRoutes(app=app, logger=mock_logger)


def test_slack_routes_initialization(app: FastAPI, mock_logger: MagicMock):
    """
    Test that SlackRoutes initializes correctly with valid app settings.

    Args:
        app (FastAPI): The FastAPI app instance.
        mock_logger (MagicMock): The mocked logger instance.
    """
    slack_routes = SlackRoutes(app=app, logger=mock_logger)
    assert isinstance(slack_routes.slack_app, AsyncApp)
    assert isinstance(slack_routes.app_handler, AsyncSlackRequestHandler)
    assert isinstance(slack_routes.router, APIRouter)


def test_slack_routes_missing_settings(mock_logger: MagicMock):
    """
    Test that SlackRoutes raises a ValueError if app settings are missing.

    Args:
        mock_logger (MagicMock): The mocked logger instance.
    """
    app = FastAPI()  # No settings added to app state
    with pytest.raises(ValueError, match="The app settings are not set."):
        SlackRoutes(app=app, logger=mock_logger)


def test_slack_routes_missing_slack_credentials(app: FastAPI, mock_logger: MagicMock):
    """
    Test that SlackRoutes raises a ValueError if Slack credentials are missing.

    Args:
        app (FastAPI): The FastAPI app instance.
        mock_logger (MagicMock): The mocked logger instance.
    """
    app.state.settings = app.state.settings.copy(
        update={"slack_bot_token": None}
    )  # Missing Slack bot token
    with pytest.raises(ValueError, match="Slack bot token and signing secret must be set."):
        SlackRoutes(app=app, logger=mock_logger)


@pytest.mark.asyncio
async def test_slack_routes_prepare_context(slack_routes: SlackRoutes):
    """
    Test that the context is prepared correctly with required attributes.

    Args:
        slack_routes (SlackRoutes): The SlackRoutes instance.
    """
    context = slack_routes._prepare_context()
    assert context["settings"] == slack_routes.settings
    assert context["db_pool"] == slack_routes.state.db_pool
    assert context["graphs"] == slack_routes.state.graphs
    assert context["checkpointer"] == slack_routes.state.checkpointer


@pytest.mark.asyncio
async def test_slack_routes_missing_required_state(
    slack_routes: SlackRoutes, mock_logger: MagicMock
):
    """
    Test that SlackRoutes raises an HTTPException if required state attributes are missing.

    Args:
        slack_routes (SlackRoutes): The SlackRoutes instance.
        mock_logger (MagicMock): The mocked logger instance.
    """
    del slack_routes.state.db_pool  # Remove db_pool from state
    with pytest.raises(HTTPException, match="Missing attributes in app state: db_pool"):
        slack_routes._prepare_context()


def test_slack_routes_endpoints_registered(slack_routes: SlackRoutes):
    """
    Test that SlackRoutes registers the correct endpoints.

    Args:
        slack_routes (SlackRoutes): The SlackRoutes instance.
    """
    router = slack_routes.get_router()
    assert any(route.path == SlackRoutes.EVENTS_ENDPOINT for route in router.routes)
    assert any(route.path == SlackRoutes.INTERACTIONS_ENDPOINT for route in router.routes)


def test_slack_routes_events_handler(slack_routes: SlackRoutes):
    """
    Test that the events endpoint handler is created correctly.

    Args:
        slack_routes (SlackRoutes): The SlackRoutes instance.
    """
    handler = slack_routes._create_endpoint_handler("events")
    assert callable(handler)
    assert handler.__name__ == "endpoint_events"
    assert "Endpoint for Slack events" in handler.__doc__
