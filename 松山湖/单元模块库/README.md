# 单元模块库与上下层求解入口

本目录保存设备模块、场景解析和通用 Energy Hub 建模代码。仓库同时保留了一套可供合作方参考的“上层容量搜索—下层运行调度—求解器”实现；为避免维护两份相同代码，求解流程位于仓库根目录，未复制到设备模块包内部。

## 调用链

1. `run_pymoo.py`：命令行入口，选择案例、搜索规模和求解器。
2. `cchp_pymoo/algorithms.py`、`cchp_pymoo/problem.py`：上层 `pymoo` NSGA-II/DE 容量搜索。
3. `cchp_pymoo/evaluator.py`：把每个容量候选传入下层运行模型，并汇总年化经济性、匹配度和碳排放指标。
4. `cchp_pymoo/operation_solph06.py`：下层 OEMOF/Pyomo 电—热—冷调度模型。
5. `cchp_pymoo/solver.py`：Gurobi (`gurobi_direct`) 与开源 HiGHS 的可用性检测和选择。

## 一键跑通上下层流程

在仓库根目录执行：

```powershell
uv sync
uv run --project . python run_bilevel_smoke.py --solver highs
```

该命令执行一个很小的 NSGA-II 搜索。每个上层候选都会调用一次下层 24 小时调度，并检查结果文件中存在非惩罚目标值。输出位于 `Results_py311/`。

如需验证本机 Gurobi 许可证和商业求解器接口：

```powershell
uv run --project . python run_bilevel_smoke.py --solver gurobi_direct
```

相关自动化测试：

```powershell
uv run --project . python -m pytest tests/test_cchp_pymoo_solver.py tests/test_cchp_pymoo_operation.py tests/test_cchp_pymoo_cli.py tests/test_bilevel_smoke.py -q
```

## 从 YAML 直接构建模型

合作方可使用仓库根目录的 `build_model_from_yaml.py`，从场景 YAML 得到 OEMOF `EnergySystem`、Pyomo 优化模型及可审计 JSON：

```powershell
uv run --project . python build_model_from_yaml.py `
  --scenario "松山湖\单元模块库\ies_design\scenarios\tobacco_factory\scenario.yaml" `
  --accept-default-bounds --solve --solver highs
```

代码调用方式：

```python
from build_model_from_yaml import build_model_from_yaml

build = build_model_from_yaml(
    "松山湖/单元模块库/ies_design/scenarios/tobacco_factory/scenario.yaml",
    accept_default_bounds=True,
)
energy_system = build.energy_system
pyomo_model = build.optimization_model
```

## 模型性质说明

当前下层调度变量均为连续变量，因此是 LP，不应称为 MILP。仓库虽然接入了 Gurobi，但“使用商业求解器”和“模型含整数变量”是两件事。旧 `operation.py` 中有一段已注释的二进制变量示例；只有正式加入设备启停、最小开停机时间、储能充放互斥等二进制约束后，下层才是 MILP。
