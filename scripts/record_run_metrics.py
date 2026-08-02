#!/usr/bin/env python3
"""Best-effort: parse the `claude -p --output-format json` result blob out
of a captured run's output and record it via `record-run-metrics`.

Never raises — a run whose metrics can't be parsed (crash before any JSON
was printed, malformed output) should not fail the calling script. Usage:

    record_run_metrics.py <job-name> <run-output-file>
"""
import json
import subprocess
import sys


def _find_result_json(path: str) -> dict | None:
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line.startswith("{") and '"total_cost_usd"' in line:
                    return json.loads(line)
    except (OSError, json.JSONDecodeError):
        return None
    return None


def main() -> None:
    if len(sys.argv) != 3:
        return
    job_name, run_output_path = sys.argv[1], sys.argv[2]

    result = _find_result_json(run_output_path)
    if result is None:
        return

    args = [
        "uv", "run", "python", "-m", "patrice_monitor.cli", "record-run-metrics",
        "--job", job_name,
    ]
    if result.get("total_cost_usd") is not None:
        args += ["--cost-usd", str(result["total_cost_usd"])]
    if result.get("duration_ms") is not None:
        args += ["--duration-ms", str(result["duration_ms"])]
    if result.get("num_turns") is not None:
        args += ["--num-turns", str(result["num_turns"])]
    args += ["--permission-denials", str(len(result.get("permission_denials") or []))]
    if result.get("is_error") is not None:
        args += ["--is-error", "true" if result["is_error"] else "false"]
    if result.get("stop_reason") is not None:
        args += ["--stop-reason", str(result["stop_reason"])]
    if result.get("result") is not None:
        args += ["--result-summary", str(result["result"])[:500]]

    try:
        subprocess.run(args, check=False)
    except OSError:
        pass


if __name__ == "__main__":
    main()
