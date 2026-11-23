"""
src/agents/base.py - Base Agent Interface and Global Agent Registry
Enables modular addition of specialized causal agents.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Type
from src.core.schemas import AgentArtifact, DataProfile, LibraryName


class BaseCausalAgent(ABC):
    """
    Abstract Base Class that every specialist causal agent must implement.
    Adding a new agent requires only subclassing BaseCausalAgent and decorating with @register_agent.
    """
    name: str
    library: LibraryName
    environment: str = "env-bayes"  # env-bayes, env-geo, or env-ml
    description: str

    @abstractmethod
    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        """
        Determines if this agent is mathematically or functionally appropriate
        for the given dataset profile and user query.
        """
        pass

    @abstractmethod
    def execute(
        self,
        data_path: str,
        role: str,
        upstream_artifact: Optional[AgentArtifact] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        """
        Executes the agent's underlying statistical routine (or triggers the subprocess runner).
        Returns a validated AgentArtifact containing insights and sampler diagnostics.
        """
        pass


class AgentRegistry:
    """Central registry for discovering, registering, and inspecting available causal agents."""
    _registry: Dict[str, Type[BaseCausalAgent]] = {}

    @classmethod
    def register(cls, agent_cls: Type[BaseCausalAgent]) -> Type[BaseCausalAgent]:
        """Class decorator to register an agent."""
        if not hasattr(agent_cls, "name") or not agent_cls.name:
            raise ValueError(f"Agent class {agent_cls.__name__} must define a unique 'name' attribute.")
        cls._registry[agent_cls.name] = agent_cls
        return agent_cls

    @classmethod
    def get(cls, name: str) -> Optional[Type[BaseCausalAgent]]:
        """Retrieves an agent class by its registered name."""
        return cls._registry.get(name)

    @classmethod
    def list_agents(cls) -> Dict[str, Dict[str, str]]:
        """Lists all registered agents with their metadata."""
        return {
            name: {
                "library": getattr(agent_cls, "library", "unknown"),
                "environment": getattr(agent_cls, "environment", "env-bayes"),
                "description": getattr(agent_cls, "description", ""),
            }
            for name, agent_cls in cls._registry.items()
        }

    @classmethod
    def all_agents(cls) -> List[Type[BaseCausalAgent]]:
        """Returns all registered agent classes."""
        return list(cls._registry.values())
