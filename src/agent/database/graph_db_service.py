"""
This module is responsible for managing additional database tables required for Slack Graph Event
interactions. It handles table creation, including managing Slack thread states and graph input
prompts, and provides a migration system for handling future database schema updates.

The service integrates with an asynchronous PostgreSQL connection pool (`AsyncConnectionPool`)
and ensures that migrations are applied in the correct order to maintain the integrity of
the database schema.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Any, Optional

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import Error as psycopg2Error
from psycopg_pool import AsyncConnectionPool

from ..utils.logger import AppLogger


class GraphDBService:
    """
    Service for managing the additional database tables required for Slack Graph Event interactions.
    This includes creating the necessary tables and managing their state.
    """

    @staticmethod
    async def create_checkpointer(pool: AsyncConnectionPool) -> AsyncPostgresSaver:
        """
        Creates and sets up an AsyncPostgresSaver for checkpointing.

        This method initializes the AsyncPostgresSaver with the provided connection pool
        and sets up the necessary database schema.

        Args:
            pool (AsyncConnectionPool): The asynchronous PostgreSQL connection pool.

        Returns:
            AsyncPostgresSaver: The initialized checkpointer instance.

        Raises:
            Exception: If setting up the checkpointer fails.
        """
        try:
            # Initialize the AsyncPostgresSaver with the connection pool
            checkpointer = AsyncPostgresSaver(pool)

            # Set up the database schema and migrations
            await checkpointer.setup()

            # Set up additional tables for managing Slack Graph Events
            await GraphDBService.create_additional_tables(pool)

            AppLogger.info("Checkpointer created and database schema set up successfully.")
            return checkpointer
        except Exception as e:
            AppLogger.exception(f"Failed to create checkpointer: {str(e)}")
            raise

    @staticmethod
    async def create_additional_tables(pool: AsyncConnectionPool) -> None:
        """
        Create the necessary tables for managing Slack thread state and graph input prompts.
        Includes a migration system to handle multiple updates.

        Args:
            pool (AsyncConnectionPool): The asynchronous PostgreSQL connection pool.

        Raises:
            Exception: If creating tables fails.
        """
        # Define all migrations that need to be applied in the correct order
        migrations = [
            # Migration 1: Create slack_threads and slack_graph_input tables
            """
            CREATE TABLE IF NOT EXISTS slack_threads (
                thread_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                graph_id TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS slack_graph_input (
                id SERIAL PRIMARY KEY,
                thread_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                input_value TEXT, -- Stores user-provided input
                created_at TIMESTAMPTZ DEFAULT NOW(),
                FOREIGN KEY (thread_id) REFERENCES slack_threads(thread_id)
            );
            """,
            # Future migrations can be added here as needed
        ]

        # Query to ensure the migration table exists
        migration_table_query = """
        CREATE TABLE IF NOT EXISTS slack_thread_migrations (
            v INTEGER PRIMARY KEY -- Stores the version of the latest applied migration
        );
        """

        try:
            # Establish a connection with the database
            async with pool.connection() as conn:
                async with conn.cursor() as cur:
                    # Create the migration tracking table if it does not exist
                    await cur.execute(migration_table_query)

                    # Check the latest migration version
                    version: int = -1
                    try:
                        # Retrieve the latest migration version
                        result = await cur.execute(
                            "SELECT v FROM slack_thread_migrations ORDER BY v DESC LIMIT 1"
                        )

                        result = await cur.fetchone()

                        # If the result exists, extract the version
                        if result is not None:
                            version = result[0]  # Retrieve the version from the first column
                    except psycopg2Error:  # More specific exception for database-related errors
                        version = -1  # If the table is empty or doesn't exist yet

                    # Apply any pending migrations
                    for v, migration in zip(
                        range(version + 1, len(migrations)),
                        migrations[version + 1 :],  # Start applying from the last executed version
                    ):
                        # Execute each migration script
                        await cur.execute(migration)
                        # Record the new migration version
                        await cur.execute(f"INSERT INTO slack_thread_migrations (v) VALUES ({v})")

            AppLogger.info(
                "Additional tables and migrations for Slack Graph Event handling created successfully."
            )
        except Exception as e:
            AppLogger.exception(f"Failed to create additional tables: {str(e)})")
            raise

    @staticmethod
    async def get_slack_thread(
        pool: AsyncConnectionPool, thread_id: str
    ) -> Optional[dict[str, Any]]:
        """
        Retrieves a Slack thread entry from the database based on the thread_id.

        Args:
            pool (AsyncConnectionPool): The asynchronous PostgreSQL connection pool.
            thread_id (str): The Slack thread ID.

        Returns:
            Optional[dict]: The Slack thread information, or None if it doesn't exist.
        """
        query = "SELECT * FROM slack_threads WHERE thread_id = %s;"
        try:
            async with pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(query, (thread_id,))
                    result = await cur.fetchone()
                    if result:
                        return {
                            "thread_id": result[0],
                            "user_id": result[1],
                            "graph_id": result[2],
                            "created_at": result[3],
                        }
        except psycopg2Error as e:
            AppLogger.exception(f"Failed to retrieve Slack thread: {str(e)}")
        return None

    @staticmethod
    async def create_slack_thread(
        pool: AsyncConnectionPool, thread_id: str, user_id: str, graph_id: str
    ) -> None:
        """
        Creates a new entry in the slack_threads table.

        Args:
            pool (AsyncConnectionPool): The asynchronous PostgreSQL connection pool.
            thread_id (str): The Slack thread ID.
            user_id (str): The ID of the user who initiated the thread.
            graph_id (str): The ID (or name) of the graph being used.

        Raises:
            Exception: If the database operation fails.
        """
        query = """
        INSERT INTO slack_threads (thread_id, user_id, graph_id, created_at)
        VALUES (%s, %s, %s, NOW());
        """
        try:
            async with pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(query, (thread_id, user_id, graph_id))
            AppLogger.info(f"Slack thread '{thread_id}' created successfully.")
        except psycopg2Error as e:
            AppLogger.exception(f"Failed to create Slack thread: {str(e)}")
            raise

    @staticmethod
    async def save_slack_graph_input(
        pool: AsyncConnectionPool, thread_id: str, user_id: str, input_value: str
    ) -> None:
        """
        Saves the input provided by the user for a given graph execution in a thread.

        Args:
            pool (AsyncConnectionPool): The asynchronous PostgreSQL connection pool.
            thread_id (str): The Slack thread ID.
            user_id (str): The Slack user ID.
            input_value (str): The user-provided input value.

        Raises:
            Exception: If the database operation fails.
        """
        query = """
        INSERT INTO slack_graph_input (thread_id, user_id ,input_value, created_at)
        VALUES (%s, %s, %s, NOW())
        """
        try:
            async with pool.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(query, (thread_id, user_id, input_value))
            AppLogger.info(f"Graph input saved for thread '{thread_id}'.")
        except psycopg2Error as e:
            AppLogger.exception(f"Failed to save graph input: {str(e)}")
            raise
