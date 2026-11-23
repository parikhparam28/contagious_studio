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
    ) -> Dict[str, Any]:
        """
        Executes the planned sequence of specialist agents and collects handoff artifacts.
        """
        profile = self.profile_dataset(data_path)
        if plan is None:
            plan = self.plan(profile, prompt)

        # 1. Circuit Breaker Pre-Flight Validation (Identifiability & Horizon)
        pre_report = CircuitBreakers.validate_data_and_plan(profile, plan)

        executed_artifacts: Dict[int, AgentArtifact] = {}
        divergences: List[str] = []
        current_data_path = data_path

        for step in plan.steps:
            agent_cls = AgentRegistry.get(step.agent_name)
            if not agent_cls:
                raise ValueError(f"Agent '{step.agent_name}' is not registered in AgentRegistry.")
            
            agent = agent_cls()

            # Resolve upstream artifact if this step consumes from a previous one
            upstream_art = None
            if step.consumes_from_step and step.consumes_from_step in executed_artifacts:
                upstream_art = executed_artifacts[step.consumes_from_step]

            # Execute the specialist agent on current (possibly sanitized) data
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

        # 2. Circuit Breaker Post-Flight Validation (MCMC Convergence, ESS, Divergences)
        post_report = CircuitBreakers.validate_posterior_diagnostics(executed_artifacts)

        # 3. Check for model divergence if a benchmark was included
        if plan.benchmark_included:
            divergences = self._check_divergence(executed_artifacts)

        return {
            "profile": profile,
            "plan": plan,
            "artifacts": executed_artifacts,
            "divergences": divergences,
            "pre_validation": pre_report,
            "post_validation": post_report,
            "summary": self._generate_summary(plan, executed_artifacts, divergences, pre_report, post_report),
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

        return "\n".join(lines)
