# Omega constraint pullback — Crown integration candidate

Date: 2026-12-06. Status: algebraically proved for the stated compatible operators; actual Crown speed and storage gain unmeasured.

## Identity
Over a finite field F_q, let U|x> = omega^{P(x)} |Mx+a>, where M is invertible and the phase has unit magnitude. Let Pi(C,d) select basis labels satisfying Cx=d. On each basis vector both Pi(C,d)U and U Pi(CM,d-Ca) emit the same label and phase if C(Mx+a)=d, otherwise zero. Extend by linearity. This is projector pullback under affine monomial operators, not a claim of a new general quantum identity.

For ordered affine stages f_i(x)=M_i x+a_i, define A_0=I, b_0=0, A_i=M_i A_{i-1}, b_i=M_i b_{i-1}+a_i. A constraint C_i y_i=d_i at stage i pulls back to C_i A_i x=d_i-C_i b_i. Stack all pulled-back rows and reduce over the same field. If inconsistent, no feasible basis label survives. Otherwise for rank r in n coordinates the compatible support has q^(n-r) labels. Compose phases by substitution if needed; do not discard them when they affect the result.

## First concrete bridge
The original CIPC19 coordinate certificate, research/acer-contract/cipc19_coordinate.rs, commit f78aaa9d018a3609d67624c7c399b6c02bb8b913, already represents the forty Omega catalog operations as context-bound bit permutations: out[i]=in[p[i]]. These are affine with zero translation over F_2, not automatically ternary affine maps. For one parity row, move its coefficient at output i to input p[i]; compose maps using the original compose order. No expanded intermediate payload is required to pull back a parity row. Use native ternary maps over F_3 only after their representation and inverses are independently verified.

## Acceptance plan
- Compare existing forward materialize-and-test against pulled-back rows using the original operators, inverses, fixed-width contexts and ordered compositions; include contradictory rows, zero rows, redundant rows, differing contexts and non-affine rejection.
- Treat constraints as exact admissibility tests, not learned predictions; do not reject the correct source path on a GNN score. Preserve residuals, range state, phase where applicable and all metadata needed for inversion.
- Use the recovered L0/L1/L2/L4 and Quant8 proposal machinery from PR85 for ranking only. Any branch pruning must have an exact certificate or a reversible fallback.
- Compare end-to-end time, peak memory and paid bytes with a matched unmodified Crown; independent full enwik9 hash is mandatory for any compression claim.
- Keep this separate from the already accepted Collective Crown two-file PLAY (run 47610754933, 274450653 paid bytes, 2.195605224 BPC) and the new replay. No GT256 equivalence, speedup, storage improvement, universal quantum simulation or complexity-class result asserted.

The full original corpus must not be silently replaced by support enumeration. A finite-field rank reduction removes redundant constraints; it does not make independent source information disappear.
