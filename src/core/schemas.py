"""
src/core/schemas.py - Canonical Data Contracts and Schemas
Defines all Pydantic models for data profiling, agent execution plans, and causal artifacts.
"""

from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field

# -------------------------------------------------------------------------
# Supported Frameworks & Library Types
# -------------------------------------------------------------------------
LibraryName = Literal[
    "papilon",
    "causalpy",
    "dowhy_econml",
    "pymc_marketing",
    "google_meridian",
    "robynpy",
    "deepcausalmmm",
]

# -------------------------------------------------------------------------
# 1. Dataset Profiling Schema
# -------------------------------------------------------------------------
class DataProfile(BaseModel):
    """Deterministic summary metrics produced by profiling the raw/canonical dataset."""
    n_observations: int = Field(..., description="Total row count")
    date_min: str = Field(..., description="Earliest timestamp in dataset")
    date_max: str = Field(..., description="Latest timestamp in dataset")
    duration_days: int = Field(..., description="Span of dataset in days")
    frequency: Literal["daily", "weekly", "monthly", "unknown"] = Field("weekly", description="Inferred frequency")
    
    geo_count: int = Field(1, description="Number of distinct geographic regions")
    is_multi_geo: bool = Field(False, description="True if geo_count >= 5")
    geo_column: Optional[str] = Field(None, description="Name of geo/region column")
    
    target_column: str = Field("sales", description="Target KPI column name")
    lever_columns: List[str] = Field(default_factory=list, description="Controllable internal levers (lever_*)")
    event_columns: List[str] = Field(default_factory=list, description="Exogenous external events (event_*)")
    control_columns: List[str] = Field(default_factory=list, description="Other contextual controls")
    
    # Collinearity & Matrix Conditioning
    high_collinearity: bool = Field(False, description="True if any pair of levers has correlation > 0.75")
    collinear_pairs: List[Tuple[str, str, float]] = Field(
        default_factory=list, description="List of (var1, var2, correlation_value) pairs exceeding threshold"
    )
    
    # Event Sparsity
    event_sparsity: Dict[str, float] = Field(
        default_factory=dict, description="Fraction of zeroes/nulls for each event column"
    )
    
    # Missing values
    missing_rates: Dict[str, float] = Field(
        default_factory=dict, description="Missingness fraction per column"
    )

    # Operational & Structural Sentinel Flags (Prevents Spurious Correlations)
    has_stockouts: bool = Field(False, description="Inventory out-of-stock / censoring detected")
    has_distribution_shifts: bool = Field(False, description="ACV / store count footprint changed over time")
    has_buybox_issues: bool = Field(False, description="Marketplace Buy Box loss detected")
    has_telemetry_glitches: bool = Field(False, description="Checkout latency spikes or payment gateway failures")
    has_intertemporal_promos: bool = Field(False, description="Deep promotions with forward borrowing / pantry loading")
    has_product_launches: bool = Field(False, description="New product launch / Osborne slump detected")
    has_competitor_pricing: bool = Field(False, description="Competitor pricing data available")
    has_cost_instruments: bool = Field(False, description="Exogenous cost-shifter instrument available (e.g. Unit_Cost)")
    candidate_cost_instruments: List[str] = Field(default_factory=list, description="Detected candidate cost instruments")
    has_segmenting_features: bool = Field(False, description="Categorical customer/product/region segments available for CATE")
    candidate_segmenting_features: List[str] = Field(default_factory=list, description="Detected segmenting features")
    has_multi_product: bool = Field(False, description="Multiple product categories or SKUs available for cross-elasticity")
    candidate_product_col: Optional[str] = Field(None, description="Detected product/SKU/category column")
    has_panel_structure: bool = Field(False, description="Repeated observations per unit over time for Staggered DiD")
    candidate_unit_col: Optional[str] = Field(None, description="Detected unit/cohort column for panel analysis")
    structural_adjustments_needed: List[str] = Field(
        default_factory=list, description="List of required structural sentinel pre-adjustments"
    )


# -------------------------------------------------------------------------
# 2. Execution Plan & Routing Schemas
# -------------------------------------------------------------------------
class PlanStep(BaseModel):
    """A single execution step in the orchestrated causal pipeline."""
    step_order: int = Field(..., description="1-indexed sequence order")
    agent_name: str = Field(..., description="Registered agent identifier")
    library: LibraryName = Field(..., description="Underlying mathematical library")
    role: str = Field(..., description="Specific analytical responsibility in this pipeline")
    consumes_from_step: Optional[int] = Field(
        None, description="Step order from which this step inherits calibration/hyperparameters"
    )
    handoff_type: Optional[Literal["lift_test_prior", "adstock_shape", "elasticity_prior", "interaction_dag", "none"]] = Field(
        "none", description="Type of statistical prior or artifact handed over"
    )
    environment: str = Field("env-bayes", description="Target virtual environment (env-bayes, env-geo, env-ml)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Execution parameters for the adapter")


class ExecutionPlan(BaseModel):
    """The master blueprint emitted by the Router/Supervisor agent."""
    rationale: str = Field(..., description="Detailed econometric rationale for selecting this pipeline")
    primary_architecture: str = Field(..., description="Core Bayesian engine chosen (PyMC-Marketing or Google Meridian)")
    steps: List[PlanStep] = Field(..., description="Ordered list of execution steps")
    benchmark_included: bool = Field(False, description="Whether a fast frequentist/ML benchmark is paired")
    estimated_complexity: Literal["low", "medium", "high"] = Field("medium")


# -------------------------------------------------------------------------
# 3. Artifact & Causal Insight Schemas
# -------------------------------------------------------------------------
class CausalInsight(BaseModel):
    """A single quantified causal attribution finding."""
    driver_name: str = Field(..., description="Feature or event name")
    driver_type: Literal["internal_lever", "external_event", "organic_baseline"] = "external_event"
    date_window: Optional[Tuple[str, str]] = Field(None, description="Start and end dates if window-specific")
    estimated_lift: float = Field(..., description="Mean counterfactual effect on sales")
    ci_lower_90: float = Field(..., description="5th percentile of posterior / bootstrap")
    ci_upper_90: float = Field(..., description="95th percentile of posterior / bootstrap")
    statistically_significant: bool = Field(True, description="True if 90% CI does not span zero")
    interpretation: str = Field("", description="Human-readable causal explanation")


class AgentArtifact(BaseModel):
    """Standardized output contract emitted by every specialist adapter."""
    run_id: str
    agent_name: str
    library: LibraryName
    converged: bool = Field(True, description="Passed R-hat < 1.05, ESS, and divergence checks")
    diagnostics: Dict[str, Any] = Field(
        default_factory=dict,
        description="Sampler diagnostics: r_hat_max, min_ess, mape, divergences, pareto_k",
    )
    insights: List[CausalInsight] = Field(default_factory=list)
    calibration_artifact_path: Optional[str] = Field(
        None, description="Path to exported prior / lift test JSON for downstream models"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict)
