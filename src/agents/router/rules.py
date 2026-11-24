"""
src/agents/router/rules.py - Deterministic Causal Routing Matrix
Encodes the expert rules governing agent selection, ordering, and artifact handoffs.
"""

from typing import List, Tuple
from src.core.schemas import DataProfile, ExecutionPlan, PlanStep


class CausalRoutingRules:
    """Expert rules engine that translates data diagnostics + user prompt into a phased ExecutionPlan."""

    @classmethod
    def evaluate(cls, profile: DataProfile, prompt: str) -> ExecutionPlan:
        prompt_lower = prompt.lower()
        steps: List[PlanStep] = []
        current_step_order = 1
        rationale_items: List[str] = []

        # --- 1. Detect Intent Triggers ---
        wants_shock_isolation = (
            len(profile.event_columns) > 0 and (
                any(
                    k in prompt_lower for k in [
                        "shock", "outage", "stockout", "competitor", "strike", 
                        "one-off", "discrete", "interrupted", "synthetic control", "incident"
                    ]
                ) or any(sparsity >= 0.85 for sparsity in profile.event_sparsity.values())
            )
        )

        wants_carryover_discovery = any(
            k in prompt_lower for k in [
                "carryover", "decay", "adstock", "lag shape", "delayed", "unknown lag", "peak"
            ]
        ) or (
            any("spend" in l.lower() or "paid" in l.lower() or "ad_" in l.lower() or "media" in l.lower() for l in profile.lever_columns)
            and "immediate" not in prompt_lower
        )

        wants_elasticity_dml = any(
            k in prompt_lower for k in [
                "elasticity", "price", "discount", "confound", "unbiased", "dml", "double machine learning"
            ]
        ) or profile.high_collinearity

        wants_interaction_dag = any(
            k in prompt_lower for k in [
                "interaction", "synergy", "neural", "dag", "cross-channel", "cross event", "deepcausal"
            ]
        ) or ((len(profile.lever_columns) + len(profile.event_columns)) > 8 and profile.n_observations >= 150)

        wants_benchmark = any(
            k in prompt_lower for k in [
                "benchmark", "compare", "all", "revisit", "robyn", "sanity check", "triangulate", "divergence"
            ]
        )

        wants_funnel_disentangle = any(
            k in prompt_lower for k in [
                "simultaneous", "funnel", "disentangle", "redesign", "rebrand", "same day", "concurrent launch"
            ]
        )

        wants_regime_shift = any(
            k in prompt_lower for k in [
                "black swan", "regime", "structural break", "change point", "pandemic", "crisis", "kalman", "time-varying"
            ]
        )

        wants_latent_factor = any(
            k in prompt_lower for k in [
                "unrecorded", "omitted", "latent", "stealth", "competitor blitz", "invisible", "favar", "factor"
            ]
        )

        wants_iv_2sls = profile.has_cost_instruments or any(
            k in prompt_lower for k in [
                "instrument", "2sls", "iv", "cost", "endogeneity", "simultaneity", "wholesale", "supplier"
            ]
        )

        wants_causal_forest = profile.has_segmenting_features and (
            any(k in prompt_lower for k in [
                "segment", "who", "customer type", "category", "forest", "heterogeneity", "subgroup", "personalized", "tier"
            ]) or "all" in prompt_lower
        )

        wants_staggered_did = any(
            k in prompt_lower for k in [
                "staggered", "did", "rollout", "cohort", "phased", "event study", "difference-in-differences"
            ]
        ) or (profile.has_panel_structure and "staggered" in prompt_lower)

        wants_cannibalization = profile.has_multi_product and (
            any(k in prompt_lower for k in [
                "cannibal", "substitut", "cross-elasticity", "portfolio", "steal", "category", "sku", "product"
            ]) or "all" in prompt_lower
        )

        wants_budget_optimizer = any(
            k in prompt_lower for k in [
                "optimize", "budget", "allocation", "reallocate", "maximize profit", "spend guidance", "how much to spend", "all"
            ]
        )

        wants_sentinel = (
            len(profile.structural_adjustments_needed) > 0
            or any(k in prompt_lower for k in [
                "sentinel", "unbias", "sanit", "stockout", "oos", "acv", "distribution",
                "buy box", "buybox", "latency", "payment", "pantry", "pull forward", "osborne"
            ])
        )

        # --- 2. Stage 0: Structural Sentinel (Operational Unbiasing) ---
        sentinel_step_num = None
        if wants_sentinel:
            sentinel_step_num = current_step_order
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="structural_sentinel_agent",
                    library="pymc_marketing",
                    role="Reconstruct latent demand, normalize physical ACV footprint, discount media by Buy Box share, and isolate telemetry friction",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={"target_col": profile.target_column},
                )
            )
            adj_str = ", ".join(profile.structural_adjustments_needed[:2]) if profile.structural_adjustments_needed else "Operational unbiasing"
            rationale_items.append(
                f"Step {current_step_order}: Structural Sentinel unbiases operational confounders ({adj_str}) before econometric fitting."
            )
            current_step_order += 1

        # --- 3. Stage 1: Upstream Discovery & Isolation ---
        
        # A. Papilon: Carryover & Decay shape discovery
        papilon_step_num = None
        if wants_carryover_discovery:
            papilon_step_num = current_step_order
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="carryover_discovery_agent",
                    library="papilon",
                    role="Hypothesis testing on adstock decay shapes (Geometric vs Weibull delayed peak) via Bayes factors",
                    consumes_from_step=None,
                    handoff_type="adstock_shape",
                    environment="env-bayes",
                    parameters={"l_max": 8, "gate_check": True},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Papilon tests carryover hypotheses to determine optimal lag decay before fitting full MMM."
            )
            current_step_order += 1

        # B. CausalPy: Discrete Shock Isolation
        causalpy_step_num = None
        if wants_shock_isolation:
            causalpy_step_num = current_step_order
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="causal_shock_agent",
                    library="causalpy",
                    role="Isolate counterfactual lift of discrete external shock via Interrupted Time Series / Synthetic Control",
                    consumes_from_step=None,
                    handoff_type="lift_test_prior",
                    environment="env-bayes",
                    parameters={"target": profile.target_column, "credible_interval": 0.90},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: CausalPy isolates exact counterfactual lift of discrete shock to calibrate downstream MMM curves."
            )
            current_step_order += 1

        # B2. Staggered Difference-in-Differences (Callaway & Sant'Anna)
        if wants_staggered_did:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="staggered_did_agent",
                    library="causalpy",
                    role="Estimate group-time ATT(g, t) and dynamic event-study impacts for staggered cohort rollouts",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={"unit_col": profile.candidate_unit_col},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Staggered DiD evaluates multi-cohort rollout effects avoiding negative weights."
            )
            current_step_order += 1

        # C. DoWhy / EconML: Double ML Price Elasticity
        econml_step_num = None
        if wants_elasticity_dml:
            econml_step_num = current_step_order
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="elasticity_agent",
                    library="dowhy_econml",
                    role="Estimate unconfounded price/promo elasticity using Double Machine Learning (DML)",
                    consumes_from_step=None,
                    handoff_type="elasticity_prior",
                    environment="env-bayes",
                    parameters={"method": "LinearDML", "cv_folds": 5},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: EconML runs Double ML to orthogonalize high collinearity and supply unbiased elasticity bounds."
            )
            current_step_order += 1

        # C2. Instrumental Variables 2SLS (Endogeneity & Cost Instruments)
        if wants_iv_2sls:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="instrumental_variable_agent",
                    library="dowhy_econml",
                    role="Estimate unconfounded structural price elasticity via 2-Stage Least Squares (2SLS) instrumented by cost shifters",
                    consumes_from_step=None,
                    handoff_type="elasticity_prior",
                    environment="env-bayes",
                    parameters={"instruments": profile.candidate_cost_instruments},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: 2SLS breaks simultaneity bias between price and demand using exogenous cost shifters."
            )
            current_step_order += 1

        # C3. Heterogeneous Causal Forest (Subgroup CATE)
        if wants_causal_forest:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="causal_forest_agent",
                    library="dowhy_econml",
                    role="Estimate Heterogeneous Treatment Effects (CATE) across customer segments, product categories, and regions",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-ml",
                    parameters={"segments": profile.candidate_segmenting_features},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Causal Forest estimates segment-level elasticity tau(X) to identify deadweight margin loss."
            )
            current_step_order += 1

        # C4. Portfolio Cross-Elasticity & Cannibalization
        if wants_cannibalization:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="cannibalization_agent",
                    library="dowhy_econml",
                    role="Estimate multi-product cross-price elasticities and Portfolio Cannibalization Index (PCI)",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-ml",
                    parameters={"product_col": profile.candidate_product_col},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Cannibalization Agent estimates cross-elasticity matrix to prevent intra-brand margin bleed."
            )
            current_step_order += 1

        # D. DeepCausalMMM: Neural Interaction DAG
        deepcausal_step_num = None
        if wants_interaction_dag:
            deepcausal_step_num = current_step_order
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="neural_dag_agent",
                    library="deepcausalmmm",
                    role="Learn cross-channel and cross-event interaction DAG using GRU neural architecture",
                    consumes_from_step=None,
                    handoff_type="interaction_dag",
                    environment="env-ml",
                    parameters={"epochs": 50, "hidden_dim": 64},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: DeepCausalMMM learns non-linear interaction DAGs to reveal multi-channel synergy terms."
            )
            current_step_order += 1

        # E. Funnel Disentangler: Simultaneous Unmeasured Interventions
        if wants_funnel_disentangle:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="funnel_disentangler_agent",
                    library="pymc_marketing",
                    role="Disentangle simultaneous Day-1 launches (packaging + redesign + price) across conversion funnel stages",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Funnel Disentangler maps simultaneous Day-1 interventions to distinct conversion stages (CTR vs Cart Rate vs Checkout Rate)."
            )
            current_step_order += 1

        # F. Latent Factor Engine: Unrecorded Omitted Variables
        if wants_latent_factor:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="latent_factor_agent",
                    library="pymc_marketing",
                    role="Extract common latent factor F_t from cross-series residuals to isolate stealth competitor promotions",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={"n_factors": 1},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Dynamic Factor Engine extracts unrecorded competitor/macro shocks (FAVAR) from residuals to protect advertising betas."
            )
            current_step_order += 1

        # G. Adaptive Regime Shift: Black Swan Shocks
        if wants_regime_shift:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="regime_shift_agent",
                    library="pymc_marketing",
                    role="Detect Bayesian change-points and adapt time-varying dynamic parameters beta_t via Kalman filter",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Adaptive Regime Engine partitions time series at structural breaks and estimates dynamic state-space parameters beta_t."
            )
            current_step_order += 1

        # --- 3. Stage 2: Core Calibrated Bayesian Engine ---
        core_step_num = current_step_order
        if profile.is_multi_geo:
            # Multi-geo (>= 5 regions) -> Google Meridian
            primary_arch = "Google Meridian (Hierarchical Bayesian Geo MMM)"
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="geo_meridian_agent",
                    library="google_meridian",
                    role="Hierarchical Bayesian MMM with regional pooling, search controls, and geo-experiment calibration",
                    consumes_from_step=causalpy_step_num or papilon_step_num,
                    handoff_type="lift_test_prior" if causalpy_step_num else "none",
                    environment="env-geo",
                    parameters={"geo_column": profile.geo_column, "target_accept": 0.90},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Google Meridian serves as primary engine due to {profile.geo_count} distinct geographic regions."
            )
        else:
            # Single-geo or national -> PyMC-Marketing
            primary_arch = "PyMC-Marketing (Full Bayesian MMM)"
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="bayesian_mmm_agent",
                    library="pymc_marketing",
                    role="Core Bayesian time-series decomposition with Fourier seasonality, Hill saturation, and lift test anchoring",
                    consumes_from_step=causalpy_step_num or papilon_step_num or econml_step_num,
                    handoff_type="lift_test_prior" if causalpy_step_num else ("adstock_shape" if papilon_step_num else "none"),
                    environment="env-bayes",
                    parameters={"yearly_seasonality": 2, "target_accept": 0.90},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: PyMC-Marketing is chosen as core Bayesian engine, integrating upstream lift tests and adstock priors."
            )
        current_step_order += 1

        # --- 4. Stage 3: Triangulation & Benchmarking (Meta Robyn) ---
        if wants_benchmark:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="ml_benchmark_agent",
                    library="robynpy",
                    role="Fast Ridge regression + Nevergrad Pareto optimization benchmark to sanity-check Bayesian attributions",
                    consumes_from_step=None,
                    handoff_type="none",
                    environment="env-ml",
                    parameters={"trials": 2000, "pareto_front": True},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Meta Robyn benchmark runs in parallel to detect any divergence with Bayesian posterior means."
            )
            current_step_order += 1

        # --- 5. Stage 4: Forward Decision Optimization ---
        if wants_budget_optimizer:
            steps.append(
                PlanStep(
                    step_order=current_step_order,
                    agent_name="budget_optimizer_agent",
                    library="pymc_marketing",
                    role="Solve KKT equal-marginal return budget reallocation to maximize expected profit under constraints",
                    consumes_from_step=core_step_num,
                    handoff_type="none",
                    environment="env-bayes",
                    parameters={},
                )
            )
            rationale_items.append(
                f"Step {current_step_order}: Budget Optimizer translates response curves into actionable, profit-maximizing spend guidance."
            )
            current_step_order += 1

        full_rationale = "\n".join(rationale_items)
        complexity = "high" if len(steps) >= 4 else ("medium" if len(steps) >= 2 else "low")

        return ExecutionPlan(
            rationale=full_rationale,
            primary_architecture=primary_arch,
            steps=steps,
            benchmark_included=wants_benchmark,
            estimated_complexity=complexity,
        )
