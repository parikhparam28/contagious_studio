"""
src/reliability/audit_engine.py - Vulnerability Prober & Enterprise System Auditor Engine
Continuously audits data, execution plans, and model artifacts for second-order causal failure modes.
"""

from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.core.schemas import AgentArtifact, DataProfile, ExecutionPlan
from src.reliability.sector_profiles import SECTOR_PROFILES, SectorDetector, SectorType


class AuditFinding(BaseModel):
    category: str
    severity: str  # "CRITICAL", "HIGH", "MEDIUM", "LOW"
    description: str
    vulnerable_component: str
    remediation_required: str


class VulnerabilityReport(BaseModel):
    detected_sector: SectorType
    sector_name: str
    findings: List[AuditFinding] = Field(default_factory=list)
    system_health_score: float = Field(100.0, description="0 to 100 reliability score")
    is_production_ready: bool = Field(True)


class VulnerabilityAuditEngine:
    """Probes the causal architecture across 6 advanced vulnerability vectors."""

    @classmethod
    def audit(
        cls,
        df: pd.DataFrame,
        profile: DataProfile,
        plan: ExecutionPlan,
        artifacts: Optional[Dict[int, AgentArtifact]] = None,
        sector_override: Optional[SectorType] = None,
    ) -> VulnerabilityReport:
        findings: List[AuditFinding] = []

        # 1. Sector Identification & Profile Alignment
        raw_sector = sector_override or SectorDetector.detect(list(df.columns))
        if raw_sector == "national_cpg" or "cpg" in str(raw_sector).lower():
            sector = "cpg_fmcg"
        elif raw_sector in SECTOR_PROFILES:
            sector = raw_sector
        else:
            sector = SectorDetector.detect(list(df.columns))
        sector_cfg = SECTOR_PROFILES.get(sector, SECTOR_PROFILES["general_retail"])

        # Check: Missing critical sector instrumentation
        if sector_cfg.requires_acv and not profile.has_distribution_shifts and "acv_pct" not in df.columns:
            findings.append(
                AuditFinding(
                    category="Sector Instrumentation Gap",
                    severity="HIGH",
                    description=(
                        f"Sector '{sector_cfg.sector_name}' strongly requires physical distribution (ACV) tracking, "
                        "but no ACV/store count columns were detected. High risk of misattributing store expansion to media."
                    ),
                    vulnerable_component="Data Ingestion",
                    remediation_required="Inject synthetic distribution proxy or request ACV logs from trade marketing.",
                )
            )

        if sector_cfg.requires_buybox and not profile.has_buybox_issues and "buybox_share" not in df.columns:
            findings.append(
                AuditFinding(
                    category="Sector Instrumentation Gap",
                    severity="MEDIUM",
                    description=(
                        f"Sector '{sector_cfg.sector_name}' frequently suffers from Amazon/Marketplace 3P Buy Box loss. "
                        "No Buy Box share column found; media effectiveness during stockouts may be misestimated."
                    ),
                    vulnerable_component="Data Ingestion",
                    remediation_required="Add marketplace Buy Box share telemetry.",
                )
            )

        # 2. Factor Purity & Semantic Contamination Check
        if "latent_unobserved_shock_factor" in df.columns:
            f_series = df["latent_unobserved_shock_factor"].fillna(0).values
            for lever in profile.lever_columns:
                if lever in df.columns and pd.api.types.is_numeric_dtype(df[lever]):
                    lever_vals = df[lever].fillna(0).values
                    corr = float(np.corrcoef(f_series, lever_vals)[0, 1])
                    if not np.isnan(corr) and abs(corr) > 0.35:
                        findings.append(
                            AuditFinding(
                                category="Factor Semantic Contamination",
                                severity="HIGH",
                                description=(
                                    f"Latent shock factor F_t has significant correlation (|r| = {abs(corr):.2f}) "
                                    f"with internal lever '{lever}'. Internal company actions have leaked into the latent factor, "
                                    "risking credit theft from internal campaigns."
                                ),
                                vulnerable_component="DynamicFactorEngine (FAVAR)",
                                remediation_required=f"Orthogonalize F_t with respect to '{lever}' via Gram-Schmidt projection.",
                            )
                        )

        # 3. Exploration Starvation / Optimization Death Spiral
        for lever in profile.lever_columns:
            if lever in df.columns and pd.api.types.is_numeric_dtype(df[lever]):
                series = df[lever].values
                mean_val = float(np.mean(series))
                std_val = float(np.std(series))
                zero_count = int(np.sum(series <= 1e-4))
                
                # Check if spend variance is near-zero or if spend was zeroed out for > 20% of dataset
                if mean_val > 0 and (std_val / mean_val) < 0.08:
                    findings.append(
                        AuditFinding(
                            category="Exploration Starvation",
                            severity="MEDIUM",
                            description=(
                                f"Lever '{lever}' has near-zero empirical variance (std/mean = {std_val/mean_val:.3f}). "
                                "Model cannot measure elasticity curves due to flat historical allocation."
                            ),
                            vulnerable_component="Budget Allocator / Optimizer",
                            remediation_required=f"Enforce an exploration variance pulse on '{lever}' (Epsilon-greedy reserve).",
                        )
                    )
                elif len(series) > 0 and (zero_count / len(series)) > 0.40:
                    findings.append(
                        AuditFinding(
                            category="Channel Starvation Death Spiral",
                            severity="HIGH",
                            description=(
                                f"Lever '{lever}' is zeroed out for {zero_count}/{len(series)} periods ({zero_count/len(series)*100:.1f}%). "
                                "Risk of permanently concluding the channel is dead due to lack of experimental observation."
                            ),
                            vulnerable_component="Budget Allocator",
                            remediation_required="Mandate an exploratory budget reserve to re-test marginal elasticity.",
                        )
                    )

        # 4. Kalman Beta Volatility & Noise Over-Tracking
        if artifacts:
            for art in artifacts.values():
                if art.agent_name == "regime_shift_agent":
                    # Check dynamic beta columns in metadata/dataframe
                    for col in df.columns:
                        if col.startswith("dynamic_beta_"):
                            b_vals = df[col].values
                            b_mean = np.mean(b_vals)
                            b_std = np.std(b_vals)
                            cv = abs(b_std / b_mean) if abs(b_mean) > 1e-6 else 0
                            if cv > 2.0:
                                findings.append(
                                    AuditFinding(
                                        category="Kalman Noise Over-Tracking",
                                        severity="MEDIUM",
                                        description=(
                                            f"Dynamic parameter '{col}' has high coefficient of variation (CV = {cv:.2f}). "
                                            "The state-space filter is over-tracking weekly random noise as permanent parameter shifts."
                                        ),
                                        vulnerable_component="AdaptiveRegimeEngine",
                                        remediation_required="Apply Bayesian shrinkage / exponential smoothing to dynamic beta trajectories.",
                                    )
                                )

        # 5. Goodhart's Law & Spend Hoarding (Campaign timing gaming)
        if "date" in df.columns and len(profile.lever_columns) > 0:
            # Check if spend is tightly correlated with annual seasonality
            t = np.arange(len(df))
            fourier_proxy = np.sin(2 * np.pi * t / 52.14)
            for lever in profile.lever_columns:
                if lever in df.columns and pd.api.types.is_numeric_dtype(df[lever]):
                    corr = float(np.corrcoef(df[lever].fillna(0).values, fourier_proxy)[0, 1])
                    if not np.isnan(corr) and corr > 0.65:
                        findings.append(
                            AuditFinding(
                                category="Goodhart's Law Spend Hoarding",
                                severity="LOW",
                                description=(
                                    f"Lever '{lever}' exhibits high correlation ({corr:.2f}) with natural annual seasonality. "
                                    "Human teams may be concentrating budgets during organic surges, risking over-attribution."
                                ),
                                vulnerable_component="Human Campaign Planning",
                                remediation_required="Validate lever with randomized off-peak lift experiments.",
                            )
                        )

        # Compute Reliability Score
        score = 100.0
        for f in findings:
            if f.severity == "CRITICAL":
                score -= 30.0
            elif f.severity == "HIGH":
                score -= 15.0
            elif f.severity == "MEDIUM":
                score -= 8.0
            elif f.severity == "LOW":
                score -= 3.0
        score = max(0.0, score)

        return VulnerabilityReport(
            detected_sector=sector,
            sector_name=sector_cfg.sector_name,
            findings=findings,
            system_health_score=round(score, 1),
            is_production_ready=score >= 70.0,
        )
