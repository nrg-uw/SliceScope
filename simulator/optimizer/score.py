# === Relative error tolerances by slice type ===
SLICE_TYPE_ALPHA = {
    "URLLC": 0.05,  # 5% relative error
    "eMBB": 0.05,  # 5% relative error
    "mMTC": 0.05,  # 5% relative error
}

# === Minimum absolute tolerance in ms ===
EPSILON_FLOOR_MS = 0.002  # 2 µs


# === Tolerance computation function ===
def compute_tolerance_ms(sla_target_ms, slice_type, epsilon_floor_ms=EPSILON_FLOOR_MS):
    alpha = SLICE_TYPE_ALPHA.get(slice_type, 0.01)
    return max(epsilon_floor_ms, alpha * sla_target_ms)
