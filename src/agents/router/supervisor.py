"""
src/agents/router/supervisor.py - The Causal Supervisor and Router Agent
Profiles sales data, parses user analytical intent, constructs the execution plan, and orchestrates specialist agents.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import pandas as pd

from src.agents.base import AgentRegistry
from src.agents.router.rules import CausalRoutingRules
from src.core.profiler import DataProfiler
from src.core.circuit_breakers import CircuitBreakers, ValidationReport
from src.core.schemas import AgentArtifact, DataProfile, ExecutionPlan, PlanStep


class CausalSupervisorAgent:
    """
    Diagnostic-First Supervisor Agent for Causal Sales & External Event Modeling.
    Selects, orders, and connects specialized agents based on hard data profiling + user prompt.
    """

    def __init__(self, name: str = "causal_supervisor"):
        self.name = name

    def profile_dataset(
        self,
        data_or_path: Union[str, Path, pd.DataFrame],
        date_col: Optional[str] = None,
        target_col: Optional[str] = None,
        geo_col: Optional[str] = None,
    ) -> DataProfile:
        """Runs the deterministic profiler on the dataset."""
        return DataProfiler.profile(
            data_or_path=data_or_path,
            date_col=date_col,
            target_col=target_col,
            geo_col=geo_col,
        )

    def plan(
        self,
        profile: DataProfile,
        prompt: str,
        use_llm: bool = False,
    ) -> ExecutionPlan:
        """
        Creates an ExecutionPlan.
        Uses deterministic expert rules by default; can augment with LLM if requested.
        """
        # Always run deterministic routing matrix as primary/fallback
        plan = CausalRoutingRules.evaluate(profile, prompt)

        if use_llm:
            try:
                # Optional LLM refinement if langchain/openai is installed and configured
                from langchain_openai import ChatOpenAI
                from src.agents.router.prompts import ROUTER_SYSTEM_PROMPT
                
                llm = ChatOpenAI(model="gpt-4o", temperature=0)
                planner = llm.with_structured_output(ExecutionPlan)
                llm_prompt = (
                    f"User Question: {prompt}\n"
                    f"Data Profile:\n{profile.model_dump_json(indent=2)}"
                )
                llm_plan = planner.invoke([
                    {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
                    {"role": "user", "content": llm_prompt}
                ])
                if isinstance(llm_plan, ExecutionPlan):
                    return llm_plan
            except Exception as e:
                # Fallback to deterministic rules if LLM is unavailable
                pass

        return plan

    def run_pipeline(
        self,
        data_path: str,
        prompt: str,
        plan: Optional[ExecutionPlan] = None,
        audit_and_heal: bool = False,
        sector: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes the planned sequence of specialist agents, with optional
        proactive vulnerability auditing and self-healing.
        """
        profile = self.profile_dataset(data_path)
        if plan is None:
            plan = self.plan(profile, prompt)

        # 1. Circuit Breaker Pre-Flight Validation (Identifiability & Horizon)
        pre_report = CircuitBreakers.validate_data_and_plan(profile, plan)

        executed_artifacts: Dict[int, AgentArtifact] = {}
        divergences: List[str] = []
        current_data_path = data_path
        audit_artifact: Optional[AgentArtifact] = None
        healing_artifact: Optional[AgentArtifact] = None

        # 2. Proactive Closed-Loop Audit & Self-Healing (if enabled or requested)
        if audit_and_heal or any(k in prompt.lower() for k in ["audit", "heal", "remediate", "reliable", "sector"]):
            auditor_cls = AgentRegistry.get("system_auditor_agent")
            healer_cls = AgentRegistry.get("self_healer_agent")
            if auditor_cls and healer_cls:
                auditor = auditor_cls()
                audit_artifact = auditor.execute(
                    data_path=current_data_path,
                    role="Proactive Vulnerability Audit across Industry Sector",
                    parameters={"sector": sector},
                )
                healer = healer_cls()
                healing_artifact = healer.execute(
                    data_path=current_data_path,
                    role="Automated Causal Pipeline Remediation",
                    upstream_artifact=audit_artifact,
                    parameters={"sector": sector},
                )
                # Switch pipeline input to the self-healed, sanitized production dataset
                healed_path = healing_artifact.metadata.get("sanitized_data_path")
                if healed_path and Path(healed_path).exists():
                    current_data_path = healed_path

        for step in plan.steps:
            agent_cls = AgentRegistry.get(step.agent_name)
            if not agent_cls:
                raise ValueError(f"Agent '{step.agent_name}' is not registered in AgentRegistry.")
            
            agent = agent_cls()

            # Resolve upstream artifact if this step consumes from a previous one
            upstream_art = None
            if step.consumes_from_step and step.consumes_from_step in executed_artifacts:
                upstream_art = executed_artifacts[step.consumes_from_step]

            # Execute the specialist agent on current (possibly sanitized/healed) data
            artifact = agent.execute(
                data_path=current_data_path,
                role=step.role,
                upstream_artifact=upstream_art,
                parameters=step.parameters,
            )
            executed_artifacts[step.step_order] = artifact

            # If sentinel sanitization produced an unconfounded dataset, hand it to downstream models
            if step.agent_name == "structural_sentinel_agent":
                sanitized_path = artifact.metadata.get("sanitized_data_path")
                if sanitized_path and Path(sanitized_path).exists():
                    current_data_path = sanitized_path

        # 3. Circuit Breaker Post-Flight Validation (MCMC Convergence, ESS, Divergences)
        post_report = CircuitBreakers.validate_posterior_diagnostics(executed_artifacts)

        # 4. Check for model divergence if a benchmark was included
        if plan.benchmark_included:
            divergences = self._check_divergence(executed_artifacts)

        # 5. Placebo & Robustness Refutation Battery
        refutation_suite = None
        try:
            from src.core.refuters import CausalRobustnessAuditor
            df_ref = pd.read_csv(current_data_path) if str(current_data_path).endswith(".csv") else pd.read_parquet(current_data_path)
            cand_treatments = [c for c in profile.lever_columns if c in df_ref.columns and pd.api.types.is_numeric_dtype(df_ref[c])]
            if cand_treatments and profile.target_column in df_ref.columns:
                refutation_suite = CausalRobustnessAuditor.audit_robustness(
                    df=df_ref,
                    target_col=profile.target_column,
                    treatment_col=cand_treatments[0],
                    control_cols=[c for c in profile.control_columns if c in df_ref.columns],
                )
        except Exception:
            refutation_suite = None

        return {
            "profile": profile,
            "plan": plan,
            "artifacts": executed_artifacts,
            "divergences": divergences,
            "pre_validation": pre_report,
            "post_validation": post_report,
            "refutation_suite": refutation_suite,
            "audit_artifact": audit_artifact,
            "healing_artifact": healing_artifact,
            "summary": self._generate_summary(
                plan, executed_artifacts, divergences, pre_report, post_report, audit_artifact, healing_artifact, refutation_suite
            ),
        }

    def _check_divergence(self, artifacts: Dict[int, AgentArtifact]) -> List[str]:
        """Detects whether frequentist/ridge baseline diverges from Bayesian posterior mean."""
        divergence_notes = []
        bayes_art = next((a for a in artifacts.values() if a.library in ["pymc_marketing", "google_meridian"]), None)
        benchmark_art = next((a for a in artifacts.values() if a.library == "robynpy"), None)

        if bayes_art and benchmark_art:
            bayes_drivers = {ins.driver_name: ins.estimated_lift for ins in bayes_art.insights}
            bench_drivers = {ins.driver_name: ins.estimated_lift for ins in benchmark_art.insights}

            for driver, bayes_val in bayes_drivers.items():
                if driver in bench_drivers:
                    bench_val = bench_drivers[driver]
                    diff_pct = abs(bayes_val - bench_val) / max(abs(bayes_val), 1.0)
                    if diff_pct > 0.20:
                        divergence_notes.append(
                            f"Divergence detected on '{driver}': Bayesian mean = {bayes_val:,.1f}, "
                            f"Robyn Ridge = {bench_val:,.1f} ({diff_pct*100:.1f}% divergence). "
                            "Check for multicollinearity or prior dominance."
                        )
                    else:
                        divergence_notes.append(
                            f"Strong agreement on '{driver}': Bayesian ({bayes_val:,.1f}) "
                            f"and Robyn ({bench_val:,.1f}) within {diff_pct*100:.1f}%."
                        )
        return divergence_notes

    def _generate_summary(
        self,
        plan: ExecutionPlan,
        artifacts: Dict[int, AgentArtifact],
        divergences: List[str],
        pre_report: Optional[ValidationReport] = None,
        post_report: Optional[ValidationReport] = None,
        audit_artifact: Optional[AgentArtifact] = None,
        healing_artifact: Optional[AgentArtifact] = None,
        refutation_suite: Optional[Any] = None,
    ) -> str:
        """Formats an executive summary of the multi-agent causal insights."""
        lines = [
            "# Multi-Agent Causal Insight Summary",
            f"**Primary Architecture**: {plan.primary_architecture}",
            f"**Pipeline Complexity**: {plan.estimated_complexity.upper()}",
            "\n### Orchestrated Agent Steps:",
        ]
        for step in plan.steps:
            art = artifacts.get(step.step_order)
            status = "✓ Converged" if art and art.converged else "Pending"
            lines.append(f"- Step {step.step_order} [{step.agent_name} ({step.library})]: {step.role} -> {status}")

        # Proactive Audit & Self-Healing Status
        if audit_artifact and healing_artifact:
            diag_a = audit_artifact.diagnostics
            diag_h = healing_artifact.diagnostics
            lines.append("\n### Proactive System Audit & Self-Healing:")
            lines.append(f"- **Industry Sector**: {diag_a.get('sector_name')} (Score: {diag_a.get('system_health_score')}/100)")
            lines.append(f"- **Vulnerabilities Audited**: {diag_a.get('findings_count')} issue(s) detected across 6 vectors")
            for ins in audit_artifact.insights:
                lines.append(f"  *Audit: {ins.driver_name} - {ins.interpretation}*")
            lines.append(f"- **Self-Healing Actions**: {diag_h.get('actions_count')} programmatic repair(s) executed")
            for ins in healing_artifact.insights:
                lines.append(f"  *Remedy: {ins.driver_name} - {ins.interpretation}*")

        lines.append("\n### Quantified Causal Findings:")
        for step_order, art in artifacts.items():
            for ins in art.insights:
                window_str = f" ({ins.date_window[0]} to {ins.date_window[1]})" if ins.date_window else ""
                lines.append(
                    f"- **{ins.driver_name}**{window_str}: Mean Lift = {ins.estimated_lift:+,.1f} "
                    f"[90% CI: {ins.ci_lower_90:+,.1f}, {ins.ci_upper_90:+,.1f}]"
                )
                if ins.interpretation:
                    lines.append(f"  *Insight: {ins.interpretation}*")

        # Econometric Safety & Circuit-Breaker Status
        lines.append("\n### Econometric Quality & Circuit-Breaker Status:")
        if pre_report:
            status_pre = "✓ PASSED" if pre_report.passed else "⚠️ FAILED"
            lines.append(f"- **Identifiability & Horizon Gate**: {status_pre}")
            for err in pre_report.critical_errors:
                lines.append(f"  *CRITICAL: {err}*")
            for warn in pre_report.warnings:
                lines.append(f"  *Note: {warn}*")

        if post_report:
            status_post = "✓ PASSED (R-hat < 1.05, ESS >= 300)" if post_report.passed else "❌ FAILED (Convergence/ESS Issue)"
            lines.append(f"- **MCMC Convergence & Numerical Gate**: {status_post}")
            for err in post_report.critical_errors:
                lines.append(f"  *CRITICAL: {err}*")
            for warn in post_report.warnings:
                lines.append(f"  *Note: {warn}*")

        if divergences:
            lines.append("\n### Model Triangulation & Cross-Checks:")
            for div in divergences:
                lines.append(f"- {div}")

        # Automated Placebo & Robustness Bounds
        if refutation_suite:
            lines.append("\n### Causal Refutation & Sensitivity Bounds:")
            lines.append(f"- **Robustness Battery**: {refutation_suite.executive_robustness_summary}")
            lines.append(f"  *Placebo Refutation: {refutation_suite.placebo_test.verdict}*")
            lines.append(f"  *Sensitivity Analysis: {refutation_suite.sensitivity_bounds.interpretation}*")

        return "\n".join(lines)
