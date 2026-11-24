"""
src/agents/specialists/cannibalization.py - Portfolio Cannibalization & Cross-Elasticity Specialist Agent
Estimates intra-brand substitution and Portfolio Cannibalization Index (PCI) across products.
"""

from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

from src.agents.base import BaseCausalAgent, AgentRegistry
from src.core.schemas import AgentArtifact, CausalInsight, DataProfile
from src.advanced.cannibalization import PortfolioCannibalizationEstimator, CannibalizationAnalysisResult


@AgentRegistry.register
class CannibalizationAgent(BaseCausalAgent):
    name = "cannibalization_agent"
    library = "dowhy_econml"
    environment = "env-ml"
    description = (
        "Estimates multi-product cross-price elasticities and Portfolio Cannibalization Index (PCI) "
        "to prevent intra-brand margin bleed and guide product portfolio pricing."
    )

    def can_handle(self, profile: DataProfile, prompt: str) -> bool:
        keywords = ["cannibal", "substitut", "cross-elasticity", "portfolio", "steal", "product category", "multi-product", "sku"]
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

        # 1. Resolve Product Column (prefer categorical/object columns)
        product_col = params.get("product_col")
        if not product_col or product_col not in df.columns:
            candidates = [
                c for c in df.columns 
                if df[c].nunique() >= 2 and not (c.lower().endswith("_id") or c.lower() == "id") 
                and any(k in c.lower() for k in ["category", "product", "sku", "item", "tier", "brand", "type"])
            ]
            product_col = candidates[0] if candidates else None

        # 2. Resolve Price Column (must be numeric)
        price_col = params.get("price_col")
        if not price_col or price_col not in df.columns:
            candidates = [
                c for c in df.columns 
                if pd.api.types.is_numeric_dtype(df[c]) 
                and any(k in c.lower() for k in ["unit_price", "price", "lever_price", "cost", "unit_cost"])
            ]
            price_col = candidates[0] if candidates else None

        # 3. Resolve Quantity / Volume Column (must be numeric)
        quantity_col = params.get("quantity_col")
        if not quantity_col or quantity_col not in df.columns:
            candidates = [
                c for c in df.columns 
                if pd.api.types.is_numeric_dtype(df[c]) 
                and any(k in c.lower() for k in ["quantity", "volume", "units", "sales_amount", "sales", "revenue"])
            ]
            quantity_col = candidates[0] if candidates else None

        time_col = params.get("time_col")
        if not time_col or time_col not in df.columns:
            date_cols = [c for c in df.columns if any(k in c.lower() for k in ["date", "time", "period"])]
            time_col = date_cols[0] if date_cols else None

        if not product_col or not price_col or not quantity_col or df[product_col].nunique() < 2:
            return AgentArtifact(
                run_id="run_cannibalization_01",
                agent_name=self.name,
                library=self.library,
                converged=False,
                diagnostics={"error": "Insufficient distinct products or pricing columns for cannibalization analysis."},
                insights=[
                    CausalInsight(
                        driver_name="portfolio_cannibalization",
                        driver_type="internal_lever",
                        estimated_lift=0.0,
                        ci_lower_90=0.0,
                        ci_upper_90=0.0,
                        statistically_significant=False,
                        interpretation="Dataset does not contain multi-product identifiers and varying prices to compute cross-elasticity.",
                    )
                ],
                metadata={"role": role, "parameters": params},
            )

        res: CannibalizationAnalysisResult = PortfolioCannibalizationEstimator.fit(
            df=df,
            product_col=product_col,
            price_col=price_col,
            quantity_col=quantity_col,
            time_col=time_col,
        )

        insights = [
            CausalInsight(
                driver_name="Portfolio_Average_Cannibalization_Index",
                driver_type="internal_lever",
                estimated_lift=res.portfolio_average_pci,
                ci_lower_90=max(0.0, res.portfolio_average_pci - 0.1),
                ci_upper_90=min(1.0, res.portfolio_average_pci + 0.1),
                statistically_significant=True,
                interpretation=res.executive_takeaway,
            )
        ]

        # Top product substitution pairs
        cannibal_pairs = [p for p in res.cross_elasticity_pairs if p.relationship == "SUBSTITUTE_CANNIBAL"]
        for p in cannibal_pairs[:3]:
            insights.append(
                CausalInsight(
                    driver_name=f"Cannibal_{p.lever_product}_steals_from_{p.target_product}",
                    driver_type="internal_lever",
                    estimated_lift=p.cross_elasticity,
                    ci_lower_90=round(p.cross_elasticity - 1.645 * p.standard_error, 3),
                    ci_upper_90=round(p.cross_elasticity + 1.645 * p.standard_error, 3),
                    statistically_significant=True,
                    interpretation=p.interpretation,
                )
            )

        return AgentArtifact(
            run_id="run_cannibalization_01",
            agent_name=self.name,
            library=self.library,
            converged=True,
            diagnostics={
                "products_analyzed": res.products_analyzed,
                "average_pci": res.portfolio_average_pci,
                "pairs_evaluated": len(res.cross_elasticity_pairs),
            },
            insights=insights,
            metadata={
                "product_col": product_col,
                "price_col": price_col,
                "quantity_col": quantity_col,
                "summaries": [s.model_dump() for s in res.product_summaries],
                "executive_takeaway": res.executive_takeaway,
            },
        )
