"""
noise_sweep.py - Monte Carlo noise sweep for the 3-qubit bit-flip code.

Model: each of the 3 data qubits suffers an independent bit flip (X) with
probability p. Syndrome extraction and recovery are assumed perfect
(noiseless ancillas and gates). Each random error pattern is decoded with
the syndrome/recovery result taken from the exact Qiskit Statevector
simulation of all 8 patterns (see qec_circuit.build_lookup), and a trial
counts as a logical error when the recovered |0_L> has fidelity 0.

Theory: logical error rate p_L = 3 p^2 (1 - p) + p^3 = 3 p^2 - 2 p^3.
The encoded qubit beats a single unencoded qubit when p_L < p, i.e. p < 1/2.

Outputs: terminal table, ASCII chart, qec_error_curve.svg, qec_report.json.

Run:  python noise_sweep.py
"""

import json
import math
import platform
import time

import numpy as np
import qiskit

from qec_circuit import all_patterns, build_lookup, circuit_stats

SEED = 42
SHOTS = 4000
P_VALUES = [0.00, 0.02, 0.05, 0.10, 0.15, 0.20,
            0.25, 0.30, 0.35, 0.40, 0.45, 0.50]
REPORT_JSON = "qec_report.json"
CURVE_SVG = "qec_error_curve.svg"


def theoretical_logical(p):
    return 3 * p ** 2 - 2 * p ** 3


def simulate(p, lookup, rng, shots=SHOTS):
    """Monte Carlo: return simulated logical error rate."""
    flips = rng.random((shots, 3)) < p
    failures = 0
    for row in flips:
        pattern = "".join("1" if b else "0" for b in row)
        if lookup[pattern]["fidelity"] < 0.5:
            failures += 1
    return failures / shots


def run_sweep(shots=SHOTS, seed=SEED):
    lookup = build_lookup()
    rng = np.random.default_rng(seed)
    rows = []
    for p in P_VALUES:
        sim = simulate(p, lookup, rng, shots)
        theo = theoretical_logical(p)
        sigma = math.sqrt(max(theo * (1 - theo), 0.0) / shots)
        rows.append({
            "p": p,
            "physical_error_rate": p,
            "theoretical_logical_error_rate": round(theo, 6),
            "simulated_logical_error_rate": round(sim, 6),
            "binomial_sigma": round(sigma, 6),
            "abs_difference": round(abs(sim - theo), 6),
            "error_reduction_factor": round(p / sim, 4) if sim > 0 else None,
        })
    return lookup, rows


def print_table(rows):
    print(f"{'p':>5} | {'physical':>8} | {'theory p_L':>10} | {'sim p_L':>8} | "
          f"{'|diff|':>7} | {'p / p_L':>8}")
    print("-" * 62)
    for r in rows:
        red = "-" if r["error_reduction_factor"] is None else f"{r['error_reduction_factor']:.2f}"
        print(f"{r['p']:>5.2f} | {r['physical_error_rate']:>8.4f} | "
              f"{r['theoretical_logical_error_rate']:>10.4f} | "
              f"{r['simulated_logical_error_rate']:>8.4f} | "
              f"{r['abs_difference']:>7.4f} | {red:>8}")


def ascii_chart(rows, width=50, height=20):
    grid = [[" "] * (width + 1) for _ in range(height + 1)]
    def put(x, y, ch):
        col = int(round(x * width))
        row = height - int(round(y * height))
        if grid[row][col] in (" ", ch):
            grid[row][col] = ch
        else:
            grid[row][col] = "#"
    # Both axes span 0.00 to 0.50.
    for i in range(width + 1):
        p = 0.5 * i / width
        put(i / width, p / 0.5, ".")                       # unencoded = p
        put(i / width, theoretical_logical(p) / 0.5, "-")  # theory curve
    for r in rows:
        put(r["p"] / 0.5, r["simulated_logical_error_rate"] / 0.5, "*")
    lines = []
    for j, row in enumerate(grid):
        y = 0.5 * (height - j) / height
        label = f"{y:4.2f} |" if j % 5 == 0 else "     |"
        lines.append(label + "".join(row))
    lines.append("     +" + "-" * (width + 1))
    lines.append("      0.00" + " " * (width - 12) + "0.50")
    lines.append("")
    lines.append("  . unencoded physical error rate p")
    lines.append("  - theoretical encoded p_L = 3p^2 - 2p^3")
    lines.append("  * simulated encoded p_L   (# = overlap)")
    lines.append("  Break-even: curves meet at p = 0.50; below it the encoded")
    lines.append("  logical qubit has the lower error rate.")
    return "\n".join(lines)


def write_svg(rows, path=CURVE_SVG):
    W, H = 760, 500
    L, R, T, B = 80, 30, 60, 70
    pw, ph = W - L - R, H - T - B
    def X(p): return L + p / 0.5 * pw
    def Y(v): return T + (1 - v / 0.5) * ph
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{W/2}" y="30" text-anchor="middle" font-size="20" '
         f'font-weight="bold" fill="#111">3-Qubit Bit-Flip Code: Logical vs Physical Error Rate</text>',
         f'<text x="{W/2}" y="50" text-anchor="middle" font-size="12" fill="#555">'
         f'Qiskit statevector syndrome table + Monte Carlo ({SHOTS} shots per p, seed {SEED})</text>']
    for k in range(6):
        v = k / 10
        s.append(f'<line x1="{L}" y1="{Y(v):.1f}" x2="{L+pw}" y2="{Y(v):.1f}" stroke="#e5e5e5"/>')
        s.append(f'<text x="{L-10}" y="{Y(v)+4:.1f}" text-anchor="end" font-size="12" fill="#333">{v:.1f}</text>')
        s.append(f'<line x1="{X(v):.1f}" y1="{T}" x2="{X(v):.1f}" y2="{T+ph}" stroke="#e5e5e5"/>')
        s.append(f'<text x="{X(v):.1f}" y="{T+ph+20}" text-anchor="middle" font-size="12" fill="#333">{v:.1f}</text>')
    s.append(f'<rect x="{L}" y="{T}" width="{pw}" height="{ph}" fill="none" stroke="#333"/>')
    s.append(f'<text x="{L+pw/2}" y="{H-25}" text-anchor="middle" font-size="14" fill="#111">Physical bit-flip probability p</text>')
    s.append(f'<text x="22" y="{T+ph/2}" text-anchor="middle" font-size="14" fill="#111" '
             f'transform="rotate(-90 22 {T+ph/2})">Error rate</text>')
    # physical line
    s.append(f'<line x1="{X(0):.1f}" y1="{Y(0):.1f}" x2="{X(0.5):.1f}" y2="{Y(0.5):.1f}" '
             f'stroke="#d62728" stroke-width="2.5" stroke-dasharray="7,5"/>')
    pts = []
    for i in range(101):
        p = i / 200
        pts.append(f"{X(p):.1f},{Y(theoretical_logical(p)):.1f}")
    s.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#1f77b4" stroke-width="3"/>')
    for r in rows:
        s.append(f'<circle cx="{X(r["p"]):.1f}" cy="{Y(r["simulated_logical_error_rate"]):.1f}" '
                 f'r="5" fill="#ffffff" stroke="#1f77b4" stroke-width="2.5"/>')
    # break-even marker
    s.append(f'<circle cx="{X(0.5):.1f}" cy="{Y(0.5):.1f}" r="7" fill="none" stroke="#2ca02c" stroke-width="2.5"/>')
    s.append(f'<text x="{X(0.5)-10:.1f}" y="{Y(0.5)+24:.1f}" text-anchor="end" font-size="12" fill="#2ca02c">break-even p = 0.50</text>')
    # legend
    lx, ly = L + 20, T + 20
    s.append(f'<rect x="{lx-10}" y="{ly-15}" width="300" height="78" fill="#ffffff" stroke="#cccccc"/>')
    s.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+35}" y2="{ly}" stroke="#d62728" stroke-width="2.5" stroke-dasharray="7,5"/>')
    s.append(f'<text x="{lx+45}" y="{ly+4}" font-size="13" fill="#111">Unencoded physical error rate p</text>')
    s.append(f'<line x1="{lx}" y1="{ly+24}" x2="{lx+35}" y2="{ly+24}" stroke="#1f77b4" stroke-width="3"/>')
    s.append(f'<text x="{lx+45}" y="{ly+28}" font-size="13" fill="#111">Theory: p_L = 3p^2 - 2p^3</text>')
    s.append(f'<circle cx="{lx+17}" cy="{ly+48}" r="5" fill="#ffffff" stroke="#1f77b4" stroke-width="2.5"/>')
    s.append(f'<text x="{lx+45}" y="{ly+52}" font-size="13" fill="#111">Simulated encoded p_L</text>')
    s.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(s) + "\n")


GRC_TAKEAWAY = {
    "summary": (
        "Quantum error correction is how future quantum computers will become "
        "reliable enough to run Shor's algorithm at cryptographically relevant "
        "scale. Error correction lowers the logical error rate only when the "
        "physical error rate is below a threshold (here p < 0.5 for independent "
        "bit flips). Until large fault-tolerant machines exist, the practical "
        "defense is migrating cryptography to post-quantum standards now, "
        "because of harvest-now, decrypt-later collection."
    ),
    "nist_ir_8547": (
        "NIST IR 8547 (Transition to Post-Quantum Cryptography Standards) plans "
        "to deprecate quantum-vulnerable public-key algorithms after 2030 and "
        "disallow them after 2035."
    ),
    "cnsa_2_0": (
        "NSA CNSA 2.0 expects new National Security System acquisitions to "
        "support CNSA 2.0 algorithms starting January 1, 2027."
    ),
    "grc_actions": [
        "Keep a cryptographic inventory (CBOM) of where RSA, ECC, and DH are used.",
        "Track vendor PQC roadmaps and crypto-agility in the risk register.",
        "Prioritize long-lived confidential data exposed to harvest-now, decrypt-later.",
        "Treat quantum hardware progress, including error-correction milestones, as an input to migration timelines.",
    ],
    "sources": [
        "https://www.nist.gov/publications/transition-post-quantum-cryptography-standards",
        "https://www.nist.gov/news-events/news/2026/10/nist-report-provides-guidelines-transition-post-quantum-cryptography",
        "https://www.nsa.gov/Cybersecurity/Post-Quantum-Cybersecurity-Resources/",
    ],
}


def build_report(lookup, rows, runtime):
    below = [r for r in rows if 0 < r["p"] < 0.5]
    return {
        "project": "quantum-qec-lab",
        "description": "3-qubit bit-flip quantum error correction simulator (Qiskit statevector)",
        "environment": {
            "python": platform.python_version(),
            "qiskit": qiskit.__version__,
            "numpy": np.__version__,
        },
        "code": {"name": "3-qubit repetition (bit-flip) code", "distance": 3,
                 "correctable_errors": 1, "protects_against": "bit-flip (X) errors only"},
        "circuit_stats": circuit_stats(),
        "syndrome_table": {
            pat: {"syndrome_a0a1": v["syndrome"], "correction": v["correction"],
                  "fidelity_0L_after_recovery": round(v["fidelity"], 6)}
            for pat, v in lookup.items()
        },
        "simulation": {"seed": SEED, "shots_per_p": SHOTS},
        "sweep": rows,
        "checks": {
            "encoded_beats_unencoded_for_all_0_lt_p_lt_0.5": all(
                r["simulated_logical_error_rate"] < r["p"] for r in below),
        },
        "runtime_seconds": round(runtime, 3),
        "assumptions": [
            "Independent bit-flip (X) errors on data qubits only.",
            "Noiseless syndrome extraction, ancillas, and recovery.",
            "Phase-flip (Z) errors are not corrected by this code.",
        ],
        "grc_pqc_takeaway": GRC_TAKEAWAY,
    }


def main():
    t0 = time.perf_counter()
    lookup, rows = run_sweep()
    print("=" * 62)
    print("3-Qubit Bit-Flip Code - Noise Sweep")
    print(f"seed={SEED}, shots per p={SHOTS}")
    print("=" * 62)
    print("\nQiskit-verified decoding table (error pattern q0q1q2):")
    for pat in all_patterns():
        v = lookup[pat]
        print(f"  {pat} -> syndrome {v['syndrome']} -> {v['correction']:<6} "
              f"-> fidelity {v['fidelity']:.4f}")
    print()
    print_table(rows)
    print("\nASCII error-rate chart\n")
    print(ascii_chart(rows))
    write_svg(rows)
    runtime = time.perf_counter() - t0
    report = build_report(lookup, rows, runtime)
    with open(REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nSaved {CURVE_SVG} and {REPORT_JSON}")
    print(f"Runtime: {runtime:.2f} s")


if __name__ == "__main__":
    main()
