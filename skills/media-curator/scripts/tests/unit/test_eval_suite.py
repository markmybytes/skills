"""CI pin over the eval suite invariants (see evals/run.py doctor)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

EVALS_RUN = Path(__file__).resolve().parents[3] / "evals" / "run.py"


def _load_run_module():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("mc_evals_run", EVALS_RUN)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["mc_evals_run"] = module
    spec.loader.exec_module(module)
    return module


def test_eval_suite_doctor_clean() -> None:
    run = _load_run_module()
    problems = run.suite_problems()
    assert problems == [], problems
