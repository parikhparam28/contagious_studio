"""
main.py - Interactive CLI Entrypoint for the Causal Multi-Agent System
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.agents.base import AgentRegistry
from src.agents.router.supervisor import CausalSupervisorAgent
import src.agents.specialists  # Register all agents


def main():
    parser = argparse.ArgumentParser(
        description="Contagious: Causal Multi-Agent Sales & External Event Intelligence System"
    )
    parser.add_argument(
        "--data",
        "-d",
        type=str,
        default="data/processed/national_sales_events.csv",
        help="Path to sales & events dataset (CSV or Parquet)",
    )
    parser.add_argument(
        "--prompt",
        "-p",
        type=str,
        default="What was the exact causal lift from the competitor outage in June 2025, and how did our ad spend perform?",
        help="Analytical goal or question",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Only display data profile and the planned agent execution blueprint without executing steps",
    )
    parser.add_argument(
        "--sector",
        "-s",
        type=str,
        default=None,
        choices=["cpg_fmcg", "ecommerce_d2c", "b2b_saas", "automotive_durables", "fintech_finance", "general_retail"],
        help="Target enterprise sector (auto-detected if omitted)",
    )
    parser.add_argument(
        "--audit-heal",
        action="store_true",
        help="Execute proactive Red-Team vulnerability audit and automated self-healing remediation",
    )
    parser.add_argument(
        "--list-agents",
        action="store_true",
        help="List all registered specialist agents",
    )

    args = parser.parse_args()

    if args.list_agents:
        print("\nRegistered Specialist Causal Agents:")
        print("=" * 70)
        for name, meta in AgentRegistry.list_agents().items():
            print(f"- {name} [{meta['library']}] (Env: {meta['environment']}):")
            print(f"  {meta['description']}\n")
        return

    print("\n" + "=" * 70)
    print("CONTAGIOUS: CAUSAL MULTI-AGENT INTELLIGENCE SYSTEM")
    print("=" * 70)
    print(f"Dataset : {args.data}")
    print(f"Prompt  : {args.prompt}")
    print("-" * 70)

    supervisor = CausalSupervisorAgent()

    # Step 1: Profile Data
    print("\n[Stage 1] Profiling Dataset...")
    profile = supervisor.profile_dataset(args.data)
    print(f"✓ Observations : {profile.n_observations} rows ({profile.frequency} cadence)")
    print(f"✓ Timespan     : {profile.date_min} to {profile.date_max} ({profile.duration_days} days)")
    print(f"✓ Geos         : {profile.geo_count} region(s) (Multi-Geo: {profile.is_multi_geo})")
    print(f"✓ Levers ({len(profile.lever_columns)}) : {', '.join(profile.lever_columns)}")
    print(f"✓ Events ({len(profile.event_columns)}) : {', '.join(profile.event_columns)}")
    if profile.high_collinearity:
        print(f"⚠️ High Collinearity Detected in pairs: {profile.collinear_pairs}")

    # Step 2: Formulate Routing & Execution Plan
    print("\n[Stage 2] Routing & Agent Combination Plan...")
    plan = supervisor.plan(profile, args.prompt)
    print(f"✓ Primary Architecture : {plan.primary_architecture}")
    print(f"✓ Planned Steps Count  : {len(plan.steps)}")
    print(f"✓ Complexity Rating    : {plan.estimated_complexity.upper()}\n")

    print("Execution Sequence:")
    for step in plan.steps:
        handoff = f" (Consumes Step {step.consumes_from_step} -> {step.handoff_type})" if step.consumes_from_step else ""
        print(f"  Step {step.step_order}: [{step.agent_name} ({step.library}) on {step.environment}]{handoff}")
        print(f"         Role: {step.role}")

    if args.plan_only:
        print("\nPlan formulation complete (--plan-only enabled).")
        return

    # Step 3: Execute Orchestrated Pipeline
    print("\n[Stage 3] Executing Multi-Agent Pipeline...")
    result = supervisor.run_pipeline(
        args.data,
        args.prompt,
        plan=plan,
        audit_and_heal=args.audit_heal,
        sector=args.sector,
    )

    print("\n" + "=" * 70)
    print("EXECUTIVE CAUSAL SYNTHESIS REPORT")
    print("=" * 70)
    print(result["summary"])
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
