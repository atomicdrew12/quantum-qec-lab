"""
qec_circuit.py - 3-qubit bit-flip quantum error-correction code (Qiskit statevector).

Qubit layout (5 qubits total):
  q0, q1, q2  -> data qubits that hold the encoded logical qubit
  a0 (index 3) -> ancilla holding parity q0 XOR q1
  a1 (index 4) -> ancilla holding parity q1 XOR q2

Encoding: |0> -> |000>, |1> -> |111>, alpha|0> + beta|1> -> alpha|000> + beta|111>.
Syndrome extraction uses only parity checks (CX gates onto the ancillas), so it
learns WHICH qubit flipped without learning the logical value. That is why a
logical superposition survives.

Bit ordering note (important!):
  Syndrome strings in this lab are written "a0 a1" (a0 first), matching the
  usual textbook table:
      00 -> no error, 10 -> flip q0, 11 -> flip q1, 01 -> flip q2.
  Qiskit PRINTS measured bitstrings little-endian: the leftmost character is
  the highest qubit index. A Qiskit measurement string of the ancillas is
  therefore "a1 a0", the reverse of the textbook label. Internally we always
  use the integer index
      s = a0 + 2*a1
  so s = 0 -> "00", s = 1 -> "10" (a0=1), s = 3 -> "11", s = 2 -> "01" (a1=1),
  and we never depend on how a string is printed. run_case() cross-checks the
  syndrome read from full-statevector probabilities (index arithmetic) against
  the syndrome read from Statevector.measure().

Error pattern strings are written "q0 q1 q2" (leftmost char = q0), e.g.
"001" means a single X on q2.

Run:  python qec_circuit.py
"""

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister
from qiskit.quantum_info import DensityMatrix, Statevector, partial_trace

DATA = [0, 1, 2]
ANCILLAS = [3, 4]

# Syndrome index s = a0 + 2*a1 -> data qubit to flip (None = do nothing)
RECOVERY = {0: None, 1: 0, 3: 1, 2: 2}

# Logical states: name -> (alpha, beta)
LOGICAL_STATES = {
    "|0_L>": (1.0 + 0j, 0.0 + 0j),
    "|1_L>": (0.0 + 0j, 1.0 + 0j),
    "|+_L>": (1 / np.sqrt(2) + 0j, 1 / np.sqrt(2) + 0j),
}


def syndrome_label(s):
    """Return the syndrome as the printed string 'a1 a0'."""
    a0, a1 = s & 1, (s >> 1) & 1
    return f"{a0}{a1}"


def pattern_to_errors(bits):
    """'101' means X on q0 and q2 (leftmost char = q0)."""
    return [i for i, b in enumerate(bits) if b == "1"]


def errors_to_pattern(errors):
    return "".join("1" if i in errors else "0" for i in DATA)


def build_circuit(alpha, beta, errors=(), measure_syndrome=False, recover=False,
                  syndrome=None):
    """Build the 5-qubit bit-flip code circuit.

    errors: iterable of data qubit indices that receive an X (bit flip).
    measure_syndrome: add classical measurement of a0, a1.
    recover: apply recovery. If syndrome is None the recovery is a coherent
             (measurement-free) correction controlled by the ancillas.
             If syndrome is an int, apply the X fixed by RECOVERY[syndrome].
    """
    data = QuantumRegister(3, "q")
    anc = QuantumRegister(2, "a")
    qc = QuantumCircuit(data, anc, name="bit-flip code")

    # 1. Prepare the logical state on q0, then encode.
    if not (np.isclose(alpha, 1) and np.isclose(beta, 0)):
        qc.initialize([alpha, beta], 0)
    qc.barrier(label="encode")
    qc.cx(0, 1)
    qc.cx(0, 2)

    # 2. Inject bit-flip errors.
    qc.barrier(label="error")
    for q in errors:
        if q not in DATA:
            raise ValueError(f"error qubit {q} not in {DATA}")
        qc.x(q)

    # 3. Syndrome extraction (parity checks).
    qc.barrier(label="syndrome")
    qc.cx(0, 3)
    qc.cx(1, 3)  # a0 = q0 XOR q1
    qc.cx(1, 4)
    qc.cx(2, 4)  # a1 = q1 XOR q2

    if measure_syndrome:
        qc.measure_all(add_bits=True)  # not used by the statevector path

    # 4. Recovery.
    if recover:
        qc.barrier(label="recover")
        if syndrome is None:
            # Coherent recovery controlled by the ancillas:
            # a0=1,a1=0 -> X q0 ; a0=1,a1=1 -> X q1 ; a0=0,a1=1 -> X q2
            qc.x(4)
            qc.ccx(3, 4, 0)          # a0 AND NOT a1
            qc.x(4)
            qc.ccx(3, 4, 1)          # a0 AND a1
            qc.x(3)
            qc.ccx(3, 4, 2)          # NOT a0 AND a1
            qc.x(3)
        else:
            target = RECOVERY[syndrome]
            if target is not None:
                qc.x(target)
    return qc


def target_state(alpha, beta):
    """Ideal encoded statevector on the 3 data qubits (ancillas |00>)."""
    vec = np.zeros(32, dtype=complex)
    vec[0b00000] = alpha  # |a1 a0 q2 q1 q0> = 00000
    vec[0b00111] = beta   # data = 111, ancillas = 00
    return Statevector(vec)


def run_case(alpha, beta, errors=()):
    """Simulate one error pattern exactly and return a dict of results."""
    qc = build_circuit(alpha, beta, errors)
    sv = Statevector(qc)

    # Syndrome probabilities, indexed by s = a0 + 2*a1.
    probs_full = sv.probabilities()
    syn_probs = np.zeros(4)
    for idx, p in enumerate(probs_full):
        s = ((idx >> 3) & 1) + 2 * ((idx >> 4) & 1)
        syn_probs[s] += p
    s_obs = int(np.argmax(syn_probs))

    # Post-measurement state: project onto the observed syndrome.
    bits_str, projected = sv.measure(ANCILLAS)
    # Statevector.measure returns (bitstring, post-measurement state). The
    # bitstring is printed little-endian over qargs [a0, a1], i.e. "a1 a0".
    a1, a0 = int(bits_str[0]), int(bits_str[1])
    s_meas = a0 + 2 * a1
    assert s_meas == s_obs

    # Recovery conditioned on the measured syndrome.
    rec = QuantumCircuit(5)
    target = RECOVERY[s_meas]
    if target is not None:
        rec.x(target)
    post = projected.evolve(rec)

    # Fidelity of the recovered DATA state with the ideal logical state.
    rho_data = partial_trace(post, ANCILLAS)
    ideal = np.array([alpha, 0, 0, 0, 0, 0, 0, beta], dtype=complex)
    fid = float(np.real(np.vdot(ideal, rho_data.data @ ideal)))

    fid_flipped = flipped_fidelity(rho_data.data, alpha, beta)

    # Coherent (no measurement) recovery should give the same result.
    coh = Statevector(build_circuit(alpha, beta, errors, recover=True))
    coh_rho = partial_trace(coh, ANCILLAS)
    coh_fid = float(np.real(np.vdot(ideal, coh_rho.data @ ideal)))

    return {
        "errors": errors_to_pattern(errors),
        "syndrome_index": s_meas,
        "syndrome": syndrome_label(s_meas),
        "syndrome_prob": float(syn_probs[s_meas]),
        "correction": "none" if target is None else f"X q{target}",
        "fidelity": fid,
        "coherent_fidelity": coh_fid,
        "fidelity_to_flipped": fid_flipped,
    }


def flipped_fidelity(post_rho_data, alpha, beta):
    """Fidelity with the logically flipped state beta|000> + alpha|111>."""
    flipped = np.array([beta, 0, 0, 0, 0, 0, 0, alpha], dtype=complex)
    return float(np.real(np.vdot(flipped, post_rho_data @ flipped)))


def logical_outcome(fidelity):
    if fidelity > 1 - 1e-9:
        return "recovered"
    if fidelity < 1e-9:
        return "logical flip"
    return "mixed"


def all_patterns():
    return [format(k, "03b") for k in range(8)]


def build_lookup():
    """Run all 8 error patterns through Qiskit for |0_L> and return a table:
    pattern -> dict(syndrome_index, fidelity)."""
    alpha, beta = LOGICAL_STATES["|0_L>"]
    table = {}
    for bits in all_patterns():
        r = run_case(alpha, beta, pattern_to_errors(bits))
        table[bits] = {"syndrome_index": r["syndrome_index"],
                       "syndrome": r["syndrome"],
                       "correction": r["correction"],
                       "fidelity": r["fidelity"]}
    return table


def circuit_stats():
    qc = build_circuit(*LOGICAL_STATES["|+_L>"], errors=[1], recover=True)
    ops = {k: int(v) for k, v in qc.count_ops().items()}
    base = build_circuit(*LOGICAL_STATES["|+_L>"], errors=[1])
    return {
        "qubits": qc.num_qubits,
        "data_qubits": 3,
        "ancilla_qubits": 2,
        "depth_encode_error_syndrome": base.depth(),
        "depth_with_coherent_recovery": qc.depth(),
        "gate_counts_with_coherent_recovery": ops,
    }


def main():
    print("=" * 72)
    print("3-Qubit Bit-Flip Quantum Error Correction Code - Qiskit Statevector")
    print("=" * 72)
    demo = build_circuit(*LOGICAL_STATES["|+_L>"], errors=[1], recover=True)
    print("\nCircuit for |+_L> with an X error on q1 and coherent recovery:\n")
    print(demo.draw(output="text", fold=100))
    print("\nSyndrome -> recovery table (syndrome written 'a0 a1'; a Qiskit")
    print("measurement printout would show the reverse order 'a1 a0'):")
    for s in (0, 1, 3, 2):
        t = RECOVERY[s]
        print(f"  {syndrome_label(s)} (index {s}) -> "
              + ("no error" if t is None else f"flip q{t}"))

    for name, (alpha, beta) in LOGICAL_STATES.items():
        print(f"\nLogical state {name}")
        print("  error  #flips  syndrome  correction  fidelity  coherent  outcome")
        print("  (error pattern 'q0 q1 q2', syndrome 'a0 a1')")
        for bits in all_patterns():
            r = run_case(alpha, beta, pattern_to_errors(bits))
            assert np.isclose(r["syndrome_prob"], 1.0)
            outcome = logical_outcome(r["fidelity"])
            if r["fidelity_to_flipped"] > 1 - 1e-9 and bits.count("1") >= 2:
                outcome = ("logical flip (invisible: X|+_L> = |+_L>)"
                           if outcome == "recovered" else "logical flip")
            print(f"   {bits}      {bits.count('1')}       {r['syndrome']}"
                  f"      {r['correction']:<9}  {r['fidelity']:.4f}    "
                  f"{r['coherent_fidelity']:.4f}    {outcome}")
    print("\nResult: 0 or 1 bit-flip errors are corrected (fidelity 1.0000), even")
    print("for the superposition |+_L>: the syndrome reveals only the error, not")
    print("the logical value, so it does not collapse the logical qubit.")
    print("2 or 3 flips cause a logical bit flip (code distance d = 3, corrects")
    print("t = 1 error). On |+_L> that logical flip is invisible, because")
    print("X|+_L> = |+_L>, so its fidelity stays 1.0000. A logical flip of |+_L>")
    print("would only show up in a basis that distinguishes phase, which this")
    print("bit-flip code cannot protect anyway.")


if __name__ == "__main__":
    main()
