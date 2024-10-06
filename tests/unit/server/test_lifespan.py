"""
Unit tests for the `lifespan.py` module of the `src.agent` package.

This module tests the `LifespanManager` class, ensuring that it correctly
manages the lifespan of the FastAPI application, including initializing and
cleaning up essential resources such as the database connection pool,
checkpointing, and graph building.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from config import Settings
from src.agent.lifespan import LifespanManager


@pytest.fixture(name="mock_settings")
def fixture_mock_settings() -> Settings:
    """
    Fixture to create a mock Settings instance with necessary configuration.

    Returns:
        Settings: The mocked Settings instance.
    """
    return Settings(
        db_host="localhost",
        db_port=5432,
        db_name="test_db",
        db_username="test_user",
        db_password="test_password",
        # Override any other settings if needed
    )


@pytest.fixture(name="mock_logger")
def fixture_mock_logger() -> MagicMock:
    """
    Fixture to create a mock logger instance.

    Returns:
        MagicMock: The mocked logger instance.
    """
    return MagicMock()


@pytest.fixture(name="lifespan_manager")
def fixture_lifespan_manager(mock_settings: Settings, mock_logger: MagicMock) -> LifespanManager:
    """
    Fixture to create an instance of LifespanManager.

    Args:
        mock_settings (Settings): The mocked Settings instance.
        mock_logger (MagicMock): The mocked logger instance.

    Returns:
        LifespanManager: The instance of LifespanManager.
    """
    return LifespanManager(settings=mock_settings, logger=mock_logger)


@pytest.mark.asyncio
async def test_lifespan_startup_initializes_resources(
    lifespan_manager: LifespanManager, mock_settings: Settings
):
    """
    Test that the lifespan startup initializes essential resources, such as the
    database connection pool, checkpointer, and graphs.

    Args:
        lifespan_manager (LifespanManager): The instance of LifespanManager used for testing.
        mock_settings (Settings): The mocked Settings instance.
    """
    app = FastAPI()
    app.state.settings = mock_settings

    mock_pool = AsyncMock(spec=AsyncConnectionPool)
    mock_checkpointer = AsyncMock()
    mock_graphs = AsyncMock()

    # Configure the mock pool's __aenter__ method to return the mock pool itself
    mock_pool.__aenter__.return_value = mock_pool

    with (
        patch("src.agent.lifespan.AsyncConnectionPool", return_value=mock_pool),
        patch(
            "src.agent.lifespan.GraphDBService.create_checkpointer", return_value=mock_checkpointer
        ),
        patch("src.agent.lifespan.ReActAgentService.setup_tools", new_callable=AsyncMock),
        patch("src.agent.lifespan.ReActAgentService.graphs", return_value=mock_graphs),
    ):
        async with lifespan_manager.lifespan(app):
            # Verify that the database connection pool is initialized
            assert hasattr(app.state, "db_pool")
            assert app.state.db_pool == mock_pool

            # Verify that the checkpointer is initialized
            assert hasattr(app.state, "checkpointer")
            assert app.state.checkpointer == mock_checkpointer

            # Verify that the graphs are initialized
            assert hasattr(app.state, "graphs")
            assert app.state.graphs == mock_graphs


@pytest.mark.asyncio
async def test_lifespan_cleanup_logs_shutdown(
    lifespan_manager: LifespanManager, mock_settings: Settings, mock_logger: MagicMock
):
    """
    Test that the lifespan shutdown logs the application shutdown message.

    Args:
        lifespan_manager (LifespanManager): The instance of LifespanManager used for testing.
        mock_settings (Settings): The mocked Settings instance.
        mock_logger (MagicMock): The mocked logger instance.
    """
    app = FastAPI()
    app.state.settings = mock_settings

    mock_pool = AsyncMock(spec=AsyncConnectionPool)
    mock_pool.__aenter__.return_value = mock_pool
    mock_pool.__aexit__.return_value = None

    with (
        patch("src.agent.lifespan.AsyncConnectionPool", return_value=mock_pool),
        patch("src.agent.lifespan.GraphDBService.create_checkpointer", new_callable=AsyncMock),
        patch("src.agent.lifespan.ReActAgentService.setup_tools", new_callable=AsyncMock),
        patch("src.agent.lifespan.ReActAgentService.graphs", new_callable=AsyncMock),
    ):
        async with lifespan_manager.lifespan(app):
            pass

        # Verify that the shutdown message was logged
        mock_logger.info.assert_any_call("Application is shutting down...")


@pytest.mark.asyncio
async def test_lifespan_raises_exception_on_startup_failure(
    lifespan_manager: LifespanManager, mock_settings: Settings
):
    """
    Test that lifespan raises an exception if any resource initialization fails.

    Args:
        lifespan_manager (LifespanManager): The instance of LifespanManager used for testing.
        mock_settings (Settings): The mocked Settings instance.
    """
    app = FastAPI()
    app.state.settings = mock_settings

    mock_pool = AsyncMock(spec=AsyncConnectionPool)
    mock_pool.__aenter__.return_value = mock_pool
    mock_pool.__aexit__.return_value = None

    with (
        patch("src.agent.lifespan.AsyncConnectionPool", return_value=mock_pool),
        patch(
            "src.agent.lifespan.GraphDBService.create_checkpointer", new_callable=AsyncMock
        ) as mock_checkpointer,
        patch("src.agent.lifespan.ReActAgentService.setup_tools", new_callable=AsyncMock),
        patch("src.agent.lifespan.ReActAgentService.graphs", new_callable=AsyncMock),
    ):
        mock_checkpointer.side_effect = Exception("Failed to create checkpointer")

        with pytest.raises(Exception, match="Failed to create checkpointer"):
            async with lifespan_manager.lifespan(app):
                pass
