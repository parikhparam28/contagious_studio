"""
src/platform/scheduler.py - 24/7 Autonomous Autopilot Background Scheduler
Periodically syncs live ad-network insights, detects creative fatigue, runs Contagious
Causal Budget Optimization, and executes bounded adjustments or queues human approvals.
"""

from __future__ import annotations
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from src.platform.agents.autopilot import AutopilotOptimizerAgent
from src.platform.agents.outreach import OutreachDirectMailAgent
from src.platform.db import PlatformDatabase


class AutopilotScheduler:
    """Thread-safe daemon scheduler for continuous 24/7 AI CMO optimization."""

    def __init__(self, db: PlatformDatabase, interval_seconds: Optional[int] = None):
        self.db = db
        self.optimizer = AutopilotOptimizerAgent(db)
        self.outreach = OutreachDirectMailAgent(db)
        self.interval_seconds = interval_seconds or int(os.environ.get("AUTOPILOT_INTERVAL_SECONDS", "3600"))
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.running = False
        self.cycles_completed = 0
        self.last_run_at: Optional[str] = None
        self.last_error: Optional[str] = None

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self.running and self._thread and self._thread.is_alive():
                return self.status()
            self._stop_event.clear()
            self.running = True
            self._thread = threading.Thread(target=self._loop, name="ContagiousAutopilotScheduler", daemon=True)
            self._thread.start()
            return self.status()

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            self._stop_event.set()
            self.running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        return self.status()

    def run_once(self) -> Dict[str, Any]:
        workspaces = self.db.list_user_workspaces()
        results = []
        for ws in workspaces:
            try:
                res = self.optimizer.run_optimization_tick(ws["id"])
                drip = self.outreach.process_due_drips(ws["id"])
                results.append({"workspace_id": ws["id"], "actions": len(res["actions_taken"]), "approvals": len(res["approvals_created"]), "drips_sent": drip["sent"]})
            except Exception as exc:
                self.last_error = str(exc)
        self.cycles_completed += 1
        self.last_run_at = datetime.now(timezone.utc).isoformat()
        return {"cycles_completed": self.cycles_completed, "last_run_at": self.last_run_at, "workspaces": results}

    def _loop(self) -> None:
        while not self._stop_event.wait(timeout=max(1, self.interval_seconds)):
            try:
                self.run_once()
            except Exception as exc:
                self.last_error = str(exc)

    def status(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "interval_seconds": self.interval_seconds,
            "cycles_completed": self.cycles_completed,
            "last_run_at": self.last_run_at,
            "last_error": self.last_error,
        }
