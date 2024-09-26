"""
This module provides a service to handle Slack events, process the input from a Slack message,
and respond to the input by executing the LangGraphs.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Sequence, Union

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from psycopg_pool import AsyncConnectionPool
from slack_bolt.async_app import AsyncSay
from slack_sdk.models.blocks import Block

from config import Settings

from ..react.react_agent_service import ReActAgentService
from ..utils.logger import AppLogger
from .slack_graph_service import SlackGraphDBService


class SlackGraphEventHandler:
    """
    Handles Slack events by utilizing the appropriate graph and executing it based on the input.
    """

    @staticmethod
    async def handle_event(
        db_pool: AsyncConnectionPool,
        settings: Settings,
        graphs: dict[str, CompiledStateGraph],
        body: dict[str, Any],
        thread_ts: str,
        say: AsyncSay,
    ) -> None:
        """
        Processes a Slack event by retrieving the appropriate graph and executing it based on input.

        Args:
            db_pool (AsyncConnectionPool): Asynchronous PostgreSQL connection pool.
            settings (Settings): Application settings.
            graphs (Dict[str, CompiledStateGraph]): Dictionary of agent graphs.
            body (dict[str, Any]): The body of the Slack event.
            thread_ts (str): Thread timestamp to respond in the same thread.
            say (AsyncSay): A function to send a message back to the Slack user.
        """
        try:
            text = body.get("event", {}).get("text", "")
            user_id = body.get("event", {}).get("user")

            # Check if the thread exists in the database
            slack_thread = await SlackGraphDBService.get_slack_thread(db_pool, thread_ts)

            if not slack_thread:
                # Parse the graph id (command) from the Slack message
                graph_id = SlackGraphEventHandler.parse_command(text)
                if not graph_id or graph_id not in graphs:
                    await say(text=f"Graph '{graph_id}' not recognized.", thread_ts=thread_ts)
                    return

                # Create a new entry for this thread in the database
                await SlackGraphDBService.create_slack_thread(db_pool, thread_ts, user_id, graph_id)

                await say(
                    text=f"Graph '{graph_id}' selected. Please provide the required input to proceed.",
                    thread_ts=thread_ts,
                )

                return

            else:
                # Get the graph id for the thread from the database
                graph_id = slack_thread["graph_id"]

                # Retrieve the graph instance based on the graph_id
                graph = graphs[graph_id]

                # Parse the user input
                input_value = SlackGraphEventHandler.parse_command(text)
                if not input_value:
                    await say(text=f"Provide a valid input for '{graph_id}'.", thread_ts=thread_ts)
                    return

                # Generate a unique execution_id based on the thread, graph name, and user
                execution_id = SlackGraphEventHandler.generate_execution_id(
                    thread_ts, graph_id, user_id
                )

                # Save the new graph input in the database
                await SlackGraphDBService.save_graph_input(
                    db_pool, thread_ts, execution_id, user_id, input_value
                )

                # Execute the graph with the input from the Slack thread
                result = await SlackGraphEventHandler.execute_graph(
                    graph_id, graph, settings, input_value, execution_id
                )

                # Respond with the result or prompt for next input
                await say(
                    text=f"Graph executed successfully. Result: {result}", thread_ts=thread_ts
                )
        except Exception as e:
            AppLogger.exception(f"Error handling Slack event: {str(e)}")
            await say(text="An error occurred while processing your request.", thread_ts=thread_ts)

    @staticmethod
    def generate_execution_id(thread_ts: str, graph_id: str, user_id: str) -> str:
        """
        Generates a unique execution ID based on the thread, graph, and user.

        Args:
            thread_ts (str): The Slack thread timestamp.
            graph_id (str): The name of the graph being executed.
            user_id (str): The ID of the user executing the graph.

        Returns:
            str: A unique execution ID.
        """
        # Combine thread_ts, graph_name, and user_id to create a unique hash-based UUID
        seed_data = f"{thread_ts}-{graph_id}-{user_id}-{datetime.now(timezone.utc).isoformat()}"
        execution_id = uuid.uuid5(uuid.NAMESPACE_DNS, seed_data)
        return str(execution_id)

    @staticmethod
    def parse_command(text: str) -> Optional[str]:
        """
        Parses the bot mention and command from the Slack event text.

        Args:
            text (str): The Slack event text containing the bot mention and command.

        Returns:
            Optional[str]: The extracted command, or None if no command was found.
        """
        # Match the pattern for a bot mention followed by any text
        match = re.match(r"<@.*?>\s*(.*)", text)
        if match:
            command = match.group(1).strip()
            return command
        return None

    @staticmethod
    async def execute_graph(
        graph_id: str,
        graph: CompiledStateGraph,
        settings: Settings,
        input_text: str,
        execution_id: str,
    ) -> Union[str, dict[str, Any]]:
        """
        Executes the graph with the provided input and returns the result.

        Args:
            graph_id (str): The ID of the graph to execute.
            graph (CompiledStateGraph): The graph to execute.
            settings (Settings): The application settings.
            input_text (str): The input text to be processed by the graph.
            execution_id (str): The unique execution ID for the graph within the thread.
        Returns:
            str or dict: The result of the graph execution.
        """
        AppLogger.info(f"Executing graph '{graph.name}' with input: {input_text}")

        try:
            # Prepare the agent configuration
            react_config = ReActAgentService.get_agent_config(graph_id, settings)
            config_data = react_config.model_dump()
            config_data["thread_id"] = execution_id
            config = RunnableConfig(configurable=config_data)

            # Prepare input messages for the graph execution
            messages = [HumanMessage(content=input_text)]

            # Execute the graph and get result
            result = await graph.ainvoke({"messages": messages}, config=config)

            return result
        except Exception as e:
            AppLogger.error(f"Error executing graph '{graph.name}': {str(e)}")
            return f"Error executing graph '{graph.name}': {str(e)}"

    @staticmethod
    async def handle_good_interaction() -> Optional[Sequence[Union[dict[str, Any], Block]]]:
        """
        Generates a response for a 'good' interaction in Slack, potentially including a random quote.

        If the user interaction is positive ('good'), this method fetches a random quote and
        forms a response including the quote. If no quote is available, a generic positive
        response is returned.

        Returns:
            Optional[Sequence[Union[dict[str, Any], Block]]]: A sequence of message blocks
                                                            to be sent as a response in Slack,
                                                            or None if no response is needed.
        """

        # Response blocks
        blocks: Optional[Sequence[Union[dict[str, Any], Block]]] = []

        return blocks

    @staticmethod
    async def handle_bad_interaction() -> Optional[Sequence[Union[dict[str, Any], Block]]]:
        """
        Generates a response for a 'bad' interaction in Slack, potentially including a random quote.

        If the user interaction is negative ('bad'), this method fetches a random quote and
        forms an encouraging response including the quote. If no quote is available, a generic
        comforting response is returned.

        Returns:
            Optional[Sequence[Union[dict[str, Any], Block]]]: A sequence of message blocks
                                                            to be sent as a response in Slack,
                                                            or None if no response is needed.
        """
        # Response blocks
        blocks: Optional[Sequence[Union[dict[str, Any], Block]]] = []

        return blocks
