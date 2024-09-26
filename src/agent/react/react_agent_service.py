"""
This module provides the `ReActAgentService` class, which implements methods for interacting
with ReAct agents within the system.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Literal, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from psycopg_pool import AsyncConnectionPool

from config import Settings

from ..services.slack_graph_service import SlackGraphDBService
from ..utils.logger import AppLogger
from .prompts import SYSTEM_PROMPT_SEARCH_AGENT
from .react_agent_config import ReActAgentConfig
from .search_tools import SearchTool
from .state import InputState, State
from .utils import load_chat_model


class ReActAgentService:
    """The `ReActAgentService` class provides methods for
    managing ReAct agents within the system.
    """

    @staticmethod
    def get_agent_config(agent_name: str, settings: Settings) -> ReActAgentConfig:
        """Retrieves the configuration for a given agent name.

        This method creates and returns a `ReActAgentConfig` object for the specified agent.
        If the agent name is not recognized, it raises a `ValueError`.

        Args:
            agent_name (str): The name of the agent for which to retrieve the configuration.
            settings (Settings): The application settings containing
                necessary configurations like API keys.

        Returns:
            ReActAgentConfig: The configuration object for the specified agent.

        Raises:
            ValueError: If the agent name is not recognized.
        """
        if agent_name == "web_search":
            return ReActAgentConfig(
                id=agent_name,
                name="Web Search Agent",
                system_prompt=SYSTEM_PROMPT_SEARCH_AGENT,
                tools=[SearchTool.search_tavily],
                model="openai/gpt-4o",
                # model="anthropic/claude-3-5-sonnet-20240620",
                api_key=settings.openai_api_key,
                # api_key=settings.anthropic_api_key,
                tool_configs={
                    "tavily_api_key": settings.tavily_api_key,
                    "max_search_results": 10,
                },
            )
        else:
            # Handle unknown agent names or provide default configuration
            raise ValueError(f"Unknown agent name: {agent_name}")

    @staticmethod
    async def call_model(state: State, config: RunnableConfig) -> dict[str, list[AIMessage]]:
        """Calls the language model to generate a response based on the current conversation state.

        Args:
            state (State): The current state of the conversation, including messages and step count.
            config (RunnableConfig): Configuration for the model run, containing agent settings.

        Returns:
            dict[str, list[AIMessage]]: A dictionary with a key 'messages' containing a
                list of `AIMessage` objects representing the model's response.
        """

        try:
            # Extract the agent configuration
            AppLogger.info("Extracting agent configuration.")
            configuration = ReActAgentConfig.from_runnable_config(config)

            # Create a prompt template. Customize this to change the agent's behavior.
            AppLogger.info("Creating prompt template.")
            prompt = ChatPromptTemplate.from_messages(
                [("system", configuration.system_prompt), ("placeholder", "{messages}")]
            )

            # Prepare the input for the model, including the current system time
            AppLogger.info(f"Preparing input with state messages: {state.messages}")
            message_value = await prompt.ainvoke(
                {"messages": state.messages},
                config,
            )

            # Initialize the model without tool binding. Change the model or add more tools here.
            AppLogger.info(f"Initializing base model: {configuration.model}")
            base_model: BaseChatModel = load_chat_model(configuration.model, configuration.api_key)
            # AppLogger.info(f"Model initialized: {base_model.model_name}")

            # Bind tools to the model
            AppLogger.info(f"Binding tools: {configuration.tools}")
            model = base_model.bind_tools(tools=configuration.tools)
            AppLogger.info(f"Model initialized with tools: {configuration.tools}")

            # Get the model's response
            AppLogger.info("Getting the model's response.")
            response = cast(AIMessage, await model.ainvoke(message_value, config))

            # Handle the case when it's the last step and the model still wants to use a tool
            if state.is_last_step and response.tool_calls:
                AppLogger.warning("Reached last step and the model still wants to use a tool.")
                return {
                    "messages": [
                        AIMessage(
                            id=response.id,
                            content=(
                                "Sorry, I could not find an answer to "
                                "your question in the specified number of steps."
                            ),
                        )
                    ]
                }

            # Return the model's response as a list to be added to existing messages
            AppLogger.info(f"Model response received: {response}")
            return {"messages": [response]}

        except Exception as e:
            # Catch and log any errors
            AppLogger.error(f"Error during model execution: {str(e)}", exc_info=True)
            return {
                "messages": [
                    AIMessage(
                        content=(
                            "An error occurred while processing your request. "
                            "Please try again later."
                        ),
                    )
                ]
            }

    @staticmethod
    def route_model_output(state: State) -> Literal["__end__", "tools"]:
        """Determines the next node in the conversation graph based on the model's output.

        This function checks if the model's last message contains any tool calls.
        If there are tool calls, it returns 'tools' to indicate that the tools
        should be executed next.
        Otherwise, it returns '__end__' to indicate that the conversation can end.

        Args:
            state (State): The current state of the conversation.

        Returns:
            Literal["__end__", "tools"]: A string indicating the next node to
                call in the conversation graph.
        """
        last_message = state.messages[-1]
        if not isinstance(last_message, AIMessage):
            raise ValueError(
                f"Expected AIMessage in output edges, but got {type(last_message).__name__}"
            )
        # If there is no tool call, then we finish
        if not last_message.tool_calls:
            return "__end__"
        # Otherwise we execute the requested actions
        return "tools"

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
            await SlackGraphDBService.create_additional_tables(pool)

            AppLogger.info("Checkpointer created and database schema set up successfully.")
            return checkpointer
        except Exception as e:
            AppLogger.exception(f"Failed to create checkpointer: {str(e)}")
            raise

    @staticmethod
    async def graphs(
        settings: Settings, checkpointer: AsyncPostgresSaver
    ) -> dict[str, CompiledStateGraph]:
        """
        Builds and compiles state graphs for each agent listed in the settings.

        This method iterates over the agent names specified in `settings.react_agents`,
        retrieves their configurations, and builds a state graph for each agent.
        The graphs are compiled and stored in a dictionary with agent names as keys.

        Args:
            settings (Settings): The application settings containing agent
                names and other configurations.
            checkpointer (AsyncPostgresSaver): The checkpointer for managing checkpoints.

        Returns:
            Dict[str, CompiledStateGraph]: A dictionary mapping agent names
                to their compiled state graphs.

        Raises:
            ValueError: If an agent configuration is invalid or missing.
            Exception: For any other errors during graph compilation.
        """
        graphs: dict[str, CompiledStateGraph] = {}
        try:
            for agent_name in settings.react_agents:
                # Get agent config
                agent_config = ReActAgentService.get_agent_config(agent_name, settings)

                react_graph = StateGraph(State, input=InputState, config_schema=ReActAgentConfig)
                react_graph.add_node("call_model", ReActAgentService.call_model)
                react_graph.add_node("tools", ToolNode(agent_config.tools))
                react_graph.add_edge("__start__", "call_model")
                react_graph.add_conditional_edges(
                    "call_model", ReActAgentService.route_model_output
                )
                react_graph.add_edge("tools", "call_model")

                # Compile the graph with check pointer
                graph = react_graph.compile(checkpointer=checkpointer)
                graph.name = agent_config.name
                graphs[agent_name] = graph

                AppLogger.info(f"Graph for agent '{agent_name}' compiled successfully.")
            return graphs
        except Exception as e:
            AppLogger.exception(f"Failed to build graphs: {str(e)}")
            raise
            raise
            raise
