"""
This module provides a Pydantic-based settings configuration.

It reads the configuration values from environment variables,
with a fallback to a `.env` file.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Centralized configuration settings for the FastAPI application.
    """

    # Slack configuration
    slack_bot_token: str = Field(..., description="Bot token for authenticating with Slack API.")
    slack_signing_secret: str = Field(
        ..., description="Signing secret for verifying Slack requests."
    )
    slack_verification: str = Field(
        ..., description="Verification token for validating Slack events."
    )
    slack_client_id: str = Field(..., description="Client ID for Slack app integration.")
    slack_client_secret: str = Field(..., description="Client secret for Slack app integration.")

    # PostgreSQL configuration
    db_host: str = Field(..., description="Hostname or IP address of the PostgreSQL server.")
    db_port: int = Field(
        5432, description="Port number on which the PostgreSQL server is listening."
    )
    db_name: str = Field(..., description="Name of the PostgreSQL database.")
    db_username: str = Field(..., description="Username for authenticating with PostgreSQL.")
    db_password: str = Field(..., description="Password for authenticating with PostgreSQL.")

    # LLM configuration
    openai_api_key: str = Field(..., description="API key for OpenAI services.")
    anthropic_api_key: str = Field(..., description="API key for Anthropic services.")

    # Tools configuration
    tavily_api_key: str = Field(..., description="API key for Tavily services.")
    langchain_project: str = Field(..., description="Project identifier for Langsmith integration.")
    langchain_api_key: str = Field(..., description="API key for Langsmith services.")
    langchain_endpoint: str = Field(..., description="Endpoint for Langsmith services.")
    langchain_tracing_v2: str = Field(
        "false", description="Whether to use the v2 version of Langsmith's Tracing API."
    )

    # Graph configuration
    react_agents: list[str] = Field(
        default_factory=lambda: ["web_search"], description="List of React agents to initialize."
    )

    # Server configuration
    host: str = Field("0.0.0.0", description="Host address where the server will listen.")
    port: int = Field(3000, description="Port number on which the server will run.")
    request_timeout: int = Field(
        60, description="Timeout duration for incoming requests in seconds."
    )
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: ["*"],
        description="List of origins that are allowed to make cross-origin requests.",
    )
    server_log_level: str = Field("info", description="Log level for server-related logs.")
    app_log_level: str = Field("debug", description="Log level for application-specific logs.")
    logging_path: str = Field("logging.json", description="Path to the logging configuration file.")
    app_name: str = Field("kubert-slack-agent", description="Name of the FastAPI application.")
    app_version: str = Field("1.0.0", description="Version of the FastAPI application.")

    model_config = {"env_file": ".env", "frozen": True}
