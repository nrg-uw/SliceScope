import pickle
import logging
import numpy as np
import pandas as pd
import gurobipy as gp
from gurobipy import GRB

from simulator.optimizer.delta_lookups import compute_lookups_parallel
from simulator.optimizer.helpers import measure_time
from simulator.optimizer.slice_slas import process_slice_slas
from simulator.optimizer.score import compute_tolerance_ms

import simulator.config as cfg


# ============================================================
# Calibration parameters
# ============================================================

ROBUSTNESS_MARGIN = 0.25
OVERHEAD_WEIGHT_KAPPA = 100.0
OVERHEAD_REF_BYTES = 20.0

SLICE_PRIORITY = {"URLLC": 0, "eMBB": 1, "mMTC": 2}
DEFAULT_MAX_TRIALS = 20
OPTIMIZER_TIME_LIMIT_SEC = 1e-6


# ============================================================
# Result formatting
# ============================================================


def optimizer_results_to_df(
    x,
    slices,
    delta_ranges,
    error_lookup,
    overhead_lookup,
    error_tolerances,
    metrics,
):
    total_overhead = 0.0
    total_error = 0.0
    metric_dfs = {}
    deltas = {m: {} for m in metrics}
    slas_violated = {m: [] for m in metrics}

    for metric in metrics:
        rows = []
        for slice_name, slice_type in slices.items():
            chosen_delta = None
            for delta in delta_ranges[metric][slice_type]:
                if x[metric, slice_name, delta].X > 0.5:
                    chosen_delta = delta
                    break

            if chosen_delta is None:
                slas_violated[metric].append({slice_name: slice_type})
                continue

            err = error_lookup[metric][chosen_delta][slice_name]
            oh = overhead_lookup[metric][chosen_delta][slice_name]
            tol = error_tolerances[metric][slice_type]

            total_error += err
            total_overhead += oh
            deltas[metric][slice_name] = chosen_delta

            if err > tol:
                slas_violated[metric].append({slice_name: slice_type})

            rows.append(
                {
                    "Slice": slice_name,
                    "Type": slice_type,
                    "Delta": chosen_delta * 1e3,
                    "Error (%)": err,
                    "Tolerance (%)": tol,
                    "Overhead (bytes/metric)": oh,
                }
            )

        df = (
            pd.DataFrame(rows).set_index("Slice")
            if rows
            else pd.DataFrame().set_index("Slice")
        )
        metric_dfs[metric] = df

    summary = {"total_overhead": total_overhead, "total_error": total_error}
    return summary, metric_dfs, deltas, slas_violated


# ============================================================
# MILP optimizer (v3)
# ============================================================


def optimize_deltas(
    slices,
    delta_ranges,
    error_lookups,
    overhead_lookups,
    error_tolerances,
    metrics,
    lambda_tradeoff=0.5,
):

    with gp.Env(empty=True) as env:
        env.setParam("OutputFlag", 0)
        env.start()

        with gp.Model("delta_optimization", env=env) as model:

            x = {}
            for m in metrics:
                for s, st in slices.items():
                    for d in delta_ranges[m][st]:
                        x[m, s, d] = model.addVar(vtype=GRB.BINARY)

            max_overhead = max(
                overhead_lookups[m][d][s]
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )
            min_overhead = min(
                overhead_lookups[m][d][s]
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )

            max_error = max(
                error_lookups[m][d][s]
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )
            min_error = min(
                error_lookups[m][d][s]
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )

            oh_denom = max_overhead - min_overhead or 1.0
            err_denom = max_error - min_error or 1.0

            error_objective = gp.quicksum(
                x[m, s, d] * (error_lookups[m][d][s] - min_error) / err_denom
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )

            overhead_objective = gp.quicksum(
                x[m, s, d] * (overhead_lookups[m][d][s] - min_overhead) / oh_denom
                for m in metrics
                for s, st in slices.items()
                for d in delta_ranges[m][st]
            )

            overhead_objective *= OVERHEAD_WEIGHT_KAPPA

            model.setObjective(
                lambda_tradeoff * error_objective
                + (1 - lambda_tradeoff) * overhead_objective,
                GRB.MINIMIZE,
            )

            for m in metrics:
                for s, st in slices.items():
                    model.addConstr(
                        gp.quicksum(x[m, s, d] for d in delta_ranges[m][st]) == 1
                    )

                    tol = error_tolerances[m][st]
                    model.addConstr(
                        (1 + ROBUSTNESS_MARGIN)
                        * gp.quicksum(
                            x[m, s, d] * error_lookups[m][d][s]
                            for d in delta_ranges[m][st]
                        )
                        <= tol
                    )

            model.setParam("TimeLimit", OPTIMIZER_TIME_LIMIT_SEC)
            model.optimize()

            if model.status != GRB.OPTIMAL:
                return None, None, None

            summary, metric_dfs, deltas, _ = optimizer_results_to_df(
                x,
                slices,
                delta_ranges,
                error_lookups,
                overhead_lookups,
                error_tolerances,
                metrics,
            )

            return summary, metric_dfs, deltas


# ============================================================
# Greedy heuristic
# ============================================================


# @measure_time
def run_optimizer_heuristic(
    error_lookups,
    overhead_lookups,
    slices,
    slice_slas,
    delta_ranges,
    overhead_budget,
    metrics,
    max_trials=DEFAULT_MAX_TRIALS,
):
    """
    Greedy SLA-safe fallback heuristic.

    - Iterates over slices in order of criticality
    - Enforces error tolerances per (slice, metric)
    - Minimizes overhead among SLA-valid candidates
    - Falls back to most conservative (min-error) choice if needed
    """

    # Sort slices by criticality (lower value = higher priority)
    sorted_slices = sorted(
        slices.items(),
        key=lambda kv: SLICE_PRIORITY.get(kv[1], 99),
    )

    selected_deltas = {m: {} for m in metrics}
    total_error = 0.0
    total_overhead = 0.0

    slice_slas_df = process_slice_slas(slice_slas)

    for m in metrics:
        for s, st in sorted_slices:
            # Candidate deltas (most conservative first assumed)
            candidates = delta_ranges[m][st][:max_trials]

            sla_value = slice_slas_df[m][s]
            tol_ms = compute_tolerance_ms(sla_value, st)

            # --- Step 1: filter SLA-valid candidates ---
            valid = []
            for d in candidates:
                err = error_lookups[m][d][s]
                oh = overhead_lookups[m][d][s]

                if err <= tol_ms and total_overhead + oh <= overhead_budget:
                    valid.append((d, err, oh))

            # --- Step 2: choose best candidate ---
            if valid:
                d, err, oh = min(valid, key=lambda x: x[2])
            else:
                # fall back to most conservative (min error)
                fallback = []
                for d in candidates:
                    err = error_lookups[m][d][s]
                    oh = overhead_lookups[m][d][s]

                    if total_overhead + oh <= overhead_budget:
                        fallback.append((d, err, oh))

                if not fallback:
                    # Absolute last resort: pick smallest error ignoring budget
                    d = min(
                        candidates,
                        key=lambda d_: error_lookups[m][d_][s],
                    )
                    err = error_lookups[m][d][s]
                    oh = overhead_lookups[m][d][s]
                else:
                    d, err, oh = min(fallback, key=lambda x: x[1])

            selected_deltas[m][s] = d
            total_error += err
            total_overhead += oh

    summary = {
        "total_error": total_error,
        "total_overhead": total_overhead,
    }
    return summary, selected_deltas


# ============================================================
# End-to-end runner
# ============================================================


def run_optimizer(
    dt,
    slices,
    slice_paths,
    slice_slas,
    delta_ranges,
    error_tolerances,
    overhead_budget,
    metrics,
    lambda_tradeoff=0.5,
):

    error_lookups, overhead_lookups = compute_lookups_parallel(
        dt, slices, slice_paths, slice_slas, delta_ranges, metrics
    )

    # Try MILP first
    summary, metric_dfs, deltas = optimize_deltas(
        slices,
        delta_ranges,
        error_lookups,
        overhead_lookups,
        error_tolerances,
        metrics,
        lambda_tradeoff=lambda_tradeoff,
    )

    # Fallback to greedy if MILP did not return optimal solution
    if summary is None:
        # print("==== Using greedy ====")
        summary, deltas = run_optimizer_heuristic(
            error_lookups=error_lookups,
            overhead_lookups=overhead_lookups,
            slices=slices,
            slice_slas=slice_slas,
            delta_ranges=delta_ranges,
            overhead_budget=overhead_budget,
            metrics=metrics,
        )

        # Build metric_dfs for compatibility
        metric_dfs = {}
        for m in metrics:
            rows = []
            for s, st in slices.items():
                d = deltas[m][s]
                rows.append(
                    {
                        "Slice": s,
                        "Type": st,
                        "Delta": d * 1e3,
                        "Error (%)": error_lookups[m][d][s],
                        "Tolerance (%)": error_tolerances[m][st],
                        "Overhead (bytes/metric)": overhead_lookups[m][d][s],
                    }
                )
            metric_dfs[m] = pd.DataFrame(rows).set_index("Slice")

    return summary, metric_dfs, deltas


def slas_violated_to_df(slas_violated):
    """Convert the slas_violated dictionary to a DataFrame."""
    results = []

    for metric, slices in slas_violated.items():
        for slice in slices:
            for slice_name, slice_type in slice.items():
                results.append(
                    {
                        "Slice": slice_name,
                        "Type": slice_type,
                        "Metric": metric,
                    }
                )

    if not results:
        print("No SLA violations.")
        # Return an empty DataFrame with the expected structure
        slas_violated_by_type = pd.DataFrame(columns=["Type", "Metric"]).set_index(
            "Type"
        )
        print("SLAs violated by type:")
        print(slas_violated_by_type)
        return slas_violated_by_type

    # Create DataFrame if results are present
    df = pd.DataFrame(results)
    df.set_index("Slice", inplace=True)

    slas_violated_by_type = df.groupby(["Type", "Metric"]).size().unstack().fillna(0)
    print("SLAs violated by type:")
    print(slas_violated_by_type)

    return slas_violated_by_type


# @measure_time
def get_active_slices(dt, slice_slas):
    """For a given dt datapoint, return the active slices."""
    active_slices = []
    for switch_name, dt_stats_switch in dt.items():
        for slice_name, dt_stats_slice in dt_stats_switch.items():
            if dt_stats_slice:
                active_slices.append(slice_name)

    active_slices = list(set(active_slices))
    slices = {
        slice_name: slice_slas[slice_name]["type"]
        for slice_name in slice_slas.keys()
        if slice_name in active_slices
    }
    return slices


def show_delta_summaries(metric_df):
    """Display summaries of delta values for each slice type."""
    if "Type" in metric_df.columns:
        grouped = metric_df.groupby("Type")

        # Find the mean, min, and max delta values for each slice type
        summary = grouped["Delta"].agg(["mean", "min", "max"])
        print(summary)
