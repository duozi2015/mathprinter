"""表达式解析：LaTeX/文本 → SymPy 表达式 → NumPy 向量化函数。

设计要点：
* 只使用白名单里的 SymPy 名字，``__builtins__`` 为空，杜绝任意代码执行；
* 解析与化简有超时保护，防止 SymPy 在异常输入上卡死界面；
* 绘图阶段使用 ``lambdify`` 生成的 NumPy 函数，不再经过 SymPy。
"""

from __future__ import annotations

import math
import re
import signal
import threading
from contextlib import contextmanager
from typing import Callable, Iterator

import numpy as np
import sympy
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .latex2expr import LatexError, to_plain

__all__ = [
    "ExpressionError",
    "ExpressionTimeout",
    "parse_expression",
    "build_function",
    "differentiate",
    "simplify_expression",
    "time_limit",
]

PARSE_TIMEOUT = 3.0
SIMPLIFY_TIMEOUT = 2.5
MAX_LENGTH = 600
MAX_OPS = 2000


class ExpressionError(ValueError):
    """表达式无法解析时抛出，消息可直接展示给用户。"""


class ExpressionTimeout(ExpressionError):
    """表达式解析超时。"""


# --------------------------------------------------------------------------- #
# 白名单命名空间
# --------------------------------------------------------------------------- #

_FUNCTION_NAMES = {
    "sin": sympy.sin,
    "cos": sympy.cos,
    "tan": sympy.tan,
    "cot": sympy.cot,
    "sec": sympy.sec,
    "csc": sympy.csc,
    "asin": sympy.asin,
    "acos": sympy.acos,
    "atan": sympy.atan,
    "arcsin": sympy.asin,
    "arccos": sympy.acos,
    "arctan": sympy.atan,
    "acot": sympy.acot,
    "asec": sympy.asec,
    "acsc": sympy.acsc,
    "sinh": sympy.sinh,
    "cosh": sympy.cosh,
    "tanh": sympy.tanh,
    "coth": sympy.coth,
    "sech": sympy.sech,
    "csch": sympy.csch,
    "asinh": sympy.asinh,
    "acosh": sympy.acosh,
    "atanh": sympy.atanh,
    "exp": sympy.exp,
    "log": sympy.log,
    "ln": sympy.log,
    "lg": lambda value: sympy.log(value, 10),
    "sqrt": sympy.sqrt,
    "Abs": sympy.Abs,
    "abs": sympy.Abs,
    "sign": sympy.sign,
    "sgn": sympy.sign,
    "floor": sympy.floor,
    "ceil": sympy.ceiling,
    "ceiling": sympy.ceiling,
    "gamma": sympy.gamma,
    "erf": sympy.erf,
    "factorial": sympy.factorial,
    "Min": sympy.Min,
    "Max": sympy.Max,
    "min": sympy.Min,
    "max": sympy.Max,
    "log10": lambda value: sympy.log(value, 10),
    "log2": lambda value: sympy.log(value, 2),
    "sinc": lambda value: sympy.sin(value) / value,
}

_SAFE_GLOBALS: dict[str, object] = {
    "__builtins__": {},
    "Symbol": sympy.Symbol,
    "Integer": sympy.Integer,
    "Float": sympy.Float,
    "Rational": sympy.Rational,
    "pi": sympy.pi,
    "E": sympy.E,
    "e": sympy.E,
    **_FUNCTION_NAMES,
}

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)


def _vectorized(function):
    """把 math 里的标量函数变成可作用于数组、非法值返回 NaN 的函数。"""

    def wrapper(values):
        array = np.asarray(values, dtype=float)
        output = np.full(array.shape, np.nan, dtype=float)
        for index in np.ndindex(array.shape):
            try:
                output[index] = function(float(array[index]))
            except (ValueError, OverflowError):
                pass
        return output

    return wrapper


_LAMBDIFY_MODULES = [
    "numpy",
    {
        "gamma": _vectorized(math.gamma),
        "erf": _vectorized(math.erf),
        "factorial": _vectorized(lambda value: math.gamma(value + 1)),
    },
]

_FORBIDDEN = re.compile(
    r"(?:__|\bimport\b|\blambda\b|\bopen\s*\(|\beval\s*\(|\bexec\s*\(|\bcompile\s*\("
    r"|\bglobals\s*\(|\blocals\s*\(|\binput\s*\(|\bgetattr\b|\bsetattr\b|\bdelattr\b"
    r"|\bos\.|\bsys\.|\bsubprocess\b|\bquit\b|\bexit\b)",
    re.IGNORECASE,
)

_VARIABLE_NAMES = {"x", "t", "theta"}


# --------------------------------------------------------------------------- #
# 超时保护
# --------------------------------------------------------------------------- #


def _timeout_handler(signum, frame) -> None:  # noqa: ARG001
    raise ExpressionTimeout("表达式解析超时，请简化公式后重试")


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """在主线程度中给一段纯 Python 计算加超时（Windows 上自动降级为不限制）。"""
    can_use_signal = (
        hasattr(signal, "SIGALRM")
        and hasattr(signal, "setitimer")
        and threading.current_thread() is threading.main_thread()
    )
    if not can_use_signal:
        yield
        return

    previous_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, _timeout_handler)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


# --------------------------------------------------------------------------- #
# 解析
# --------------------------------------------------------------------------- #


def parse_expression(text: str, variable: str = "x") -> sympy.Expr:
    """把用户输入解析成只含 ``variable`` 的 SymPy 表达式。"""
    if variable not in _VARIABLE_NAMES:
        raise ExpressionError(f"不支持的变量名：{variable}")

    raw = "" if text is None else str(text).strip()
    if not raw:
        raise ExpressionError("请先输入一个表达式")

    try:
        plain = to_plain(raw).strip()
    except LatexError as exc:
        raise ExpressionError(str(exc)) from exc

    if not plain:
        raise ExpressionError("表达式为空")
    if len(plain) > MAX_LENGTH:
        raise ExpressionError(f"表达式太长（超过 {MAX_LENGTH} 个字符）")
    if _FORBIDDEN.search(plain):
        raise ExpressionError("表达式包含不允许的关键字")

    symbol = sympy.Symbol(variable)
    local_dict = {
        "x": sympy.Symbol("x"),
        "t": sympy.Symbol("t"),
        "theta": sympy.Symbol("theta"),
        variable: symbol,
        **_SAFE_GLOBALS,
    }

    with time_limit(PARSE_TIMEOUT):
        try:
            expr = parse_expr(
                plain,
                local_dict=local_dict,
                global_dict=_SAFE_GLOBALS,
                transformations=_TRANSFORMS,
                evaluate=True,
            )
        except ExpressionTimeout:
            raise
        except LatexError as exc:
            raise ExpressionError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - SymPy 的异常类型很杂
            raise ExpressionError(_humanize_sympy_error(exc)) from exc

        if not isinstance(expr, sympy.Expr):
            raise ExpressionError("这不是一个可绘图的表达式")

        unknown = expr.free_symbols - {symbol}
        if unknown:
            names = "、".join(sorted(str(item) for item in unknown))
            raise ExpressionError(
                f"无法识别的变量：{names}。当前变量只能是 “{variable}”"
            )

        if expr.count_ops() > MAX_OPS:
            raise ExpressionError("表达式过于复杂，请拆分成更简单的公式")

        if expr.has(sympy.zoo, sympy.nan, sympy.oo):
            raise ExpressionError("表达式包含无定义的值（除以零或超出函数定义域）")
        if expr.is_number and expr.is_real is False:
            raise ExpressionError("表达式没有实数值，无法绘制")

    return expr


def _humanize_sympy_error(exc: Exception) -> str:
    message = str(exc)
    if "invalid syntax" in message or "unexpected" in message:
        return "语法错误：请检查括号、运算符或函数名是否写错"
    if "Token" in type(exc).__name__ or "EOF" in message:
        return "括号可能没有闭合"
    if not message:
        return "表达式解析失败"
    return f"表达式解析失败：{message}"


# --------------------------------------------------------------------------- #
# 编译为 NumPy 函数
# --------------------------------------------------------------------------- #


def build_function(expr: sympy.Expr, variable: str = "x") -> Callable[[np.ndarray], np.ndarray]:
    """把 SymPy 表达式编译成可对 NumPy 数组求值的函数，非法值返回 NaN。"""
    if variable not in _VARIABLE_NAMES:
        raise ExpressionError(f"不支持的变量名：{variable}")

    symbol = sympy.Symbol(variable)
    # lambdify 首次调用会导入 numpy 子模块，耗时不可控，因此不放在超时区间内
    try:
        raw_function = sympy.lambdify(symbol, expr, modules=_LAMBDIFY_MODULES)
    except Exception as exc:  # noqa: BLE001
        raise ExpressionError("该表达式无法转换为数值函数，请检查函数定义域") from exc

    def evaluate(values) -> np.ndarray:
        array = np.asarray(values, dtype=float)
        with np.errstate(all="ignore"):
            result = raw_function(array)
        return _as_real_array(result, array.shape)

    return evaluate


def _as_real_array(result, shape: tuple[int, ...]) -> np.ndarray:
    array = np.asarray(result)
    if array.ndim == 0:
        value = complex(array.item())
        real = value.real if abs(value.imag) <= 1e-9 else float("nan")
        return np.full(shape, real, dtype=float)

    if np.iscomplexobj(array):
        array = np.where(np.abs(array.imag) <= 1e-9, array.real, np.nan)

    array = np.asarray(array, dtype=float)
    if array.shape != shape:
        array = np.broadcast_to(array, shape).copy()

    array[~np.isfinite(array)] = np.nan
    return array


# --------------------------------------------------------------------------- #
# 符号计算
# --------------------------------------------------------------------------- #


def differentiate(expr: sympy.Expr, variable: str = "x") -> sympy.Expr:
    """求一阶导数。"""
    symbol = sympy.Symbol(variable)
    with time_limit(PARSE_TIMEOUT):
        result = sympy.diff(expr, symbol)
    if not isinstance(result, sympy.Expr):
        raise ExpressionError("该表达式无法求导")
    return result


def simplify_expression(expr: sympy.Expr) -> sympy.Expr:
    """化简表达式，用于状态栏展示。"""
    with time_limit(SIMPLIFY_TIMEOUT):
        return sympy.simplify(expr)
