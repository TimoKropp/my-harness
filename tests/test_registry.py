"""Register: conversions, checks, conflicts, gate."""

import math

import pytest

from conftest import run
from lab import units
from lab.registry import GateError

SPEC = "spec.txt"
TEXT = {
    SPEC: (
        "Table 4.1 Design data. The basic wind speed V = 105 mph (ASCE 7-22, "
        "Section 26.5). Roof live load 20 psf. Service voltage 480 V. "
        "Design ambient 40 °C."
    ),
}


def value(id_, quantity, val, unit, quote, **kw):
  return {"type": "value", "id": id_, "quantity": quantity, "value": val,
          "unit": unit, "source": {"file": SPEC, "page": 1, "quote": quote}, **kw}


# ------------------------------------------------------------ conversions
# Handrechnungen:
#   1 psf = 4.448222 N / 0.09290304 m² = 47.880259 Pa; 1 kN/m² = 1000 Pa
#   -> 2.4 kN/m² = 2400 / 47.880259 = 50.1250 psf
#   1 kcmil = 1000 cmil = 1000 * pi/4 * (0.0254 mm)² ... = 0.506707 mm²
#   -> 250 kcmil = 126.677 mm²
#   °C -> °F absolut: 40 °C = 40*9/5+32 = 104 °F
#   Differenz: 10 K (= 10 delta_degC) = 18 delta_degF


def test_kn_per_m2_to_psf():
  q = units.quantity(2.4, "kN/m**2").to("psf")
  assert math.isclose(q.magnitude, 2400 / 47.88025898, rel_tol=1e-6)
  back = units.quantity(q.magnitude, "psf").to("kN/m**2")
  assert math.isclose(back.magnitude, 2.4, rel_tol=1e-12)


def test_mm2_kcmil():
  assert math.isclose(units.quantity(250, "kcmil").to("mm**2").magnitude, 126.677, rel_tol=1e-5)
  assert math.isclose(units.quantity(126.677, "mm**2").to("kcmil").magnitude, 250, rel_tol=1e-5)


def test_temperature_absolute_and_difference():
  assert math.isclose(units.quantity(40, "degC").to("degF").magnitude, 104.0)
  assert math.isclose(units.quantity(10, "delta_degC").to("delta_degF").magnitude, 18.0)
  # a difference is not an absolute temperature: 10 delta_degC != 50 degF
  assert units.dimension_problem("temperature_difference", "degC") is not None
  assert units.dimension_problem("temperature_difference", "delta_degF") is None
  assert units.dimension_problem("temperature", "degF") is None


# ----------------------------------------------------------------- checks

def test_value_verified(make_registry):
  reg, checker, _ = make_registry(TEXT, {"V": {"value": 105, "unit": "mph", "quote": "V = 105 mph"}})
  e = run(reg.register(value("V", "wind_speed", 105, "mph", "basic wind speed V = 105 mph",
                             description="basic wind speed")))
  assert e["status"] == "verified", e["checks"]
  names = [c["name"] for c in e["checks"]]
  for n in ("source_check", "dimension_check", "roundtrip_check", "range_check", "independent_check"):
    assert n in names
  # the checker got quantity and source, never the value
  assert "105" not in str(checker.requests[0])
  assert reg.require(["V"])[0]["id"] == "V"


def test_wrong_dimension_rejected(make_registry):
  reg, checker, _ = make_registry(TEXT)
  e = run(reg.register(value("LL", "force", 20, "psf", "Roof live load 20 psf")))
  assert e["status"] == "rejected"
  dim = next(c for c in e["checks"] if c["name"] == "dimension_check")
  assert dim["result"] == "fail"
  assert checker.requests == []  # no model call for a rejected entry
  with pytest.raises(GateError):
    reg.require(["LL"])


def test_missing_source_rejected(make_registry):
  reg, _, tracer = make_registry(TEXT)
  e = run(reg.register({"type": "value", "id": "U", "quantity": "voltage", "value": 480, "unit": "V"}))
  assert e["status"] == "rejected"
  src = next(c for c in e["checks"] if c["name"] == "source_check")
  assert src["result"] == "fail" and "missing source" in src["reason"]
  assert any(ev["category"] == "source_not_found" for ev in tracer.events)


def test_value_not_in_quote_rejected(make_registry):
  reg, _, _ = make_registry(TEXT)
  e = run(reg.register(value("U", "voltage", 400, "V", "Service voltage 480 V")))
  assert e["status"] == "rejected"


def test_independent_mismatch_conflict(make_registry):
  reg, _, tracer = make_registry(TEXT, {"U": {"value": 4.8, "unit": "kV", "quote": "480 V"}})
  # 4.8 kV is a different unit -> conflict
  e = run(reg.register(value("U", "voltage", 480, "V", "Service voltage 480 V")))
  assert e["status"] == "conflict"
  assert any(ev["event"] == "conflict" for ev in tracer.events)


def test_independent_deviation_over_half_percent(make_registry):
  reg, _, _ = make_registry(TEXT, {"U": {"value": 483, "unit": "V", "quote": "483 V"}})
  e = run(reg.register(value("U", "voltage", 480, "V", "Service voltage 480 V")))
  assert e["status"] == "conflict"  # 0.625 % > 0.5 %


def test_range_is_warning_only(make_registry):
  text = {SPEC: "Ambient design factor 250 per table."}
  reg, _, _ = make_registry(text, {"F": {"value": 250, "unit": ""}})
  e = run(reg.register(value("F", "factor", 250, "", "design factor 250")))
  rc = next(c for c in e["checks"] if c["name"] == "range_check")
  assert rc["result"] == "warn"
  assert e["status"] == "verified"


def test_norm_edition_conflict(make_registry):
  text = {SPEC: "Per ASCE 7-16 Section 26.6, Kd = 0.85. Per ASCE 7-22 Section 26.6, Kd = 0.85 for MWFRS."}
  truth = {"Kd1": {"value": 0.85, "unit": "", "name": "ASCE 7", "edition": "2016"},
           "Kd2": {"value": 0.85, "unit": "", "name": "ASCE 7", "edition": "2022"}}
  reg, _, tracer = make_registry(text, truth)
  a = run(reg.register(value("Kd1", "factor", 0.85, "", "ASCE 7-16 Section 26.6, Kd = 0.85",
                             norm={"name": "ASCE 7", "edition": "2016", "section": "26.6"})))
  assert a["status"] == "verified"
  b = run(reg.register(value("Kd2", "factor", 0.85, "", "ASCE 7-22 Section 26.6, Kd = 0.85",
                             norm={"name": "ASCE 7", "edition": "2022", "section": "26.6"})))
  assert b["status"] == "conflict"
  assert reg.entries["Kd1"]["status"] == "conflict"
  assert any(ev["category"] == "norm_edition_conflict" for ev in tracer.events)


def test_checker_not_found_stays_pending(make_registry):
  reg, _, _ = make_registry(TEXT, {})
  e = run(reg.register(value("U", "voltage", 480, "V", "Service voltage 480 V")))
  assert e["status"] == "pending"
  with pytest.raises(GateError):
    reg.require(["U"])


# ------------------------------------------------------------------ tables

AMP_TEXT = {
    "nec.txt": (
        "Table 310.16 Ampacities of Insulated Conductors. Size AWG/kcmil, 75°C Copper (A). "
        "Use the next higher conductor size listed in Table 310.16."
    )
}


def amp_table(rule=True):
  t = {"type": "table", "id": "T310", "title": "Table 310.16",
       "source": {"file": "nec.txt", "page": 1},
       "columns": ["Size", "75°C Copper"], "units": {"Size": "", "75°C Copper": "A"},
       "column_quantities": {"75°C Copper": "current"},
       "rows": [["1/0", 150], ["2/0", 175], ["3/0", 200], ["4/0", 230]]}
  if rule:
    t["lookup_rule"] = {"method": "exact",
                        "source": {"file": "nec.txt", "quote": "Table 310.16 Ampacities"}}
  return t


def amp_truth():
  # sample of 3..5 numeric cells: answer every cell correctly
  return {f"r{r}c1": {"value": v, "unit": "A"} for r, v in enumerate([150, 175, 200, 230])}


def test_table_without_rule_rejected(make_registry):
  reg, _, tracer = make_registry(AMP_TEXT, amp_truth())
  t = run(reg.register(amp_table(rule=False)))
  assert t["status"] == "rejected"
  assert any(ev["category"] == "lookup_rule_missing" for ev in tracer.events)


def test_table_verified_with_sample(make_registry):
  reg, checker, _ = make_registry(AMP_TEXT, amp_truth())
  t = run(reg.register(amp_table()))
  assert t["status"] == "verified", t["checks"]
  assert 3 <= len(t["verified_cells"]) <= 5
  sent = str(checker.requests[0])
  assert "150" not in sent and "230" not in sent  # values not sent


def test_unverified_cell_rechecked_before_release(make_registry):
  t = amp_table()
  t["rows"] += [["250", 255], ["300", 285], ["350", 310]]
  truth = {f"r{r}c1": {"value": v, "unit": "A"}
           for r, v in enumerate([150, 175, 200, 230, 255, 285, 310])}
  reg, checker, _ = make_registry(AMP_TEXT, truth)
  e = run(reg.register(t))
  assert e["status"] == "verified"
  unchecked = next([r, 1] for r in range(7) if [r, 1] not in e["verified_cells"])
  n = len(checker.requests)
  run(reg.ensure_cells("T310", [unchecked]))
  assert len(checker.requests) == n + 1
  assert unchecked in reg.entries["T310"]["verified_cells"]
  # a wrong source answer for another unchecked cell -> conflict, refused
  other = next([r, 1] for r in range(7) if [r, 1] not in reg.entries["T310"]["verified_cells"])
  checker.truth[f"r{other[0]}c1"] = {"value": 999, "unit": "A"}
  with pytest.raises(GateError):
    run(reg.ensure_cells("T310", [other]))
  assert reg.entries["T310"]["status"] == "conflict"


# ---------------------------------------------------------------- schedule

SCHED_TEXT = {"plan.txt": "Erect shoring: 3 working days. Strip forms: 2 days after cure. "
                          "Pour slab 1 day. Shoring before pour. Mon-Fri working week."}


def sched():
  s = {"type": "schedule_input", "id": "S1",
       "activities": [
           {"id": "A", "name": "Erect shoring", "duration": 3, "unit": "day",
            "source": {"file": "plan.txt", "quote": "Erect shoring: 3 working days"}},
           {"id": "B", "name": "Pour slab", "duration": 1, "unit": "day",
            "source": {"file": "plan.txt", "quote": "Pour slab 1 day"}},
           {"id": "C", "name": "Strip forms", "duration": 2, "unit": "day",
            "source": {"file": "plan.txt", "quote": "Strip forms: 2 days"}}],
       "dependencies": [
           {"pred": "A", "succ": "B", "type": "FS",
            "source": {"file": "plan.txt", "quote": "Shoring before pour"}},
           {"pred": "B", "succ": "C", "type": "FS",
            "source": {"file": "plan.txt", "quote": "Strip forms: 2 days after cure"}}]}
  return s


def test_schedule_input_verified(make_registry):
  truth = {"A": {"value": 3, "unit": "day"}, "B": {"value": 1, "unit": "day"},
           "C": {"value": 2, "unit": "day"}}
  reg, _, _ = make_registry(SCHED_TEXT, truth)
  s = run(reg.register(sched()))
  assert s["status"] == "verified", s["checks"]


def test_schedule_input_bad_unit_rejected(make_registry):
  s = sched()
  s["activities"][0]["unit"] = "m"
  reg, _, _ = make_registry(SCHED_TEXT, {})
  assert run(reg.register(s))["status"] == "rejected"
