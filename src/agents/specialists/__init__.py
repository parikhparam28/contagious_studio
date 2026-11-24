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
from src.agents.specialists.latent_factor import LatentFactorAgent
from src.agents.specialists.regime_shift import RegimeShiftAgent
from src.agents.specialists.funnel_disentangler import FunnelDisentanglerAgent
from src.agents.specialists.system_auditor import SystemAuditorAgent
from src.agents.specialists.self_healer import SelfHealerAgent
from src.agents.specialists.instrumental_variable import InstrumentalVariableAgent
from src.agents.specialists.causal_forest import CausalForestAgent
from src.agents.specialists.staggered_did import StaggeredDiDAgent
from src.agents.specialists.budget_optimizer import BudgetOptimizerAgent
from src.agents.specialists.cannibalization import CannibalizationAgent

__all__ = [
    "CarryoverDiscoveryAgent",
    "CausalShockAgent",
    "ElasticityAgent",
    "BayesianMMMAgent",
    "GeoMeridianAgent",
    "NeuralDAGAgent",
    "MLBenchmarkAgent",
    "StructuralSentinelAgent",
    "LatentFactorAgent",
    "RegimeShiftAgent",
    "FunnelDisentanglerAgent",
    "SystemAuditorAgent",
    "SelfHealerAgent",
    "InstrumentalVariableAgent",
    "CausalForestAgent",
    "StaggeredDiDAgent",
    "BudgetOptimizerAgent",
    "CannibalizationAgent",
]
