"""
src/agents package initialization
"""

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.agents.router.supervisor import CausalSupervisorAgent
import src.agents.specialists  # Registers all specialist agents automatically

__all__ = ["BaseCausalAgent", "AgentRegistry", "CausalSupervisorAgent"]
