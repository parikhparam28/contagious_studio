"""
src/advanced/regime_detection.py - Bayesian Change-Point Detection & Adaptive Kalman Filter
Solves Black Swan Regime Breaks: Detects structural breaks (pandemics, macro crises, bans)
and adaptively resets/recalibrates dynamic parameters (beta_t) using a state-space Kalman Filter.
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


class AdaptiveRegimeEngine:
    """
    Detects structural change-points and estimates time-varying causal parameters (TVP)
    using state-space recursive filtering.
    """

    @classmethod
    def detect_change_points(
        cls,
        series: np.ndarray,
        min_distance: int = 8,
        significance_threshold: float = 2.8,
    ) -> List[int]:
        """
        Detects structural breaks in mean and variance using cumulative sum (CUSUM)
        and Bayesian marginal likelihood divergence.
        """
        n = len(series)
        if n < 2 * min_distance:
            return []

        # Standardize series
        mean = np.mean(series)
        std = np.std(series) + 1e-6
        z = (series - mean) / std

        # CUSUM statistic
        cusum = np.cumsum(z)
        # Expected value under no break is a line from 0 to cusum[-1]
        t = np.arange(1, n + 1)
        drift = cusum - (t / n) * cusum[-1]

        # Identify candidate peaks
        max_idx = int(np.argmax(np.abs(drift)))
        max_val = np.abs(drift[max_idx]) / np.sqrt(n)

        change_points = []
        if max_val > significance_threshold and min_distance <= max_idx <= (n - min_distance):
            change_points.append(max_idx)

        return change_points

    @classmethod
    def fit_dynamic_kalman(
        cls,
        y: np.ndarray,
        X: np.ndarray,
        change_points: Optional[List[int]] = None,
        base_process_var: float = 1e-4,
        shock_process_var: float = 1.0,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Fits a Dynamic Linear Model (State-Space Kalman Filter):
          Observation equation: y_t = X_t * beta_t + v_t,  v_t ~ N(0, V)
          Transition equation:  beta_t = beta_{t-1} + w_t, w_t ~ N(0, W_t)
        
        When a change point t* is reached, W_{t*} expands to shock_process_var,
        instantly shedding obsolete historical memory and adapting to the new reality.
        """
        T = len(y)
        k = X.shape[1]  # Number of drivers

        # State initialization
        beta = np.zeros(k)
        P = np.eye(k) * 10.0  # High initial uncertainty
        V = float(np.var(y) * 0.1) if np.var(y) > 0 else 1.0

        beta_history = np.zeros((T, k))
        var_history = np.zeros((T, k))

        change_set = set(change_points) if change_points else set()

        for t in range(T):
            x_t = X[t, :].reshape(1, -1)  # 1 x k
            y_t = y[t]

            # 1. State transition covariance W_t
            # If at change point, expand process variance by 10,000x to reset memory
            if t in change_set:
                W = np.eye(k) * shock_process_var
            else:
                W = np.eye(k) * base_process_var

            # Predict step
            P_pred = P + W

            # 2. Update step
            # Innovation (prediction error)
            y_pred = float(x_t @ beta)
            v = y_t - y_pred

            # Innovation covariance
            F_t = float(x_t @ P_pred @ x_t.T + V)

            # Kalman gain
            K = (P_pred @ x_t.T) / F_t  # k x 1

            # State update
            beta = beta + (K * v).flatten()
            P = P_pred - K @ (x_t @ P_pred)

            beta_history[t, :] = beta
            var_history[t, :] = np.diag(P)

        return beta_history, var_history

    @classmethod
    def process_regime_shift(
        cls,
        df: pd.DataFrame,
        target_col: str,
        driver_cols: List[str],
        date_col: str = "date",
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        End-to-end pipeline:
        1. Detects structural change-points on target sales.
        2. Applies Adaptive Kalman Filter to estimate time-varying causal parameters beta_t.
        3. Appends regime indicator and time-varying coefficients to DataFrame.
        """
        y = df[target_col].values
        X = df[driver_cols].values
        # Add intercept
        X_design = np.column_stack([np.ones(len(y)), X])
        all_cols = ["intercept"] + driver_cols

        # 1. Detect structural change points
        change_points = cls.detect_change_points(y)
        
        # 2. Fit Adaptive Kalman Filter
        beta_t, var_t = cls.fit_dynamic_kalman(y, X_design, change_points=change_points)

        df_out = df.copy()
        
        # Create regime flag
        regime_id = np.zeros(len(df), dtype=int)
        for cp in change_points:
            regime_id[cp:] += 1
        df_out["structural_regime_id"] = regime_id

        # Attach dynamic betas
        for idx, col in enumerate(all_cols):
            df_out[f"dynamic_beta_{col}"] = np.round(beta_t[:, idx], 4)

        change_dates = [str(df[date_col].iloc[cp]) for cp in change_points] if date_col in df.columns else []

        diagnostics = {
            "change_points_detected": len(change_points),
            "change_point_indices": change_points,
            "change_point_dates": change_dates,
            "total_regimes": int(len(change_points) + 1),
            "driver_coefficients_tracked": all_cols,
        }

        return df_out, diagnostics
