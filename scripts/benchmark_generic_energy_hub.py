from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any


def _add_ies_design_path(root: Path) -> Path:
    candidates = [
        root / "松山湖" / "单元模块库" / "ies_design",
        root / "松山湖" / "单元模块库" / "py311版本模块库" / "松山湖" / "单元模块库" / "ies_design",
        root / "ies_design",
    ]
    for path in candidates:
        if (path / "generic_oemof_factory.py").exists():
            sys.path.insert(0, str(path))
            return path
    for factory in root.rglob("generic_oemof_factory.py"):
        if factory.parent.name == "ies_design":
            sys.path.insert(0, str(factory.parent))
            return factory.parent
    raise FileNotFoundError(f"Cannot locate ies_design under {root}")


def _grid_case(periods: int) -> dict[str, Any]:
    demand = [8 + (idx % 6) for idx in range(periods)]
    return {
        "buses": [{"id": "electricity"}],
        "demand_sinks": [{"id": "electricity_demand", "input_carrier": "electricity", "profile": demand}],
        "components": [
            {
                "id": "grid",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 100},
                "variable_costs": 1.0,
            }
        ],
    }


def _pv_grid_case(periods: int) -> dict[str, Any]:
    demand = [10.0] * periods
    pv = [0, 0, 4, 8, 12, 8, 4, 0] * ((periods + 7) // 8)
    return {
        "buses": [{"id": "electricity"}],
        "demand_sinks": [{"id": "electricity_demand", "input_carrier": "electricity", "profile": demand}],
        "components": [
            {
                "id": "pv",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "fixed_profile": pv[:periods],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 1},
                "variable_costs": 0,
            },
            {
                "id": "grid",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 100},
                "variable_costs": 1.0,
            },
        ],
    }


def _heat_pump_case(periods: int) -> dict[str, Any]:
    heat = [12.0] * periods
    return {
        "buses": [{"id": "electricity"}, {"id": "heat"}],
        "demand_sinks": [{"id": "heat_demand", "input_carrier": "heat", "profile": heat}],
        "components": [
            {
                "id": "grid",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 100},
                "variable_costs": 1.0,
            },
            {
                "id": "heat_pump",
                "component_type": "Transformer",
                "input_carriers": ["electricity"],
                "output_carriers": ["heat"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 20},
                "conversion_factor": 3.0,
            },
        ],
    }


def _chp_case(periods: int) -> dict[str, Any]:
    return {
        "buses": [{"id": "natural_gas"}, {"id": "electricity"}, {"id": "heat"}],
        "demand_sinks": [
            {"id": "electricity_demand", "input_carrier": "electricity", "profile": [4.0] * periods},
            {"id": "heat_demand", "input_carrier": "heat", "profile": [5.0] * periods},
        ],
        "components": [
            {
                "id": "gas_source",
                "component_type": "Source",
                "output_carriers": ["natural_gas"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 100},
                "variable_costs": 1.0,
            },
            {
                "id": "chp",
                "component_type": "Transformer",
                "input_carriers": ["natural_gas"],
                "output_carriers": ["electricity", "heat"],
                "capacity_variables": [{"variable_name": "electric_capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"electric_capacity_kw": 20},
                "conversion_factors": {"electricity": 0.4, "heat": 0.5},
            },
        ],
    }


def _storage_case(periods: int) -> dict[str, Any]:
    demand_pattern = [6, 16, 6, 16, 6, 16]
    pv_pattern = [12, 0, 12, 0, 12, 0]
    demand = (demand_pattern * ((periods + len(demand_pattern) - 1) // len(demand_pattern)))[:periods]
    pv = (pv_pattern * ((periods + len(pv_pattern) - 1) // len(pv_pattern)))[:periods]
    return {
        "buses": [{"id": "electricity"}],
        "demand_sinks": [{"id": "electricity_demand", "input_carrier": "electricity", "profile": demand}],
        "components": [
            {
                "id": "pv",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "fixed_profile": pv,
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 1},
                "variable_costs": 0,
            },
            {
                "id": "grid",
                "component_type": "Source",
                "output_carriers": ["electricity"],
                "capacity_variables": [{"variable_name": "capacity_kw", "role": "primary_capacity"}],
                "applied_capacities": {"capacity_kw": 100},
                "variable_costs": 1.0,
            },
            {
                "id": "battery",
                "component_type": "GenericStorage",
                "input_carriers": ["electricity"],
                "output_carriers": ["electricity"],
                "capacity_variables": [
                    {"variable_name": "power_kw", "role": "primary_capacity"},
                    {"variable_name": "capacity_kwh", "role": "energy_capacity"},
                ],
                "applied_capacities": {"power_kw": 10, "capacity_kwh": 20},
                "charge_efficiency": 0.95,
                "discharge_efficiency": 0.95,
                "loss_rate": 0,
            },
        ],
    }


def _cases(periods: int) -> list[tuple[str, dict[str, Any]]]:
    return [
        ("grid_electric", _grid_case(periods)),
        ("pv_grid", _pv_grid_case(periods)),
        ("heat_pump", _heat_pump_case(periods)),
        ("chp_multi_output", _chp_case(periods)),
        ("storage_shift", _storage_case(periods)),
    ]


def _flow_map(result: dict[str, Any]) -> dict[str, float]:
    flows = result.get("dispatch_summary", {}).get("flow_totals", []) or []
    return {
        f"{row.get('from')}->{row.get('to')}": float(row.get("sum", 0) or 0)
        for row in flows
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--solver", action="append", required=True)
    parser.add_argument("--periods", type=int, default=24)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    root = Path.cwd()
    ies_dir = _add_ies_design_path(root)
    from generic_oemof_factory import GenericOemofFactory

    import oemof.solph as solph
    import pyomo
    import numpy
    import pandas

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    details: dict[str, Any] = {
        "label": args.label,
        "root": str(root),
        "ies_design": str(ies_dir),
        "python": sys.version,
        "versions": {
            "oemof.solph": getattr(solph, "__version__", ""),
            "pyomo": getattr(pyomo, "__version__", ""),
            "numpy": getattr(numpy, "__version__", ""),
            "pandas": getattr(pandas, "__version__", ""),
        },
        "solver_names": args.solver,
        "periods": args.periods,
        "repeats": args.repeats,
        "cases": {},
    }

    for case_name, spec in _cases(args.periods):
        for _ in range(args.warmup):
            GenericOemofFactory.solve_dispatch(spec, periods=args.periods, solver_names=args.solver)

        timings = []
        last_result: dict[str, Any] | None = None
        for _ in range(args.repeats):
            start = time.perf_counter()
            last_result = GenericOemofFactory.solve_dispatch(spec, periods=args.periods, solver_names=args.solver)
            timings.append(time.perf_counter() - start)

        assert last_result is not None
        row = {
            "label": args.label,
            "case": case_name,
            "solver": last_result.get("solver", ""),
            "dispatch_solved": bool(last_result.get("dispatch_solved", False)),
            "termination_condition": last_result.get("termination_condition", ""),
            "objective_value": last_result.get("objective_value"),
            "mean_seconds": statistics.mean(timings),
            "median_seconds": statistics.median(timings),
            "min_seconds": min(timings),
            "max_seconds": max(timings),
            "node_count": last_result.get("node_count", 0),
            "error": last_result.get("error", ""),
        }
        rows.append(row)
        details["cases"][case_name] = {
            **row,
            "timings": timings,
            "flows": _flow_map(last_result),
            "storage_content": last_result.get("dispatch_summary", {}).get("storage_content", []),
        }
        print(json.dumps(row, ensure_ascii=False))

    csv_path = output_dir / f"{args.label}_benchmark.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    json_path = output_dir / f"{args.label}_benchmark.json"
    json_path.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {csv_path}")
    print(f"Wrote {json_path}")


if __name__ == "__main__":
    main()
