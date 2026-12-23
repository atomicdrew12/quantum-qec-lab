# quantum-qec-lab

A beginner-friendly **3-qubit bit-flip quantum error correction (QEC) simulator** built with Qiskit statevector simulation. It shows how a quantum computer can protect one logical qubit by spreading it across three physical qubits, detect a single bit-flip error using parity checks ("syndromes"), and correct it, **even when the logical qubit is in a superposition**.

## What the lab does

- Encodes one logical qubit into 3 data qubits:
  - logical \`|0_L>\` = \`|000>\`
  - logical \`|1_L>\` = \`|111>\`
  - logical \`|+_L>\` = \`(|000> + |111>) / sqrt(2)\`
- Uses 2 ancilla qubits to measure parity syndromes:
  - \`a0 = q0 XOR q1\`
  - \`a1 = q1 XOR q2\`
- Applies the syndrome-based recovery (syndrome written \`a0 a1\`):

| Syndrome \`a0 a1\` | Meaning | Recovery |
|---|---|---|
| \`00\` | no error | none |
| \`10\` | q0 flipped | X on q0 |
| \`11\` | q1 flipped | X on q1 |
| \`01\` | q2 flipped | X on q2 |

- Tests all 8 bit-flip error patterns (\`000\` to \`111\`) on \`|0_L>\`, \`|1_L>\`, and \`|+_L>\`.
- Sweeps the physical bit-flip probability \`p\` and compares the simulated logical error rate with the unencoded error rate and the theory \`p_L = 3p^2 - 2p^3\`.

### Bit ordering

Error patterns are written \`q0 q1 q2\` and syndromes \`a0 a1\`. Qiskit **prints** measured bitstrings little-endian (leftmost character = highest qubit index), so a printed ancilla measurement would read \`a1 a0\`. The code avoids this trap by using the integer index \`s = a0 + 2*a1\` and cross-checks the syndrome from full-statevector probabilities against \`Statevector.measure()\`.

## Files

| File | Purpose |
|------|---------|
| \`qec_circuit.py\` | Builds the 5-qubit circuit, extracts syndromes, applies recovery, computes exact fidelities |
| \`noise_sweep.py\` | Monte Carlo noise sweep (seed 42, 4,000 shots per p), ASCII chart, writes \`qec_error_curve.svg\` and \`qec_report.json\` |
| \`eval_harness.py\` | 7 automated checks, exits 0 only if all pass |
| \`qec_error_curve.svg\` | Logical vs physical error-rate chart |
| \`qec_report.json\` | All metrics, circuit stats, syndrome table, and GRC / PQC takeaway |
| \`output.txt\` | Verified terminal output |

## Setup and run

\`\`\`bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python qec_circuit.py
python noise_sweep.py
python eval_harness.py
\`\`\`

Only \`qiskit\` and \`numpy\` are needed. \`qiskit-aer\` and \`matplotlib\` are not used, so there is nothing to compile on Intel macOS.

## Verified results

Tested on Python 3.14.10 with Qiskit 2.6.3 and NumPy 2.5.5.

**Circuit:** 5 qubits (3 data + 2 ancilla), depth 8 through syndrome extraction, depth 15 with coherent recovery.

**Error patterns (\`|0_L>\` and \`|1_L>\`):**

| Error pattern | Flips | Syndrome | Correction | Fidelity after recovery |
|---|---|---|---|---|
| 000 | 0 | 00 | none | 1.0000 |
| 100 | 1 | 10 | X q0 | 1.0000 |
| 010 | 1 | 11 | X q1 | 1.0000 |
| 001 | 1 | 01 | X q2 | 1.0000 |
| 110 | 2 | 01 | X q2 | 0.0000 (logical flip) |
| 011 | 2 | 10 | X q0 | 0.0000 (logical flip) |
| 101 | 2 | 11 | X q1 | 0.0000 (logical flip) |
| 111 | 3 | 00 | none | 0.0000 (logical flip) |

\`|+_L>\` is recovered with fidelity 1.0000 under every 0-error and 1-error pattern, which shows that measuring the syndrome reveals the error without revealing (or collapsing) the logical value.

**Noise sweep (4,000 shots per p, seed 42):**

| p | Unencoded | Theory p_L | Simulated p_L | p / p_L |
|---|---|---|---|---|
| 0.02 | 0.0200 | 0.0012 | 0.0008 | 26.67 |
| 0.05 | 0.0500 | 0.0073 | 0.0077 | 6.45 |
| 0.10 | 0.1000 | 0.0280 | 0.0267 | 3.74 |
| 0.20 | 0.2000 | 0.1040 | 0.0980 | 2.04 |
| 0.30 | 0.3000 | 0.2160 | 0.2122 | 1.41 |
| 0.40 | 0.4000 | 0.3520 | 0.3625 | 1.10 |
| 0.50 | 0.5000 | 0.5000 | 0.5102 | 0.98 |

![Logical vs physical error rate](qec_error_curve.svg)

Below the break-even point \`p = 0.50\`, the encoded logical qubit fails less often than a single unencoded qubit. At low \`p\`, the improvement is large because two or more flips are rare.

**eval_harness.py:** **7/7 checks passed.**

## Why this matters for cybersecurity and GRC

Quantum error correction is what will let future quantum computers run long algorithms reliably, including Shor's algorithm at the scale needed to break RSA and elliptic-curve cryptography. A code only helps when physical error rates are below a threshold, which is why fault-tolerant quantum computing is hard, but progress on error correction is one of the signals defenders and GRC teams should track.

The practical response today is migrating to post-quantum cryptography, because attackers can collect encrypted data now and decrypt it later ("harvest now, decrypt later"):

- **NIST IR 8547** (Transition to Post-Quantum Cryptography Standards) plans to deprecate quantum-vulnerable public-key algorithms after 2030 and disallow them after 2035.
- **NSA CNSA 2.0** expects new National Security System acquisitions to support CNSA 2.0 algorithms starting January 1, 2027.

GRC actions: keep a cryptographic inventory (CBOM), track vendor PQC roadmaps and crypto-agility in the risk register, and prioritize long-lived confidential data.

## Honest limitations

- The 3-qubit repetition code corrects **bit-flip (X) errors only**. It does not correct **phase-flip (Z) errors**. Protecting against both needs codes such as the Shor code, surface codes, or color codes.
- Syndrome extraction, ancillas, and recovery are assumed **noiseless**. Real hardware has noisy gates and measurements, which is why fault-tolerant designs repeat syndrome checks.
- For 2 or 3 errors, \`|+_L>\` keeps fidelity 1.0000 even though a logical bit flip happened, because \`X|+_L> = |+_L>\`. That is not a successful correction.
- This is an educational simulator using exact statevectors. It does not run on quantum hardware and shows no quantum advantage.
- The "break-even" at \`p = 0.5\` applies to this simple independent bit-flip model, not to real device thresholds.

## References

- NIST IR 8547, Transition to Post-Quantum Cryptography Standards: https://www.nist.gov/publications/transition-post-quantum-cryptography-standards
- NIST announcement of NIST IR 8547 (October 2026): https://www.nist.gov/news-events/news/2026/10/nist-report-provides-guidelines-transition-post-quantum-cryptography
- NSA CNSA 2.0 algorithms: https://www.nsa.gov/Cybersecurity/Post-Quantum-Cybersecurity-Resources/
- Qiskit documentation: https://docs.quantum.ibm.com/
