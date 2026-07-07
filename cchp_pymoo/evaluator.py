from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .operation_solph06 import OperationModel


LAMBDA_E = 1.0
LAMBDA_H = 0.131
LAMBDA_C = 0.064
DEFAULT_EMISSION_FACTORS = {
    "grid": 0.5703,
    "gas": 0.202,
    "heat_source": 0.0,
    "cool_source": 0.0,
}


@dataclass
class EvaluationResult:
    objectives: list[float]
    status: str
    error: str = ""
    indicators: dict[str, float] = field(default_factory=dict)


def cal_solar_output(solar_radiation_list, temperature_list, ppv):
    return [
        ppv * 0.9 * r / 1000 * (1 - 0.0035 * (t - 25))
        for r, t in zip(solar_radiation_list, temperature_list)
    ]


def cal_wind_output(wind_speed_list, pwt):
    ret = [0.0 for _ in range(len(wind_speed_list))]
    for i, w in enumerate(wind_speed_list):
        if 2.5 <= w < 9:
            ret[i] = (w**3 - 2.5**3) / (9**3 - 2.5**3) * pwt
        elif 9 <= w < 25:
            ret[i] = pwt
    return ret


def evaluate_vector(
    vector,
    *,
    method: str,
    case_config: dict[str, Any],
    solver_names: list[str],
    max_typical_days: int | None = None,
) -> EvaluationResult:
    try:
        values = [float(value) for value in vector]
        ppv, pwt, pgt, php, pec, pac, pes, phs, pcs = values[:9]
        cb_power = values[9] if len(values) > 9 else 0.0
        cb_capacity = values[10] if len(values) > 10 else 0.0
        if case_config.get("enable_carnot_battery", False) and cb_power > 1e-3:
            if not (4 * cb_power <= cb_capacity <= 8 * cb_power):
                return EvaluationResult(_penalty(method), "penalty", "invalid Carnot E/P ratio")

        operation_list = pd.read_csv(case_config["data_file"]).to_numpy().tolist()
        typical_days = _load_typical_days(case_config["typical_day_file"])
        if max_typical_days is not None:
            typical_days = dict(list(typical_days.items())[:max_typical_days])

        time_step = 24
        ele_price = case_config["ele_price"][:time_step]
        gas_price = case_config["gas_price"][:time_step]
        emission_factors = _emission_factors(case_config, time_step)
        lambda_e = case_config.get("lambda_e", LAMBDA_E)
        lambda_h = case_config.get("lambda_h", LAMBDA_H)
        lambda_c = case_config.get("lambda_c", LAMBDA_C)

        oc = 0.0
        max_grid_power = 0.0
        net_ele_load = [0.0 for _ in range(8760)]
        net_heat_load = [0.0 for _ in range(8760)]
        net_cool_load = [0.0 for _ in range(8760)]
        euclidean_sum = 0.0

        total_grid_purchase = 0.0
        total_heat_source = 0.0
        total_cool_source = 0.0
        total_ele_load = 0.0
        total_heat_load = 0.0
        total_cool_load = 0.0
        annual_grid_purchase_kwh = 0.0
        annual_gas_consumption_kwh = 0.0
        annual_heat_source_kwh = 0.0
        annual_cool_source_kwh = 0.0
        annual_grid_emission_kg = 0.0
        annual_gas_emission_kg = 0.0
        annual_heat_source_emission_kg = 0.0
        annual_cool_source_emission_kg = 0.0
        gen_ele_list = [0.0 for _ in range(8760)]
        gen_heat_list = [0.0 for _ in range(8760)]
        gen_cool_list = [0.0 for _ in range(8760)]
        load_ele_list = [0.0 for _ in range(8760)]
        load_heat_list = [0.0 for _ in range(8760)]
        load_cool_list = [0.0 for _ in range(8760)]

        for cluster_medoid, represented_days in typical_days.items():
            time_start = (int(cluster_medoid) - 1) * 24
            day_rows = operation_list[time_start : time_start + time_step]
            ele_load = [row[0] for row in day_rows]
            heat_load = [row[1] for row in day_rows]
            cool_load = [row[2] for row in day_rows]
            solar = [row[3] for row in day_rows]
            wind = [row[4] for row in day_rows]
            temp = [row[5] for row in day_rows]
            pv_output = cal_solar_output(solar, temp, ppv)
            wt_output = cal_wind_output(wind, pwt)
            operation_model = OperationModel(
                "01/01/2019",
                time_step,
                ele_price,
                gas_price,
                ele_load,
                heat_load,
                cool_load,
                wt_output,
                pv_output,
                pgt,
                php,
                pec,
                pac,
                pes,
                phs,
                pcs,
                config=case_config,
                cb_power=cb_power,
                cb_capacity=cb_capacity,
                solver_names=solver_names,
            )
            operation_model.optimise()
            day_weight = len(represented_days)
            oc += operation_model.get_objective_value() * day_weight
            complementary = operation_model.get_complementary_results()
            for k in range(24):
                grid_kwh = max(0.0, complementary["grid"][k])
                gas_kwh = max(0.0, complementary["gas"][k])
                heat_source_kwh = max(0.0, complementary["heat source"][k])
                cool_source_kwh = max(0.0, complementary["cool source"][k])
                annual_grid_purchase_kwh += grid_kwh * day_weight
                annual_gas_consumption_kwh += gas_kwh * day_weight
                annual_heat_source_kwh += heat_source_kwh * day_weight
                annual_cool_source_kwh += cool_source_kwh * day_weight
                annual_grid_emission_kg += grid_kwh * emission_factors["grid"][k] * day_weight
                annual_gas_emission_kg += gas_kwh * emission_factors["gas"][k] * day_weight
                annual_heat_source_emission_kg += (
                    heat_source_kwh * emission_factors["heat_source"][k] * day_weight
                )
                annual_cool_source_emission_kg += (
                    cool_source_kwh * emission_factors["cool_source"][k] * day_weight
                )

            for d in represented_days:
                start_index = (int(d) - 1) * 24
                for k in range(24):
                    p_net_e = complementary["grid"][k] - complementary["electricity overflow"][k]
                    p_net_h = complementary["heat source"][k] - complementary["heat overflow"][k]
                    p_net_c = complementary["cool source"][k] - complementary["cool overflow"][k]
                    net_ele_load[start_index + k] = p_net_e
                    net_heat_load[start_index + k] = p_net_h
                    net_cool_load[start_index + k] = p_net_c
                    max_grid_power = max(max_grid_power, complementary["grid"][k])
                    if method == "euclidean":
                        euclidean_sum += np.sqrt(
                            (lambda_e * abs(p_net_e)) ** 2
                            + (lambda_h * abs(p_net_h)) ** 2
                            + (lambda_c * abs(p_net_c)) ** 2
                        )
                    if method in ("pearson", "ssr"):
                        grid_val = complementary["grid"][k]
                        ele_overflow = complementary["electricity overflow"][k]
                        heat_src_val = complementary["heat source"][k]
                        heat_overflow = complementary["heat overflow"][k]
                        cool_src_val = complementary["cool source"][k]
                        cool_overflow = complementary["cool overflow"][k]
                        gen_ele_list[start_index + k] = ele_load[k] - grid_val + ele_overflow
                        gen_heat_list[start_index + k] = heat_load[k] - heat_src_val + heat_overflow
                        gen_cool_list[start_index + k] = cool_load[k] - cool_src_val + cool_overflow
                        load_ele_list[start_index + k] = ele_load[k]
                        load_heat_list[start_index + k] = heat_load[k]
                        load_cool_list[start_index + k] = cool_load[k]
                        total_grid_purchase += max(0, grid_val)
                        total_heat_source += max(0, heat_src_val)
                        total_cool_source += max(0, cool_src_val)
                        total_ele_load += ele_load[k]
                        total_heat_load += heat_load[k]
                        total_cool_load += cool_load[k]

        coeff = case_config["invest_coeff"]
        economic_obj = sum(c * v for c, v in zip(coeff, [ppv, pwt, pgt, php, pec, pac, pes, phs, pcs]))
        economic_obj += case_config.get("storage_fixed_cost", 520) * (phs > 0.1)
        economic_obj += case_config.get("storage_fixed_cost", 520) * (pcs > 0.1)
        economic_obj += case_config.get("capacity_charge", 114.29) * max_grid_power
        economic_obj += oc
        if case_config.get("enable_carnot_battery", False) and cb_power > 0:
            economic_obj += case_config.get("cb_invest_power", 10.0) * cb_power
            economic_obj += case_config.get("cb_invest_capacity", 2.0) * cb_capacity

        matching_obj = _matching_objective(
            method,
            net_ele_load,
            net_heat_load,
            net_cool_load,
            euclidean_sum,
            gen_ele_list,
            gen_heat_list,
            gen_cool_list,
            load_ele_list,
            load_heat_list,
            load_cool_list,
            total_grid_purchase,
            total_heat_source,
            total_cool_source,
            total_ele_load,
            total_heat_load,
            total_cool_load,
        )
        objectives = [float(economic_obj)] if method == "economic_only" else [float(economic_obj), float(matching_obj)]
        if any(np.isnan(item) for item in objectives):
            return EvaluationResult(_penalty(method), "penalty", "NaN objective")
        total_emission = (
            annual_grid_emission_kg
            + annual_gas_emission_kg
            + annual_heat_source_emission_kg
            + annual_cool_source_emission_kg
        )
        indicators = {
            "annual_carbon_emission_kg": float(total_emission),
            "annual_grid_emission_kg": float(annual_grid_emission_kg),
            "annual_gas_emission_kg": float(annual_gas_emission_kg),
            "annual_heat_source_emission_kg": float(annual_heat_source_emission_kg),
            "annual_cool_source_emission_kg": float(annual_cool_source_emission_kg),
            "annual_grid_purchase_kwh": float(annual_grid_purchase_kwh),
            "annual_gas_consumption_kwh": float(annual_gas_consumption_kwh),
            "annual_heat_source_kwh": float(annual_heat_source_kwh),
            "annual_cool_source_kwh": float(annual_cool_source_kwh),
        }
        return EvaluationResult(objectives, "ok", indicators=indicators)
    except Exception as exc:
        return EvaluationResult(_penalty(method), "error", str(exc))


def _load_typical_days(path: str) -> dict[int, list[int]]:
    typical_data = pd.read_excel(path)
    out: dict[int, list[int]] = {}
    for _, row in typical_data.iterrows():
        out[int(row["typicalDayId"])] = [int(item) for item in str(row["days"]).split(",")]
    return out


def _emission_factors(case_config: dict[str, Any], time_step: int) -> dict[str, list[float]]:
    configured = dict(DEFAULT_EMISSION_FACTORS)
    configured.update(case_config.get("emission_factors", {}) or {})
    return {
        "grid": _factor_series(configured.get("grid", 0.0), time_step),
        "gas": _factor_series(configured.get("gas", 0.0), time_step),
        "heat_source": _factor_series(configured.get("heat_source", 0.0), time_step),
        "cool_source": _factor_series(configured.get("cool_source", 0.0), time_step),
    }


def _factor_series(value, length: int) -> list[float]:
    if isinstance(value, (int, float)):
        return [float(value)] * length
    data = [float(item) for item in list(value)]
    if len(data) < length:
        data.extend([data[-1] if data else 0.0] * (length - len(data)))
    return data[:length]


def _matching_objective(
    method,
    net_ele_load,
    net_heat_load,
    net_cool_load,
    euclidean_sum,
    gen_ele_list,
    gen_heat_list,
    gen_cool_list,
    load_ele_list,
    load_heat_list,
    load_cool_list,
    total_grid_purchase,
    total_heat_source,
    total_cool_source,
    total_ele_load,
    total_heat_load,
    total_cool_load,
) -> float:
    if method == "economic_only":
        return 0.0
    if method == "euclidean":
        return float(euclidean_sum / 8760)
    if method == "std":
        return float(np.std(net_ele_load) + np.std(net_heat_load) + np.std(net_cool_load))
    if method == "pearson":
        avg_rho = (
            _safe_corrcoef(gen_ele_list, load_ele_list)
            + _safe_corrcoef(gen_heat_list, load_heat_list)
            + _safe_corrcoef(gen_cool_list, load_cool_list)
        ) / 3
        return float((1 - avg_rho) * 1000)
    if method == "ssr":
        total_external = total_grid_purchase + total_heat_source + total_cool_source
        total_load = total_ele_load + total_heat_load + total_cool_load
        ssr = 1 - total_external / total_load if total_load > 1e-6 else 1.0
        return float((1 - ssr) * 1000)
    raise ValueError(f"Unsupported method: {method}")


def _safe_corrcoef(x, y) -> float:
    x_arr = np.array(x)
    y_arr = np.array(y)
    if np.std(x_arr) < 1e-6 or np.std(y_arr) < 1e-6:
        return 0.0
    return float(np.corrcoef(x_arr, y_arr)[0, 1])


def _penalty(method: str) -> list[float]:
    return [1e10] if method == "economic_only" else [1e10, 1e10]
