"""
This module provides tools for performing web searches using the Tavily search engine.
It defines the `SearchTool` class, which allows ReAct agents to perform searches
based on user queries. The configuration for the search engine, such as API keys
and result limits, is extracted from the agent's configuration.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Any, Optional, cast

from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_community.utilities.tavily_search import TavilySearchAPIWrapper
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import InjectedToolArg
from typing_extensions import Annotated

from .react_agent_config import ReActAgentConfig
from .utils import AppLogger


class SearchTool:
    """This class allows agents to invoke web searches and return results as structured data.
    It ensures that the necessary API keys and configuration parameters are present
    for performing searches.
    """

    @staticmethod
    async def search_tavily(
        query: str, *, config: Annotated[RunnableConfig, InjectedToolArg]
    ) -> Optional[list[dict[str, Any]]]:
        """Search for general web results.

        This function performs a search using the Tavily search engine, which is designed
        to provide comprehensive, accurate, and trusted results. It's particularly useful
        for answering questions about current events.
        """

        AppLogger.debug(f"Searching for '{query}' using Tavily...")

        # Extract the agent configuration
        configuration = ReActAgentConfig.from_runnable_config(config)
        tools_config = configuration.tool_configs
        tavily_api_key = tools_config.get("tavily_api_key")
        max_search_results = tools_config.get("max_search_results", 5)

        if not tavily_api_key:
            raise ValueError("The 'tavily_api_key' is required for the search tool.")

        # Initialize the Tavily search wrapper
        wrapped = TavilySearchResults(
            max_results=max_search_results,
            api_wrapper=TavilySearchAPIWrapper(tavily_api_key=tavily_api_key),
        )

        # Perform the search asynchronously
        result = await wrapped.ainvoke({"query": query})

        return cast(list[dict[str, Any]], result)
