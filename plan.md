# 实现计划（MathPrinter v1）

> 阶段 3 产物。按 TDD 红-绿-重构执行，核心模块先写测试再写实现。

## 任务列表

### T1 项目骨架
- 文件：`requirements.txt`、`requirements-dev.txt`、`.gitignore`、`mathprinter/__init__.py`
- 内容：依赖锁定（numpy / matplotlib / sympy；pytest 单独放 dev）
- 验证：`.venv/bin/python -c "import mathprinter"` 成功

### T2 编写 `tests/test_latex2expr.py`（RED）
- 用例：
  - `\frac{\sin(x)}{x}` → 含 `sin(x)` 与 `/`
  - `\sqrt{x^2+1}`、`\sqrt[3]{x}` → `sqrt(...)`、`**(1/3)`
  - `x^{2}`、`e^{-x^2}` → `x**2`、`e**(-x**2)`
  - `$\;y=\frac{1}{2}x^2\;$` → 去掉包装与前缀
  - `\sin x` → `sin(x)`
  - `\left|x\right|` → `abs(x)`
  - Unicode：`2×π`、`x²`、`√x`
  - 纯文本 `sin(x)/x` 原样可用
- 验证：pytest 全部失败（模块不存在）

### T3 实现 `mathprinter/latex2expr.py`（GREEN）
- `to_plain(text: str) -> str`
- 递归花括号转换：`\frac`、`\sqrt[n]{}`、`^`/`_`、`\left/\right`、函数命令吃一个因子、`|x|` → `abs(x)`
- 转换异常时回退原文
- 验证：T2 全绿

### T4 编写 `tests/test_parser.py`（RED）
- 用例：`sin(x)` 在 π/2≈1；`2x` 隐式乘；`x^2`；`e` 常量；`\frac{...}` 全链路；
  未识别符号报 `ExpressionError`；`__import__`/`open(` 等被拦截；`diff(x**2)` → `2*x`
- 验证：失败

### T5 实现 `mathprinter/parser.py`（GREEN）
- `parse_expression(text, variable="x") -> sympy.Expr`（含 3s `setitimer` 超时、长度与关键字黑名单）
- `build_function(expr, variable) -> Callable[[ndarray], ndarray]`（lambdify + 非有限/复数 → nan）
- `derivative(expr, variable)`
- 验证：T4 全绿

### T6 编写 `tests/test_plotter.py`（RED）
- 用例：直角采样点数与端点；`1/x` 附近出现 NaN；`tan` 断点；常量函数自动纵轴不为 0 高度；
  极坐标单位圆 `r=1`；参数方程圆；渲染后 Figure 上有 Line2D
- 验证：失败

### T7 实现 `mathprinter/model.py` 与 `mathprinter/plotter.py`（GREEN）
- `Curve` 数据类（mode / expressions / color / visible / show_derivative）
- `PlotSpec`（xmin,xmax,ymin,ymax,samples,tmin,tmax,title）
- `sample_curve`、`break_discontinuities`、`auto_ylim`、`render_figure`
- 验证：T6 全绿

### T8 实现 `mathprinter/app.py`（界面）
- 深色 ttk 主题；模式切换、参数输入、范围/采样控制
- 曲线列表（颜色、可见、导数、删除）滚动面板
- 画布 + NavigationToolbar；回车/绘制；中文错误提示；状态栏展示 SymPy 化简
- 验证：脚本化实例化 App + 调用绘制后 `destroy()` 不报错

### T9 入口与文档
- `main.py`、`run.sh`（用 `.venv` 启动）、`README.md`（安装、用法、LaTeX 示例）
- 验证：`./run.sh` 启动成功

### T10 验收与审查
- 生成示例图（`examples/` 下 PNG）确认渲染
- 全量 pytest、`review.md`、`final_report.md`

## 依赖顺序

T1 → T2/T3 → T4/T5 → T6/T7 → T8 → T9 → T10

## 风险与回退

- 若 matplotlib 在 Python 3.14 无 wheel：改用 `python3.13` 建 venv（brew 安装）或源码编译
- 若 SymPy 超时不可中断：降级为 `multiprocessing` 子进程解析（仅在该风险出现时实现）
