"""
src/agents/specialists/__init__.py - Imports and registers all specialist agents
"""

from src.agents.specialists.carryover_disc import CarryoverDiscoveryAgent
from src.agents.specialists.causal_shock import CausalShockAgent
from src.agents.specialists.elasticity import ElasticityAgent
from src.agents.specialists.bayes_mmm import BayesianMMMAgent
from src.agents.specialists.geo_meridian import GeoMeridianAgent
from src.agents.specialists.neural_dag import NeuralDAGAgent
from src.agents.specialists.ml_benchmark import MLBenchmarkAgent
from src.agents.specialists.structural_sentinel import StructuralSentinelAgent

__all__ = [
    "CarryoverDiscoveryAgent",
    "CausalShockAgent",
    "ElasticityAgent",
    "BayesianMMMAgent",
    "GeoMeridianAgent",
    "NeuralDAGAgent",
    "MLBenchmarkAgent",
    "StructuralSentinelAgent",
]
