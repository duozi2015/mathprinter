# MathPrinter 设计文档

> 阶段 1 产物（Brainstorming / 设计验证）。经用户确认后才进入实现计划与编码。

## 1. 问题陈述

一个本地桌面小工具：输入数学表达式，立即得到可缩放、可导出、带图例的函数图像，无需写脚本。

## 2. 目标用户

学生、教师、工程师。核心场景是"快速看一眼这个函数长什么样"，以及"对比几条曲线"。

## 3. 方案对比

### 方案 A：tkinter + 内嵌 Matplotlib FigureCanvasTkAgg（推荐）
- 优点：原生交互（缩放/平移/取点）、无需浏览器、单进程、代码量小
- 缺点：UI 观感依赖 ttk 主题，需自行美化
- 复杂度：中

### 方案 B：tkinter + 生成 PNG 后用 Label 显示
- 优点：实现最简单
- 缺点：无法缩放平移，每次重绘要落盘，交互体验差
- 复杂度：低

### 方案 C：Flask + 前端图表库
- 优点：界面现代
- 缺点：偏离"基于 tkinter"的要求，多一个服务进程
- 复杂度：高

**结论**：选 A。表达式解析采用 SymPy（用户指定），因为可以顺带获得语法校验、化简展示和一阶导数。

## 4. 功能范围（v1）

1. **三种绘图模式**
   - 直角坐标 `y = f(x)`
   - 参数方程 `x(t)`, `y(t)`
   - 极坐标 `r(θ)`，θ ∈ [0, 2π]
2. **多曲线叠加**：表达式列表，每条曲线有颜色、图例名、显示/隐藏开关、删除按钮
3. **表达式能力**：四则、幂（`^` 与 `**` 均可）、三角/反三角/双曲、`exp/log/sqrt/abs/floor/ceil`、常量 `pi/e`、隐式乘号（`2x`、`3sin(x)`、`x(x+1)`）
4. **LaTeX / Unicode 输入**（适配从 AI 对话直接复制）：
   - LaTeX：`\frac{a}{b}`、`\sqrt[n]{x}`、`x^{2}`、`\sin x`、`\ln`、`\cdot`、`\times`、`\pi`、`\theta`、`\left( \right)`、`\mathrm{}`/`\text{}`
   - Unicode：`× ÷ − ² ³ √ π θ` 等字符
   - 自动去掉外层 `$...$`、`\[...\]`、`\(...\)`，以及开头的 `f(x) =`、`y =`、`r =`
   - 实现为独立的 `latex2expr` 递归转换器（花括号配对），不做正则硬替换
5. **SymPy 增值功能**：解析校验、化简结果展示、可选绘制一阶导数曲线（虚线）
6. **视野控制**：xmin/xmax、ymin/ymax（留空自动）、采样点数；**对数纵轴**：当 `max|y|/min|y| > 1e6` 且所有 y > 0 时提示切换，对数范围取 `10**percentile(log10(y), [5, 95])`；线性模式下大数量级刻度显式写成 `1.5e24`
7. **图表样式**：网格、坐标轴过原点、图例、标题、深色主题、自动配色
8. **交互**：回车或"绘制"按钮触发；Matplotlib 工具栏（缩放/平移/保存）；错误信息中文提示
9. **导出**：通过工具栏保存 PNG/SVG

**明确不做（YAGNI）**：3D 曲面、动画、符号积分结果绘图、多窗口、账号/云同步。

## 5. 技术架构

```
math_printer/
├── main.py                 # 入口，创建 Tk 根窗口
├── requirements.txt
├── mathprinter/
│   ├── __init__.py
│   ├── latex2expr.py       # LaTeX / Unicode → 普通数学表达式文本
│   ├── parser.py           # SymPy 解析 → NumPy 可向量化函数（含超时保护）
│   ├── plotter.py          # 采样、断点处理、自动纵轴、Figure 构建
│   ├── model.py            # Curve 数据类、PlotSpec、调色板
│   └── app.py              # tkinter 界面与事件绑定
└── tests/
    ├── test_latex2expr.py
    ├── test_parser.py
    └── test_plotter.py
```

### 关键技术决策

| 问题 | 决策 |
|---|---|
| 表达式解析 | `sympy.parsing.sympy_parser.parse_expr`，`global_dict` 清空内置函数，附加 `implicit_multiplication_application`、`convert_xor` |
| LaTeX 转换 | 自写递归下降转换器：按花括号配对处理 `\frac`/`\sqrt`/上标，再处理命令与 Unicode；失败时退回原文，不阻断普通表达式 |
| 防止卡死 | `signal.setitimer` 3 秒超时，超时抛 `ExpressionTimeout`；纯 Python 的 SymPy 可被中断 |
| 快速求值 | 解析成功后 `sympy.lambdify(..., modules="numpy")` 生成向量化函数，绘图阶段不再走 SymPy |
| 复数/越界 | `np.errstate(all="ignore")`，非有限值或虚部非零 → `nan` |
| 断点（tan、1/x） | 相邻点纵向跳变超过阈值时插入 `nan`，避免竖直假线 |
| 自动纵轴 | 取 2%~98% 分位数，再留 12% 边距，防止渐近线把图压扁 |
| 中文字体 | 按 `PingFang SC → Heiti SC → Arial Unicode MS` 回退 |
| 主题 | 深色（#1e1e2e 背景），8 色高对比调色板 |

### 数据流

```
输入框文本 → latex2expr.to_plain() → parser.build_function() → sympy.lambdify → numpy ufunc
           → plotter.sample_curve() → (x, y) 数组（含 nan 断点）
           → plotter.render()       → matplotlib Figure
           → FigureCanvasTkAgg.draw()
```

## 6. 界面布局

```
┌───────────────────────────────────────────────────────────┐
│ 模式: [直角 y=f(x) ▾]   范围 x: [ -10 ] ~ [ 10 ]  采样[2000]│
│ 表达式: y = [ sin(x)/x                    ]  [＋添加] [绘制]│
├──────────────────┬────────────────────────────────────────┤
│ 曲线列表          │                                        │
│ ☑ sin(x)/x  红   │        Matplotlib 画布                 │
│   └ 导数  ☐      │        （工具栏：缩放/平移/保存）        │
│ ☑ x^2       蓝   │                                        │
│ [删除] [清空]     │                                        │
├──────────────────┴────────────────────────────────────────┤
│ 状态栏：✓ 已绘制 2 条曲线   |  SymPy 化简：sin(x)/x        │
└───────────────────────────────────────────────────────────┘
```

## 7. 关键风险

1. **SymPy 对恶意/复杂输入卡死** → 3 秒超时 + 禁用内置函数 + 不调用 `eval`
2. **LaTeX 方言差异**（`\dfrac`、`\operatorname`、多层嵌套）→ 转换器覆盖常见命令；无法转换时回退原文并给出可读错误
3. **渐近线导致图像失真** → NaN 断点 + 分位数自动纵轴
4. **Python 3.14 依赖轮子缺失** → 已在项目 `.venv` 中实测安装 matplotlib/sympy
5. **tkinter 在部分 macOS 主题下配色异常** → 统一 ttk.Style 显式配色，不依赖系统主题

## 8. 成功标准

- [ ] 输入 `sin(x)/x` 得到正确曲线，原点附近无异常
- [ ] 粘贴 `\frac{\sin(x)}{x}`、`\sqrt{x^2+1}`、`e^{-x^2}` 均能正确绘制
- [ ] 三种模式（直角/参数/极坐标）结果正确
- [ ] 多条曲线同图显示、颜色区分、图例正确
- [ ] 非法表达式显示中文错误且程序不崩溃
- [ ] 回车即可绘制，工具栏可保存 PNG
- [ ] `e^{e^{e^{x}}}` 等跨数量级函数能自动使用对数纵轴，纵轴不被 1e25 偏移量误导
- [ ] `pytest` 覆盖 latex2expr / parser / plotter 核心逻辑并全部通过
