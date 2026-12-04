"""Unit registry (pint) and the quantity/range tables used by the register."""

import json
import math
import pathlib

import pint

DATA = pathlib.Path(__file__).resolve().parent / "data"

ureg = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
Q_ = ureg.Quantity

# Units the default pint registry lacks. Currency is its own base dimension:
# costs convert only within USD (no exchange rates).
for definition in (
    "US_dollar = [currency] = USD = dollar = usd",
    "MCM = kcmil",
    "psf = pound_force / foot ** 2",
    "plf = pound_force / foot",
    "klf = kip / foot",
    "ksf = kip / foot ** 2",
    "pcf = pound_force / foot ** 3",
    "each = [item] = EA = ea",
    "LS = each",
    "LF = foot",
    "SF = foot ** 2",
    "SY = yard ** 2",
    "CY = yard ** 3",
    "workday = day = working_day = wd",
):
  try:
    ureg.define(definition)
  except pint.errors.RedefinitionError:
    pass


def _load(name):
  data = json.loads((DATA / name).read_text())
  return {k: v for k, v in data.items() if not k.startswith("_")}


QUANTITIES = _load("quantities.json")
RANGES = _load("ranges.json")

ABSOLUTE_TEMPERATURE_UNITS = {"degree_Celsius", "degree_Fahrenheit"}


def parse_unit(unit):
  """Parses a unit string; '' or None means dimensionless."""
  if unit in (None, "", "1", "-"):
    return ureg.dimensionless
  return ureg.Unit(unit) if not isinstance(unit, pint.Unit) else unit


def is_offset(unit):
  u = parse_unit(unit)
  return not units_registry_multiplicative(u)


def quantity(value, unit):
  return Q_(value, parse_unit(unit))


def to_si(value, unit):
  """Value in SI base units (absolute temperatures in K)."""
  return quantity(value, unit).to_base_units().magnitude


def from_si(si_value, unit):
  base = quantity(1, unit).to_base_units().units
  return Q_(si_value, base).to(parse_unit(unit)).magnitude


def same_unit(u1, u2):
  """True if both units are the same unit (same dimension and factor 1)."""
  try:
    a, b = parse_unit(u1), parse_unit(u2)
  except (pint.errors.PintError, ValueError, TypeError, AttributeError):
    return False
  if a.dimensionality != b.dimensionality:
    return False
  if is_offset(a) or is_offset(b):
    return math.isclose(Q_(0, a).to(b).magnitude, Q_(0, b).magnitude, abs_tol=1e-9) and \
        math.isclose(Q_(100, a).to(b).magnitude, 100, rel_tol=1e-9)
  return math.isclose(Q_(1, a).to(b).magnitude, 1.0, rel_tol=1e-9)


def dimension_problem(quantity_name, unit):
  """Returns None if `unit` fits `quantity_name`, else the reason."""
  if quantity_name not in QUANTITIES:
    return f"unknown quantity {quantity_name!r} (known: {', '.join(sorted(QUANTITIES))})"
  try:
    u = parse_unit(unit)
  except (pint.errors.PintError, ValueError, TypeError, AttributeError) as exc:
    return f"unit {unit!r} cannot be parsed: {exc}"
  ref = parse_unit(QUANTITIES[quantity_name])
  if u.dimensionality != ref.dimensionality:
    return (f"unit {unit!r} has dimension {u.dimensionality}, quantity "
            f"{quantity_name!r} needs {ref.dimensionality}")
  if quantity_name == "temperature_difference" and is_offset(u):
    return (f"{unit!r} is an absolute temperature scale; a temperature "
            "difference needs delta_degC, delta_degF, K or degR")
  return None


def units_registry_multiplicative(u):
  """False for offset units such as degC/degF."""
  return Q_(1, u)._is_multiplicative
