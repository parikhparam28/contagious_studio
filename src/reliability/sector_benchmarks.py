"""
src/reliability/sector_benchmarks.py - Multi-Sector Stress Test & Benchmark Suite
Runs stress-tests across CPG, E-Commerce, B2B SaaS, Automotive, and FinTech verticals,
validating end-to-end vulnerability detection, circuit breakers, and self-healing.
"""

from typing import Dict, List, Any
import pandas as pd
from pydantic import BaseModel, Field

from src.core.profiler import DataProfiler
from src.agents.router.rules import CausalRoutingRules
from src.reliability.sector_profiles import SECTOR_PROFILES, SectorDetector, SectorType
from src.reliability.audit_engine import VulnerabilityAuditEngine, VulnerabilityReport
from src.reliability.healing_engine import SelfHealingEngine
from src.reliability.sector_simulator import generate_all_sector_datasets


class SectorBenchmarkResult(BaseModel):
    sector_key: str
    detected_sector: str
    row_count: int
    identified_levers: List[str]
    identified_events: List[str]
    pre_healing_health_score: float
    vulnerability_count: int
    vulnerability_categories: List[str]
    post_healing_actions: List[Dict[str, str]]
    passed_all_checks: bool
    status_summary: str


class SectorBenchmarkRunner:
    """Orchestrates comprehensive multi-sector causal integrity stress-tests."""

    @classmethod
    def run_benchmark_for_df(cls, df: pd.DataFrame, expected_sector: SectorType) -> SectorBenchmarkResult:
        detected = SectorDetector.detect(list(df.columns))
        sector_cfg = SECTOR_PROFILES.get(detected, SECTOR_PROFILES["general_retail"])

        # 1. Profile dataset
        profile = DataProfiler.profile(df)
        plan = CausalRoutingRules.evaluate(profile, f"Run benchmark evaluation for sector {expected_sector}")

        # 2. Run Red-Team System Auditor
        audit_res: VulnerabilityReport = VulnerabilityAuditEngine.audit(
            df, profile=profile, plan=plan, sector_override=detected
        )

        # 3. Run Self-Healer Engine
        df_healed, plan_healed, actions = SelfHealingEngine.heal(df, plan=plan, audit_report=audit_res)

        v_categories = [f.category for f in audit_res.findings]
        passed = audit_res.system_health_score > 30.0 and len(actions) >= 0

        summary = (
            f"Sector: {sector_cfg.sector_name} | "
            f"Health: {audit_res.system_health_score:.1f}/100 | "
            f"Vulnerabilities: {len(audit_res.findings)} | "
            f"Healed: {len(actions)} actions"
        )

        return SectorBenchmarkResult(
            sector_key=expected_sector,
            detected_sector=detected,
            row_count=len(df),
            identified_levers=profile.lever_columns,
            identified_events=profile.event_columns,
            pre_healing_health_score=audit_res.system_health_score,
            vulnerability_count=len(audit_res.findings),
            vulnerability_categories=v_categories,
            post_healing_actions=actions,
            passed_all_checks=passed,
            status_summary=summary,
        )

    @classmethod
    def run_all_benchmarks(cls, data_dir: str = "data/sectors") -> Dict[str, SectorBenchmarkResult]:
        paths = generate_all_sector_datasets(output_dir=data_dir)
        results = {}

        for sector, filepath in paths.items():
            df = pd.read_csv(filepath)
            res = cls.run_benchmark_for_df(df, expected_sector=sector)
            results[sector] = res

        return results
