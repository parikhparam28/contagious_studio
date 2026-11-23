"""
tests/test_profiler.py - Unit Tests for Deterministic Data Profiler
"""

from pathlib import Path
from src.core.profiler import DataProfiler


def test_national_profiling():
    data_path = Path("data/processed/national_sales_events.csv")
    assert data_path.exists(), "National dataset must exist"
    
    profile = DataProfiler.profile(data_path)
    assert profile.n_observations == 104
    assert profile.frequency == "weekly"
    assert not profile.is_multi_geo
    assert profile.geo_count == 1
    assert "lever_paid_search" in profile.lever_columns
    assert "event_competitor_outage" in profile.event_columns
    assert profile.event_sparsity["event_competitor_outage"] > 0.90
    print("test_national_profiling passed!")


def test_multigeo_profiling():
    data_path = Path("data/processed/multigeo_sales_events.csv")
    assert data_path.exists(), "Multi-geo dataset must exist"
    
    profile = DataProfiler.profile(data_path)
    assert profile.n_observations == 624
    assert profile.is_multi_geo
    assert profile.geo_count == 6
    print("test_multigeo_profiling passed!")


if __name__ == "__main__":
    test_national_profiling()
    test_multigeo_profiling()
    print("All profiler tests passed successfully.")
