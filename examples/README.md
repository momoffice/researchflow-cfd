# 用五个例子理解核查结果

所有数字都是教学用合成数据。请在仓库根目录执行 `python -IB -X utf8 examples/demo.py`。脚本逐项核对返回状态和关键证据，并在结果不符时退出。

| 输入 | 预期 | 判断依据 |
|---|---|---|
| [基准](baseline.csv) 与 [换算](converted.csv) | `ok` | A 工况同一指标的 2 kPa 等于 2000 Pa |
| 基准与 [单位误改](unit-slip.csv) | `blocked` | 数值未变，单位从 kPa 被写成 Pa |
| [原句](before.txt) 与 [改句](after.txt) | `review` | 原句下降了 15%，改句只剩下 15% |
| [缺少网格族信息](grid.csv) | `review` | 只有单元数、控制条件与压降值，尚不能确认系统加密 |
| [补充网格族信息](grid-family.csv) | `review` | 可以条件估算 GCI，仍缺独立的不确定度上界 |

## 复算网格示例

三组网格的单元数分别为 125,000、1,000,000 和 8,000,000。声明三维、同一网格族和系统加密后，特征间距比为 2。压降依次是 108、102、100.5 Pa，相邻差值之比为 4，因此观测阶为 2。使用示例返回的安全系数 1.25，细网格 GCI 为 `1.25 × (1.5 / 100.5) / (2² − 1) × 100% ≈ 0.622%`。

```sh
python -IB -X utf8 skills/researchflow-cfd/scripts/rfcheck.py grid --root examples --purpose exercise grid-family.csv
```

检查 `triplets[0].gci_fine_pct`、`pct_bounds_status` 和 `independence`。真实研究还需核实网格质量、迭代误差、统计波动、渐近性和测点定义。不要把演示数据并入论文。

[核查说明](../skills/researchflow-cfd/references/checks/cfd.md) · [回到首页](../README.md)
