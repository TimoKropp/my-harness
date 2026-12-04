"""Evaluates arithmetic expressions on pint quantities without `eval`.

Allowed: numbers, names bound by the caller, + - * / ** %, unary -,
whitelisted functions, and the methods .to("unit"), .m_as("unit"),
.to_base_units(). No unit literals: every dimensioned number has to come
from a bound name (that is, from the register).
"""

import ast
import math

import numpy as np

from lab import units


class ExprError(ValueError):
  pass


def _q(x):
  return x if isinstance(x, units.ureg.Quantity) else units.Q_(x, "")


FUNCS = {
    "sqrt": np.sqrt, "exp": np.exp, "log": np.log, "log10": np.log10,
    "sin": np.sin, "cos": np.cos, "tan": np.tan, "asin": np.arcsin,
    "acos": np.arccos, "atan": np.arctan, "atan2": np.arctan2,
    "abs": abs, "min": min, "max": max, "ceil": np.ceil, "floor": np.floor,
}
CONSTANTS = {"pi": math.pi}
METHODS = {"to", "m_as", "to_base_units"}
BINOPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
          ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
          ast.Pow: lambda a, b: a ** b, ast.Mod: lambda a, b: a % b}


def evaluate(expression, names, funcs=None):
  funcs = {**FUNCS, **(funcs or {})}
  try:
    tree = ast.parse(expression, mode="eval")
  except SyntaxError as exc:
    raise ExprError(f"syntax error: {exc.msg}") from exc

  def ev(node):
    if isinstance(node, ast.Expression):
      return ev(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
        and not isinstance(node.value, bool):
      return node.value
    if isinstance(node, ast.Name):
      if node.id in names:
        return names[node.id]
      if node.id in CONSTANTS:
        return CONSTANTS[node.id]
      raise ExprError(f"unknown name {node.id!r}; bind it to a register id")
    if isinstance(node, ast.BinOp) and type(node.op) in BINOPS:
      return BINOPS[type(node.op)](ev(node.left), ev(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
      v = ev(node.operand)
      return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, (ast.List, ast.Tuple)):
      return [ev(e) for e in node.elts]
    if isinstance(node, ast.Call) and not node.keywords:
      if isinstance(node.func, ast.Name) and node.func.id in funcs:
        return funcs[node.func.id](*[ev(a) for a in node.args])
      if isinstance(node.func, ast.Attribute) and node.func.attr in METHODS:
        target = _q(ev(node.func.value))
        args = []
        for a in node.args:
          if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
            raise ExprError(f".{node.func.attr}() takes a unit string")
          args.append(units.parse_unit(a.value))
        return getattr(target, node.func.attr)(*args)
    raise ExprError(f"not allowed in an expression: {ast.dump(node)[:80]}")

  try:
    return ev(tree)
  except ExprError:
    raise
  except Exception as exc:  # pint dimensionality errors, zero division, ...
    raise ExprError(f"{type(exc).__name__}: {exc}") from exc
