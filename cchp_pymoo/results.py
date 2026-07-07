from __future__ import annotations

import csv
import json
import platform
import time
from pathlib import Path
from typing import Any

import numpy as np

from .algorithms import MethodResult


METHOD_DIR = {
    "economic_only": "Economic_only",
    "std": "Std",
    "euclidean": "Euclidean",
    "pearson": "Pearson",
    "ssr": "SSR",
}

VAR_NAMES = ["PV", "WT", "GT", "HP", "EC", "AC", "ES", "HS", "CS", "CB_Power", "CB_Capacity"]
INDICATOR_COLUMNS = [
    ("Carbon_Emission_kg", "annual_carbon_emission_kg"),
    ("Grid_Emission_kg", "annual_grid_emission_kg"),
    ("Gas_Emission_kg", "annual_gas_emission_kg"),
    ("Heat_Source_Emission_kg", "annual_heat_source_emission_kg"),
    ("Cool_Source_Emission_kg", "annual_cool_source_emission_kg"),
    ("Grid_Purchase_kWh", "annual_grid_purchase_kwh"),
    ("Gas_Consumption_kWh", "annual_gas_consumption_kwh"),
]


def export_experiment(
    *,
    output_dir: Path,
    case_name: str,
    methods: list[str],
    solver_names: list[str],
    seed: int,
    pop_size: int,
    n_gen: int,
    results: dict[str, MethodResult],
    backend: str = "pymoo",
    case_config: dict[str, Any] | None = None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for method, result in results.items():
        _export_method(output_dir, method, result)
    _write_metadata(output_dir, case_name, methods, solver_names, seed, pop_size, n_gen, backend, case_config)
    _write_report(output_dir, case_name, results, backend)


def _export_method(output_dir: Path, method: str, result: MethodResult) -> None:
    folder = output_dir / METHOD_DIR.get(method, method)
    folder.mkdir(parents=True, exist_ok=True)
    stem = METHOD_DIR.get(method, method)
    np.savetxt(folder / f"ObjV_{stem}.csv", result.F, delimiter=",", header=_objective_header(result.F), comments="")
    np.savetxt(folder / f"Phen_{stem}.csv", result.X, delimiter=",", header=",".join(VAR_NAMES[: result.X.shape[1]]), comments="")
    _write_pareto(folder / f"Pareto_{stem}.csv", result)


def _objective_header(F: np.ndarray) -> str:
    return "Economic_Cost" if F.shape[1] == 1 else "Economic_Cost,Matching_Index"


def _write_pareto(path: Path, result: MethodResult) -> None:
    fieldnames = ["Solution_ID", "Economic_Cost"]
    if result.F.shape[1] > 1:
        fieldnames.append("Matching_Index")
    fieldnames.extend(name for name, _ in INDICATOR_COLUMNS)
    fieldnames.extend(VAR_NAMES[: result.X.shape[1]])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for idx, (x_row, f_row) in enumerate(zip(result.X, result.F)):
            row: dict[str, Any] = {"Solution_ID": idx, "Economic_Cost": float(f_row[0])}
            if result.F.shape[1] > 1:
                row["Matching_Index"] = float(f_row[1])
            indicators = result.indicators[idx] if idx < len(result.indicators) else {}
            for column_name, indicator_name in INDICATOR_COLUMNS:
                row[column_name] = float(indicators.get(indicator_name, 0.0))
            for name, value in zip(VAR_NAMES, x_row):
                row[name] = float(value)
            writer.writerow(row)


def _write_metadata(
    output_dir: Path,
    case_name: str,
    methods,
    solver_names,
    seed,
    pop_size,
    n_gen,
    backend: str,
    case_config: dict[str, Any] | None,
) -> None:
    import oemof.solph
    import pyomo
    import pymoo

    metadata = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "backend": backend,
        "case": case_name,
        "methods": list(methods),
        "solver_names": list(solver_names),
        "seed": seed,
        "pop_size": pop_size,
        "n_gen": n_gen,
        "python": platform.python_version(),
        "pymoo": getattr(pymoo, "__version__", "unknown"),
        "oemof_solph": oemof.solph.__version__,
        "pyomo": pyomo.__version__,
        "emission_factors": (case_config or {}).get("emission_factors", {}),
    }
    try:
        import geatpy

        metadata["geatpy"] = getattr(geatpy, "__version__", "unknown")
    except ImportError:
        metadata["geatpy"] = None
    (output_dir / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_report(output_dir: Path, case_name: str, results: dict[str, MethodResult], backend: str) -> None:
    lines = [f"# py311/{backend} CCHP comparison report", "", f"Case: `{case_name}`", ""]
    for method, result in results.items():
        best_idx = int(np.argmin(result.F[:, 0]))
        lines.extend(
            [
                f"## {method}",
                "",
                f"- Solutions: {len(result.F)}",
                f"- Runtime seconds: {result.runtime_seconds:.3f}",
                f"- Best economic cost: {float(result.F[best_idx, 0]):.6f}",
            ]
        )
        if result.F.shape[1] > 1:
            lines.append(f"- Best matching index: {float(np.min(result.F[:, 1])):.6f}")
        lines.append("")
    (output_dir / "comparison_report.md").write_text("\n".join(lines), encoding="utf-8")
