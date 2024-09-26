"""
This module defines the configuration class for ReAct agents used within the system.
Each agent has its own language model, system prompt, and set of tools that allow
it to interact with users and perform tasks.

Author: Patryk Golabek
Company: Translucent Computing Inc.
Copyright: 2024 Translucent Computing Inc.
"""

from typing import Annotated, Any, Callable, Optional

from langchain_core.runnables import RunnableConfig, ensure_config
from pydantic import BaseModel, Field


class ReActAgentConfig(BaseModel):
    """
    The configuration class for ReAct agents.

    This class encapsulates the necessary configurations for ReAct agents, including
    the agent's name, language model, system prompt, and tools. The configuration
    can either be defined manually or constructed from a `RunnableConfig` object,
    which typically contains the runtime configuration passed in from external
    sources.

    Attributes:
        id (str): Agent identifier
        name (str): The name of the agent.
        model (str): The language model used by the agent (e.g., "openai/gpt-4").
        api_key (str): The API key for the model
        system_prompt (str): The system prompt that defines the behavior and context for the agent's interactions.
        tools (List[Callable[..., Any]]): A list of tools that the agent can use during its runtime.
        tools_config (dict[str, Any]): Configuration required by the tools
    """

    id: str = Field(description="Agent identifier")
    name: str = Field(description="The name of the agent.")
    model: Annotated[str, {"__template_metadata__": {"kind": "llm"}}] = Field(
        description="The name of the language model to use for the agent's main interactions. Should be in the form: provider/model-name.",
    )
    api_key: str = Field(description="API Key that is required by the model.")
    system_prompt: str = Field(
        description="The system prompt to use for the agent's interactions. This prompt sets the context and behavior for the agent."
    )
    tools: list[Callable[..., Any]] = Field(
        default_factory=list, description="A list of tools that the agent can use."
    )
    tool_configs: dict[str, Any] = Field(
        default_factory=dict, description="Tools configuration parameters"
    )

    @classmethod
    def from_runnable_config(cls, config: Optional[RunnableConfig] = None) -> "ReActAgentConfig":
        """
        Create an `ReActAgentConfig` instance from a `RunnableConfig` object.
        """
        config = ensure_config(config)
        configurable = config.get("configurable") or {}
        return cls(**configurable)
