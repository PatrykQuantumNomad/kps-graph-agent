"""
This module provides a factory method to create and configure an instance of the
FastAPI application, complete with logging, routes, error handling, CORS, and middleware.

The goal of this module is to provide a fully-configured, ready-to-deploy FastAPI application
that includes Prometheus metrics collection, error handling, and request management.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

import logging
import logging.config
import os
import platform
from contextlib import asynccontextmanager
from typing import Any, Optional, Union
from urllib.parse import quote_plus

from fastapi import FastAPI, Request
from fastapi import __version__ as fastapi_version
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from prometheus_client import Info
from psycopg_pool import AsyncConnectionPool
from starlette_exporter import PrometheusMiddleware, handle_metrics
from starlette_exporter.optional_metrics import request_body_size, response_body_size

from config import Settings

from .exceptions.fastapi_error_handler import ErrorHandler
from .react.react_agent_service import ReActAgentService
from .routes.slack_routes import SlackRoutes
from .services.slack_middleware import SlackMiddleware
from .utils.file_utils import load_json_file
from .utils.log_filter import SuppressSpecificLogEntries
from .utils.logger import AppLogger
from .utils.middleware import RequestIDMiddleware, TimeoutMiddleware

# Prometheus metric to track FastAPI app information (app_name, python_version, etc.)
INFO = Info("fastapi_app_info", "FastAPI application information.")


class FastAPIAppBuilder:
    """Builder class to configure and construct a FastAPI application.

    This class provides methods to set up various components of a FastAPI application,
    such as settings, logging, metrics, error handlers, routes, and middleware.
    """

    def __init__(
        self, settings: Optional[Settings] = None, logger: Optional[logging.Logger] = None
    ):
        """Initializes a new instance of FastAPIAppBuilder.

        Args:
            settings (Optional[Settings]): Configuration settings for the application.
                If None, defaults to loading from environment variables.
            logger (Optional[logging.Logger]): Logger instance. If None, a default logger is used.
        """
        self.fast_api = FastAPI(lifespan=self.lifespan)
        self.logger = logger or AppLogger.get_logger()
        self.settings = settings or Settings()  # type: ignore

        # Export environment variables for LangSmith
        os.environ["LANGCHAIN_PROJECT"] = self.settings.langchain_project
        os.environ["LANGCHAIN_TRACING_V2"] = self.settings.langchain_tracing_v2
        os.environ["LANGCHAIN_API_KEY"] = self.settings.langchain_api_key

    def setup_settings(self) -> "FastAPIAppBuilder":
        """Initializes and loads application settings.

        This method assigns configuration settings from the environment or
        configuration file to the FastAPI application instance.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """
        self.fast_api.state.settings = self.settings
        return self

    def setup_logging(self) -> "FastAPIAppBuilder":
        """Sets up logging configurations for the FastAPI application.

        This method loads the logging configuration from a JSON file specified
        in the application settings and applies it. It also configures
        the log level and sets up specific log filtering for certain endpoints.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """

        try:
            # Load the logging configuration from JSON file
            logging_config: dict[str, Any] = load_json_file(self.settings.logging_path)

            # Apply the logging configuration
            logging.config.dictConfig(logging_config)

            # Set the log level on the passed logger and its handlers
            log_level = self.settings.app_log_level.upper()
            self.logger.setLevel(log_level)
            for handler in self.logger.handlers:
                handler.setLevel(log_level)

            # Suppress logging for specific endpoints, e.g., /metrics to reduce log noise
            endpoints_to_suppress = ["/metrics"]
            uvicorn_access_logger = logging.getLogger("uvicorn.access")
            uvicorn_access_logger.addFilter(SuppressSpecificLogEntries(endpoints_to_suppress))

            self.logger.info("Logging has been configured successfully.")
        except Exception as e:
            self.logger.exception("Failed to set up logging: %s", e)
            raise
        return self

    def setup_metrics(self) -> "FastAPIAppBuilder":
        """Sets up Prometheus middleware for collecting application metrics.

        This method configures Prometheus metrics, including request/response sizes,
        and excludes certain paths and methods from metrics collection.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """
        try:
            settings: Settings = self.settings

            # Track FastAPI app version and Python/fastapi version via Prometheus
            INFO.info(
                {
                    "app_name": settings.app_name,
                    "python_version": platform.python_version(),
                    "fastapi_version": fastapi_version,
                    "app_version": settings.app_version,
                }
            )

            # Add Prometheus middleware with optional request/response size tracking
            self.fast_api.add_middleware(
                PrometheusMiddleware,
                group_paths=False,
                prefix="http",
                app_name=settings.app_name,
                optional_metrics=[response_body_size, request_body_size],
                skip_paths=["/healthcheck"],
                skip_methods=["OPTIONS"],
            )

            # Expose the /metrics endpoint for Prometheus scraping
            self.fast_api.add_route("/metrics", handle_metrics)  # type: ignore

            self.logger.info("Prometheus metrics have been set up successfully.")
        except Exception as e:
            self.logger.exception("Failed to set up Prometheus metrics: %s", e)
            raise
        return self

    def setup_error_handlers(self) -> "FastAPIAppBuilder":
        """Configures the global error handlers for the application.

        This method registers custom error handlers to provide meaningful and
        user-friendly responses in case of exceptions during request processing.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """
        try:
            error_handler = ErrorHandler(self.fast_api, self.logger)
            error_handler.register_default_handlers()
            self.logger.info("Error handlers have been registered successfully.")
        except Exception as e:
            self.logger.exception("Failed to set up error handlers: %s", e)
            raise

        return self

    def setup_routes(self) -> "FastAPIAppBuilder":
        """Defines and registers the general routes for the FastAPI application.

        This method adds basic routes such as a health check endpoint, a root endpoint,
        and an endpoint for listing all routes available in the application.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """

        @self.fast_api.get("/healthcheck", tags=["Health"])
        async def health_check():  # type: ignore
            """Endpoint for health checking the application."""
            return {"status": "Healthy"}

        @self.fast_api.get("/", response_class=HTMLResponse, tags=["Root"])
        async def root():  # type: ignore
            """Root endpoint that returns a welcome HTML page."""
            html_content = """
                <!DOCTYPE html>
                <html>
                <head>
                    <title>Welcome</title>
                </head>
                <body>
                    <h1>Welcome to the Kubert Agent FastAPI service!</h1>
                </body>
                </html>
                """
            return HTMLResponse(content=html_content)

        @self.fast_api.get("/endpoints/", response_class=JSONResponse, tags=["Utility"])
        async def endpoints(request: Request):  # type: ignore
            """
            Endpoint to list all available routes in the application.

            Args:
                request (Request): The incoming HTTP request.

            Returns:
                JSONResponse: A list of all routes available in the application.
            """
            endpoints: list[dict[str, Union[str, list[str]]]] = [
                {"path": route.path, "name": route.name, "methods": list(route.methods)}
                for route in request.app.routes
                if hasattr(route, "path")
            ]

            # Use jsonable_encoder to ensure the data is properly serialized
            formatted_response = jsonable_encoder({"endpoints": endpoints})

            # Return the JSONResponse with the formatted data
            return JSONResponse(content=formatted_response)

        self.logger.info("General routes have been set up successfully.")
        return self

    def setup_route_integration(self) -> "FastAPIAppBuilder":
        """Sets up additional application routes such as Slack integration.

        This method includes Slack routes and integrates Slack middleware for handling
        Slack-specific requests.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """
        try:
            # Set up routes for Slack integration
            slack_routes = SlackRoutes(self.fast_api, self.logger)
            self.fast_api.include_router(slack_routes.get_router(), tags=["Slack"])

            # Integrate Slack middleware for handling Slack-specific requests
            SlackMiddleware(slack_routes.get_slack_app(), self.logger)

            self.logger.info("Slack routes and middleware have been integrated successfully.")
        except Exception as e:
            self.logger.exception("Failed to integrate Slack routes and middleware: %s", e)
            raise

        return self

    def setup_middleware(self) -> "FastAPIAppBuilder":
        """Sets up middleware for the FastAPI application, including CORS, request ID,
        and timeout handling.

        This method configures the middleware necessary for CORS, unique request ID generation,
        and timeout enforcement.

        Returns:
            FastAPIAppBuilder: The instance of the builder (self).
        """
        try:
            # Add TimeoutMiddleware with a timeout
            self.fast_api.add_middleware(TimeoutMiddleware, timeout=self.settings.request_timeout)

            # Add request ID middleware
            self.fast_api.add_middleware(RequestIDMiddleware)

            # Set all CORS enabled origins
            self.fast_api.add_middleware(
                CORSMiddleware,
                allow_origins=self.settings.cors_allowed_origins,
                allow_credentials=True,
                allow_methods=["*"],  # Allow all HTTP methods
                allow_headers=["*"],  # Allow all headers
                expose_headers=["*"],  # Expose all headers
            )

            self.logger.info("Additional middleware has been set up successfully.")
        except Exception as e:
            self.logger.exception("Failed to set up middleware: %s", e)
            raise

        return self

    def build(self) -> FastAPI:
        """Finalizes the application configuration and returns the FastAPI instance.

        Returns:
            FastAPI: The fully configured FastAPI application.
        """
        self.logger.info("FastAPI application has been built successfully.")
        return self.fast_api

    @asynccontextmanager
    async def lifespan(self, app: FastAPI):
        """
        Lifespan event handler to initialize and cleanup resources.
        This context manager initializes the database connection pool, creates a checkpointer,
        builds state graphs for agents, and ensures proper cleanup of resources
        upon application shutdown.
        """
        try:
            settings: Settings = app.state.settings

            # URL-encode the database credentials to handle special characters
            db_username = quote_plus(settings.db_username)
            db_password = quote_plus(settings.db_password)

            # Construct the database URI from settings
            db_uri = (
                f"postgresql://{db_username}:{db_password}"
                f"@{settings.db_host}:{settings.db_port}/"
                f"{settings.db_name}"
            )

            # Create the connection pool using async with
            async with AsyncConnectionPool(
                conninfo=db_uri, max_size=20, kwargs={"autocommit": True}
            ) as pool:
                app.state.db_pool = pool
                self.logger.info("Database connection pool created successfully.")

                # Create checkpointer
                self.logger.info("Creating checkpointer...")
                app.state.checkpointer = await ReActAgentService.create_checkpointer(
                    app.state.db_pool
                )

                # Build graphs
                self.logger.info("Building graphs...")
                app.state.graphs = await ReActAgentService.graphs(settings, app.state.checkpointer)
                self.logger.info("Graphs built successfully.")

                # Validate resource initialization
                missing_resources = [
                    res
                    for res in ["db_pool", "checkpointer", "graphs"]
                    if not hasattr(app.state, res)
                ]
                if missing_resources:
                    error_msg = f"Missing required resources in app state: {missing_resources}"
                    self.logger.error(error_msg)
                    raise ValueError(error_msg)

                # Yield control to the application to start processing
                yield

        except Exception as e:
            self.logger.exception("Failed during application lifespan initialization: %s", e)
            raise
        finally:
            self.logger.info("Application is shutting down...")


def create_app() -> FastAPI:
    """
    Factory method to create, configure, and return an instance of the FastAPI application.

    The method sets up the application with logging, error handling, routing, middleware,
    and external service integrations, ensuring the app is ready for deployment.

    Returns:
        FastAPI: The configured FastAPI application instance.
    """
    # Initialize and configure the AppLogger before passing it to the builder
    AppLogger.initialize_logger(log_level=logging.INFO)

    builder = FastAPIAppBuilder(settings=Settings(), logger=AppLogger.logger)  # type: ignore
    app = (
        builder.setup_settings()  # Initialize settings
        .setup_logging()  # Configure logging
        .setup_metrics()  # Setup Prometheus metrics
        .setup_error_handlers()  # Configure error handlers
        .setup_routes()  # Define basic routes
        .setup_route_integration()  # Integrate Slack routes
        .setup_middleware()  # Configure middleware
        .build()
    )
    return app
