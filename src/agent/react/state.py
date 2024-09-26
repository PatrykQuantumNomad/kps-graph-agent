"""Define the state structures for the agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from langgraph.managed import IsLastStep
from typing_extensions import Annotated


@dataclass
class InputState:
    """
    Defines the input state for the agent.
    This class is used to define the initial state and structure of incoming data.
    """

    # The `add_messages` annotation ensures that new messages are merged with existing ones,
    # updating by ID to maintain an "append-only" state unless
    # a message with the same ID is provided.
    messages: Annotated[Sequence[AnyMessage], add_messages] = field(default_factory=list)


@dataclass
class State(InputState):
    """
    Represents the complete state of the agent, extending InputState with additional attributes.
    This class can be used to store any information needed throughout the agent's lifecycle.
    """

    # Indicates whether the current step is the last one before the graph raises an error.
    # This is a 'managed' variable, controlled by the state machine rather than user code.
    # It is set to 'True' when the step count reaches recursion_limit - 1.
    is_last_step: IsLastStep = field(default=False)
