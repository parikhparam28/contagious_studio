"""
src/advanced/staggered_did.py - Staggered Difference-in-Differences (Callaway & Sant'Anna 2021)
Implements robust group-time average treatment effects ATT(g, t) and pre-trend parallel testing
avoiding negative weighting bias of two-way fixed effects under staggered policy adoption.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
import scipy.stats as stats


class GroupTimeATT(BaseModel):
    """Estimated treatment effect for cohort g at time t."""
    cohort_time: str = Field(..., description="First treatment adoption period for cohort g")
    evaluation_time: str = Field(..., description="Observation period t")
    event_time: int = Field(..., description="Periods since first adoption (t - g)")
    estimated_att: float
    standard_error: float
    p_value: float
    ci_90: Tuple[float, float]
    is_post_treatment: bool


class DynamicEventEffect(BaseModel):
    """Aggregated dynamic event-study effect at relative time e = t - g."""
    relative_period: int = Field(..., description="Event time: e < 0 is pre-treatment, e >= 0 is post-treatment")
    estimated_effect: float
    standard_error: float
    ci_90: Tuple[float, float]
    p_value: float
    is_statistically_significant: bool


class StaggeredDiDResult(BaseModel):
    """Complete diagnostic and estimation result from Staggered DiD."""
    target_column: str
    unit_column: str
    time_column: str
    treatment_column: str
    overall_att: float
    ci_90: Tuple[float, float]
    p_value: float
    is_statistically_significant: bool
    
    # Pre-trend diagnostics
    parallel_trends_passed: bool = Field(..., description="True if pre-treatment effects are indistinguishable from 0 (p >= 0.05)")
    parallel_trends_p_value: float
    parallel_trends_chi2: float
    
    # Granular estimates
    group_time_effects: List[GroupTimeATT]
    dynamic_event_study: List[DynamicEventEffect]
    executive_takeaway: str


class StaggeredDiDEstimator:
    """
    Executes Callaway & Sant'Anna (2021) group-time ATT estimation on panel data.
    """

    @classmethod
    def fit(
        cls,
        df: pd.DataFrame,
        target_col: str,
        unit_col: str,
        time_col: str,
        treatment_col: str,
    ) -> StaggeredDiDResult:
        data = df.dropna(subset=[target_col, unit_col, time_col, treatment_col]).copy()
        
        # Sort by unit and time
        data[time_col] = data[time_col].astype(str)
        sorted_times = sorted(data[time_col].unique())
        time_to_idx = {t: idx for idx, t in enumerate(sorted_times)}
        data["_t_idx"] = data[time_col].map(time_to_idx)

        # Determine adoption time G_i for each unit
        # G_i is the earliest time index where treatment_col > 0. If never treated, G_i = inf.
        treated_rows = data[data[treatment_col] > 0]
        if treated_rows.empty:
            raise ValueError("No treated observations found in treatment_col.")

        first_treat = treated_rows.groupby(unit_col)["_t_idx"].min().to_dict()
        all_units = data[unit_col].unique()
        data["_g_idx"] = data[unit_col].map(lambda u: first_treat.get(u, float("inf")))

        # Cohorts are the distinct adoption times (excluding inf)
        unique_cohorts = sorted([c for c in data["_g_idx"].unique() if c != float("inf")])
        if not unique_cohorts:
            raise ValueError("No valid adoption cohorts identified for Staggered DiD.")

        # Estimate group-time ATT(g, t)
        group_time_list: List[GroupTimeATT] = []
        event_time_estimates: Dict[int, List[Tuple[float, float]]] = {}

        for g in unique_cohorts:
            # Base period for cohort g is g - 1
            base_t = g - 1
            if base_t < 0:
                continue  # Cannot evaluate if treated in period 0 without baseline

            for t_idx, t_val in enumerate(sorted_times):
                # Control group: units not yet treated by time t (g_i > t) or never treated
                control_mask = (data["_g_idx"] > t_idx) & (data["_t_idx"].isin([base_t, t_idx]))
                cohort_mask = (data["_g_idx"] == g) & (data["_t_idx"].isin([base_t, t_idx]))

                df_cohort = data[cohort_mask]
                df_control = data[control_mask]

                # Need both baseline and evaluation period for cohort
                c_base = df_cohort[df_cohort["_t_idx"] == base_t][target_col].values
                c_eval = df_cohort[df_cohort["_t_idx"] == t_idx][target_col].values

                ctrl_base = df_control[df_control["_t_idx"] == base_t][target_col].values
                ctrl_eval = df_control[df_control["_t_idx"] == t_idx][target_col].values

                if len(c_base) == 0 or len(c_eval) == 0 or len(ctrl_base) == 0 or len(ctrl_eval) == 0:
                    continue

                delta_cohort = np.mean(c_eval) - np.mean(c_base)
                delta_ctrl = np.mean(ctrl_eval) - np.mean(ctrl_base)
                att_gt = float(delta_cohort - delta_ctrl)

                # Variance estimation via two-sample delta difference
                var_c = (np.var(c_eval) / max(1, len(c_eval))) + (np.var(c_base) / max(1, len(c_base)))
                var_ctrl = (np.var(ctrl_eval) / max(1, len(ctrl_eval))) + (np.var(ctrl_base) / max(1, len(ctrl_base)))
                se_gt = float(np.sqrt(max(1e-6, var_c + var_ctrl)))

                z_stat = att_gt / se_gt if se_gt > 0 else 0.0
                p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z_stat))))
                z_90 = 1.645
                ci_90 = (round(att_gt - z_90 * se_gt, 3), round(att_gt + z_90 * se_gt, 3))

                event_k = int(t_idx - g)
                is_post = bool(event_k >= 0)

                g_time_str = sorted_times[int(g)]
                group_time_list.append(
                    GroupTimeATT(
                        cohort_time=g_time_str,
                        evaluation_time=t_val,
                        event_time=event_k,
                        estimated_att=round(att_gt, 3),
                        standard_error=round(se_gt, 3),
                        p_value=round(p_val, 4),
                        ci_90=ci_90,
                        is_post_treatment=is_post,
                    )
                )

                if event_k not in event_time_estimates:
                    event_time_estimates[event_k] = []
                event_time_estimates[event_k].append((att_gt, se_gt))

        # Dynamic Event-Study Aggregation (averaging across cohorts by relative event time e)
        dynamic_effects: List[DynamicEventEffect] = []
        pre_event_effects = []
        pre_event_vars = []

        for e_k in sorted(event_time_estimates.keys()):
            pairs = event_time_estimates[e_k]
            # Inverse-variance or equal weighting across cohorts
            weights = [1.0 / max(1e-4, se ** 2) for _, se in pairs]
            w_sum = sum(weights)
            eff_e = sum(eff * w for (eff, _), w in zip(pairs, weights)) / w_sum
            se_e = float(np.sqrt(1.0 / w_sum))

            z_e = eff_e / se_e if se_e > 0 else 0.0
            p_e = float(2.0 * (1.0 - stats.norm.cdf(abs(z_e))))
            ci_e = (round(eff_e - 1.645 * se_e, 3), round(eff_e + 1.645 * se_e, 3))

            dynamic_effects.append(
                DynamicEventEffect(
                    relative_period=e_k,
                    estimated_effect=round(eff_e, 3),
                    standard_error=round(se_e, 3),
                    ci_90=ci_e,
                    p_value=round(p_e, 4),
                    is_statistically_significant=bool(p_e < 0.10),
                )
            )

            if e_k < 0:
                pre_event_effects.append(eff_e)
                pre_event_vars.append(se_e ** 2)

        # Pre-treatment Parallel Trends Test
        if pre_event_effects:
            chi2_stat = float(sum((eff ** 2) / max(1e-6, var) for eff, var in zip(pre_event_effects, pre_event_vars)))
            df_chi2 = len(pre_event_effects)
            p_parallel = float(1.0 - stats.chi2.cdf(chi2_stat, df=df_chi2))
            passed_parallel = bool(p_parallel >= 0.05)
        else:
            chi2_stat = 0.0
            p_parallel = 1.0
            passed_parallel = True

        # Overall Post-Treatment ATT
        post_atts = [gt.estimated_att for gt in group_time_list if gt.is_post_treatment]
        post_ses = [gt.standard_error for gt in group_time_list if gt.is_post_treatment]
        if post_atts:
            overall_att = float(np.mean(post_atts))
            pooled_se = float(np.sqrt(np.mean([s ** 2 for s in post_ses]) / len(post_atts)))
        else:
            overall_att = 0.0
            pooled_se = 1.0

        z_all = overall_att / pooled_se if pooled_se > 0 else 0.0
        p_all = float(2.0 * (1.0 - stats.norm.cdf(abs(z_all))))
        ci_all = (round(overall_att - 1.645 * pooled_se, 3), round(overall_att + 1.645 * pooled_se, 3))
        is_sig_all = bool(p_all < 0.10)

        takeaway = (
            f"Staggered DiD estimated an overall average treatment effect on the treated (ATT) of "
            f"{overall_att:+.3f} (90% CI: [{ci_all[0]:.3f}, {ci_all[1]:.3f}], p = {p_all:.3f}). "
            f"Pre-treatment parallel trends assumption: {'PASSED ✓ (p = ' + str(round(p_parallel, 3)) + ' >= 0.05)' if passed_parallel else 'VIOLATED ⚠️ (p = ' + str(round(p_parallel, 3)) + ' < 0.05)'}."
        )

        return StaggeredDiDResult(
            target_column=target_col,
            unit_column=unit_col,
            time_column=time_col,
            treatment_column=treatment_col,
            overall_att=round(overall_att, 3),
            ci_90=ci_all,
            p_value=round(p_all, 4),
            is_statistically_significant=is_sig_all,
            parallel_trends_passed=passed_parallel,
            parallel_trends_p_value=round(p_parallel, 4),
            parallel_trends_chi2=round(chi2_stat, 2),
            group_time_effects=group_time_list,
            dynamic_event_study=dynamic_effects,
            executive_takeaway=takeaway,
        )
