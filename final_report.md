# MathPrinter 完成报告（v1.4.0）

## 一、项目概览

一个本地数学绘图工具：输入表达式（含直接粘贴的 LaTeX），得到可缩放、可保存、可多曲线对比的函数图像。

- 界面：tkinter + Pillow，亮色 Apple 风格玻璃卡片、分段控件与克制动效
- 计算：NumPy + SymPy
- 绘图：Matplotlib（`FigureCanvasTkAgg` 内嵌画布）
- 平台：macOS / Python 3.14 实测通过

## 二、交付物

| 文件 | 说明 |
|---|---|
| `main.py` | 启动入口 |
| `run.sh` | 使用项目 `.venv` 启动 |
| `mathprinter/latex2expr.py` | LaTeX / Unicode → 普通表达式（递归花括号解析） |
| `mathprinter/parser.py` | SymPy 白名单解析、超时、求导、化简、NumPy 编译 |
| `mathprinter/plotter.py` | 采样、断点处理、自动纵轴、Figure 渲染 |
| `mathprinter/intersections.py` | 交点检测、分数/π 格式化、画布标注 |
| `mathprinter/coords.py` | 按 x/y 坐标查询曲线上的对应点 |
| `mathprinter/model.py` | 数据类、模式映射、亮/暗调色板与图表主题 |
| `mathprinter/app.py` | tkinter 界面、曲线列表、事件绑定 |
| `mathprinter/ui/` | 主题 token、磨砂卡片、自定义控件、启动动画、动效、原生标题栏 |
| `build_dmg.sh` / `MathPrinter.spec` | PyInstaller 构建与 DMG 打包 |
| `scripts/make_icon.py` | 生成 1024px 图标与 `.icns` |
| `tests/` | 138 个 pytest 用例 |
| `examples/preview.py` | 无界面生成 7 张亮色示例图 |
| `design.md` / `design_light.md` / `plan.md` / `review.md` | 设计、亮色改造、计划、审查记录 |
| `README.md` | 安装、使用、语法、打包与限制 |

## 三、运行方式

```bash
cd /Users/doudou_files/Claude/tools/math_printer
./run.sh
```

新环境：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

## 四、已实现功能

1. 三种模式：直角坐标、参数方程、极坐标；
2. 多曲线叠加：颜色、图例、显示/隐藏、删除、取回编辑；
3. 直角坐标可叠加一阶导数（虚线）；
4. LaTeX / Unicode 输入：`\frac`、`\sqrt[n]`、上标、`\sin x`、`\left|...\right|`、`π/θ/√/²` 等；
5. 隐式乘号：`2x`、`3sin(x)`、`x(x+1)`；
6. 渐近线断点、分位数自动纵轴、亮色 Apple 风格界面、中文字体；
7. **数量级自适应**：`max|y|/min|y| > 1e6` 且全为正时提示切换对数纵轴，
   对数范围取 `10**percentile(log10(y), [5, 95])`；线性模式大数量级刻度显式写成 `1.5e24`；
8. 回车绘制、工具栏缩放/平移/保存；
9. 中文错误提示、3 秒解析超时、危险输入拦截；
10. 状态栏展示 SymPy 化简结果；
11. **自动求交点**：对当前可见曲线两两求交，只对 `π/6`、`π/4`、`3π/4`、`2π`
    这类简洁形式显示精确值，其余显示小数；支持穿越交点、相切交点、参数方程/极坐标折线求交；
12. **启动动画**：空白 0.5s → 彩色标题 1s 渐显 → 保持 3s（同步显示灰色版本号与
    `by douzi2015`）→ 整体左滑 1s 露出主界面；`MATHPINTER_REDUCED_MOTION=1` 可跳过；
13. **坐标查询**：输入 `x` 或 `y` 坐标（`2`、`pi/2`、`sqrt(3)/2`，或直接写 `x=2` / `y=pi/2`），
    在全部可见曲线上找出对应点，画出辅助线与“精确形式 + 小数”标签；支持直角坐标、
    参数方程与极坐标，能识别切点并对端点重复点去重。

## 五、测试与验收

```
$ .venv/bin/python -m pytest -q
138 passed
```

覆盖范围：

- `test_latex2expr.py`：核心 LaTeX 命令、嵌套 frac/sqrt、包装符与前缀、Unicode、非法环境；
- `test_parser.py`：向量化求值、隐式乘号/函数应用、常量、LaTeX 全链路、NaN 处理、安全拦截、求导、化简、超时；
- `test_plotter.py`：采样端点、导数、断点、自动纵轴、极坐标/参数圆、渲染与固定纵轴；
- `test_intersections.py`：直线/抛物线交点、平行线、相切交点、`sin/cos` 的 π 形式、
  极坐标圆与直线、完全重合提示、去重/截断、格式化与画布标注；新增简单/大 π 倍数断言；
- `test_coords.py`：坐标输入解析、直角坐标 x/y 查询、切点、参数方程双向查询、
  极坐标端点去重、截断、重合提示、辅助线/标记/标签绘制；
- `test_app_smoke.py`：真实创建 Tk 窗口、绘制 LaTeX 公式、保存 PNG、错误输入不崩溃、
  从界面求交点与清除标记；新增坐标查询、轴前缀、无曲线/非法输入与清除标记流程；
- `test_splash.py`：启动时间轴常量、多色渐变端点/中点、reduced-motion 跳过、
  标题/版本号布局与遮罩清理。

示例图（`examples/`）已人工核对：直角坐标、渐近线、心形线、李萨如、LaTeX/Unicode、对数纵轴均正确。

## 六、关键实现说明

- **安全**：`parse_expr` 只暴露 SymPy 白名单名字，`__builtins__` 为空，不执行任意代码；额外拦截 `__import__`、`open(`、`eval(` 等。
- **性能**：SymPy 只负责解析/求导/化简，绘图走 `lambdify` 生成的 NumPy 函数；2000~20000 采样点仍是毫秒级。
- **数学正确性**：纵向跳变超过自动纵轴跨度一半时插入 NaN，`tan`、`1/x` 不再出现假竖线；纵轴用 2%~98% 分位数，避免渐近线压扁图像。
- **LaTeX**：自写递归转换器，按花括号配对处理 `\frac`/`\sqrt`/上下标，不依赖脆弱的正则替换。

## 七、环境

- Python 3.14.6（Homebrew）
- numpy 2.5.5、matplotlib 3.11.2、sympy 1.14.0、pytest 9.2.0
- 依赖安装在项目内 `.venv`，未污染系统 Python
- 首次安装时 PyPI 较慢，matplotlib 通过清华镜像完成安装

## 八、已知限制

- 不支持 cases / matrix / 积分号 / 求和号；
- 不支持复数图像与隐函数；
- 参数方程、极坐标暂不支持导数曲线；
- 切换模式会重置对应范围输入；
- 单条曲线解析超过 3 秒会提示超时；
- 交点检测是数值方法；完全重合的曲线有无数个交点，只提示“重合”而不逐个标记；
- 坐标查询同样是数值方法，极端振荡函数不保证覆盖每一个根；
- 交点标签只保留简单的 π 倍数，`19π/6`、`11π/4` 等大倍数退回小数；
- 交点标签最多显示 24 个，交点总数最多保留 48 个；坐标查询最多显示 32 个点。

## 九、后续可选优化

1. 表达式编译结果缓存；
2. 后台线程解析 + 取消按钮；
3. 分段函数与隐函数；
4. 表达式历史与主题切换。

## 十、收尾说明

项目已在本地初始化为 git 仓库：
- `v1.0.0`：初始功能版本；
- `v1.1.0`：亮色 Apple 风格 UI、性能优化与文档更新；
- `v1.2.0`：自动求交点、分数/π 标注、DMG 打包；
- `v1.3.0`：启动渐显 / 左滑动画、版本号 byline 与 reduced-motion 支持；
- `v1.4.0`：x/y 坐标查询、查询辅助线与标记；交点精确形式收敛为简单 π 倍数。

没有远程仓库，因此未执行推送或建 PR；所有交付物直接提交在 `main` 分支。

## 十一、`e^{e^{e^{x}}}` 纵轴问题修复

现象：纵轴看起来只有 `0.25 ~ 1.5`。

根因：该函数在 `x ∈ [-10, 10]` 的真实范围是 `0 ~ 3.78e25`，Matplotlib 把刻度显示成
`0.0 ~ 3.5` 并在左上角标注 `1e25` 偏移量；偏移量很小且不显眼，容易被读成真实范围。

修复内容：

- 新增对数纵轴自动检测：所有有限 y > 0 且 `max|y| / min|y| > 1e6` 时弹窗询问；
- 对数范围取 `10**percentile(log10(y), [5, 95])`，非正数点置 NaN；
- 线性模式下数量级 ≥ 1e4 或 < 1e-3 时，刻度直接显示 `1.5e24`，并隐藏 offset 文本；
- 自动纵轴不再给全正数据加负 padding；
- 拒绝过一次后记住当前曲线组合，不重复弹窗；
- 新增 12 个测试（含该表达式的回归测试），当时总计 82 个（v1.1 增加到 88 个）。

## 十二、v1.1.0 亮色 Apple 风格改造

- 新增 `mathprinter/ui/`：`theme.py`、`glass.py`、`widgets.py`、`anim.py`、`vibrancy.py`。
- 模式选择改为 Apple 分段控件；输入框、按钮、开关、状态胶囊全部换成圆角自绘控件。
- 卡片使用 Pillow 磨砂底图 + 半透明白 + 发丝描边 + 柔和阴影；macOS 标题栏可选原生毛玻璃。
- Matplotlib 默认切换为亮色 `LIGHT_THEME`，曲线调色板换成 Apple 系统色；7 张示例图重新生成。
- 动效基于 `after()`，可用 `MATHPINTER_REDUCED_MOTION=1` 关闭。
- 窗口缩放采用“轻量占位 + 90ms 防抖”，避免反复生成 `PhotoImage` 造成拖动卡顿。
- 修复：分段控件/开关误用 tkinter 内部 `_w`、圆角输入框初始宽度为 1px、图表标题被裁切、
  状态胶囊动画期间前景色读取滞后。
- 测试：**88 passed**；`compileall` 通过；本地提交并打 `v1.1.0` 标签。

## 十三、v1.2.0 自动求交点与 DMG

- 新增 `mathprinter/intersections.py`：
  - 直角坐标曲线用 `f(x)-g(x)` 变号 + 二分法求根，相切点用黄金分割找 `|f-g|` 极小值；
  - 参数方程/极坐标把曲线视为折线，向量化求线段交点，再用二维牛顿迭代精修；
  - 结果按坐标去重；完全重合的曲线提示“无穷多个交点”；
  - `format_value` / `format_point` 用 SymPy `nsimplify` 尝试 `π`、`e`、`√2`、`√3`，
    输出 `π/4`、`1/2`、`√2/2` 等精确形式，并始终附带 6 位小数；
  - `annotate_axes` 画空心圆标记和两行标签，左右交替避免遮挡。
- 界面：侧栏底部新增 **求交点**、**清除标记**；求交使用当前可见曲线，至少需要两条。
- 求交结果在修改曲线、显示/隐藏、范围变化后自动清除，避免旧标记误导。
- 打包：
  - `scripts/make_icon.py` 用 Pillow 生成 1024px 图标并转 `.icns`；
  - `MathPrinter.spec` + `build_dmg.sh` 构建 `dist/MathPrinter.app` 和
    `dist/MathPrinter-1.2.0.dmg`（约 45MB）；
  - ad-hoc 签名；DMG 内含 `/Applications` 快捷方式，可直接拖入安装；
  - `main.py --version` / `--self-test` 用于验证打包后的核心模块。
- 测试：**108 passed**；`compileall` 通过；`.app --self-test` 与 DMG 挂载后自检均通过。

## 十四、v1.3.0 启动动画

- 新增 `mathprinter/ui/splash.py`：覆盖整个主界面的启动遮罩，不创建额外窗口、不抢焦点。
- 时间轴：
  - `0.0 ~ 0.5s` 空白；
  - `0.5 ~ 1.5s` `MathPrinter` 大字按蓝 → 靛蓝 → 紫 → 粉的渐变逐字渐显；
  - `1.5 ~ 1.9s` 标题下方灰色渐显 `v1.3.0 · by douzi2015`；
  - `1.5 ~ 4.5s` 标题保持；
  - `4.5 ~ 5.5s` 整个遮罩向左滑出，露出主界面。
- 使用 tkinter Canvas 文本逐字插值颜色，避免每帧生成大尺寸 `PhotoImage`；
  窗口缩放时按宽度重算字号与位置。
- `MATHPINTER_REDUCED_MOTION=1` 时完全不创建遮罩，直接进入主界面。
- 修复：`Canvas.lift()` 在 tkinter 中指向 item 的 `tag_raise`，改用 Tk 窗口 `raise` 命令；
  遮罩仅在真正映射时拦截回车，隐藏窗口（测试）不受影响。
- 实测时间轴：空白结束 0.556s、标题完成 1.568s、左滑开始 4.569s、遮罩销毁 5.572s。
- 测试：**113 passed**；`compileall` 通过；`.app --self-test` 与 DMG 挂载后自检均通过。

## 十五、v1.4.0 坐标查询与精确形式收敛

- 新增 `mathprinter/coords.py`：
  - `parse_coordinate` 复用 SymPy 白名单解析，支持 `2`、`pi/2`、`sqrt(3)/2`、`1/2`；
  - `find_points(axis="x"|"y")` 在全部可见曲线上查询：
    - 直角坐标的 `x` 查询直接代入 `f(x)`；
    - `y` 查询以及参数方程/极坐标的双向查询用“采样变号 + 二分”求根；
    - 相切解用黄金分割检测（如 `x^2` 与 `y=0` 在原点）；
    - 极坐标/周期曲线按曲线下标与坐标去重，避免参数端点重复；
  - `annotate_query` 画查询辅助线、彩色圆点与两行标签；查询点颜色跟随曲线颜色。
- 界面：侧栏新增 **坐标查询** 分段控件（`x =` / `y =`）、数值输入框与 **查找** 按钮；
  支持回车；输入 `x=2` / `y=pi/2` 时自动切换轴。
- 交点格式化收敛：
  - 只有分母 `{1,2,3,4,6}`、`|系数| ≤ 2π`、分子 ≤ 12 的 π 倍数才显示为精确形式；
  - `19π/6`、`13π/6`、`11π/4` 等大倍数退回小数，不再满屏 `aπ`；
  - 有理数、`√2/2`、`e` 等简单形式保持不变。
- 交点与坐标查询标记互斥；**清除标记** 同时清理两类标记，重新绘制/切换曲线时自动清除。
- `main.py --self-test` 增加坐标查询与大 π 倍数回退检查。
- 测试：**138 passed**；`compileall` 通过；`.app --self-test` 与 DMG 挂载后自检均通过。
- 构建产物：`dist/MathPrinter.app`（约 82MB）、`dist/MathPrinter-1.4.0.dmg`（约 45MB，
  SHA-256 `c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85`）。

