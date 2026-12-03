"""latex2expr 的单元测试（先于实现编写）。"""

import re

import pytest

from mathprinter.latex2expr import LatexError, to_plain


def norm(text: str) -> str:
    """去掉所有空白，便于比较。"""
    return re.sub(r"\s+", "", text)


@pytest.mark.parametrize(
    "latex, expected",
    [
        (r"\frac{\sin(x)}{x}", "((sin(x))/(x))"),
        (r"\frac{1}{2}x^2", "((1)/(2))x**(2)"),
        (r"\sqrt{x^2+1}", "sqrt(x**(2)+1)"),
        (r"\sqrt[3]{x}", "(x)**(1/(3))"),
        (r"e^{-x^2}", "e**(-x**(2))"),
        (r"\sin x", "sin(x)"),
        (r"\sin\left(x\right)", "sin(x)"),
        (r"\sin\theta", "sin(theta)"),
        (r"\sin^2 x", "(sin(x))**(2)"),
        (r"\ln x", "log(x)"),
        (r"\log_{10}(x)", "log10(x)"),
        (r"\left|x\right|", "abs(x)"),
        (r"|x|+|y|", "abs(x)+abs(y)"),
        (r"2\times\pi", "2*pi"),
        (r"x\cdot y", "x*y"),
        (r"\operatorname{sgn}(x)", "sign(x)"),
        (r"x^{2}+1", "x**(2)+1"),
        (r"\frac{1}{1+\frac{1}{x}}", "((1)/(1+((1)/(x))))"),
    ],
)
def test_latex_conversion(latex, expected):
    assert norm(to_plain(latex)) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("sin(x)/x", "sin(x)/x"),
        (r"$y=\frac{1}{2}x^2$", "((1)/(2))x**(2)"),
        (r"\[f(x)=\sqrt{x}\]", "sqrt(x)"),
        (r"y=\sin x", "sin(x)"),
        (r"r(\theta)=1+\cos(\theta)", "1+cos(theta)"),
    ],
)
def test_wrappers_and_prefixes(text, expected):
    assert norm(to_plain(text)) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("x²", "x**(2)"),
        ("2×π", "2*pi"),
        ("x÷2", "x/2"),
        ("−x", "-x"),
        ("√x", "sqrt(x)"),
        ("（x＋1）", "(x+1)"),
    ],
)
def test_unicode(text, expected):
    assert norm(to_plain(text)) == expected


def test_plain_expression_is_preserved():
    assert to_plain("2*x + 1") == "2*x + 1"


def test_unsupported_environment_raises():
    with pytest.raises(LatexError):
        to_plain(r"\begin{cases} x & x>0 \\ -x & x<0 \end{cases}")


def test_unsupported_operator_raises():
    with pytest.raises(LatexError):
        to_plain(r"\int_0^1 x^2 dx")
