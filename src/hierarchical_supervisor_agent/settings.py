from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


ENV_PREFIX = "HIERARCHICAL_SUPERVISOR_AGENT_"


def default_workspace_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(f"{ENV_PREFIX}{name}", str(default)))


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(f"{ENV_PREFIX}{name}", str(default)))


class AppSettings(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    app_name: str = "Hierarchical Supervisor Agent"
    environment: str = os.getenv(f"{ENV_PREFIX}ENVIRONMENT", "local")
    max_iterations: int = Field(default_factory=lambda: _env_int("MAX_ITERATIONS", 4), ge=1, le=20)
    max_execution_seconds: float = Field(
        default_factory=lambda: _env_float("MAX_EXECUTION_SECONDS", 5.0),
        gt=0.0,
        le=60.0,
    )
    tool_timeout_seconds: float = Field(
        default_factory=lambda: _env_float("TOOL_TIMEOUT_SECONDS", 1.0),
        gt=0.0,
        le=30.0,
    )
    tool_retry_limit: int = Field(default_factory=lambda: _env_int("TOOL_RETRY_LIMIT", 1), ge=0, le=3)
    circuit_breaker_threshold: int = Field(
        default_factory=lambda: _env_int("CIRCUIT_BREAKER_THRESHOLD", 2),
        ge=1,
        le=10,
    )
    workspace_root: Path = Field(default_factory=default_workspace_root)
