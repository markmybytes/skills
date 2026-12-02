"""Shared fixtures for unit tests."""

import os

import pytest
from hypothesis import HealthCheck, Verbosity, settings

from media_curator.core.fileops import FileOps

settings.register_profile(
    "ci",
    max_examples=1000,
    deadline=1000,
    suppress_health_check=[HealthCheck.too_slow],
)

settings.register_profile(
    "dev",
    max_examples=100,
    deadline=500,
)

settings.register_profile(
    "debug",
    max_examples=10,
    deadline=None,
    verbosity=Verbosity.verbose,
)

settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "dev"))


@pytest.fixture
def file_ops_real() -> FileOps:
    """Real FileOps instance (no dry-run)."""
    logs: list[str] = []
    fops = FileOps(dry_run=False, logger=logs.append)
    fops._test_logs = logs  # Attach logs for test inspection
    return fops


@pytest.fixture
def file_ops_dry() -> FileOps:
    """Dry-run FileOps instance."""
    logs: list[str] = []
    fops = FileOps(dry_run=True, logger=logs.append)
    fops._test_logs = logs  # Attach logs for test inspection
    return fops
