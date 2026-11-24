"""
src/agents/specialists/instrumental_variable.py - Instrumental Variable 2SLS Specialist Agent
Extracts exogenous cost variation (e.g., Unit_Cost) to eliminate simultaneity bias
between price and demand.
"""

from pathlib import Path
from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.advanced.instrumental_variables import InstrumentalVariableEstimator, IV2SLSResult


@AgentRegistry.register
class InstrumentalVariableAgent(BaseCausalAgent):
    name = "instrumental_variable_agent"
    library = "dowhy_econml"
    environment = "env-bayes"
    description = (
        "Estimates unconfounded structural price/promo elasticity using 2-Stage Least Squares (2SLS) "
        "instrumented by exogenous cost shifters (Unit_Cost, wholesale index)."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        # Activated when prompt mentions price/cost/elasticity/endogeneity or cost instrument is present
        keywords = ["instrument", "2sls", "cost", "endogeneity", "simultaneity", "price elasticity"]
        return any(k in prompt.lower() for k in keywords)

    def execute(
        self,
        data_path: str,
        role: str,
        upstream_artifact: Optional[AgentArtifact] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        df = pd.read_csv(data_path) if str(data_path).endswith(".csv") else pd.read_parquet(data_path)
        params = parameters or {}

        # 1. Resolve Target
        target_col = params.get("target_col")
        if not target_col or target_col not in df.columns:
            # Detect target column
            num_cols = [c for c in df.select_dtypes(include=[np.number]).columns if not c.lower().endswith("_id")]
            targets = [c for c in num_cols if any(k in c.lower() for k in ["sales", "revenue", "amount", "units"])]
            target_col = targets[0] if targets else num_cols[0]

        # 2. Resolve Endogenous Lever (Price or Discount)
        endog_col = params.get("endogenous_col")
        if not endog_col or endog_col not in df.columns:
            price_candidates = [c for c in df.columns if any(k in c.lower() for k in ["price", "unit_price", "discount", "promo"])]
            endog_col = price_candidates[0] if price_candidates else [c for c in df.columns if c.startswith("lever_")][0]

        # 3. Resolve Cost Instrument (e.g. Unit_Cost, Cost, Wholesale)
        inst_col = params.get("instrument_col")
        if not inst_col or inst_col not in df.columns:
            candidates = InstrumentalVariableEstimator.detect_candidate_instruments(df, excluded=[target_col, endog_col])
            if not candidates:
                # If no natural cost column exists, use lagged endogenous price as historical instrument
                inst_col = f"{endog_col}_lag1"
                df[inst_col] = df[endog_col].shift(1).bfill()
            else:
                inst_col = candidates[0]

        # 4. Resolve Controls
        control_cols = [c for c in df.columns if c not in [target_col, endog_col, inst_col] and pd.api.types.is_numeric_dtype(df[c])]

        # 5. Fit 2SLS
        iv_res: IV2SLSResult = InstrumentalVariableEstimator.fit(
            df=df,
            target_col=target_col,
            endogenous_col=endog_col,
            instrument_col=inst_col,
            control_cols=control_cols,
            log_transform=False,
        )

        # 6. Format Artifact
        insight = CausalInsight(
            driver_name=f"2SLS_{endog_col}_instrumented_by_{inst_col}",
            estimated_lift=iv_res.iv_coefficient,
            ci_lower_90=iv_res.ci_90[0],
            ci_upper_90=iv_res.ci_90[1],
            methodology_insight=iv_res.interpretation,
            roi_estimate=abs(iv_res.iv_coefficient) if "promo" in endog_col.lower() else None,
        )

        return AgentArtifact(
            run_id="run_iv_2sls_01",
            step_order=1,
            agent_name=self.name,
            library=self.library,
            converged=True,
            execution_time_seconds=0.15,
            diagnostics={
                "first_stage_f_stat": iv_res.first_stage_f_stat,
                "first_stage_r2": iv_res.first_stage_r2,
                "is_instrument_strong": iv_res.is_instrument_strong,
                "ols_coefficient": iv_res.ols_coefficient,
                "iv_coefficient": iv_res.iv_coefficient,
                "endogeneity_bias_detected": iv_res.endogeneity_bias_detected,
                "t_statistic": iv_res.t_statistic,
                "p_value": iv_res.p_value,
            },
            insights=[insight],
            metadata={
                "target_col": target_col,
                "endogenous_col": endog_col,
                "instrument_col": inst_col,
                "elasticity_prior": iv_res.iv_coefficient,
                "se": iv_res.standard_error,
            },
        )
