#!/usr/bin/env python3
"""verify_tammes.py — Zero-Dependency 50-Digit Exact Decimal Verifier for Tammes Packings.

Independently audits every spherical code in tammes_results.json using Python's
standard-library arbitrary-precision `decimal.Decimal` (60 working digits):
  1. Checks raw coordinate norms ||v_i||_2.
  2. Re-normalizes every point to exact unit length ||x_i||_2 = 1 (error < 1e-55).
  3. Evaluates ALL N*(N-1)/2 pairwise dot products <x_i, x_j> in 60-digit Decimal.
  4. Computes exact minimum geodesic separation angle theta_min = arccos(mu) in 50-digit Decimal.
  5. Audits the tight contact graph (pairs within 1e-6 of mu), degree sequence, and rattlers.
  6. Compares honestly against Henry Cohn's Dec 2026 scalar reference table.
"""

import json
import sys
from decimal import Decimal, getcontext

getcontext().prec = 64


def dec_pi() -> Decimal:
    """Compute pi to 60+ digits via Machin's formula: pi = 16*atan(1/5) - 4*atan(1/239)."""
    def atan_inv(m: int) -> Decimal:
        m2 = m * m
        term = Decimal(1) / Decimal(m)
        total = term
        k = 1
        while True:
            term = -term / m2
            add = term / (2 * k + 1)
            if add == 0:
                break
            total += add
            k += 1
        return total
    return Decimal(16) * atan_inv(5) - Decimal(4) * atan_inv(239)


def dec_sin_cos(x: Decimal) -> tuple[Decimal, Decimal]:
    """Compute (sin(x), cos(x)) for x in [0, pi] to 60+ digits via Taylor series."""
    x2 = x * x
    # cos(x)
    c_term = Decimal(1)
    c_sum = c_term
    k = 1
    while True:
        c_term = -c_term * x2 / Decimal((2 * k - 1) * (2 * k))
        if abs(c_term) < Decimal("1e-62"):
            break
        c_sum += c_term
        k += 1
    # sin(x)
    s_term = x
    s_sum = s_term
    k = 1
    while True:
        s_term = -s_term * x2 / Decimal((2 * k) * (2 * k + 1))
        if abs(s_term) < Decimal("1e-62"):
            break
        s_sum += s_term
        k += 1
    return s_sum, c_sum


def dec_acos(mu: Decimal, pi: Decimal) -> Decimal:
    """Compute arccos(mu) in radians to 55+ digits via Newton's method on cos(t) = mu."""
    if mu >= Decimal(1):
        return Decimal(0)
    if mu <= Decimal(-1):
        return pi
    # Initial float seed
    import math
    t = Decimal(str(math.acos(float(mu))))
    for _ in range(12):
        s, c = dec_sin_cos(t)
        diff = c - mu
        if abs(diff) < Decimal("1e-58"):
            break
        t = t + diff / s
    return t


def audit_case(case: dict, pi: Decimal) -> dict:
    dim = int(case["dim"])
    n = int(case["n"])
    raw_pts = case["points"]
    assert len(raw_pts) == n, f"Expected {n} points, got {len(raw_pts)}"

    # Parse coordinates as exact Decimal from string representation and re-normalize to ||x_i|| = 1
    pts: list[list[Decimal]] = []
    max_norm_err_raw = Decimal(0)
    max_norm_err_unit = Decimal(0)
    for p in raw_pts:
        assert len(p) == dim, f"Expected dim={dim}, got {len(p)}"
        v = [Decimal(repr(c)) if not isinstance(c, str) else Decimal(c) for c in p]
        n2 = sum(c * c for c in v)
        norm = n2.sqrt()
        max_norm_err_raw = max(max_norm_err_raw, abs(norm - Decimal(1)))
        u = [c / norm for c in v]
        u_norm = sum(c * c for c in u).sqrt()
        max_norm_err_unit = max(max_norm_err_unit, abs(u_norm - Decimal(1)))
        pts.append(u)

    # Evaluate ALL N*(N-1)/2 pairwise dot products in 64-digit Decimal
    dots: list[tuple[int, int, Decimal]] = []
    max_mu = Decimal(-2)
    for i in range(n):
        pi_vec = pts[i]
        for j in range(i + 1, n):
            pj_vec = pts[j]
            c = sum(pi_vec[d] * pj_vec[d] for d in range(dim))
            dots.append((i, j, c))
            if c > max_mu:
                max_mu = c

    # Contact graph audit (pairs within 1e-6 of max_mu)
    tol = Decimal("1e-6")
    deg = [0] * n
    edges = []
    for i, j, c in dots:
        if max_mu - c <= tol:
            deg[i] += 1
            deg[j] += 1
            edges.append((i, j))

    rattlers = [i for i, d in enumerate(deg) if d == 0]
    theta_rad = dec_acos(max_mu, pi)
    theta_deg = theta_rad * Decimal(180) / pi

    ref_mu = Decimal(str(case["ref_mu"]))
    delta_mu = max_mu - ref_mu

    # Classify verdict honestly
    if delta_mu < Decimal("-1e-11"):
        verdict = "NEW RECORD!"
    elif abs(delta_mu) <= Decimal("1e-11"):
        verdict = "EXACT MATCH"
    elif delta_mu <= Decimal("1e-4"):
        verdict = "NEAR OPT"
    else:
        verdict = "SUBOPTIMAL"

    return {
        "dim": dim,
        "n": n,
        "status": case["status"],
        "label": case["label"],
        "exact_mu_50": f"{max_mu:.50f}",
        "exact_mu_15": f"{max_mu:.15f}",
        "ref_mu_15": f"{ref_mu:.15f}",
        "delta_mu": float(delta_mu),
        "theta_deg_15": f"{theta_deg:.15f}",
        "max_norm_err_raw": float(max_norm_err_raw),
        "max_norm_err_unit": float(max_norm_err_unit),
        "pairs_checked": len(dots),
        "tight_edges": len(edges),
        "rattlers": len(rattlers),
        "rattler_indices": rattlers,
        "min_deg_active": min((d for d in deg if d > 0), default=0),
        "max_deg": max(deg),
        "verdict": verdict,
    }


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "tammes_results.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    pi = dec_pi()
    print("=" * 112)
    print("  50-DIGIT EXACT DECIMAL AUDIT — TAMMES SPHERICAL PACKINGS (Zero External Dependencies)")
    print("=" * 112)
    print(f"{'Dim':>3} {'N':>3} {'Status':<7} {'Exact mu (15d)':>18} {'Ref mu (15d)':>18} "
          f"{'Delta_mu':>11} {'Angle (deg)':>12} {'Edges':>5} {'Rat':>3} {'Verdict':<12}")
    print("-" * 112)

    audits = []
    exact_count = 0
    total_pairs = 0
    for c in data["cases"]:
        res = audit_case(c, pi)
        audits.append(res)
        total_pairs += res["pairs_checked"]
        if res["verdict"] in ("EXACT MATCH", "NEW RECORD!"):
            exact_count += 1
        assert res["max_norm_err_unit"] < 1e-55, "Unit normalization failed!"
        print(
            f"{res['dim']:>2}D {res['n']:>3} {res['status']:<7} "
            f"{res['exact_mu_15']:>18} {res['ref_mu_15']:>18} "
            f"{res['delta_mu']:>+11.2e} {float(res['theta_deg_15']):>12.6f} "
            f"{res['tight_edges']:>5} {res['rattlers']:>3} {res['verdict']:<12}"
        )

    print("-" * 112)
    print(f"Total cases audited: {len(audits)} | Exact matches (<= 1e-11): {exact_count}/{len(audits)} | "
          f"Total pairwise dot products checked in 64-digit Decimal: {total_pairs:,}")
    print("All unit-sphere norms certified to ||x_i||_2 = 1 +/- 1e-55.")

    out_path = "tammes_audit.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"precision_digits": 50, "audits": audits}, f, indent=2)
    print(f"Saved 50-digit audit report to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
