# MathPrinter

输入一个数学表达式，直接得到可缩放、可导出、可叠加对比的函数图像。

基于 **tkinter + NumPy + Matplotlib + SymPy**，表达式计算全部在本地运行。
只有检查更新时会访问 GitHub，且可以关闭。

![直角坐标示例](examples/01_cartesian.png)

## 功能

- **三种绘图模式**：直角坐标 `y=f(x)`、参数方程 `x(t), y(t)`、极坐标 `r(θ)`
- **多曲线叠加**：曲线列表可显示/隐藏、改颜色、删除、重新编辑
- **一阶导数**：直角坐标曲线可勾选 `f′`，用虚线画在同一张图上
- **LaTeX / Unicode 输入**：可以直接粘贴 AI 对话里的公式
  （`\frac{\sin x}{x}`、`\sqrt{x^2+1}`、`e^{-x^2}`、`x²`、`√x`、`2×π`……）
- **数学上更可靠**：`tan(x)`、`1/x` 的渐近线自动断开；自动纵轴忽略离群点
- **数量级自适应**：当数据最大值/最小值超过 1e6 且全为正数时，提示切换对数纵轴；
  线性模式下大数量级刻度直接显示 `1.5e24`，不再隐藏 `1e25` 偏移量
- **自动求交点**：对当前可见曲线两两求交，只对 `π/6`、`π/4`、`3π/4`、`2π`
  这类简洁的分数/精确形式显示精确值，其余直接显示小数坐标；支持穿越交点和相切交点
- **坐标查询**：输入 `x` 或 `y` 坐标（如 `2`、`pi/2`、`sqrt(3)`），
  在全部可见曲线上找出对应点，画出查询辅助线和坐标标签；也支持直接输入 `x=2` / `y=pi/2`
- **交互**：回车即绘制；Matplotlib 工具栏支持缩放、平移、保存 PNG/SVG
- **亮色 Apple 风格界面**：玻璃卡片、圆角输入框、分段控件、状态胶囊与克制动效；
  macOS 下可选启用原生标题栏毛玻璃
- **安全**：表达式走 SymPy 白名单解析，不执行任意代码，3 秒超时保护
- **自动更新**：打包版启动时在后台检查 GitHub Releases；也可以点标题栏的
  「检查更新」。下载后校验 SHA-256，支持退出应用、替换 .app 并自动重启；
  无法自动安装时会打开 DMG 让你手动拖入 Applications

## 快速开始

项目内已经创建好 `.venv` 并安装了依赖：

```bash
./run.sh
```

如果在新机器上从零开始：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

> PyPI 下载慢时可以换镜像：
> `.venv/bin/python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt`

### 界面与动效

- 默认使用亮色主题，不提供深浅色切换，保证图表与卡片始终是高对比的浅色。
- 卡片、输入框、按钮和状态胶囊都由 Pillow 生成圆角/阴影，不依赖系统主题。
- 模式选择使用 Apple 风格分段控件，选中胶囊会平滑滑动。
- 拖动窗口时先绘制轻量占位，停止拖动后再生成磨砂纹理，避免窗口缩放卡顿。
- **启动动画**：空白 0.5s → 彩色 `MathPrinter` 大字在 1s 内渐显 → 保持 3s，
  同时显示灰色版本号与 `by douzi2015` → 整体向左滑出 1s，露出主界面。
- 需要完全关闭动效（包括启动动画，例如录屏或远程桌面）时：

```bash
MATHPINTER_REDUCED_MOTION=1 ./run.sh
```

- macOS 原生标题栏毛玻璃是可选的。安装 `pyobjc-framework-Cocoa` 后自动启用；
  未安装或调用失败时会自动回退到 Pillow 方案，不影响使用。

### 打包 macOS DMG

项目自带 PyInstaller 配置和打包脚本：

```bash
./build_dmg.sh
```

脚本会：

1. 生成 `build/MathPrinter.icns` 应用图标；
2. 用 `MathPrinter.spec` 构建 `dist/MathPrinter.app`；
3. 做 ad-hoc 签名；
4. 生成带 `/Applications` 快捷方式的 `dist/MathPrinter-<版本>.dmg`。

打包后的应用可以直接运行自检，不打开窗口：

```bash
dist/MathPrinter.app/Contents/MacOS/MathPrinter --version
dist/MathPrinter.app/Contents/MacOS/MathPrinter --self-test
dist/MathPrinter.app/Contents/MacOS/MathPrinter --check-update
```

> 本地 ad-hoc 签名适合自己使用。如果把 DMG 发给别人，对方首次打开可能需要在
> “系统设置 → 隐私与安全性”里允许；正式分发建议使用 Apple Developer ID 签名和公证。

### 发布到 GitHub Releases

仓库：<https://github.com/duozi2015/mathprinter>

构建完成后，用发布脚本打 tag 并上传 DMG：

```bash
./scripts/publish_release.sh
```

脚本会：

1. 读取 `mathprinter.__version__`，生成 `v<版本>` 标签；
2. 计算 DMG 的 SHA-256，并自动补进 Release 说明；
3. 推送当前分支和 tag；
4. 创建或更新 GitHub Release，把 `dist/MathPrinter-<版本>.dmg` 作为附件上传。

也可以自己写发布说明：

```bash
NOTES_FILE=release-notes.md ./scripts/publish_release.sh
```

> 更新器会优先读取 GitHub Release 附件自带的 `sha256:` digest，同时兼容发布说明里的
> `SHA-256: <64 位十六进制>` 行。两者都没有时会拒绝下载，避免安装未校验的文件。

### 自动更新

- 只有打包后的 `.app` 会在启动动画结束后自动检查更新；源码运行和测试环境保持离线。
- 发现新版本时会询问：**是**下载并安装、**否**稍后提醒、**取消**跳过这个版本。
- 下载完成后先校验 SHA-256，再挂载 DMG 并用 `codesign --verify` 检查应用签名。
- 如果应用位于可写的 `/Applications`，会启动一个脱离主进程的安装脚本：
  等待应用退出 → 替换 `MathPrinter.app` → 重新打开；复制失败会回滚旧版本。
- 如果没有写权限、不是打包版，或自动安装失败，会打开 DMG，手动拖入 Applications 即可。
- 想关闭自动检查（手动「检查更新」仍然可用）：

```bash
open -a MathPrinter --env MATHPINTER_DISABLE_UPDATE_CHECK=1
# 或直接运行二进制以继承当前 shell 的环境变量：
MATHPINTER_DISABLE_UPDATE_CHECK=1 /Applications/MathPrinter.app/Contents/MacOS/MathPrinter
```

> 自动更新不会绕过 Gatekeeper。当前仍使用 ad-hoc 签名，新版本首次启动如果被拦截，
> 需要在“系统设置 → 隐私与安全性”中允许。拿到 Apple Developer ID 后，可继续在
> `mathprinter/update.py` 中增加公证校验和签名身份检查。

## 使用

1. 顶部选择**模式**；
2. 输入表达式（直角坐标只需一个，参数方程需要两个）；
3. 按 **回车** 或点击 **绘制**；
4. 想加第二条曲线？直接改输入框里的表达式再按回车；
5. 曲线列表里：
   - 勾选框控制显示/隐藏
   - `f′` 为同时绘制一阶导数
   - 点击表达式把曲线取回输入框修改
   - `×` 删除
6. 想找交点时，先确保至少两条曲线处于**可见**状态，再点侧栏底部的 **求交点**；
   交点会用空心圆标出，并显示“精确形式 + 小数”两行标签（只有简洁形式才显示精确值）。
   **清除标记** 只移除交点/查询标记，不影响曲线。
7. 想查询某个坐标对应的点时，在侧栏的**坐标查询**里选择 `x =` 或 `y =`，
   输入数值后点 **查找**（或直接按回车）。可以输入 `2`、`pi/2`、`sqrt(3)/2`，
   也可以直接写 `x=2`、`y=pi/2`；查询结果会用彩色圆点和辅助线标出。
8. 右下角工具栏可以缩放、平移、保存图片。

### 视野与采样

| 控件 | 说明 |
|---|---|
| x 范围 | 直角坐标的绘图区间 |
| t / θ 范围 | 参数方程与极坐标的取值区间（默认 0 ~ 2π） |
| 采样 | 采样点数，默认 2000；越高越平滑 |
| 自动纵轴 | 用 2%~98% 分位数定范围，避免渐近线把图压扁 |
| 对数纵轴 | 手动开关；数据跨多个数量级时也会自动询问。对数模式用 5%~95% 的 log10 分位数定范围 |

> 当所有 y > 0 且 `max|y| / min|y| > 1e6` 时，绘制前会提示是否切换对数纵轴。
> 选择"否"后，同一组曲线不会重复打扰；修改表达式或范围后会重新判断。

## 表达式语法

| 类型 | 示例 |
|---|---|
| 四则与幂 | `2*x + 1`、`x/3`、`x^2`、`2**x` |
| 隐式乘号 | `2x`、`3sin(x)`、`x(x+1)`、`2π` |
| 三角 / 反三角 | `sin(x)`、`cos(2x)`、`atan(x)`、`arcsin(x)` |
| 双曲 | `sinh(x)`、`tanh(x)` |
| 指数对数 | `exp(x)`、`e^x`、`log(x)`、`ln(x)`、`log10(x)`、`log2(x)` |
| 其它 | `sqrt(x)`、`abs(x)`、`|x|`、`floor(x)`、`sign(x)`、`gamma(x)`、`erf(x)` |
| 常量 | `pi`、`e` |

### LaTeX 输入示例

| LaTeX | 等价写法 |
|---|---|
| `\frac{\sin x}{x}` | `sin(x)/x` |
| `\sqrt{x^2+1}` | `sqrt(x^2+1)` |
| `\sqrt[3]{x}` | `x^(1/3)` |
| `e^{-x^2}` | `exp(-x^2)` |
| `\left|x\right|` | `abs(x)` |
| `\sin^2 x` | `sin(x)^2` |
| `\log_{10}(x)` | `log10(x)` |
| `$y=\frac{1}{2}x^2$` | `0.5*x^2`（自动去掉 `$` 和 `y=`） |

## 示例图

| 极坐标心形线 | 参数方程李萨如 |
|---|---|
| ![](examples/03_polar.png) | ![](examples/04_parametric.png) |
| **渐近线断点** | **LaTeX / Unicode** |
| ![](examples/02_discontinuities.png) | ![](examples/05_latex_unicode.png) |

**数量级跨度过大时自动使用对数纵轴：**

![](examples/06_extreme_log.png)

线性纵轴下刻度也会显式写出数量级（`1.5e24`），而不是把 `1e25` 藏在角落：

![](examples/07_linear_ticks.png)

重新生成示例图：

```bash
.venv/bin/python examples/preview.py
```

## 项目结构

```
math_printer/
├── main.py                 # 启动入口（支持 --version / --self-test）
├── run.sh                  # 使用 .venv 启动
├── build_dmg.sh            # 构建 .app + DMG
├── MathPrinter.spec        # PyInstaller 配置
├── mathprinter/
│   ├── latex2expr.py       # LaTeX / Unicode → 普通表达式
│   ├── parser.py           # SymPy 解析（白名单 + 超时）→ NumPy 函数
│   ├── plotter.py          # 采样、断点处理、自动纵轴、渲染
│   ├── intersections.py    # 交点检测、分数/π 格式化、画布标注
│   ├── coords.py           # 按 x/y 坐标查询曲线上的对应点
│   ├── update.py           # GitHub Releases 检查、下载、SHA-256 校验与安装
│   ├── model.py            # 数据类、亮/暗调色板与图表主题
│   ├── app.py              # tkinter 界面、曲线列表、事件绑定、更新提示
│   └── ui/
│       ├── theme.py        # 颜色、字体、圆角、动效 token
│       ├── glass.py        # Pillow 磨砂纹理、圆角卡片、阴影
│       ├── widgets.py      # GlassCard / RoundedEntry / PillButton / 分段控件等
│       ├── splash.py       # 启动遮罩：彩色标题渐显、版本号、左滑退场
│       ├── anim.py         # after() 补间动画与 reduced-motion
│       └── vibrancy.py     # macOS 原生标题栏毛玻璃（可选）
├── scripts/make_icon.py    # 生成 1024px 图标与 .icns
├── scripts/publish_release.sh  # 打 tag、上传 DMG 到 GitHub Releases
├── tests/                  # pytest 单元 / 冒烟测试
├── examples/preview.py     # 无界面生成示例图
├── design.md               # 初版设计文档
├── design_light.md         # 亮色 Apple 风格改造方案
└── plan.md                 # 实现计划
```

## 测试

```bash
.venv/bin/python -m pytest -q
```

覆盖 LaTeX 转换、表达式解析与安全拦截、断点/自动纵轴、三种绘图模式、交点检测、
x/y 坐标查询、更新版本比较 / Release 解析 / SHA-256 校验 / 设置持久化、界面冒烟测试。

## 已知限制

- 不支持分段函数（`cases`）、矩阵、积分号、求和号；
- 不支持复数图像，只绘制实数值；
- 单条表达式解析超过 3 秒会提示超时；
- 参数方程与极坐标暂不支持导数曲线；
- 交点检测是数值方法：直角坐标用二分/黄金分割精修，参数方程/极坐标用折线求交 +
  参数空间牛顿迭代；完全重合的曲线有无数个交点，只提示“重合”而不逐个标记；
- 坐标查询同样是数值方法：x 查询直接代入直角坐标，y 查询以及参数/极坐标用采样 +
  二分/黄金分割求根；切线方向上的切点也能识别，但不保证覆盖极端振荡函数的每一个根；
- 交点标签只保留简单的 π 倍数（如 `π/4`、`3π/4`、`2π`）；`19π/6`、`11π/4` 这类
  大倍数会退回小数显示，避免满屏都是 `aπ`；
- 交点标签最多显示 24 个，交点总数最多保留 48 个；坐标查询最多显示 32 个点
  （避免极端振荡函数把图面塞满）。

## 解析流程

```
输入文本
  └─ latex2expr.to_plain      LaTeX / Unicode → 普通表达式
      └─ SymPy.parse_expr     白名单解析、变量校验、3s 超时
          └─ lambdify         编译为 NumPy 向量化函数
              └─ 采样         插入 NaN 断开渐近线
                  └─ Matplotlib 渲染到内嵌画布
```
