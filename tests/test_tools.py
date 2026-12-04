"""calc, table_calc, schedule, cable_check, load_combos against hand calculations."""

import datetime
import math

import pytest

from conftest import run
from lab import graph
from lab.cable_check import cable_check
from lab.calc import CalcError, calc
from lab.load_combos import load_combos
from lab.registry import GateError
from lab.schedule import ScheduleCycle, compute as cpm
from lab.table_calc import IncompatibleAggregation, LookupOutOfRange, compute, export, lookup


def v(reg, id_, value, unit, quantity=None):
  """A verified value (test shortcut; the checks themselves are in test_registry)."""
  return reg.add_derived({"type": "value", "id": id_, "value": value, "unit": unit,
                          "quantity": quantity})


def table(reg, id_, columns, units_, rows, method):
  return reg.add_derived({"type": "table", "id": id_, "title": id_, "columns": columns,
                          "units": units_, "rows": rows, "lookup_rule": {"method": method}})


# ------------------------------------------------------------------- gate

def test_calc_refuses_unverified(make_registry):
  reg, _, tracer = make_registry({})
  reg.entries["X"] = {"id": "X", "type": "value", "value": 1, "unit": "m", "status": "pending",
                      "checks": []}
  with pytest.raises(GateError):
    calc(reg, "x * 2", {"x": "X"})
  assert any(e["category"] == "unverified_input" for e in tracer.events)


def test_calc_units_and_store(make_registry):
  reg, _, _ = make_registry({})
  v(reg, "w", 2.4, "kN/m**2")
  v(reg, "L", 6, "m")
  # Handrechnung: Linienlast = 2.4 kN/m² * 6 m = 14.4 kN/m = 14.4/14.5939 = 0.98670 klf
  r = calc(reg, "w * L", {"w": "w", "L": "L"}, result_unit="kN/m", quantity="line_load",
           store_as="q_line")
  assert math.isclose(r["value"], 14.4)
  assert reg.entries["q_line"]["status"] == "verified"
  r2 = calc(reg, "q.to('klf')", {"q": "q_line"})
  assert math.isclose(r2["value"], 14.4 / 14.593903, rel_tol=1e-6)
  with pytest.raises(CalcError):
    calc(reg, "w + L", {"w": "w", "L": "L"})  # Pa + m
  with pytest.raises(CalcError):
    calc(reg, "w * 3 * kN", {"w": "w"})  # no unit literals


# ------------------------------------------------------------- table_calc

def deck(reg):
  # span (ft) -> allowable diaphragm shear (plf); invented numbers for the test
  return table(reg, "DECK", ["span", "q_allow"], {"span": "ft", "q_allow": "plf"},
               [[5, 600], [6, 520], [7, 450], [8, 390]], "next_higher")


def test_next_higher_on_row_and_just_above(make_registry):
  reg, _, _ = make_registry({})
  deck(reg)
  v(reg, "s6", 6, "ft")
  v(reg, "s6p", 6.01, "ft")
  # genau auf der Zeile 6 ft -> Zeile 6 ft (520 plf)
  assert run(lookup(reg, "DECK", "span", "s6", "q_allow"))["value"] == 520
  # knapp darüber -> nächste höhere Zeile 7 ft (450 plf)
  r = run(lookup(reg, "DECK", "span", "s6p", "q_allow"))
  assert r["value"] == 450 and r["rows_used"][0]["span"] == 7


def test_key_in_other_unit(make_registry):
  reg, _, _ = make_registry({})
  deck(reg)
  v(reg, "s", 72, "inch")  # 72 in = 6 ft -> 520 plf
  assert run(lookup(reg, "DECK", "span", "s", "q_allow"))["value"] == 520


def test_linear_interpolation(make_registry):
  reg, _, _ = make_registry({})
  table(reg, "CF", ["ambient", "factor"], {"ambient": "degC", "factor": ""},
        [[30, 1.0], [35, 0.94], [40, 0.88]], "linear_interpolation")
  v(reg, "t", 37.5, "degC")
  # Handrechnung: 0.94 + (0.88-0.94) * (37.5-35)/(40-35) = 0.94 - 0.03 = 0.91
  r = run(lookup(reg, "CF", "ambient", "t", "factor"))
  assert math.isclose(r["value"], 0.91)
  assert len(r["rows_used"]) == 2


def test_out_of_range_never_extrapolates(make_registry):
  reg, _, _ = make_registry({})
  deck(reg)
  table(reg, "CF", ["ambient", "factor"], {"ambient": "degC", "factor": ""},
        [[30, 1.0], [40, 0.88]], "linear_interpolation")
  v(reg, "s9", 9, "ft")
  v(reg, "t45", 45, "degC")
  with pytest.raises(LookupOutOfRange):
    run(lookup(reg, "DECK", "span", "s9", "q_allow"))
  with pytest.raises(LookupOutOfRange):
    run(lookup(reg, "CF", "ambient", "t45", "factor"))


def test_literal_key_only_for_exact(make_registry):
  reg, _, _ = make_registry({})
  deck(reg)
  with pytest.raises(GateError):
    run(lookup(reg, "DECK", "span", 6, "q_allow"))


def test_lookup_rechecks_unverified_cell(make_registry):
  text = {"t.txt": "Table A Span ft Shear plf. Use the next higher span."}
  truth = {f"r{r}c1": {"value": x, "unit": "plf"} for r, x in enumerate([600, 520, 450, 390])}
  truth.update({f"r{r}c0": {"value": x, "unit": "ft"} for r, x in enumerate([5, 6, 7, 8])})
  reg, checker, _ = make_registry(text, truth)
  t = run(reg.register({
      "type": "table", "id": "A", "title": "Table A", "source": {"file": "t.txt"},
      "columns": ["Span", "Shear"], "units": {"Span": "ft", "Shear": "plf"},
      "rows": [[5, 600], [6, 520], [7, 450], [8, 390]],
      "lookup_rule": {"method": "next_higher",
                      "source": {"file": "t.txt", "quote": "Use the next higher span"}}}))
  assert t["status"] == "verified", t["checks"]
  v(reg, "s", 7.5, "ft")
  before = len(checker.requests)
  r = run(lookup(reg, "A", "Span", "s", "Shear"))
  assert r["value"] == 390
  # key and value cells of row 8 ft were not all in the sample -> re-checked
  assert len(checker.requests) >= before
  assert [3, 1] in reg.entries["A"]["verified_cells"]


def test_compute_and_incompatible_sum(make_registry, tmp_path):
  reg, _, _ = make_registry({})
  table(reg, "EST", ["item", "qty", "qty_unit", "unit_price", "price_unit"],
        {"qty": "@qty_unit", "unit_price": "@price_unit"},
        [["pipe", 120, "LF", 45, "USD/LF"], ["valve", 4, "EA", 1250, "USD/EA"]], "exact")
  # Handrechnung: 120 LF * 45 USD/LF = 5400 USD; 4 EA * 1250 USD/EA = 5000 USD; Summe 10400 USD
  r = run(compute(reg, "EST", {"cost": "qty * unit_price"}, {"total": "sum(cost)"}))
  assert r["aggregates"]["EST__computed.total"]["value"] == 10400
  assert reg.entries["EST__computed.total"]["status"] == "verified"
  # Summe über LF und EA ist inkompatibel
  with pytest.raises(IncompatibleAggregation):
    run(compute(reg, "EST", {}, {"bad": "sum(qty)"}, store_as="EST2"))
  # export with units in the header
  written = {}

  async def writer(path, data):
    written[path] = data

  run(export(reg, "EST__computed", "/tmp/x.csv", "csv", writer))
  head = written["/tmp/x.csv"].decode().splitlines()[0]
  assert head.startswith("item,qty,qty_unit,unit_price,price_unit,cost [USD]")
  run(export(reg, "EST__computed", "/tmp/x.xlsx", "xlsx", writer))
  from openpyxl import load_workbook
  p = tmp_path / "x.xlsx"
  p.write_bytes(written["/tmp/x.xlsx"])
  ws = load_workbook(p).active
  cost_col = [c.value for c in ws[1]].index("cost [USD]") + 1
  assert ws.cell(row=1, column=cost_col).comment.text == "= qty * unit_price"


# --------------------------------------------------------------- schedule

def sched(acts, deps, **kw):
  return {"activities": [{"id": a, "duration": d, "unit": "day",
                          "duration_type": kw.get("dtype", "working")} for a, d in acts],
          "dependencies": [dict(zip(("pred", "succ", "type", "lag"), d)) for d in deps],
          **{k: x for k, x in kw.items() if k != "dtype"}}


def test_simple_fs_path():
  # A(3) -> B(2) -> C(4): Ende 9, alles kritisch
  r = cpm(sched([("A", 3), ("B", 2), ("C", 4)], [("A", "B", "FS", 0), ("B", "C", "FS", 0)]))
  assert r["project_duration_days"] == 9
  assert r["critical_path"] == ["A", "B", "C"]


def test_ss_with_lag():
  # A(5); B(4) SS+2 -> B beginnt Tag 2, endet 6; Projektende 6.
  # Rückwärts: LS(B) = 2 -> LS(A) <= 2 - 2 = 0 -> Gesamtpuffer A = 0:
  # der Start von A treibt B, A ist kritisch, obwohl sein Ende (5) einen Tag Luft hat.
  r = cpm(sched([("A", 5), ("B", 4)], [("A", "B", "SS", 2)]))
  rows = {a["id"]: a for a in r["activities"]}
  assert rows["B"]["ES"] == 2 and rows["B"]["EF"] == 6
  assert r["project_duration_days"] == 6
  assert rows["A"]["total_float"] == 0 and rows["A"]["critical"] and rows["B"]["critical"]
  assert r["critical_path"] == ["A", "B"]
  # mit A(8): B (2..6) endet vor A (8) -> B hat 2 Tage Puffer
  r = cpm(sched([("A", 8), ("B", 4)], [("A", "B", "SS", 2)]))
  rows = {a["id"]: a for a in r["activities"]}
  assert rows["B"]["total_float"] == 2 and not rows["B"]["critical"]


def test_two_parallel_paths():
  # S(1) -> A(4) -> E(1), S -> B(2) -> E: Pfad über A = 6, über B = 4 -> B Puffer 2
  r = cpm(sched([("S", 1), ("A", 4), ("B", 2), ("E", 1)],
                [("S", "A", "FS", 0), ("S", "B", "FS", 0), ("A", "E", "FS", 0),
                 ("B", "E", "FS", 0)]))
  rows = {a["id"]: a for a in r["activities"]}
  assert r["critical_path"] == ["S", "A", "E"]
  assert rows["B"]["total_float"] == 2 and rows["B"]["free_float"] == 2
  assert r["project_duration_days"] == 6


def test_cycle_names_activities():
  with pytest.raises(ScheduleCycle) as exc:
    cpm(sched([("A", 1), ("B", 1), ("C", 1)],
              [("A", "B", "FS", 0), ("B", "C", "FS", 0), ("C", "A", "FS", 0)]))
  assert set(exc.value.nodes) == {"A", "B", "C"}
  assert exc.value.category == "schedule_cycle"


def test_weekend_calendar():
  # Start Fr 2027-01-01 (Feiertag) Mo-Fr: A(3 AT) -> Mo 4., Di 5., Mi 6.; B(2 AT) Do 7., Fr 8.
  # Mit Feiertag am 1.1. beginnt A am Montag. Ohne Kalender wäre Ende Tag 5.
  r = cpm(sched([("A", 3), ("B", 2)], [("A", "B", "FS", 0)],
                calendar={"workdays": ["Mon", "Tue", "Wed", "Thu", "Fri"],
                          "holidays": ["2027-01-01"]},
                start_date={"date": "2027-01-01"}))
  rows = {a["id"]: a for a in r["activities"]}
  assert rows["A"]["early_start"] == "2027-01-04"
  assert rows["A"]["early_finish"] == "2027-01-06"
  assert rows["B"]["early_finish"] == "2027-01-08"
  assert r["project_finish"] == "2027-01-08"
  assert datetime.date(2027, 1, 4).weekday() == 0


def test_negative_lag_overlap():
  # A(5) -> B(3) FS-2: B beginnt Tag 3 (Überlappung 2 Tage), Ende 6
  r = cpm(sched([("A", 5), ("B", 3)], [("A", "B", "FS", -2)]))
  rows = {a["id"]: a for a in r["activities"]}
  assert rows["B"]["ES"] == 3 and r["project_duration_days"] == 6


def test_graph_levels_for_planner():
  lv = graph.levels(["a", "b", "c", "d"], [("a", "c"), ("b", "c"), ("c", "d")])
  assert lv == [["a", "b"], ["c"], ["d"]]


# ------------------------------------------------------------ cable_check

def test_cable_check_hand_calc(make_registry):
  reg, _, _ = make_registry({})
  table(reg, "AMP", ["size", "amp75"], {"size": "", "amp75": "A"},
        [["4/0", 230], ["250", 255]], "exact")
  table(reg, "RES", ["size", "r"], {"size": "", "r": "ohm/kft"},
        [["4/0", 0.0608], ["250", 0.0515]], "exact")
  table(reg, "TCF", ["ambient", "f"], {"ambient": "degC", "f": ""},
        [[30, 1.0], [40, 0.88]], "next_higher")
  v(reg, "amb", 35, "degC")
  v(reg, "I1", 200, "A")
  v(reg, "L1", 200, "ft")
  v(reg, "I2", 50, "A")
  v(reg, "L2", 300, "ft")
  v(reg, "U", 480, "V")
  v(reg, "VDmax", 5, "percent")
  spec = {"vd_limit": "VDmax", "circuits": [
      {"id": "F1", "parent": None, "current": "I1", "length": "L1", "voltage": "U", "phases": 3,
       "conductor": "4/0", "ampacity": {"table": "AMP", "key_column": "size", "target_column": "amp75"},
       "factors": [{"table": "TCF", "key_column": "ambient", "key": "amb", "target_column": "f"}],
       "resistance": {"table": "RES", "key_column": "size", "target_column": "r"}},
      {"id": "F2", "parent": "F1", "current": "I2", "length": "L2", "voltage": "U", "phases": 3,
       "conductor": "250", "ampacity": {"table": "AMP", "key_column": "size", "target_column": "amp75"},
       "factors": [], "resistance": {"table": "RES", "key_column": "size", "target_column": "r"}}]}
  r = run(cable_check(reg, spec))
  f1, f2 = r["circuits"]
  # F1: Belastbarkeit 230 A * 0.88 (35 °C -> nächste höhere Zeile 40 °C) = 202.4 A
  #     Ausnutzung 200/202.4 = 0.98814
  #     ΔU = √3 * 200 A * 0.0608 Ω/kft * 0.2 kft = 4.2123 V -> 0.8776 %
  assert math.isclose(f1["ampacity_A"], 202.4)
  assert math.isclose(f1["utilization"], 200 / 202.4)
  assert math.isclose(f1["vd_segment_V"], math.sqrt(3) * 200 * 0.0608 * 0.2, rel_tol=1e-9)
  # F2: ΔU = √3 * 50 * 0.0515 * 0.3 = 1.33802 V -> 0.27875 %; kumuliert 1.15635 %
  vd2 = math.sqrt(3) * 50 * 0.0515 * 0.3 / 480
  assert math.isclose(f2["vd_cumulative"], math.sqrt(3) * 200 * 0.0608 * 0.2 / 480 + vd2,
                      rel_tol=1e-9)
  assert f1["pass"] and f2["pass"] and r["all_pass"]
  # with a 1 % limit F2 fails only on the cumulative drop (F1 alone is 0.878 %)
  v(reg, "VD1", 1, "percent")
  r = run(cable_check(reg, {**spec, "vd_limit": "VD1"}))
  assert r["circuits"][0]["pass_vd"] and not r["circuits"][1]["pass_vd"]


# ------------------------------------------------------------- load_combos

def test_load_combos_hand_calc(make_registry):
  reg, _, _ = make_registry({})
  v(reg, "MD", 100, "kN*m")
  v(reg, "ML", 60, "kN*m")
  v(reg, "MW", -40, "kN*m")
  v(reg, "VD", 50, "kN")
  v(reg, "VL", 30, "kN")
  v(reg, "VW", 25, "kN")
  for n, f in {"f14": 1.4, "f12": 1.2, "f16": 1.6, "f10": 1.0, "f09": 0.9, "f05": 0.5}.items():
    v(reg, n, f, "")
  spec = {"cases": {"D": {"M": "MD", "V": "VD"}, "L": {"M": "ML", "V": "VL"},
                    "W": {"M": "MW", "V": "VW"}},
          "combinations": [
              {"name": "1.4D", "factors": {"D": "f14"}},
              {"name": "1.2D+1.6L", "factors": {"D": "f12", "L": "f16"}},
              {"name": "1.2D+1.0W+0.5L", "factors": {"D": "f12", "W": "f10", "L": "f05"}},
              {"name": "0.9D+1.0W", "factors": {"D": "f09", "W": "f10"}}]}
  r = load_combos(reg, spec)
  # M: 140 / 120+96=216 / 120-40+30=110 / 90-40=50 -> max 216 (1.2D+1.6L), min 50
  # V: 70 / 60+48=108 / 60+25+15=100 / 45+25=70 -> max 108
  assert math.isclose(r["governing"]["M"]["max"]["value"], 216)
  assert r["governing"]["M"]["max"]["combination"] == "1.2D+1.6L"
  assert math.isclose(r["governing"]["M"]["min"]["value"], 50)
  assert math.isclose(r["governing"]["V"]["max"]["value"], 108)


def test_load_combos_missing_effect_is_error(make_registry):
  reg, _, _ = make_registry({})
  v(reg, "MD", 100, "kN*m")
  v(reg, "f", 1.4, "")
  with pytest.raises(CalcError):
    load_combos(reg, {"cases": {"D": {"M": "MD"}, "L": {"V": "MD"}},
                      "combinations": [{"name": "x", "factors": {"D": "f", "L": "f"}}]})
