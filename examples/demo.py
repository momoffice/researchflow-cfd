"""Exercise the public CLI against synthetic data. No paper, solver or third-party package needed."""
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "skills" / "researchflow-cfd" / "scripts" / "rfcheck.py"


def check(wanted, command, *args):
    proc = subprocess.run(
        [sys.executable, "-IB", "-X", "utf8", str(CLI), command,
         "--root", str(HERE), *args], capture_output=True, encoding="utf-8"
    )
    if proc.returncode not in (0, 1):
        raise SystemExit(proc.stderr or proc.stdout)
    reply = json.loads(proc.stdout)
    if reply["status"] != wanted or proc.returncode != int(wanted != "ok"):
        raise SystemExit(f"Unexpected outcome for {args}: {reply}")
    print(f"{wanted:7}  {command:4}  {' '.join(args)}")
    return reply


def main():
    equal = check("ok", "diff", "baseline.csv", "converted.csv")
    slip = check("blocked", "diff", "baseline.csv", "unit-slip.csv")
    meaning = check("review", "diff", "before.txt", "after.txt")
    if not (equal["equivalent"] and slip["unit_changes"] and meaning["context_changes"]):
        raise SystemExit("Expected specific evidence in the three diff results")
    first = check("review", "grid", "--purpose", "exercise", "grid.csv")
    full = check("review", "grid", "--purpose", "exercise", "grid-family.csv")
    if any(t.get("eligible") for t in first["triplets"]):
        raise SystemExit("Unexpected GCI estimate without a grid family")
    estimate = full["triplets"][0]
    if not (math.isclose(estimate["p"], 2.0) and
            math.isclose(estimate["gci_fine_pct"], 0.6218905472636816) and
            estimate["pct_bounds_status"] == "missing_uncertainty" and
            full["independence"] == "not_assessed"):
        raise SystemExit("Unexpected grid result")
    print(f"p = {estimate['p']:.1f} | fine GCI = {estimate['gci_fine_pct']:.3f}%"
          " | grid independence: not assessed")


if __name__ == "__main__":
    main()
