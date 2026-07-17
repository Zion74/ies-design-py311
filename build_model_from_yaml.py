from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
IES_DESIGN_DIR = PROJECT_ROOT / "松山湖" / "单元模块库" / "ies_design"


@dataclass
class YamlModelBuild:
    """Objects produced by the YAML -> OEMOF/Pyomo build pipeline."""

    scenario_path: Path
    resolved_scenario: dict[str, Any]
    validation: dict[str, Any]
    model_spec: dict[str, Any]
    dispatch_spec: dict[str, Any]
    energy_system: Any
    optimization_model: Any
    node_specs: list[dict[str, Any]]
    skipped_components: list[dict[str, Any]]
    solve_result: dict[str, Any] | None = None


def build_model_from_yaml(
    scenario_path: str | Path,
    *,
    project_root: str | Path = PROJECT_ROOT,
    month: int = 1,
    periods: int = 24,
    capacity_assignment: dict[str, dict[str, float]] | None = None,
    accept_default_bounds: bool = False,
    solve: bool = False,
    solver_names: list[str] | None = None,
) -> YamlModelBuild:
    """Build a real OEMOF EnergySystem and Pyomo model from a scenario YAML.

    ``optimization_model`` is the unsolved ``oemof.solph.Model`` (a Pyomo
    concrete model). Set ``solve=True`` to run the same dispatch specification
    through the repository's solver adapter as well.
    """

    root = Path(project_root).resolve()
    ies_design_dir = root / "松山湖" / "单元模块库" / "ies_design"
    if not ies_design_dir.exists():
        raise FileNotFoundError(f"IES design module directory not found: {ies_design_dir}")
    if str(ies_design_dir) not in sys.path:
        sys.path.insert(0, str(ies_design_dir))

    from defaults_resolver import DefaultsResolver
    from generic_energy_hub_inputs import GenericEnergyHubInputs
    from generic_model_builder import GenericModelBuilder
    from generic_oemof_factory import GenericOemofFactory
    from scenario_loader import ScenarioLoader
    from schema_validator import SchemaValidator

    source = _resolve_scenario_path(scenario_path, root)
    resolved = DefaultsResolver(ies_design_dir / "defaults").resolve(
        ScenarioLoader.load(source)
    )
    validation_result = SchemaValidator.validate(resolved, project_root=root)
    validation = {
        "ok": validation_result.ok,
        "runnable": validation_result.runnable,
        "status": validation_result.status,
        "backend": validation_result.backend,
        "errors": list(validation_result.errors),
        "warnings": list(validation_result.warnings),
    }
    if not validation_result.ok:
        details = "; ".join(validation_result.errors)
        raise ValueError(f"Scenario validation failed: {details}")

    model_spec = GenericModelBuilder.build(resolved, build_oemof=False)
    dispatch_spec = GenericEnergyHubInputs.build_dispatch_spec(
        resolved,
        project_root=root,
        month=month,
        periods=periods,
        capacity_assignment=capacity_assignment,
        accept_default_bounds=accept_default_bounds,
    )
    oemof_build = GenericOemofFactory.build(dispatch_spec, periods=periods)
    if not oemof_build.get("created"):
        raise RuntimeError(f"OEMOF model build failed: {oemof_build.get('error', '')}")

    import oemof.solph as solph

    energy_system = oemof_build["energy_system"]
    optimization_model = solph.Model(energy_system)
    solve_result = None
    if solve:
        solve_result = GenericOemofFactory.solve_dispatch(
            dispatch_spec,
            periods=periods,
            solver_names=solver_names or _preferred_solver_order(),
        )

    return YamlModelBuild(
        scenario_path=source,
        resolved_scenario=resolved,
        validation=validation,
        model_spec=model_spec,
        dispatch_spec=dispatch_spec,
        energy_system=energy_system,
        optimization_model=optimization_model,
        node_specs=list(oemof_build.get("node_specs", [])),
        skipped_components=list(oemof_build.get("skipped_components", [])),
        solve_result=solve_result,
    )


def export_yaml_model_build(build: YamlModelBuild, output_dir: str | Path) -> dict[str, Path]:
    """Export only serializable, collaboration-friendly build artifacts."""

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "resolved_scenario": output / "resolved_scenario.json",
        "model_spec": output / "model_spec.json",
        "dispatch_spec": output / "dispatch_spec.json",
        "build_summary": output / "model_build_summary.json",
    }
    _write_json(paths["resolved_scenario"], build.resolved_scenario)
    _write_json(paths["model_spec"], build.model_spec)
    _write_json(paths["dispatch_spec"], build.dispatch_spec)
    _write_json(paths["build_summary"], build_summary(build))
    return paths


def build_summary(build: YamlModelBuild) -> dict[str, Any]:
    model = build.optimization_model
    solve_result = build.solve_result or {}
    return {
        "schema_version": "yaml_model_build.v1",
        "scenario_path": str(build.scenario_path),
        "scenario_id": build.resolved_scenario.get("scenario", {}).get("id", ""),
        "validation": build.validation,
        "backend": build.model_spec.get("backend", ""),
        "periods": int(build.dispatch_spec.get("periods", 0)),
        "bus_count": len(build.dispatch_spec.get("buses", [])),
        "component_count": len(build.dispatch_spec.get("components", [])),
        "oemof_node_count": len(build.energy_system.nodes),
        "pyomo_variable_count": int(model.nvariables()),
        "pyomo_constraint_count": int(model.nconstraints()),
        "skipped_components": build.skipped_components,
        "solve": {
            "requested": build.solve_result is not None,
            "dispatch_solved": bool(solve_result.get("dispatch_solved", False)),
            "solver": solve_result.get("solver", ""),
            "termination_condition": solve_result.get("termination_condition", ""),
            "objective_value": solve_result.get("objective_value"),
            "error": solve_result.get("error", ""),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build an OEMOF EnergySystem and Pyomo optimization model from scenario YAML"
    )
    parser.add_argument("--scenario", required=True, help="Path to scenario.yaml")
    parser.add_argument("--output", default="DesignResults/yaml_model_build")
    parser.add_argument("--month", type=int, default=1)
    parser.add_argument("--periods", type=int, default=24)
    parser.add_argument(
        "--accept-default-bounds",
        action="store_true",
        help="Fill missing capacity bounds with documented acceptance defaults",
    )
    parser.add_argument("--solve", action="store_true", help="Solve the built dispatch model")
    parser.add_argument(
        "--solver",
        choices=["auto", "gurobi_direct", "highs", "glpk"],
        default="auto",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    solver_names = None if args.solver == "auto" else [args.solver]
    build = build_model_from_yaml(
        args.scenario,
        month=args.month,
        periods=args.periods,
        accept_default_bounds=args.accept_default_bounds,
        solve=args.solve,
        solver_names=solver_names,
    )
    outputs = export_yaml_model_build(build, args.output)
    summary = build_summary(build)
    print("YAML model build passed")
    print(f"  scenario: {summary['scenario_id']}")
    print(f"  OEMOF nodes: {summary['oemof_node_count']}")
    print(f"  Pyomo variables: {summary['pyomo_variable_count']}")
    print(f"  Pyomo constraints: {summary['pyomo_constraint_count']}")
    if args.solve:
        print(f"  solver: {summary['solve']['solver']}")
        print(f"  termination: {summary['solve']['termination_condition']}")
        if not summary["solve"]["dispatch_solved"]:
            print(f"  error: {summary['solve']['error']}")
            return 3
    print("  artifacts:")
    for name, path in outputs.items():
        print(f"    {name}: {path}")
    return 0


def _preferred_solver_order() -> list[str]:
    try:
        from solver_config import preferred_solver_order

        return preferred_solver_order()
    except Exception:
        return ["highs", "glpk"]


def _resolve_scenario_path(value: str | Path, project_root: Path) -> Path:
    path = Path(value)
    candidates = [path, project_root / path] if not path.is_absolute() else [path]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    raise FileNotFoundError(f"Scenario YAML not found: {value}")


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
