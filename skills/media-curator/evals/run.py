"""Suite runner for the media-curator eval harness.

Deterministic, agent-free tooling for the eval suite in ``evals.json``:

- ``doctor``: validate suite invariants (unique ids, known assertion kinds,
  fixture trees and provider artifacts exist, prompts reference the artifact).
- ``list``: print the suite with categories and coverage.
- ``grade <iteration-dir>``: discover ``eval-*/with_skill`` run directories
  under an iteration workspace, grade each with grade.py, and write
  ``summary.json`` next to them as the comparable baseline.

Agent runs themselves are dispatched outside this tool (a subagent per
eval, prompt taken from the eval spec); this runner covers everything
deterministic around them.

Exit codes: 0 ok, 1 problems found, 2 usage.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
REPO_SCRIPTS = EVALS_DIR.parent / "scripts"
KNOWN_KINDS = {"valid", "count", "placed", "excluded", "flagged", "season_only"}
REQUIRED_KEYS = {"id", "prompt", "expected_output", "files", "assertions"}


def load_suite() -> dict[str, object]:
    return json.loads((EVALS_DIR / "evals.json").read_text(encoding="utf-8"))


def fixture_root(eval_id: str) -> Path:
    prefix = eval_id.split("-")[0]  # e.g. "fx12"
    return REPO_SCRIPTS / "tests" / "fixtures" / "synthetic" / f"FX-{prefix[2:]}"


def suite_problems() -> list[str]:
    problems: list[str] = []
    data = load_suite()
    evals = data.get("evals")
    if not isinstance(evals, list) or not evals:
        return ["evals must be a non-empty array"]
    ids: list[str] = []
    for spec in evals:
        eid = spec.get("id", "<missing>")
        ids.append(str(eid))
        missing = REQUIRED_KEYS - set(spec)
        if missing:
            problems.append(f"{eid}: missing keys {sorted(missing)}")
        if not spec.get("assertions"):
            problems.append(f"{eid}: assertions must be non-empty")
        for assertion in spec.get("assertions", []):
            if assertion.get("kind") not in KNOWN_KINDS:
                problems.append(f"{eid}: unknown assertion kind {assertion.get('kind')!r}")
        root = fixture_root(str(eid))
        if not root.is_dir():
            problems.append(f"{eid}: fixture tree missing: {root}")
        provider = EVALS_DIR / "providers" / f"{eid}.tmdb.json"
        if not provider.is_file():
            problems.append(f"{eid}: provider artifact missing: {provider}")
        if "providers/" not in str(spec.get("prompt", "")) and ".tmdb.json" not in str(spec.get("prompt", "")):
            problems.append(f"{eid}: prompt does not reference the provider artifact")
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        problems.append(f"duplicate eval ids: {sorted(duplicates)}")
    return problems


def grade_iteration(iteration_dir: Path) -> int:
    grade_py = EVALS_DIR / "grade.py"
    data = load_suite()
    summary: dict[str, object] = {"evals": {}, "all_passed": True}
    for spec in data["evals"]:
        eid = spec["id"]
        run_dir = iteration_dir / f"eval-{eid.split('-')[0]}" / "with_skill"
        map_path = run_dir / "episode-map.json"
        if not map_path.is_file():
            summary["evals"][eid] = {"status": "missing", "detail": str(run_dir)}
            summary["all_passed"] = False
            continue
        cmd = [
            sys.executable,
            str(grade_py),
            str(map_path),
            eid,
            "--fixture",
            str(fixture_root(eid)),
        ]
        notes = run_dir / "mapping-notes.json"
        if notes.is_file():
            cmd += ["--notes", str(notes)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        entry: dict[str, object] = {
            "status": "pass" if proc.returncode == 0 else "fail",
            "exit": proc.returncode,
            "output": (proc.stdout + proc.stderr).strip(),
        }
        summary["evals"][eid] = entry
        if proc.returncode != 0:
            summary["all_passed"] = False
        print(f"{eid}: {entry['status']}")
    out = iteration_dir / "summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"summary: {out}")
    return 0 if summary["all_passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="media-curator eval suite runner")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="validate suite invariants")
    sub.add_parser("list", help="print the suite")
    grade = sub.add_parser("grade", help="grade every run directory under an iteration workspace")
    grade.add_argument("iteration_dir", type=Path)
    args = parser.parse_args()

    if args.command == "doctor":
        problems = suite_problems()
        for line in problems:
            print(f"PROBLEM: {line}")
        print(f"doctor: {'ok' if not problems else f'{len(problems)} problem(s)'}")
        return 1 if problems else 0

    if args.command == "list":
        data = load_suite()
        for spec in data["evals"]:
            covers = spec.get("covers", "-")
            print(f"{spec['id']}  [{spec.get('category', 'judgment')}]  covers: {covers}")
        return 0

    return grade_iteration(args.iteration_dir)


if __name__ == "__main__":
    raise SystemExit(main())
