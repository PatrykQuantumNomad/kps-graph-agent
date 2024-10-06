"""
This module provides the `ReActAgentService` class, which implements methods for interacting
with ReAct agents within the system.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Literal, cast

from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_community.utilities.tavily_search import TavilySearchAPIWrapper
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import SecretStr

from config import Settings

from ..utils.logger import AppLogger
from .prompts import SYSTEM_PROMPT_SEARCH_AGENT
from .react_agent_config import ReActAgentConfig
from .state import ReActInputState, ReActState
from .utils import load_chat_model


class ReActAgentService:
    """The `ReActAgentService` class provides methods for
    managing ReAct agents within the system.
    """

    TOOLS: dict[str, BaseTool] = {}

    TOOL_TAVILY_SEARCH = "tavily_search"

    @staticmethod
    async def tools_to_user(tools: list[str]) -> list[BaseTool]:
        """Converts a list of tool names to a list of BaseTool instances.

        Args:
            tools (list[str]): A list of tool names.

        Returns:
            list[BaseTool]: A list of BaseTool instances.
        """
        tools_to_bind: list[BaseTool] = []
        for tool_name in tools:
            if tool_name in ReActAgentService.TOOLS:
                tools_to_bind.append(ReActAgentService.TOOLS[tool_name])
            else:
                AppLogger.warning(f"Tool '{tool_name}' not found in ReActAgentService.TOOLS")
        return tools_to_bind

    @staticmethod
    async def setup_tools(settings: Settings) -> None:
        """Sets up the tools for the ReAct agents.

        This method initializes the tools for the ReAct agents and stores them in the `TOOLS` dictionary.

        Args:
            settings (Settings): The application settings containing
                necessary configurations like API keys.

        Raises:
            ValueError: If the Tavily search tool is not configured.
        """

        # Extract the API key from settings
        tavily_api_key = settings.tavily_api_key
        if not tavily_api_key:
            raise ValueError("The 'tavily_api_key' is required for the Tavily search tool.")

        # Initialize the Tavily search API wrapper
        tavily_api_wrapper = TavilySearchAPIWrapper(tavily_api_key=SecretStr(tavily_api_key))

        # Initialize the Tavily search results tool with configurations
        tavily_search_tool = TavilySearchResults(
            max_results=5,
            search_depth="advanced",
            include_answer=False,
            include_raw_content=False,
            include_images=False,
            include_domains=[],
            exclude_domains=[],
            api_wrapper=tavily_api_wrapper,
        )

        ReActAgentService.TOOLS.update({ReActAgentService.TOOL_TAVILY_SEARCH: tavily_search_tool})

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
                model="openai/gpt-4o",
                api_key=settings.openai_api_key,
                tools=[ReActAgentService.TOOL_TAVILY_SEARCH],
            )
        else:
            # Handle unknown agent names or provide default configuration
            raise ValueError(f"Unknown agent name: {agent_name}")

    @staticmethod
    async def call_model(state: ReActState, config: RunnableConfig) -> dict[str, list[AIMessage]]:
        """Calls the language model to generate a response based on the current conversation state.

        Args:
            state (ReActState): The current state of the conversation, including messages and step count.
            config (RunnableConfig): Configuration for the model run, containing agent settings.

        Returns:
            dict[str, list[AIMessage]]: A dictionary with a key 'messages' containing a
                list of `AIMessage` objects representing the model's response.
        """

        try:
            # Extract the agent configuration
            configuration = ReActAgentConfig.from_runnable_config(config)

            # Get summary if it exists
            summary = state.summary

            # Prepare the messages for the model
            if summary:
                # Include the summary in the system message
                system_message = SystemMessage(content=f"Summary of conversation so far: {summary}")
                messages = [system_message] + list(state.messages)
            else:
                messages = list(state.messages)

            # Create a prompt template. Customize this to change the agent's behavior.
            prompt = ChatPromptTemplate.from_messages(
                [("system", configuration.system_prompt), ("placeholder", "{messages}")]
            )

            # Prepare the input for the model, including the current system time
            message_value = await prompt.ainvoke(
                {"messages": messages},
                config,
            )

            # Initialize the model and bind tools.
            base_model: BaseChatModel = load_chat_model(configuration.model, configuration.api_key)

            # Get the tools to bind to the model
            tools_to_bind = await ReActAgentService.tools_to_user(configuration.tools)

            # Bind tools to the model
            model = base_model.bind_tools(tools=tools_to_bind)

            # Get the model's response
            response = cast(AIMessage, await model.ainvoke(message_value, config))

            # Update state with the new message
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
    async def summarize_conversation(state: ReActState, config: RunnableConfig) -> ReActState:
        """Summarizes the conversation and updates the state."""
        try:
            # Extract the agent configuration
            configuration = ReActAgentConfig.from_runnable_config(config)

            # Check if the conversation is too short
            if len(state.messages) <= 6:
                return state

            # Get existing summary
            summary = state.summary

            # Prepare the summarization prompt
            if summary:
                # Extend the existing summary
                summary_prompt = (
                    f"This is the summary of the conversation so far: {summary}\n\n"
                    "Based on the new messages, extend the summary accordingly."
                )
            else:
                # Create a new summary
                summary_prompt = "Summarize the conversation so far."

            # Prepare messages for summarization
            messages_to_summarize = list(state.messages)
            messages = messages_to_summarize + [HumanMessage(content=summary_prompt)]

            # Initialize the model
            base_model: BaseChatModel = load_chat_model(configuration.model, configuration.api_key)
            # Get the summary
            response = await base_model.ainvoke(messages, config)

            state.messages = [
                RemoveMessage(id=m.id) for m in state.messages[:-2] if m.id is not None
            ]
            state.summary = response.content
            return state

        except Exception as e:
            # Handle errors
            AppLogger.error(f"Error during summarization: {str(e)}", exc_info=True)
            return state

    @staticmethod
    async def route_model_output(state: ReActState) -> Literal["__end__", "call_model"]:
        """Determine the next node based on the model's output.

        This function checks if the model's last message contains tool calls.

        Args:
            state (State): The current state of the conversation.

        Returns:
            str: The name of the next node to call ("__end__" or "call_model").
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
        return "call_model"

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

                react_graph = StateGraph(
                    ReActState, input=ReActInputState, config_schema=ReActAgentConfig
                )

                react_graph.add_node(
                    "summarize_conversation", ReActAgentService.summarize_conversation
                )
                react_graph.add_node("call_model", ReActAgentService.call_model)

                react_graph.add_edge(START, "summarize_conversation")
                react_graph.add_edge("summarize_conversation", "call_model")
                react_graph.add_edge("call_model", END)

                # Compile the graph with check pointer
                graph = react_graph.compile(checkpointer=checkpointer)
                graph.name = agent_config.name
                graphs[agent_name] = graph

                AppLogger.info(f"Graph for agent '{agent_name}' compiled successfully.")
            return graphs
        except Exception as e:
            AppLogger.exception(f"Failed to build graphs: {str(e)}")
            raise
