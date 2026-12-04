"""Calculation tools for the solving roles: tables, units, unit algebra, plausibility.

All four run in the harness process, not in the task container, and never call
eval(): equations are parsed with `ast` and only arithmetic, numbers, names and
a few whitelisted functions are evaluated. Units come from pint (SI conversions,
simplification to base and derived SI units), symbolic forms from sympy.

  calc_table      CSV with unit-tagged columns + row formulas -> computed table
  unit_check      convert a value, report SI base form and physical quantity
  unit_equation   units only: what unit does an equation produce, does it match
                  the expected unit or quantity, and by which factor
  plausibility    happy path (typical values) and edge cases (min/max per input,
                  all-min, all-max), sensitivities, range and conversion-error flags

Syntax shared by all tools:
  equations   "name = expr" per line (or ";"), later lines may use earlier names;
              ^ or ** for powers; sqrt, exp, log, log10, sin, cos, tan, abs, min, max, pi
  units       pint strings: kN, MW, kN/m^2, m/s**2, degC, percent, ...
  quantities  a unit or a name from QUANTITIES (pressure, line_load, power, ...)
"""

import ast
import csv
import functools
import io
import math
import re

MAX_TEXT = 6000
MAX_ROWS = 500
MAX_EXP = 12

QUANTITIES = {
    "dimensionless": "dimensionless", "ratio": "dimensionless", "angle": "rad",
    "length": "m", "area": "m^2", "volume": "m^3", "time": "s", "mass": "kg",
    "temperature": "K", "current": "A", "amount": "mol", "frequency": "Hz",
    "velocity": "m/s", "speed": "m/s", "acceleration": "m/s^2", "angular_velocity": "rad/s",
    "force": "N", "point_load": "N", "line_load": "N/m", "area_load": "N/m^2",
    "pressure": "Pa", "stress": "Pa", "modulus": "Pa", "moment": "N*m", "torque": "N*m",
    "energy": "J", "work": "J", "heat": "J", "power": "W", "density": "kg/m^3",
    "unit_weight": "N/m^3", "mass_flow": "kg/s", "volume_flow": "m^3/s", "flow": "m^3/s",
    "stiffness": "N/m", "rotational_stiffness": "N*m/rad", "second_moment_of_area": "m^4",
    "section_modulus": "m^3", "heat_flux": "W/m^2", "irradiance": "W/m^2",
    "thermal_conductivity": "W/(m*K)", "heat_transfer_coefficient": "W/(m^2*K)",
    "specific_heat": "J/(kg*K)", "dynamic_viscosity": "Pa*s", "kinematic_viscosity": "m^2/s",
    "voltage": "V", "resistance": "ohm", "charge": "C", "capacitance": "F", "inductance": "H",
    "energy_density": "J/m^3", "specific_energy": "J/kg", "momentum": "kg*m/s",
}

# factors that typically mean a unit slip, with the usual cause
SLIPS = [
    (1e3, "factor 1000: k/M or m/k prefix slip (e.g. kW vs MW, N vs kN, mm vs m)"),
    (1e6, "factor 10^6: two prefix steps (e.g. W vs MW, mm^2 vs m^2, N/mm^2 vs N/m^2)"),
    (1e9, "factor 10^9: e.g. mm^3 vs m^3 or W vs GW"),
    (1e2, "factor 100: percent vs fraction, or cm vs m"),
    (1e4, "factor 10^4: cm^2 vs m^2"),
    (3.6, "factor 3.6: km/h vs m/s, or kWh vs MJ"),
    (3600.0, "factor 3600: per hour vs per second (Wh vs J)"),
    (60.0, "factor 60: per minute vs per second"),
    (9.80665, "factor g = 9.81: kg vs N (mass vs weight), kgf"),
    (2 * math.pi, "factor 2*pi: Hz vs rad/s"),
    (1000 * 9.80665, "factor ~9810: t vs kN, or kg vs N with a prefix slip"),
    (0.3048, "factor 0.3048: ft vs m"), (25.4, "factor 25.4: in vs mm"),
    (4.44822, "factor 4.448: lbf vs N"), (6.89476, "factor 6.895: psi vs kPa"),
    (1.8, "factor 1.8: degF vs K/degC intervals"),
]


@functools.lru_cache(maxsize=1)
def ureg():
  import pint
  r = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
  r.formatter.default_format = "~P"
  return r


def Q(value, unit=""):
  r = ureg()
  unit = str(unit or "").strip().replace("^", "**")
  if len(unit) > 120:
    raise ValueError("unit text too long")
  if unit in ("", "-", "1", "dimensionless"):
    return r.Quantity(value, "dimensionless")
  return r.Quantity(value, unit)


def parse_value(text):
  """'12.5 MW' -> Quantity; '3' -> dimensionless."""
  text = str(text).strip().replace("^", "**")
  m = re.match(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*)$", text)
  if not m:
    raise ValueError(f"not a number with a unit: {text!r}")
  return Q(float(m.group(1)), m.group(2))


def target_unit(text):
  """Unit string or quantity name -> (unit string, label)."""
  t = str(text or "").strip()
  key = t.lower().replace(" ", "_").replace("-", "_")
  if key in QUANTITIES:
    return QUANTITIES[key], f"{t} ({QUANTITIES[key]})"
  Q(1, t)  # raises on an unknown unit
  return t, t


def fmt(q, digits=6):
  if not hasattr(q, "units"):
    return f"{q:.{digits}g}"
  unit = f"{q.units:~P}"
  return f"{q.magnitude:.{digits}g} {unit}".strip()


def base_form(q):
  b = (1 * q.units).to_base_units()
  dims = str(q.dimensionality) if q.dimensionality else "dimensionless"
  return f"{b.magnitude:.6g} {b.units:~P}".strip(), dims


def quantity_names(q):
  names = []
  for name, unit in QUANTITIES.items():
    try:
      if Q(1, unit).dimensionality == q.dimensionality:
        names.append(name)
    except Exception:
      pass
  return names


def range_slip(y, lo, hi):
  """An out-of-range value that one typical slip factor would bring into [lo, hi] -> hint."""
  for f, why in SLIPS:
    for g, op in ((f, "x"), (1 / f, "/")):
      if lo <= y * g <= hi:
        return f"{op}{f:g} would be in range: {why}"
  return ""


def slip_hint(ratio):
  """A ratio of two results -> the likely unit slip, or ''."""
  if not ratio or not math.isfinite(ratio) or ratio <= 0:
    return ""
  r = ratio if ratio >= 1 else 1 / ratio
  if r < 1.02:
    return ""
  for f, why in SLIPS:
    if abs(r / f - 1) < 0.02:
      return why
  return ""


# -- expressions ----------------------------------------------------------------
FUNCS_DIMLESS = {"exp": math.exp, "log": math.log, "ln": math.log, "log10": math.log10,
                 "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
                 "acos": math.acos, "atan": math.atan, "tanh": math.tanh}


class Expr:
  """A parsed expression; evaluates over pint quantities or builds a sympy expression."""

  def __init__(self, text):
    text = str(text).strip().replace("^", "**")
    if len(text) > 1000:
      raise ValueError("expression too long")
    try:
      self.tree = ast.parse(text, mode="eval").body
    except SyntaxError as exc:
      raise ValueError(f"cannot parse {text!r}: {exc.msg}") from None
    self.text = text
    self.names = sorted({n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name)}
                        - set(FUNCS_DIMLESS) - {"sqrt", "abs", "min", "max", "pi"})
    self.check(self.tree)

  def check(self, node):
    ok = (ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Call, ast.Load, ast.Add, ast.Sub,
          ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd)
    for n in ast.walk(node):
      if not isinstance(n, ok):
        raise ValueError(f"not allowed in an equation: {type(n).__name__}")
      if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
        raise ValueError("only numbers are allowed as constants")
      if isinstance(n, ast.Call):
        if not isinstance(n.func, ast.Name) or n.keywords or not n.args:
          raise ValueError("only calls like sqrt(x) are allowed")
        if n.func.id not in FUNCS_DIMLESS and n.func.id not in ("sqrt", "abs", "min", "max"):
          raise ValueError(f"unknown function {n.func.id}")

  def eval(self, env):
    return self._ev(self.tree, env)

  def _ev(self, n, env):
    if isinstance(n, ast.Constant):
      return Q(float(n.value))
    if isinstance(n, ast.Name):
      if n.id == "pi":
        return Q(math.pi)
      if n.id not in env:
        raise ValueError(f"no value or unit given for {n.id}")
      return env[n.id]
    if isinstance(n, ast.UnaryOp):
      v = self._ev(n.operand, env)
      return -v if isinstance(n.op, ast.USub) else v
    if isinstance(n, ast.BinOp):
      a = self._ev(n.left, env)
      b = self._ev(n.right, env)
      try:
        if isinstance(n.op, ast.Add):
          return a + b
        if isinstance(n.op, ast.Sub):
          return a - b
        if isinstance(n.op, ast.Mult):
          return a * b
        if isinstance(n.op, ast.Div):
          return a / b
        e = b.to("dimensionless").magnitude if hasattr(b, "to") else float(b)
        if abs(e) > MAX_EXP:
          raise ValueError(f"exponent {e:g} too large")
        return a ** e
      except ZeroDivisionError:
        raise ValueError(f"division by zero in {ast.unparse(n)}") from None
      except Exception as exc:
        if type(exc).__name__ == "DimensionalityError":
          raise ValueError(f"unit mismatch in {ast.unparse(n)}: {a.units:~P} vs {b.units:~P} "
                           f"({a.dimensionality} vs {b.dimensionality})") from None
        raise
    if isinstance(n, ast.Call):
      args = [self._ev(a, env) for a in n.args]
      f = n.func.id
      if f == "sqrt":
        return args[0] ** 0.5
      if f == "abs":
        return abs(args[0])
      if f in ("min", "max"):
        try:
          return (min if f == "min" else max)(args)
        except Exception:
          raise ValueError(f"{f}() needs arguments with the same dimension") from None
      a = args[0]
      if a.dimensionality:
        raise ValueError(f"{f}() needs a dimensionless argument, got {a.units:~P} in {ast.unparse(n)}")
      try:
        return Q(FUNCS_DIMLESS[f](a.to("dimensionless").magnitude))
      except (ValueError, OverflowError) as exc:
        raise ValueError(f"{f}({fmt(a)}): {exc}") from None
    raise ValueError("unsupported expression")

  def sym(self, defs=None):
    import sympy
    defs = defs or {}

    def go(n):
      if isinstance(n, ast.Constant):
        return sympy.nsimplify(n.value) if isinstance(n.value, int) or float(n.value).is_integer() \
            else sympy.Float(n.value)
      if isinstance(n, ast.Name):
        if n.id == "pi":
          return sympy.pi
        return defs.get(n.id, sympy.Symbol(n.id))
      if isinstance(n, ast.UnaryOp):
        v = go(n.operand)
        return -v if isinstance(n.op, ast.USub) else v
      if isinstance(n, ast.BinOp):
        a, b = go(n.left), go(n.right)
        return {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b,
                ast.Div: lambda: a / b, ast.Pow: lambda: a ** b}[type(n.op)]()
      if isinstance(n, ast.Call):
        args = [go(a) for a in n.args]
        f = {"ln": "log"}.get(n.func.id, n.func.id)
        if f in ("min", "max"):
          return getattr(sympy, f.capitalize())(*args)
        if f == "log10":
          return sympy.log(args[0], 10)
        return getattr(sympy, f)(*args)
      raise ValueError("unsupported expression")
    return go(self.tree)


def parse_equations(text):
  """'a = x*y; b = a/2' -> [(name, Expr)]; a bare expression gets the name 'result'."""
  text = str(text or "")
  if len(text) > MAX_TEXT:
    raise ValueError("equations too long")
  out = []
  for line in re.split(r"[;\n]", text):
    line = line.strip()
    if not line or line.startswith("#"):
      continue
    if "=" in line and not re.search(r"[<>!=]=", line):
      name, expr = line.split("=", 1)
      name = name.strip()
      if not re.fullmatch(r"[A-Za-z_]\w*", name):
        raise ValueError(f"left side must be one name: {name!r}")
    else:
      name, expr = "result", line
    out.append((name, Expr(expr)))
  if not out:
    raise ValueError("no equation given")
  return out


def evaluate(eqs, env):
  env = dict(env)
  for name, ex in eqs:
    env[name] = ex.eval(env)
  return env


def parse_assignments(text):
  """'rho = 1.25 kg/m^3; v = m/s' -> {name: text}."""
  out = {}
  for part in re.split(r"[;\n]", str(text or "")):
    part = part.strip()
    if not part:
      continue
    if "=" not in part and ":" not in part:
      raise ValueError(f"expected 'name = value unit', got {part!r}")
    name, val = re.split(r"\s*[=:]\s*", part, maxsplit=1)
    out[name.strip()] = val.strip()
  return out


def as_unit_quantity(text):
  """'kg/m^3' or '1.25 kg/m^3' -> 1 * unit (only the unit counts)."""
  text = str(text).strip()
  try:
    return Q(1, parse_value(text).units)
  except ValueError:
    return Q(1, text)


# -- tools ----------------------------------------------------------------------
def unit_check(value, to=""):
  """Converts a value; reports SI base form, dimension and matching physical quantities."""
  try:
    q = parse_value(value)
    base, dims = base_form(q)
    lines = [f"value: {fmt(q)}", f"SI base: {fmt(q.to_base_units())}  (1 {q.units:~P} = {base})",
             f"dimension: {dims}", f"physical quantity: {', '.join(quantity_names(q)) or 'n/a'}",
             f"compact: {fmt(q.to_compact())}"]
    if str(to).strip():
      unit, label = target_unit(to)
      try:
        lines.append(f"in {label}: {fmt(q.to(unit))}")
      except Exception:
        t = Q(1, unit)
        lines.append(f"INCOMPATIBLE: {q.units:~P} is {dims}, {label} is {t.dimensionality}; "
                     "this is not a unit conversion but a wrong quantity")
    return "\n".join(lines)
  except Exception as exc:
    return f"error: {exc}"


def unit_equation(equations, units, expected=""):
  """Units-only check of equations: derived unit, SI simplification, match with expected."""
  try:
    eqs = parse_equations(equations)
    given = {k: as_unit_quantity(v) for k, v in parse_assignments(units).items()}
    needed = {n for _, ex in eqs for n in ex.names} - {name for name, _ in eqs}
    missing = sorted(needed - set(given))
    if missing:
      return f"error: give a unit for {', '.join(missing)} (use '1' or '-' for dimensionless)"
    env = evaluate(eqs, given)
    lines, defs = [], {}
    for name, ex in eqs:
      q = env[name]
      base, dims = base_form(q)
      defs[name] = ex.sym(defs)
      lines.append(f"{name} = {ex.text}\n  unit: {q.units:~P}  ->  SI: {base} [{dims}]"
                   f"  quantity: {', '.join(quantity_names(q)[:4]) or 'n/a'}")
    name, ex = eqs[-1]
    q = env[name]
    try:
      import sympy
      lines.append(f"symbolic: {name} = {sympy.simplify(defs[name])}")
    except Exception as exc:
      lines.append(f"symbolic: n/a ({exc})")
    if str(expected).strip():
      unit, label = target_unit(expected)
      t = Q(1, unit)
      if t.dimensionality == q.dimensionality:
        factor = Q(1, q.units).to(unit).magnitude
        if abs(factor - 1) < 1e-9:
          lines.append(f"OK: {name} has the expected unit {label}")
        else:
          hint = slip_hint(factor)
          lines.append(f"DIMENSION OK, SCALE DIFFERS: 1 {q.units:~P} = {factor:.6g} {unit}; with these "
                       f"input units multiply the result by {factor:.6g} to get {label}"
                       + (f" ({hint})" if hint else ""))
      else:
        lines.append(f"MISMATCH: {name} is {q.dimensionality} ({q.units:~P}), expected {label} is "
                     f"{t.dimensionality}; the equation or an input unit is wrong")
    return "\n".join(lines)
  except Exception as exc:
    return f"error: {exc}"


def parse_range(text):
  """'kN/m [0.5 .. 200]' or 'line_load 0.5..200' -> (unit, label, lo, hi)."""
  text = str(text or "").strip()
  m = re.match(r"^(.*?)\s*\[?\s*([-+]?[\d.eE+-]+)\s*(?:\.\.|to|–|-)\s*([-+]?[\d.eE+-]+)\s*\]?$", text)
  if m and m.group(1).strip():
    unit, label = target_unit(m.group(1))
    return unit, label, float(m.group(2)), float(m.group(3))
  unit, label = target_unit(text)
  return unit, label, None, None


def plausibility(equations, inputs, expected, claimed=""):
  """Happy path, edge cases and sensitivities of equations; flags range and unit-slip errors.

  inputs: 'name = typical | min | max' per line (each with its unit), or 'name = value' for a
  constant. expected: unit or quantity, optionally with a plausible range '[lo .. hi]'.
  claimed: the value the solution computed for the typical inputs (optional).
  """
  try:
    eqs = parse_equations(equations)
    spec = parse_assignments(inputs)
    typ, lo, hi = {}, {}, {}
    for k, v in spec.items():
      parts = [p.strip() for p in v.split("|")]
      typ[k] = parse_value(parts[0])
      if len(parts) >= 3:
        lo[k], hi[k] = parse_value(parts[1]).to(typ[k].units), parse_value(parts[2]).to(typ[k].units)
    needed = {n for _, ex in eqs for n in ex.names} - {name for name, _ in eqs}
    missing = sorted(needed - set(typ))
    if missing:
      return f"error: give typical values for {', '.join(missing)}"
    name = eqs[-1][0]
    unit, label, rlo, rhi = parse_range(expected)
    target = Q(1, unit)

    def run(env):
      q = evaluate(eqs, env)[name]
      if q.dimensionality != target.dimensionality:
        raise ValueError(f"MISMATCH: result is {q.dimensionality} ({q.units:~P}), expected {label}")
      return q.to(unit).magnitude

    cases = [("happy path (all typical)", dict(typ))]
    for k in lo:
      cases.append((f"{k} = min {fmt(lo[k])}", {**typ, k: lo[k]}))
      cases.append((f"{k} = max {fmt(hi[k])}", {**typ, k: hi[k]}))
    if lo:
      cases.append(("all min", {**typ, **lo}))
      cases.append(("all max", {**typ, **hi}))
    rows, flags, happy = [], [], None
    for title, env in cases:
      try:
        y = run(env)
      except ValueError as exc:
        if str(exc).startswith("MISMATCH"):
          return f"error: {exc}"
        rows.append((title, "n/a", f"FAIL: {exc}"))
        flags.append(f"{title}: {exc}")
        continue
      flag = ""
      if not math.isfinite(y):
        flag = "FAIL: not finite"
      elif rlo is not None and not (rlo <= y <= rhi):
        hint = range_slip(y, rlo, rhi)
        flag = f"OUT OF RANGE [{rlo:g} .. {rhi:g}]" + (" (sign!)" if y < 0 <= rlo else "") \
            + (f"; {hint}" if hint else "")
      if happy is None and title.startswith("happy"):
        happy = y
      if flag:
        flags.append(f"{title}: {y:.6g} {unit} {flag}")
      rows.append((title, f"{y:.6g}", flag.split(";")[0] if flag else "ok"))
    sens = []
    if happy:
      for k in typ:
        if typ[k].magnitude == 0:
          continue
        try:
          y2 = run({**typ, k: typ[k] * 1.01})
          e = math.log(abs(y2 / happy)) / math.log(1.01) if y2 and happy else 0.0
          if abs(e) > 0.01:
            sens.append(f"{k}: {e:+.2f}")
        except ValueError:
          pass
    out = [f"result {name} in {label}", "| case | value | check |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in rows]
    if sens:
      out.append("sensitivity (d ln y / d ln x at typical values; +2 means y ~ x^2): " + ", ".join(sens))
    if str(claimed).strip() and happy is not None:
      c = parse_value(claimed)
      if c.dimensionality != target.dimensionality:
        flags.append(f"claimed value {fmt(c)} is {c.dimensionality}, expected {label}")
      else:
        cv = c.to(unit).magnitude
        ratio = cv / happy if happy else float("inf")
        if abs(ratio - 1) <= 0.01:
          out.append(f"claimed {fmt(c)} matches the happy path ({happy:.6g} {unit})")
        else:
          hint = slip_hint(abs(ratio))
          flags.append(f"claimed {fmt(c)} = {cv:.6g} {unit} vs recomputed {happy:.6g} {unit} "
                       f"(ratio {ratio:.4g})" + (f": {hint}" if hint else ""))
    out.append("FLAGS:\n- " + "\n- ".join(flags) if flags else "no flags")
    return "\n".join(out)
  except Exception as exc:
    return f"error: {exc}"


def calc_table(table, formulas):
  """table: CSV, header cells 'name [unit]'; formulas: 'out [unit] = expr' per line, per row.

  Returns (markdown text, csv text). Units are carried through every formula, so a
  wrong unit combination is an error instead of a wrong number.
  """
  try:
    text = str(table or "").strip()
    if len(text) > 200_000:
      raise ValueError("table too long")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
      raise ValueError("empty table")
    head, body = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    if len(body) > MAX_ROWS:
      raise ValueError(f"more than {MAX_ROWS} rows")
    cols = []
    for h in head:
      m = re.match(r"^\s*([A-Za-z_]\w*)\s*(?:\[(.*)\])?\s*$", h)
      if not m:
        raise ValueError(f"header {h!r}: use name or name [unit]")
      cols.append((m.group(1), (m.group(2) or "").strip()))
    outs = []
    for line in re.split(r"[;\n]", str(formulas or "")):
      line = line.strip()
      if not line:
        continue
      m = re.match(r"^([A-Za-z_]\w*)\s*(?:\[(.*?)\])?\s*=\s*(.+)$", line)
      if not m:
        raise ValueError(f"formula {line!r}: use out [unit] = expr")
      outs.append((m.group(1), (m.group(2) or "").strip(), Expr(m.group(3))))
    table_out, errors = [], []
    for i, r in enumerate(body, 1):
      env, shown = {}, []
      for (name, unit), cell in zip(cols, r):
        cell = cell.strip()
        try:
          env[name] = Q(float(cell), unit)
          shown.append(cell)
        except ValueError:
          shown.append(cell)  # text column
      for name, unit, ex in outs:
        try:
          q = ex.eval(env)
          q = q.to(unit.replace("^", "**")) if unit else q
          env[name] = q
          shown.append(f"{q.magnitude:.6g}")
        except Exception as exc:
          shown.append("ERR")
          errors.append(f"row {i}, {name}: {exc}")
      table_out.append(shown)
    unit_of = {}
    if body:
      env0 = {}
      for (name, unit), cell in zip(cols, body[0]):
        try:
          env0[name] = Q(float(cell), unit)
        except ValueError:
          pass
      for name, unit, ex in outs:
        try:
          q = ex.eval(env0)
          env0[name] = q.to(unit.replace("^", "**")) if unit else q
          unit_of[name] = unit or f"{q.units:~P}"
        except Exception:
          unit_of[name] = unit
    header = [f"{n} [{u}]" if u else n for n, u in cols] + \
        [f"{n} [{unit_of.get(n, u)}]" if unit_of.get(n, u) else n for n, u, _ in outs]
    md = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    md += ["| " + " | ".join(r) + " |" for r in table_out[:60]]
    if len(table_out) > 60:
      md.append(f"... {len(table_out) - 60} more rows")
    summary = []
    for j, h in enumerate(header):
      vals = []
      for r in table_out:
        try:
          vals.append(float(r[j]))
        except (ValueError, IndexError):
          pass
      if len(vals) > 1 and len(vals) == len(table_out):
        summary.append(f"{h}: min {min(vals):.6g}, max {max(vals):.6g}, sum {sum(vals):.6g}")
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows([header] + table_out)
    txt = "\n".join(md)
    if summary:
      txt += "\n\ncolumns: " + "; ".join(summary)
    if errors:
      txt += "\n\nERRORS:\n- " + "\n- ".join(errors[:20])
    return txt, buf.getvalue()
  except Exception as exc:
    return f"error: {exc}", ""


def claimed_matches(claimed, expected, number, rtol=0.01):
  """Does a plausibility call's claimed value ('562 Pa') match a reported number? The number may
  be in the claimed unit or in the expected unit."""
  try:
    q = parse_value(claimed)
  except Exception:
    return False
  mags = [q.magnitude]
  try:
    unit, _, _, _ = parse_range(expected)
    mags.append(q.to(unit).magnitude)
  except Exception:
    pass
  return any(abs(m - number) <= rtol * max(abs(m), abs(number), 1e-12) for m in mags)
