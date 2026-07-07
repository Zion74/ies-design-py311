from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

import oemof.solph as solph
from oemof.solph import components, processing, views

from .solver import preferred_solver_names


class OperationModel:
    """CCHP dispatch model ported to oemof.solph 0.6."""

    def __init__(
        self,
        local_time,
        time_step,
        ele_price,
        gas_price,
        ele_load,
        heat_demand,
        cool_demand,
        wt_output,
        pv_output,
        gt_capacity,
        ehp_capacity,
        ec_capacity,
        ac_capacity,
        ele_storage_io,
        heat_storage_io,
        cool_storage_io,
        config: dict[str, Any] | None = None,
        cb_power=0,
        cb_capacity=0,
        solver_names: list[str] | None = None,
    ):
        self.time_step = int(time_step)
        self.solver_names = solver_names or preferred_solver_names()
        self.solver_used = ""
        self.energy_system = solph.EnergySystem(
            timeindex=pd.date_range(local_time, periods=self.time_step, freq="h"),
            infer_last_interval=True,
        )
        self._nodes: dict[str, Any] = {}
        self._build(
            ele_price=_as_list(ele_price, self.time_step),
            gas_price=_as_list(gas_price, self.time_step),
            ele_load=_as_list(ele_load, self.time_step),
            heat_demand=_as_list(heat_demand, self.time_step),
            cool_demand=_as_list(cool_demand, self.time_step),
            wt_output=_as_list(wt_output, self.time_step),
            pv_output=_as_list(pv_output, self.time_step),
            gt_capacity=float(gt_capacity),
            ehp_capacity=float(ehp_capacity),
            ec_capacity=float(ec_capacity),
            ac_capacity=float(ac_capacity),
            ele_storage_io=float(ele_storage_io),
            heat_storage_io=float(heat_storage_io),
            cool_storage_io=float(cool_storage_io),
            config=config or {},
            cb_power=float(cb_power),
            cb_capacity=float(cb_capacity),
        )
        self.model = solph.Model(self.energy_system)

    def _build(
        self,
        *,
        ele_price,
        gas_price,
        ele_load,
        heat_demand,
        cool_demand,
        wt_output,
        pv_output,
        gt_capacity,
        ehp_capacity,
        ec_capacity,
        ac_capacity,
        ele_storage_io,
        heat_storage_io,
        cool_storage_io,
        config,
        cb_power,
        cb_capacity,
    ) -> None:
        Source = components.Source
        Sink = components.Sink
        Converter = components.Converter
        GenericStorage = components.GenericStorage

        ele_bus = solph.Bus(label="electricity bus")
        heat_bus = solph.Bus(label="heat bus")
        cool_bus = solph.Bus(label="cool bus")
        gas_bus = solph.Bus(label="gas bus")
        self.energy_system.add(ele_bus, heat_bus, cool_bus, gas_bus)

        def add(label: str, node: Any) -> Any:
            self._nodes[label] = node
            self.energy_system.add(node)
            return node

        add(
            "electricity demand",
            Sink(label="electricity demand", inputs={ele_bus: solph.Flow(fix=ele_load, nominal_capacity=1)}),
        )
        add(
            "heat demand",
            Sink(label="heat demand", inputs={heat_bus: solph.Flow(fix=heat_demand, nominal_capacity=1)}),
        )
        add(
            "cool demand",
            Sink(label="cool demand", inputs={cool_bus: solph.Flow(fix=cool_demand, nominal_capacity=1)}),
        )

        grid = add("grid", Source(label="grid", outputs={ele_bus: solph.Flow(nominal_capacity=1e7, variable_costs=ele_price)}))
        heat_source = add(
            "heat source",
            Source(label="heat source", outputs={heat_bus: solph.Flow(nominal_capacity=1e6, variable_costs=1e7)}),
        )
        cool_source = add(
            "cool source",
            Source(label="cool source", outputs={cool_bus: solph.Flow(nominal_capacity=1e6, variable_costs=1e7)}),
        )
        gas = add("gas", Source(label="gas", outputs={gas_bus: solph.Flow(nominal_capacity=1e7, variable_costs=gas_price)}))
        add("wind turbine", Source(label="wind turbine", outputs={ele_bus: solph.Flow(fix=wt_output, nominal_capacity=1)}))
        add("photovoltaic", Source(label="photovoltaic", outputs={ele_bus: solph.Flow(fix=pv_output, nominal_capacity=1)}))

        gt_eta_e = float(config.get("gt_eta_e", 0.33))
        gt_eta_h = float(config.get("gt_eta_h", 0.50))
        ac_cop = float(config.get("ac_cop", 0.75))
        ac_heat_ratio = float(config.get("ac_heat_ratio", 0.983))
        ac_ele_ratio = float(config.get("ac_ele_ratio", 0.017))
        ehp_cop = float(config.get("ehp_cop", 4.44))
        ec_cop = float(config.get("ec_cop", 2.87))
        es_charge_eff = float(config.get("es_charge_eff", 0.95))
        es_discharge_eff = float(config.get("es_discharge_eff", 0.90))
        es_loss_rate = float(config.get("es_loss_rate", 0.000125))
        hs_cs_charge_eff = float(config.get("hs_cs_charge_eff", 0.90))
        hs_cs_discharge_eff = float(config.get("hs_cs_discharge_eff", 0.90))
        hs_cs_loss_rate = float(config.get("hs_cs_loss_rate", 0.001))

        add(
            "gas turbine",
            Converter(
                label="gas turbine",
                inputs={gas_bus: solph.Flow()},
                outputs={
                    ele_bus: solph.Flow(nominal_capacity=max(gt_capacity, 0.0)),
                    heat_bus: solph.Flow(nominal_capacity=max(gt_capacity * 1.5, 0.0)),
                },
                conversion_factors={ele_bus: gt_eta_e, heat_bus: gt_eta_h},
            ),
        )
        add(
            "absorption chiller",
            Converter(
                label="absorption chiller",
                inputs={heat_bus: solph.Flow(), ele_bus: solph.Flow()},
                outputs={cool_bus: solph.Flow(nominal_capacity=max(ac_capacity, 0.0))},
                conversion_factors={cool_bus: ac_cop, heat_bus: ac_heat_ratio, ele_bus: ac_ele_ratio},
            ),
        )
        add(
            "electricity heat pump",
            Converter(
                label="electricity heat pump",
                inputs={ele_bus: solph.Flow()},
                outputs={heat_bus: solph.Flow(nominal_capacity=max(ehp_capacity, 0.0))},
                conversion_factors={heat_bus: ehp_cop},
            ),
        )
        add(
            "electricity chiller",
            Converter(
                label="electricity chiller",
                inputs={ele_bus: solph.Flow()},
                outputs={cool_bus: solph.Flow(nominal_capacity=max(ec_capacity, 0.0))},
                conversion_factors={cool_bus: ec_cop},
            ),
        )

        add(
            "electricity overflow",
            Sink(label="electricity overflow", inputs={ele_bus: solph.Flow(nominal_capacity=1e5, variable_costs=0)}),
        )
        add("heat overflow", Sink(label="heat overflow", inputs={heat_bus: solph.Flow(nominal_capacity=1e5, variable_costs=0)}))
        add("cool overflow", Sink(label="cool overflow", inputs={cool_bus: solph.Flow(nominal_capacity=1e5, variable_costs=0)}))

        if ele_storage_io > 0:
            add(
                "electricity storage",
                GenericStorage(
                    label="electricity storage",
                    inputs={ele_bus: solph.Flow(nominal_capacity=ele_storage_io)},
                    outputs={ele_bus: solph.Flow(nominal_capacity=ele_storage_io)},
                    nominal_capacity=ele_storage_io * 2,
                    loss_rate=es_loss_rate,
                    initial_storage_level=0,
                    inflow_conversion_factor=es_charge_eff,
                    outflow_conversion_factor=es_discharge_eff,
                    balanced=False,
                ),
            )
        if heat_storage_io > 0:
            add(
                "heat storage",
                GenericStorage(
                    label="heat storage",
                    inputs={heat_bus: solph.Flow(nominal_capacity=heat_storage_io)},
                    outputs={heat_bus: solph.Flow(nominal_capacity=heat_storage_io)},
                    nominal_capacity=heat_storage_io * 4 / 3,
                    loss_rate=hs_cs_loss_rate,
                    initial_storage_level=0,
                    inflow_conversion_factor=hs_cs_charge_eff,
                    outflow_conversion_factor=hs_cs_discharge_eff,
                    balanced=False,
                ),
            )
        if cool_storage_io > 0:
            add(
                "cool storage",
                GenericStorage(
                    label="cool storage",
                    inputs={cool_bus: solph.Flow(nominal_capacity=cool_storage_io)},
                    outputs={cool_bus: solph.Flow(nominal_capacity=cool_storage_io)},
                    nominal_capacity=cool_storage_io * 4 / 3,
                    loss_rate=hs_cs_loss_rate,
                    initial_storage_level=0,
                    inflow_conversion_factor=hs_cs_charge_eff,
                    outflow_conversion_factor=hs_cs_discharge_eff,
                    balanced=False,
                ),
            )
        if cb_power > 0 and cb_capacity > 0:
            cb_rte = float(config.get("cb_rte", 0.60))
            add(
                "carnot battery",
                GenericStorage(
                    label="carnot battery",
                    inputs={ele_bus: solph.Flow(nominal_capacity=cb_power)},
                    outputs={ele_bus: solph.Flow(nominal_capacity=cb_power)},
                    nominal_capacity=cb_capacity,
                    loss_rate=float(config.get("cb_loss_rate", 0.002)),
                    initial_storage_level=0,
                    inflow_conversion_factor=cb_rte**0.5,
                    outflow_conversion_factor=cb_rte**0.5,
                    balanced=False,
                ),
            )

        self._flow_refs = {
            "grid": (grid, ele_bus),
            "heat source": (heat_source, heat_bus),
            "cool source": (cool_source, cool_bus),
        }

    def optimise(self) -> None:
        errors: list[str] = []
        for solver_name in self.solver_names:
            try:
                result = self.model.solve(solver=solver_name, solver_io=_solver_io(solver_name), allow_nonoptimal=True)
                termination = _termination_condition(getattr(self.model, "solver_results", result))
                if termination.lower() != "optimal":
                    errors.append(f"{solver_name}: termination_condition={termination}")
                    continue
                self.solver_used = solver_name
                self.energy_system.results = {
                    "main": processing.results(self.model),
                    "meta": {"objective": float(self.model.objective()), "solver": {"backend": solver_name}},
                }
                return
            except Exception as exc:
                errors.append(f"{solver_name}: {exc}")
        raise RuntimeError("; ".join(errors))

    def get_objective_value(self) -> float:
        return float(self.energy_system.results["meta"]["objective"])

    def get_complementary_results(self) -> dict[str, list[float]]:
        results = self.energy_system.results["main"]
        out = {
            "grid": self._node_flow(results, "grid"),
            "gas": self._node_flow(results, "gas"),
            "electricity overflow": self._node_flow(results, "electricity overflow"),
            "heat source": self._node_flow(results, "heat source"),
            "heat overflow": self._node_flow(results, "heat overflow"),
            "cool source": self._node_flow(results, "cool source"),
            "cool overflow": self._node_flow(results, "cool overflow"),
            "gt_ele": self._node_flow(results, "gas turbine", to_label="electricity bus"),
        }
        return {key: values[: self.time_step] for key, values in out.items()}

    def _node_flow(self, results: dict, label: str, to_label: str | None = None) -> list[float]:
        try:
            node = views.node(results, label)
            sequences = node["sequences"]
            for column in sequences.columns:
                edge, variable = column
                source, target = edge
                if variable != "flow":
                    continue
                if to_label is not None and str(target) != to_label:
                    continue
                return [
                    0.0 if pd.isna(value) else float(value)
                    for value in np.array(sequences[column]).tolist()
                ]
        except Exception:
            pass
        return [0.0] * self.time_step


def _as_list(values, length: int) -> list[float]:
    if isinstance(values, (int, float)):
        return [float(values)] * length
    data = [float(value) for value in list(values)]
    if len(data) < length:
        data.extend([data[-1] if data else 0.0] * (length - len(data)))
    return data[:length]


def _solver_io(solver_name: str) -> str | None:
    if solver_name in {"highs", "appsi_highs"}:
        return None
    return "lp"


def _termination_condition(result: Any) -> str:
    try:
        return str(result.solver.termination_condition)
    except Exception:
        return ""
