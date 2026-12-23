"""
eval_harness.py - automated verification for quantum-qec-lab.

Runs 7 checks and exits 0 only if all pass.

Run:  python eval_harness.py
"""

import json
import math
import os
import sys
import time
import xml.dom.minidom

from qec_circuit import (LOGICAL_STATES, all_patterns, pattern_to_errors,
                         run_case)
from noise_sweep import CURVE_SVG, REPORT_JSON, SEED, run_sweep, theoretical_logical

TOL = 1e-9
results = []


def check(name, passed, detail):
    results.append(bool(passed))
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")


def cases(state, weights):
    alpha, beta = LOGICAL_STATES[state]
    out = []
    for bits in all_patterns():
        if bits.count("1") in weights:
            out.append((bits, run_case(alpha, beta, pattern_to_errors(bits))))
    return out


def main():
    t0 = time.perf_counter()
    print("=" * 70)
    print("quantum-qec-lab - Evaluation Harness")
    print("=" * 70)

    # 1
    bad = []
    n = 0
    for state in ("|0_L>", "|1_L>"):
        for bits, r in cases(state, (0, 1)):
            n += 1
            if abs(r["fidelity"] - 1) > TOL or abs(r["coherent_fidelity"] - 1) > TOL:
                bad.append((state, bits, r["fidelity"]))
    check("1. 0- and 1-error patterns recover |0_L> and |1_L>",
          not bad, f"{n - len(bad)}/{n} cases fidelity 1.0000" + (f" bad={bad}" if bad else ""))

    # 2
    bad = []
    n = 0
    for bits, r in cases("|+_L>", (0, 1)):
        n += 1
        if abs(r["fidelity"] - 1) > TOL or abs(r["syndrome_prob"] - 1) > TOL:
            bad.append((bits, r["fidelity"]))
    check("2. |+_L> superposition preserved under 0 and 1 errors",
          not bad, f"{n - len(bad)}/{n} cases fidelity 1.0000 (syndrome does not "
                   "collapse the logical qubit)")

    # 3
    bad = []
    n = 0
    for state in ("|0_L>", "|1_L>"):
        for bits, r in cases(state, (2, 3)):
            n += 1
            if r["fidelity"] > TOL or abs(r["fidelity_to_flipped"] - 1) > TOL:
                bad.append((state, bits, r["fidelity"]))
    check("3. 2- and 3-error patterns cause a logical bit flip (d = 3, t = 1)",
          not bad, f"{n - len(bad)}/{n} cases fidelity 0.0000 to original, "
                   "1.0000 to logically flipped state")

    # 4: syndrome table matches the textbook mapping
    expected = {"000": ("00", "none"), "100": ("10", "X q0"), "010": ("11", "X q1"),
                "001": ("01", "X q2"), "110": ("01", "X q2"), "011": ("10", "X q0"),
                "101": ("11", "X q1"), "111": ("00", "none")}
    lookup, rows = run_sweep()
    mism = [p for p, (s, c) in expected.items()
            if (lookup[p]["syndrome"], lookup[p]["correction"]) != (s, c)]
    check("4. Syndrome -> recovery table matches 00/10/11/01 mapping (a0 a1 order)",
          not mism, "8/8 patterns match" if not mism else f"mismatches: {mism}")

    # 5
    worst = 0.0
    bad = []
    for r in rows:
        p = r["p"]
        theo = theoretical_logical(p)
        sigma = math.sqrt(theo * (1 - theo) / 4000)
        tol = max(5 * sigma, 0.005)
        diff = abs(r["simulated_logical_error_rate"] - theo)
        worst = max(worst, diff / sigma if sigma > 0 else 0.0)
        if diff > tol:
            bad.append((p, diff, tol))
    check("5. Simulated p_L matches 3p^2 - 2p^3 within statistical tolerance",
          not bad, f"{len(rows) - len(bad)}/{len(rows)} p values within tolerance; "
                   f"max deviation {worst:.2f} sigma (seed {SEED})")

    # 6
    below = [r for r in rows if 0 < r["p"] < 0.5]
    ok_below = all(r["simulated_logical_error_rate"] < r["p"] for r in below)
    at_half = [r for r in rows if r["p"] == 0.5][0]["simulated_logical_error_rate"]
    check("6. Threshold: encoded beats unencoded for 0 < p < 0.5; break-even at 0.5",
          ok_below and abs(at_half - 0.5) < 0.05,
          f"{sum(r['simulated_logical_error_rate'] < r['p'] for r in below)}/{len(below)} "
          f"points below break-even have p_L < p; at p=0.50 simulated p_L={at_half:.4f}")

    # 7
    problems = []
    for path in (REPORT_JSON, CURVE_SVG):
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            problems.append(f"{path} missing or empty")
    try:
        with open(REPORT_JSON, encoding="utf-8") as f:
            rep = json.load(f)
        for key in ("sweep", "circuit_stats", "syndrome_table", "grc_pqc_takeaway"):
            if key not in rep:
                problems.append(f"report missing {key}")
        if len(rep.get("sweep", [])) != len(rows):
            problems.append("report sweep length mismatch")
    except Exception as e:  # noqa: BLE001
        problems.append(f"report invalid JSON: {e}")
    try:
        dom = xml.dom.minidom.parse(CURVE_SVG)
        if dom.documentElement.tagName != "svg":
            problems.append("SVG root is not <svg>")
    except Exception as e:  # noqa: BLE001
        problems.append(f"SVG invalid: {e}")
    sizes = ", ".join(f"{p} {os.path.getsize(p)} B" for p in (REPORT_JSON, CURVE_SVG)
                      if os.path.exists(p))
    check("7. qec_report.json and qec_error_curve.svg exist and are valid",
          not problems, sizes if not problems else "; ".join(problems))

    passed = sum(results)
    print("-" * 70)
    print(f"Result: {passed}/{len(results)} checks passed "
          f"({time.perf_counter() - t0:.2f} s)")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
