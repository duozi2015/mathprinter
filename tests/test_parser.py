"""parser 的单元测试（先于实现编写）。"""

import math
import time

import numpy as np
import pytest
import sympy

from mathprinter import parser


def test_parse_basic_function():
    expr = parser.parse_expression("sin(x)", "x")
    assert expr == sympy.sin(sympy.Symbol("x"))


def test_evaluate_vectorised():
    fn = parser.build_function(parser.parse_expression("sin(x)", "x"), "x")
    values = fn(np.array([0.0, math.pi / 2, math.pi]))
    np.testing.assert_allclose(values, [0.0, 1.0, 0.0], atol=1e-12)


def test_implicit_multiplication():
    fn = parser.build_function(parser.parse_expression("2x", "x"), "x")
    np.testing.assert_allclose(fn(np.array([1.0, 3.0])), [2.0, 6.0])


def test_implicit_function_application():
    fn = parser.build_function(parser.parse_expression("sin x + 1", "x"), "x")
    np.testing.assert_allclose(fn(np.array([0.0, math.pi / 2])), [1.0, 2.0])


def test_implicit_multiplication_with_parentheses():
    fn = parser.build_function(parser.parse_expression("x(x+1)", "x"), "x")
    np.testing.assert_allclose(fn(np.array([2.0])), [6.0])


def test_ln_alias():
    assert parser.parse_expression("ln(x)", "x") == sympy.log(sympy.Symbol("x"))


def test_caret_is_power():
    fn = parser.build_function(parser.parse_expression("x^2", "x"), "x")
    np.testing.assert_allclose(fn(np.array([-2.0, 3.0])), [4.0, 9.0])


def test_constants_pi_and_e():
    fn = parser.build_function(parser.parse_expression("e^(-x^2)", "x"), "x")
    np.testing.assert_allclose(fn(np.array([0.0])), [1.0], atol=1e-12)
    assert parser.parse_expression("pi", "x") == sympy.pi


def test_latex_input_full_chain():
    fn = parser.build_function(parser.parse_expression(r"\frac{\sin(x)}{x}", "x"), "x")
    values = fn(np.array([1.0, 2.0]))
    np.testing.assert_allclose(values, [math.sin(1), math.sin(2) / 2])


def test_zero_division_become_nan():
    fn = parser.build_function(parser.parse_expression("1/x", "x"), "x")
    values = fn(np.array([-1.0, 0.0, 1.0]))
    assert np.isnan(values[1])
    assert values[0] == -1.0


def test_domain_errors_become_nan():
    fn = parser.build_function(parser.parse_expression("sqrt(x)", "x"), "x")
    values = fn(np.array([-1.0, 4.0]))
    assert np.isnan(values[0])
    assert values[1] == 2.0


def test_constant_expression_broadcasts():
    fn = parser.build_function(parser.parse_expression("3", "x"), "x")
    np.testing.assert_allclose(fn(np.zeros(4)), [3.0, 3.0, 3.0, 3.0])


def test_unknown_symbol_rejected():
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("sin(y)", "x")


def test_wrong_variable_rejected():
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("x + 1", "theta")


@pytest.mark.parametrize(
    "payload",
    [
        "__import__('os').system('echo hacked')",
        "open('/etc/passwd').read()",
        "().__class__.__bases__",
        "eval('1+1')",
    ],
)
def test_dangerous_input_rejected(payload):
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression(payload, "x")


def test_derivative():
    expr = parser.parse_expression("x^3", "x")
    assert parser.differentiate(expr, "x") == 3 * sympy.Symbol("x") ** 2


def test_simplify_expression():
    expr = parser.parse_expression("sin(x)^2 + cos(x)^2", "x")
    assert parser.simplify_expression(expr) == 1


def test_time_limit_interrupts():
    with pytest.raises(parser.ExpressionTimeout):
        with parser.time_limit(0.15):
            time.sleep(2)


def test_empty_expression_rejected():
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("   ", "x")


def test_undefined_value_rejected():
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("gamma(-1)", "x")
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("1/0", "x")


def test_non_real_constant_rejected():
    with pytest.raises(parser.ExpressionError):
        parser.parse_expression("sqrt(-1)", "x")
