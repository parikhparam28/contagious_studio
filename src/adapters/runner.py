"""
src/adapters/runner.py - Cross-Environment Subprocess Bridge
Executes specialist library adapters in their target virtual environment (env-bayes, env-geo, env-ml).
"""

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, Optional

from src.core.schemas import AgentArtifact, LibraryName


class SubprocessRunner:
    """Executes library adapters inside isolated virtual environments with fallback handling."""

    PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

    # Standard environment locations
    ENV_MAP: Dict[str, Path] = {
        "env-bayes": PROJECT_ROOT / ".envs/env-bayes/bin/python",
        "env-geo": PROJECT_ROOT / ".envs/env-geo/bin/python",
        "env-ml": PROJECT_ROOT / ".envs/env-ml/bin/python",
    }

    @classmethod
    def get_python_bin(cls, target_env: str) -> str:
        """Returns the isolated python binary path if it exists; falls back to current python sys.executable."""
        env_path = cls.ENV_MAP.get(target_env)
        if env_path and env_path.exists() and os.access(env_path, os.X_OK):
            return str(env_path)
        return sys.executable

    @classmethod
    def execute_adapter(
        cls,
        library: LibraryName,
        target_env: str,
        data_path: str,
        role: str,
        upstream_artifact_path: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> AgentArtifact:
        """
        Executes the adapter script as a separate subprocess and captures the standardized artifact.
        """
        python_bin = cls.get_python_bin(target_env)
        adapter_script = cls.PROJECT_ROOT / f"adapters/run_{library}.py"

        # If adapter script doesn't exist on disk yet, use internal mock adapter
        if not adapter_script.exists():
            adapter_script = cls.PROJECT_ROOT / f"src/adapters/mocks/mock_{library}.py"

        cmd = [
            python_bin,
            str(adapter_script),
            "--data", str(data_path),
            "--role", role,
        ]

        if upstream_artifact_path:
            cmd.extend(["--upstream-artifact", str(upstream_artifact_path)])

        if parameters:
            cmd.extend(["--parameters", json.dumps(parameters)])

        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        
        # The adapter emits a single valid JSON string on the final line
        output_lines = [line.strip() for line in result.stdout.strip().splitlines() if line.strip()]
        if not output_lines:
            raise RuntimeError(f"Adapter {adapter_script} produced no output. Stderr: {result.stderr}")
        
        last_line = output_lines[-1]
        raw_dict = json.loads(last_line)
        return AgentArtifact(**raw_dict)
