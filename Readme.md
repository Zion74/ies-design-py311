# Python 3.11 版本模块库原型

本目录是独立于主工程 Python 3.8 环境的迁移验证包，目标是验证“模块库 + 通用 Energy Hub 后端”在 Python 3.11 与新版 `oemof.solph` 下的可行性。

## 当前边界

- Python 版本：3.11
- oemof 版本：`oemof.solph==0.6.4`
- 验证重点：`ies_design` 通用模型构建、OEMOF 节点生成、线性 Energy Hub 调度求解
- 上层优化：已迁移到 `pymoo`，支持 NSGA-II/DE；旧版 `geatpy==2.7.0` 仅保留兼容入口

## 上下层调用与求解器接口

仓库已包含可运行的“上层容量搜索—下层运行调度—求解器”参考实现：

- `run_pymoo.py`：完整实验入口。
- `cchp_pymoo/problem.py`、`cchp_pymoo/algorithms.py`：上层 `pymoo` NSGA-II/DE。
- `cchp_pymoo/evaluator.py`：上层容量候选到下层调度的调用桥梁。
- `cchp_pymoo/operation_solph06.py`：下层 OEMOF/Pyomo 调度模型。
- `cchp_pymoo/solver.py`：Gurobi 与 HiGHS 接入和选择。

开源求解器一键 smoke test：

```powershell
uv sync
uv run --project . python run_bilevel_smoke.py --solver highs
```

验证商业求解器接口时改用 `--solver gurobi_direct`。更详细的合作方阅读入口见 `松山湖/单元模块库/README.md`。

> 当前下层模型是连续 LP，不是 MILP。接入 Gurobi 只说明具备商业求解器接口；只有加入启停、互斥等二进制变量和约束后，才能称为混合整数规划。

## 从 YAML 构建模型

提供给合作方的独立入口是 `build_model_from_yaml.py`。它按以下顺序执行：

`scenario.yaml → 默认参数合并 → Schema 校验 → 通用调度规格 → OEMOF EnergySystem → Pyomo 优化模型`

只构建模型并导出可审计的 JSON：

```powershell
uv run --project . python build_model_from_yaml.py `
  --scenario "松山湖\单元模块库\ies_design\scenarios\tobacco_factory\scenario.yaml" `
  --accept-default-bounds `
  --output "DesignResults\yaml_model_build"
```

构建后使用 HiGHS 求解：

```powershell
uv run --project . python build_model_from_yaml.py `
  --scenario "松山湖\单元模块库\ies_design\scenarios\tobacco_factory\scenario.yaml" `
  --accept-default-bounds --solve --solver highs
```

在 Python 中可直接调用 `build_model_from_yaml(...)`，返回值的 `energy_system` 是 OEMOF 系统对象，`optimization_model` 是尚未求解的 Pyomo 模型。

## 推荐验证命令

```powershell
uv venv --python 3.11
uv pip install -e .
uv run --project . python -m pytest tests/test_cchp_pymoo_solver.py tests/test_cchp_pymoo_operation.py tests/test_cchp_pymoo_cli.py tests/test_bilevel_smoke.py -q
python "松山湖\单元模块库\ies_design\tests\test_generic_oemof_factory.py"
python "松山湖\单元模块库\ies_design\tests\test_generic_energy_hub_inputs.py"
python "松山湖\单元模块库\ies_design\tests\test_generic_dispatch_model.py"
python "松山湖\单元模块库\ies_design\tests\test_tobacco_level3.py"
python design.py --scenario "松山湖\单元模块库\ies_design\scenarios\tobacco_factory\scenario.yaml" --run-generic-design --generic-search-levels 1.0 --solve-generic-dispatch --dispatch-month 1 --dispatch-periods 24 --accept-future --accept-default-bounds --output "DesignResults\tobacco_factory_py311_smoke"
```

## 已知迁移点

- `oemof.solph 0.6` 中 `Transformer` 已迁移为 `components.Converter`。
- `Source`、`Sink`、`Converter`、`GenericStorage` 从 `oemof.solph.components` 获取。
- `Flow` 使用 `oemof.solph.flows.Flow`。
- 新版 `conversion_factors` 支持标量或时间序列，后续可用于时变效率/COP。

## Pareto 后处理入口

单个 py311 结果目录：

```powershell
uv run --project . python run_postprocess.py --result-dir Results_py311\bench_pymoo_german_highs_test_w4_20260618
```

多个 py311 结果目录对比：

```powershell
uv run --project . python run_postprocess.py `
  --result-dirs Results_py311\bench_pymoo_german_highs_test_w4_20260618 Results_py311\bench_geatpy_german_highs_test_w4_20260618 `
  --out Results_py311\postprocess_compare_pymoo_geatpy_german_seed20260618
```

输出包括 `pareto_metrics.csv`、`mcdm_recommendations.csv`、`representative_solutions.csv`、Pareto 图和 Markdown 报告。详细解释见 `../模型库算法库构建资料/py311_Pareto后处理与方案筛选说明.md`。

## 碳排放接口

py311 版会在建模评价时从源侧流量直接计算年化碳排放，不改变现有经济性/匹配度优化目标。排放因子在 `case_config.py` 的 `emission_factors` 中配置，支持标量或 24h 序列：

```python
"emission_factors": {
    "grid": 0.5703,
    "gas": 0.202,
    "heat_source": 0.0,
    "cool_source": 0.0,
}
```

每个 `Pareto_*.csv` 会额外输出：

- `Carbon_Emission_kg`
- `Grid_Emission_kg`
- `Gas_Emission_kg`
- `Heat_Source_Emission_kg`
- `Cool_Source_Emission_kg`
- `Grid_Purchase_kWh`
- `Gas_Consumption_kWh`

合作算法组可以直接读取 `Carbon_Emission_kg` 作为低碳指标；如果要做三目标优化，可在后续把该指标接入第三目标。
