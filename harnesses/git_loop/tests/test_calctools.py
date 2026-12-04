"""The calculation tools: units, unit algebra, plausibility, tables; and that nothing is eval()-ed."""

import pytest

from harnesses.git_loop import calctools as c


def test_unit_check_converts_and_names_the_quantity():
  out = c.unit_check("12.5 MW", "kW")
  assert "in kW: 12500 kW" in out and "physical quantity: power" in out
  assert "INCOMPATIBLE" in c.unit_check("12.5 MW", "pressure")
  assert c.unit_check("3 blorbs", "").startswith("error")


def test_unit_equation_derives_si_and_matches_quantity():
  out = c.unit_equation("q = 0.5*rho*v^2", "rho = kg/m^3; v = m/s", "pressure")
  assert "OK: q has the expected unit" in out and "kg/m/s²" in out
  out = c.unit_equation("w = q*b\nM = w*L^2/8", "q = kN/m^2; b = m; L = m", "N*m")
  assert "SCALE DIFFERS" in out and "1000" in out and "prefix slip" in out
  assert "M = L**2*b*q/8" in out  # symbolic, earlier lines substituted
  assert "MISMATCH" in c.unit_equation("F = m*a", "m = kg; a = m/s", "force")
  assert "unit mismatch in a + b" in c.unit_equation("x = a + b", "a = m; b = s", "")
  assert "dimensionless argument" in c.unit_equation("y = exp(L)", "L = m", "")
  assert "give a unit for v" in c.unit_equation("q = rho*v", "rho = kg/m^3", "")


def test_plausibility_happy_path_edges_and_unit_slip():
  out = c.plausibility("q = 0.5*rho*v^2/1000", "rho = 1.25 kg/m^3; v = 30 m/s | 5 m/s | 60 m/s",
                       "kPa [0.01 .. 5]", "562.5 Pa")
  assert "| happy path (all typical) | 0.0005625 | OUT OF RANGE" in out
  assert "v = max 60 m/s" in out and "all min" in out and "all max" in out
  assert "v: +2.00" in out and "rho: +1.00" in out  # sensitivities
  assert "ratio 1000" in out and "prefix slip" in out
  ok = c.plausibility("E = P*t", "P = 2 MW | 0.5 MW | 15 MW; t = 8760 h", "MWh [1000 .. 200000]",
                      "17520000 kWh")
  assert "matches the happy path" in ok and "no flags" in ok
  edge = c.plausibility("s = F/A", "F = 10 kN; A = 1 m^2 | 0 m^2 | 2 m^2", "kPa", "")
  assert "division by zero" in edge


def test_calc_table_carries_units_and_reports_errors():
  md, csv_text = c.calc_table("name,q [kN/m^2],b [m],L [mm]\nD1,1.2,3,6000\nD2,0.9,4,8000",
                              "w [kN/m] = q*b\nM [kN*m] = w*L^2/8\nbad = q + b")
  assert "| D1 | 1.2 | 3 | 6000 | 3.6 | 16.2 | ERR |" in md
  assert "M [kN*m]: min 16.2, max 28.8, sum 45" in md
  assert "row 1, bad: unit mismatch" in md
  assert csv_text.splitlines()[0] == "name,q [kN/m^2],b [m],L [mm],w [kN/m],M [kN*m],bad"


@pytest.mark.parametrize("expr", ["__import__('os').system('true')", "(1).__class__", "[1, 2]",
                                  "x if y else z", "lambda: 1", "open('f')", "2**10000"])
def test_expressions_are_never_executed(expr):
  out = c.unit_equation(f"r = {expr}", "x = m; y = m; z = m", "")
  assert out.startswith("error")
