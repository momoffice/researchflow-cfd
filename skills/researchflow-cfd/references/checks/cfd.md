# 从 Fluent 监测数据到 Origin 对照表

仅在执行数值验证或分析信号时使用。输入要能回指实际算例、原始监测文件和统计定义。保留原件，另存 UTF-8 CSV 或 TSV。先读 JSON 判断范围与警告，再导出数据表。所有演示用 exercise，实际材料用 research。

## 1　运行方式

PowerShell 中把 $skill、$py、$root 设置为技能根目录、可用的 Python 3.11+ 解释器完整路径、当前论文项目根目录。数据文件名相对 $root，以 / 分隔。运行时只用标准库。以下研究文件名与参数仅演示用法，实际执行时按来源替换。

~~~powershell
$cli = Join-Path $skill 'scripts/rfcheck.py'
& $py -IB -X utf8 $cli doctor
& $py -IB -X utf8 $cli grid --root $root --purpose research '数据/同工况网格.csv'
& $py -IB -X utf8 $cli timestep --root $root --purpose research '数据/同网格时间步.csv'
& $py -IB -X utf8 $cli fft --root $root --purpose research '数据/液位.csv' --case A --probe P1 --quantity height --unit mm --solver-dt-s 0.001 --save-dt-s 0.01 --compare-windows
~~~

0（ok）表示本次检查没有触发预警。1 需分清 review 和 blocked，前者可有条件结果，后者表示控制条件冲突。2 表示输入或参数无效。指令只读，输出包含来源文件摘要。未知、未给出及不适用均不当作零。不要把退出码、数值相近或某一百分比直接当作网格无关的证明。

## 2　同工况网格和固定网格时间步

一张表只分析一个物理工况、测点和指标。必需列如下。按原始值输入，顺序不限。不要把频率和波动强度放在同一列混算。

~~~csv
purpose,run,case,mesh,cells,solver_dt_s,save_dt_s,start_s,end_s,probe,metric,unit,method,value
~~~

| 字段 | 如何准备 |
|---|---|
| purpose、run | 用途必须与命令一致。run 每行一个唯一的计算编号 |
| case、method | 以可追溯标识对应几何、物性、边界以及数值格式、湍流与界面模型、统计方法。仅名称相同无法证明设置相同 |
| mesh、cells | 网格编号和单元数正整数。网格研究只改变网格，时间步研究固定两列 |
| solver_dt_s、save_dt_s | 固定求解步长和监测保存间隔，单位 s。保存间隔须为步长的整数倍。时间步研究改变步长，默认统一实际保存间隔 |
| start_s、end_s、probe | 共同物理时段及同一监测定义，包括位置、相和提取准则。直接读时序时两端点都包含 |
| metric、unit、value | 已算好的指标、结果单位、数值。常用 mean、rms、fluctuation_rms、peak_to_peak、peak_hz。统一用 Hz 提交峰频。自定义名称的物理限制需另查 |

可将 value 整列改为 series，每行填该级时序的相对路径。此时 metric 只接受上述五个英文名称，unit 是原始监测量单位。每个时序表含 time_s,value 两列，可附 purpose、case、probe、run、unit、mesh，须与主表相符。程序先检查整个时间轴，再在共同窗口计算指定指标。peak_hz 采用去均值、周期 Hann、不补零、全非零频带的单边幅值最大格点。它不能用于三级外推。

可选字段按列完整提供，缺资料时删除整列。额外工况列按完全相同核对，适合补枪径、浸深和流量等。不要把行号或每次变化的文件名当控制条件。source 可填出处，cost_s 可填耗时。时间窗、字段和条件只检查已声明内容。

- 网格估阶需要 dimension 为 2 或 3、family 表明同一网格族、refinement 为 systematic。局部单独细化填 local，仅做差异分析。可提供局部尺寸 local_h_m（m）、同域面积或体积 domain_measure（m² 或 m³）。局部尺寸和网格质量仍需核实，尤其是喷口与界面。
- uncertainty 表示各级结果绝对误差上界，与结果同单位，需独立依据。不能用波动 RMS、样本标准差或空缺填零来代替。未给上界只能作条件估算。--zero-tol 为物理近零阈值，默认 0，仍启用浮点舍入保护。
- 时间步敏感性只比较固定网格及相同物理时长的相邻结果。核实每步迭代收敛、守恒、时间推进格式、局部 Courant 数和统计稳定性。自适应步长或插值输出另做专门分析。参见 [NASA 时间收敛说明](https://www.grc.nasa.gov/www/wind/valid/tutorial/tempconv.html)。
- 保存间隔跨行不同时，仅允许以下汇总量进入人工复核。所有行每一步均保存，两个间隔的相对容差为 10⁻¹²。用 value 列，metric 必须为 time_weighted_mean（同窗时间加权均值）或 time_integral（同窗积分），并在各行 source 填入相对项目根目录的有效原始来源文件。其他控制条件一致，method 需可查回加权或积分方法。程序保存 SHA-256，来源内容和积分过程仍需核查。普通 mean、时序、波动和峰频均不享受该例外。

### 怎么读数值

rows 按细到粗排列，record 保留输入记录序号。pairs 给出细值减粗值、绝对差、相对差（以细值绝对值为分母，单位 %）。参照量无法与零区分时，百分比留空。两级只描述差异。triplets 按相邻三级逐组列出，三套以上需对照各组阶次和极限，不能只选最有利的一组。

令 1、2、3 依次为细、中、粗。h = (domain_measure / cells)^(1/d)。同域缺体积时只用相对尺度 cells^(−1/d)，比例不变。r21 = h₂/h₁，r32 = h₃/h₂。在单调幂律模型 φ(h) ≈ φ₀ + C hᵖ 下求正根。

~~~text
|(φ₃−φ₂)/(φ₂−φ₁)| = (r32^p−1)/(1−r21^(−p))
φ_ext = φ₁ + (φ₁−φ₂)/(r21^p−1)
GCI_fine (%) = 100 × 1.25 × |(φ₁−φ₂)/φ₁| / (r21^p−1)
~~~

中网格 GCI 用 2、3 两级计算。参照 [NASA 网格验证算例](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html) 和 [ASME 误差报告方法与表 1](https://www.asme.org/wwwasmeorg/media/resourcefiles/shop/journals/jfenumaccuracy.pdf)。本工具只拟合单调正阶分支。加密比小于 1.1、差值变号、分辨不出差异、无正根、分母近零等情况暂停估算。1.1 至 1.3 额外提醒。允许的观测阶范围 (10⁻⁶, 8] 是程序保护范围，不能当作通用验收标准。同一组三点拟合无法独立证明渐近性。GCI 也不覆盖模型误差或实验不确定度。

### 逐组检查与适用性

1. 声明系统加密并提供 local_h_m 时，对照每对的局部比与整体比。对称偏差 δ = max(局部比/整体比, 整体比/局部比) − 1。默认 δ > 0.05 的相邻对触发 scale_mismatch，可用 --scale-tol 设非负阈值。比较 1+δ 和 1+阈值时使用 10⁻¹⁴ 的相对容差。暂停所有涉及该对的三元组，保留原位置。局部尺寸不严格递增时整表不估阶。缺该列时 scale_check 为 not_verified。相符的比例仍需几何证据。
2. 观测阶 p 和安全系数 1.25 为标称计算。加密方式可用 refinement_method 声明 structured 或 unstructured，区别于网格单元类型。可用 fs1_25_applicable 列说明已查到支持（yes）或不适用（no）的证据，未知时省略。缺乏依据时 safety_factor_basis 为 assumed，不能声称符合某项标准。声明非结构化加密或系数不适用时，另列安全系数 3 的对照供复核。
3. 理论阶已知时，按离散方法提供 --formal-order 或各级相同的 formal_order 列，必须为有限正数。观测阶超过理论阶时，单列采用理论阶和安全系数 3 的结果 conservative_gci_fine_pct。未知时不设默认理论阶。两套估计的比值不能解释为真实误差倍数。
4. 对每对相邻有效三元组，order_checks 给出阶次差、细组外推值以及粗组最细结果 ± 该级绝对 GCI。阶次差大于 0.5 或外推值超出区间即提示复核。无效组两边的结果不跨组比较。

### 绝对上界引起的输入扰动

使用 uncertainty 时，各级扰动按可独立取值的闭区间计算。要求整个范围内的相邻差同向、可分辨，阶次均在工具许可范围内。仅对固定尺度比、固定系数 1.25 和未限阶的单调模型计算界限。相互关联的扰动不能据此断言端点可达，结果没有置信水平含义。

取 s 为中值减细值的符号。将细、中、粗三级依次加上 (−s u₁, +s u₂, −s u₃) 可求最小阶和最大绝对 GCI。将符号整体反转求另一端。p_bounds、gci_fine_abs_bounds 和 gci_fine_pct_bounds 均按从小到大排列。百分比使用同一角点的细级分母。若细、中两区间异号或触及近零门槛，不给百分比界，具体原因见 pct_bounds_status。标称值独立列出。阶次跨度达到 0.5 或 GCI 上下界比达到 2 时警告，优先比较百分比界，缺失时比较绝对界。仅在这两项提醒的阈值比较中，将相对容差 1e-12、绝对容差 0 内的近等值按达到阈值处理。提醒保留有效的估计值，不改变估阶、区间公式或输入量值的比较规则。该容差不代表求解精度保证。

## 3　时间轴与频谱

时序输入只选一条等间隔信号，第一行为 time_s,value。可附 purpose、case、probe、quantity、unit 并与命令匹配。检查时间来源和单位，绝不把序号、r/R、图片或其他物理量的时间列冒充目标时序。无时标时停止 FFT。

- --start-s 和 --end-s 可截取有实际样本的闭区间。先查整段，不自动丢点、插值或重排。严格模式下，步间与累计时间偏差分别不得超过一个保存间隔的 10⁻⁶。时间记录精度不足需回到原始导出。至少 4 点，最多 1,048,576 点，文件不超过 128 MiB。
- 已证实用单精度逐步累计保存时间时，fft 可同时指定 --time-model float32-accumulated 与 --save-dt-s。grid 和 timestep 使用 series 列时也可指定同一模型，保存间隔取表中 save_dt_s。该模型逐项复现单精度舍入，必须严格递增。步间偏差不超过相邻两点较大单精度间距的 4 倍且不超过保存间隔的 1%，累计漂移严格小于四分之一保存间隔。窗口端点须唯一对应到实存或标称采样时刻。仅在满足模型且通过额外偏差检查时容许超出严格默认值，结果为 review。axis 中记录首次偏离行、最大相邻偏差、最大累计漂移、实存首末时刻与所用间隔。没有原始导出依据时保留严格模式。
- --save-dt-s 缺失时由时间轴推算。整段均匀漏存无法仅靠现有时标发现。--solver-dt-s 可省略，不能倒推。跨度 (N−1)Δt 和记录长度 NΔt 分开。采样率 1/Δt、奈奎斯特上限 1/(2Δt) 和原生格距 1/(NΔt) 全部使用保存间隔。
- --window hann 为周期 Hann，boxcar 为矩形。--compare-windows 在相同处理下复核另一种窗的最大格点。--detrend mean 默认去均值，linear 逐段去线性趋势，none 保留直流。--band 下限 上限（Hz）只限制选峰，排除直流。--nfft 可补零至指定长度，只使输出格点更密。
- rms 为 √mean(x²)，fluctuation_rms 为 √mean((x−均值)²)，均按原窗口 N 点计算。halves 对照前后两段，另人工看原始曲线、时窗变化与平稳性。短记录、低频泄漏、混叠、多峰或换窗变化都限制解释。
- 单边幅值为 c|FFT(wx)|/Σw，PSD 为 c|FFT(wx)|²/(fs Σw²)，x 为预处理后的序列。直流和偶数变换长度的奈奎斯特点 c=1，其余 c=2。峰幅与原信号同单位，PSD 单位为原单位平方每 Hz。带内最大格点只作候选。选窗和偏离格点会影响幅值。
- --segment 设 Welch 分段点数，--overlap 设重叠点数，默认半段向下取整。完整段各自去趋势、加窗后平均功率谱。记录有效段数和尾部剩余点，间隔 fs/段长。主 FFT 保留窗口内全部数据。见 [SciPy 周期图](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.periodogram.html) 与 [Welch 方法](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.welch.html)。

### 输入精度与半窗检查

对每条实际使用的原时序窗口，在去均值、拟合和加窗之前计算 U，即该窗口最大浮点表示间距。默认按双精度评估。原始监测值保存为单精度时，三种时序入口均应加 --value-precision float32。此项独立于 --time-model。若已被截断为更少的十进制位数，仍应核实导出精度。汇总表无法恢复原始分辨率。以下阈值供项目筛查使用。

- FFT 保留全谱相对底噪过滤。时域残差 RMS 或候选峰幅不超过 64 U 时提示复核量化精度。Welch 各段用段内时域残差检查。线性去趋势先在绝对值最小样本处锚定主斜率，再拟合残余斜率。仅原序列单调且最大残差不超过 1.5 U 时认作纯斜坡。并列峰和首轮选峰使用相同频带容差。幅值并列时先按 PSD 选取，仍并列取最低频并告警。
- 由时序求得的均值、原始 RMS、波动 RMS 和峰峰值，绝对值不超过 64 U 时提示复核。每级最低有效参照为 max(--zero-tol,32 U)。任一级绝对值不超过其阈值时，涉及该级的相邻百分比留空，三级组以 zero_reference 暂停估阶。跨级差值不超过三级统计值与原信号中最大浮点间距的 32 倍时，三级组以 flat 暂停估阶。原始统计与绝对差仍保留。离散峰频单位为 Hz，不用物理量的间距筛查频率数值。
- halves 保留原始半窗统计，half_check 给出分割点和差异检查。显式线性去趋势时检查两遍拟合后的残差。仅在全窗波动 RMS 超过 64 U 时，比较两半均值差与较大的波动 RMS，以及较大的波动 RMS 与较小值的 2.5 倍。任一严格超过时提示核对启动段和采样时长，不截掉数据，也不自动判定平稳性。

## 4　输出与 Origin

默认 JSON 提供摘要。fft 加 --format full 保留全部谱线，--format csv 输出 frequency_hz、amplitude、psd 和用途。--format welch-csv 需同时指定 --segment。grid 与 timestep 加 --format csv 导出 X、Y 及诊断列。record 是输入数据记录序号，source_line 是该记录在原文件的起始行号。相邻差异放在较细一级所在行，三级 GCI 放在对应三行中最细一级所在行。无效组保留 code，估计量留空。末两行无三级结果。

CSV 模式数据走标准输出，警告或失败说明走标准错误。只在核对 JSON 后使用，保留两种结果。用新文件名保存，不覆盖既有表。下例使用 PowerShell 7。

~~~powershell
$lines = & $py -IB -X utf8 $cli grid --root $root --purpose research '数据/同工况网格.csv' --format csv
if ($lines -and $LASTEXITCODE -in 0,1) {
    $dst = Join-Path $root '数据/网格对照_Origin.csv'
    if (Test-Path -LiteralPath $dst) { throw '请换用新文件名' }
    $lines | Set-Content -LiteralPath $dst -Encoding utf8
}
~~~

在 Origin 导入表，第一列设 X，第二列设 Y。网格和时间步用实际数值坐标的散点图，频谱采用频率与幅值或 PSD，分别标注单位。不要把 GCI、相邻差或样本波动互换为误差棒。参照[原生图件复核](../08-origin.md)保存工程副本、重开并逐点核对。
