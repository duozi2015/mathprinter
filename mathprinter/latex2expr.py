"""把 LaTeX / Unicode 数学写法转换为 SymPy 可解析的普通表达式文本。

只覆盖"可绘图表达式"用到的语法，不做完整的 LaTeX 排版解析：

    \\frac{a}{b}   -> ((a)/(b))
    \\sqrt[n]{x}   -> (x)**(1/(n))
    x^{2}          -> x**(2)
    \\sin x        -> sin(x)
    \\left|x\\right| -> abs(x)
    2×π, x², √x    -> 2*pi, x**(2), sqrt(x)

不支持的排版结构（cases / matrix / 积分号 / 求和号）会抛出 :class:`LatexError`。
"""

from __future__ import annotations

import re

__all__ = ["LatexError", "to_plain"]


class LatexError(ValueError):
    """无法转换为普通数学表达式时抛出。"""


# 命令 -> 普通函数名
_FUNCTIONS = {
    "sin": "sin",
    "cos": "cos",
    "tan": "tan",
    "cot": "cot",
    "sec": "sec",
    "csc": "csc",
    "arcsin": "asin",
    "arccos": "acos",
    "arctan": "atan",
    "sinh": "sinh",
    "cosh": "cosh",
    "tanh": "tanh",
    "coth": "coth",
    "sech": "sech",
    "csch": "csch",
    "exp": "exp",
    "abs": "abs",
    "sign": "sign",
    "sgn": "sign",
    "floor": "floor",
    "ceil": "ceil",
}

_GREEK = {
    "alpha": "alpha",
    "beta": "beta",
    "gamma": "gamma",
    "delta": "delta",
    "epsilon": "epsilon",
    "varepsilon": "epsilon",
    "zeta": "zeta",
    "eta": "eta",
    "theta": "theta",
    "vartheta": "theta",
    "iota": "iota",
    "kappa": "kappa",
    "lambda": "lambda",
    "mu": "mu",
    "nu": "nu",
    "xi": "xi",
    "pi": "pi",
    "varpi": "pi",
    "rho": "rho",
    "varrho": "rho",
    "sigma": "sigma",
    "varsigma": "sigma",
    "tau": "tau",
    "upsilon": "upsilon",
    "phi": "phi",
    "varphi": "phi",
    "chi": "chi",
    "psi": "psi",
    "omega": "omega",
    "Gamma": "Gamma",
    "Delta": "Delta",
    "Theta": "Theta",
    "Lambda": "Lambda",
    "Xi": "Xi",
    "Pi": "Pi",
    "Sigma": "Sigma",
    "Phi": "Phi",
    "Psi": "Psi",
    "Omega": "Omega",
}

_LAYOUT_COMMANDS = {
    "left",
    "right",
    "big",
    "Big",
    "bigg",
    "Bigg",
    "bigl",
    "bigr",
    "Bigl",
    "Bigr",
    "biggl",
    "biggr",
    "middle",
    "displaystyle",
    "textstyle",
    "scriptstyle",
    "scriptscriptstyle",
}

_TEXT_COMMANDS = {
    "operatorname",
    "mathrm",
    "mathit",
    "mathbf",
    "mathsf",
    "mathtt",
    "mathcal",
    "text",
    "textrm",
    "mbox",
}

_DECORATION_COMMANDS = {"overline", "bar", "hat", "vec", "dot", "ddot", "widehat"}

_FORBIDDEN_COMMANDS = {
    "int",
    "iint",
    "iiint",
    "oint",
    "sum",
    "prod",
    "lim",
    "limsup",
    "liminf",
    "begin",
    "end",
}

_CHAR_MAP = {
    "×": "*",
    "·": "*",
    "⋅": "*",
    "∙": "*",
    "÷": "/",
    "−": "-",
    "–": "-",
    "—": "-",
    "＋": "+",
    "－": "-",
    "＊": "*",
    "／": "/",
    "＝": "=",
    "（": "(",
    "）": ")",
    "，": ",",
    "。": ".",
    "π": "pi",
    "θ": "theta",
    "τ": "tau",
    "φ": "phi",
    "ω": "omega",
    "λ": "lambda",
    "μ": "mu",
}

_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_SUPERSCRIPT_CHARS = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")

_PREFIX_RE = re.compile(
    r"^\s*(?:y|r\s*\([^()]{0,24}\)|[A-Za-z]\s*\([^()]{0,24}\))\s*=\s*"
)


def to_plain(text: str) -> str:
    """把 LaTeX 或 Unicode 表达式转换为普通表达式文本。

    普通表达式（如 ``sin(x)/x``）会原样返回，因此可以无脑对所有输入调用。
    """
    if text is None:
        return ""
    source = str(text).strip()
    if not source:
        return ""

    source = _strip_wrappers(source)
    source = _PREFIX_RE.sub("", source, count=1)
    source = _normalize_unicode(source)

    if "\\begin{" in source or "\\end{" in source:
        raise LatexError("暂不支持 LaTeX 环境（cases / matrix 等），请写成单个表达式")

    converted = _convert(source)
    converted = re.sub(r"[ \t]+", " ", converted).strip()
    return converted


# --------------------------------------------------------------------------- #
# 顶层预处理
# --------------------------------------------------------------------------- #


def _strip_wrappers(s: str) -> str:
    s = s.strip()
    wrappers = (("$$", "$$"), ("$", "$"), (r"\[", r"\]"), (r"\(", r"\)"))
    changed = True
    while changed:
        changed = False
        for left, right in wrappers:
            if s.startswith(left) and s.endswith(right) and len(s) >= len(left) + len(right):
                s = s[len(left) : len(s) - len(right)].strip()
                changed = True
        for style in ("\\displaystyle", "\\textstyle", "\\scriptstyle"):
            if s.startswith(style):
                s = s[len(style) :].strip()
                changed = True
    return s


def _normalize_unicode(s: str) -> str:
    out = []
    for ch in s:
        if ch in _CHAR_MAP:
            out.append(_CHAR_MAP[ch])
        elif "\u2080" <= ch <= "\u2089":  # 下标数字，直接丢弃
            continue
        else:
            out.append(ch)
    return "".join(out)


# --------------------------------------------------------------------------- #
# 递归转换
# --------------------------------------------------------------------------- #


def _convert(s: str) -> str:
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]

        if ch == "%":  # LaTeX 注释
            end = s.find("\n", i)
            i = n if end == -1 else end + 1
            continue

        if ch == "\\":
            text, i = _command(s, i)
            out.append(text)
        elif ch == "{":
            inner, i = _read_group(s, i)
            out.append("(" + _convert(inner) + ")")
        elif ch == "}":
            i += 1
        elif ch == "^":
            arg, i = _read_arg(s, i + 1)
            out.append("**(" + arg + ")")
        elif ch == "_":
            arg, i = _read_arg(s, i + 1)
            arg = re.sub(r"[^0-9A-Za-z]", "", arg)
            out.append("_" + arg if arg else "")
        elif ch == "|":
            end = _find_bar(s, i + 1)
            if end == -1:
                out.append("|")
                i += 1
            else:
                out.append("abs(" + _convert(s[i + 1 : end]) + ")")
                i = end + 1
        elif ch == "√":
            arg, i = _read_arg(s, i + 1)
            out.append("sqrt(" + arg + ")")
        elif ch in _SUPERSCRIPT_CHARS:
            j = i
            while j < n and s[j] in _SUPERSCRIPT_CHARS:
                j += 1
            digits = s[i:j].translate(_SUPERSCRIPT)
            out.append("**(" + digits + ")")
            i = j
        else:
            out.append(_CHAR_MAP.get(ch, ch))
            i += 1
    return "".join(out)


def _command(s: str, i: int) -> tuple[str, int]:
    """解析 s[i] == '\\\\' 开头的一个命令，返回 (转换文本, 新下标)。"""
    n = len(s)
    match = re.match(r"\\([A-Za-z]+)", s[i:])
    if match is None:
        nxt = s[i + 1] if i + 1 < n else ""
        i += 2
        if nxt in "{}%_&#":
            return nxt, i
        if nxt in ",;:! ":
            return "", i
        if nxt == "\\":  # 换行
            return " ", i
        return "", i

    name = match.group(1)
    j = i + match.end()

    if name in _LAYOUT_COMMANDS:
        return "", j

    if name in _FORBIDDEN_COMMANDS:
        raise LatexError("暂不支持积分、求和、极限等符号，请只输入可绘图的表达式")

    if name in ("frac", "dfrac", "tfrac", "cfrac"):
        numerator, j = _read_arg(s, j)
        denominator, j = _read_arg(s, j)
        return f"(({numerator})/({denominator}))", j

    if name == "sqrt":
        j = _skip_spaces(s, j)
        index = None
        if j < n and s[j] == "[":
            close = s.find("]", j)
            if close == -1:
                raise LatexError("\\sqrt 的方括号不匹配")
            index = _convert(s[j + 1 : close])
            j = close + 1
        radicand, j = _read_arg(s, j)
        if index:
            return f"({radicand})**(1/({index}))", j
        return f"sqrt({radicand})", j

    if name in ("cdot", "times", "ast"):
        return "*", j
    if name == "div":
        return "/", j
    if name in ("pm", "mp"):
        return "+", j

    if name in _GREEK:
        return _GREEK[name], j

    if name in ("ln", "lg"):
        base = "log" if name == "ln" else "log10"
        return _consume_function(base, s, j)

    if name == "log":
        k = _skip_spaces(s, j)
        if k < n and s[k] == "_":
            base, k2 = _read_arg(s, k + 1)
            base = base.strip()
            if base not in ("10", "2"):
                raise LatexError("暂不支持任意底数的对数，请写成 log(x)/log(b)")
            return _consume_function("log" + base, s, k2)
        return _consume_function("log", s, j)

    if name in _FUNCTIONS:
        return _consume_function(_FUNCTIONS[name], s, j)

    if name in _TEXT_COMMANDS:
        inner, j = _read_arg(s, j)
        if inner.strip() == "sgn":
            return "sign", j
        return _convert(inner), j

    if name in _DECORATION_COMMANDS:
        inner, j = _read_arg(s, j)
        return _convert(inner), j

    # 未知命令：去掉反斜杠，交给 SymPy 报"未识别符号"
    return name, j


def _consume_function(name: str, s: str, i: int) -> tuple[str, int]:
    """读取函数参数，支持 \\sin x、\\sin(x)、\\sin^2 x 等写法。"""
    i = _skip_layout(s, i)
    exponent = None
    if i < len(s) and s[i] == "^":
        exponent, i = _read_arg(s, i + 1)
        i = _skip_layout(s, i)

    argument, i = _take_argument(s, i)
    if argument is None:
        return name, i
    if exponent is not None:
        return f"({name}({argument}))**({exponent})", i
    return f"{name}({argument})", i


def _take_argument(s: str, i: int) -> tuple[str | None, int]:
    i = _skip_layout(s, i)
    n = len(s)
    if i >= n:
        return None, i

    ch = s[i]
    if ch == "(":
        inner, j = _read_paren(s, i)
        return _convert(inner), j
    if ch == "{":
        inner, j = _read_group(s, i)
        return _convert(inner), j
    if ch == "\\":
        text, j = _command(s, i)
        return text, j

    start = i
    j = i
    depth = 0
    while j < n:
        c = s[j]
        if c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and c in "+-*/=,;":
            break
        elif depth == 0 and c == "\\" and j > start:
            break
        j += 1
    if j == start:
        return None, i
    return _convert(s[start:j]), j


def _read_arg(s: str, i: int) -> tuple[str, int]:
    """读取一个参数：{...}、(…)、\\command、数字或单个字符。"""
    i = _skip_spaces(s, i)
    n = len(s)
    if i >= n:
        return "", i

    ch = s[i]
    if ch == "{":
        inner, j = _read_group(s, i)
        return _convert(inner), j
    if ch == "(":
        inner, j = _read_paren(s, i)
        return _convert(inner), j
    if ch == "\\":
        return _command(s, i)
    if ch in "+-" and i + 1 < n:
        rest, j = _read_arg(s, i + 1)
        return ch + rest, j
    if ch.isdigit() or ch == ".":
        j = i
        while j < n and (s[j].isdigit() or s[j] == "."):
            j += 1
        return s[i:j], j
    if ch in _SUPERSCRIPT_CHARS:
        j = i
        while j < n and s[j] in _SUPERSCRIPT_CHARS:
            j += 1
        return s[i:j].translate(_SUPERSCRIPT), j
    return _CHAR_MAP.get(ch, ch), i + 1


def _read_group(s: str, i: int) -> tuple[str, int]:
    """s[i] == '{'，返回 (花括号内文本, 右括号之后的下标)。"""
    if i >= len(s) or s[i] != "{":
        raise LatexError("缺少左花括号")
    depth = 0
    start = i + 1
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    raise LatexError("LaTeX 花括号不匹配")


def _read_paren(s: str, i: int) -> tuple[str, int]:
    if i >= len(s) or s[i] != "(":
        raise LatexError("缺少左括号")
    depth = 0
    start = i + 1
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    raise LatexError("括号不匹配")


def _find_bar(s: str, i: int) -> int:
    """找到与 i 之前那个 '|' 配对的竖线位置。"""
    depth = 0
    while i < len(s):
        ch = s[i]
        if ch == "{" or ch == "(":
            depth += 1
        elif ch == "}" or ch == ")":
            depth -= 1
        elif ch == "|" and depth == 0:
            return i
        i += 1
    return -1


def _skip_spaces(s: str, i: int) -> int:
    while i < len(s) and s[i] in " \t~":
        i += 1
    return i


def _skip_layout(s: str, i: int) -> int:
    """跳过空白以及 \\left、\\bigl 之类的排版命令。"""
    while True:
        i = _skip_spaces(s, i)
        match = re.match(r"\\([A-Za-z]+)", s[i:])
        if match is None:
            return i
        if match.group(1) not in _LAYOUT_COMMANDS:
            return i
        i += match.end()
