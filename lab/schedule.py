"""schedule: CPM mit FS/SS/FF/SF, Verzögerungen, Kalender.

Zeit sind ganze Tage als Index ab Projektstart (Tag 0 = Startdatum). Ein
Zeitpunkt t meint den Beginn von Tag t; EF ist exklusiv (Beginn des Tages
nach dem letzten Arbeitstag). Vorgänge mit duration_type "working" zählen nur
Arbeitstage des Kalenders, "calendar" alle Tage. Ohne Kalender ist jeder Tag
ein Arbeitstag.

Eingabe ist ein verified-Eintrag vom Typ schedule_input (Gate).
"""

import datetime
import math

from lab import graph, units


class ScheduleError(ValueError):
  category = "calc_error"


class ScheduleCycle(ScheduleError):
  category = "schedule_cycle"

  def __init__(self, nodes):
    self.nodes = nodes
    super().__init__("dependency cycle: " + " -> ".join(nodes + nodes[:1]))


DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _date(s):
  return datetime.date.fromisoformat(str(s)[:10])


class Calendar:
  def __init__(self, spec, start):
    self.start = start  # date of day 0 or None
    self.workdays = None
    self.holidays = set()
    if spec:
      wd = spec.get("workdays", ["Mon", "Tue", "Wed", "Thu", "Fri"])
      self.workdays = {d if isinstance(d, int) else DAYS[str(d).lower()[:3]] for d in wd}
      self.holidays = {_date(h) for h in spec.get("holidays", [])}
      if start is None:
        raise ScheduleError("a calendar needs start_date or end_date to place weekdays")

  def date(self, t):
    return None if self.start is None else self.start + datetime.timedelta(days=t)

  def is_work(self, t):
    if self.workdays is None:
      return True
    d = self.date(t)
    return d.weekday() in self.workdays and d not in self.holidays

  def per_week(self):
    return len(self.workdays) if self.workdays is not None else None

  def snap(self, t, working):
    if not working:
      return t
    n = 0
    while not self.is_work(t):
      t += 1
      n += 1
      if n > 3660:
        raise ScheduleError("calendar has no working days")
    return t

  def shift(self, t, n, working):
    """t moved by n days (working days if `working`); n may be negative."""
    if not working or self.workdays is None:
      return t + n
    if n != int(n):
      raise ScheduleError("working-day durations and lags must be whole days with a calendar")
    n = int(n)
    if n >= 0:
      count = 0
      while count < n:
        if self.is_work(t):
          count += 1
        t += 1
      return t
    count = 0
    while count < -n:
      t -= 1
      if self.is_work(t):
        count += 1
    return t

  def count(self, a, b, working):
    """Days from a to b (working days if `working`); negative if b < a."""
    if not working or self.workdays is None:
      return b - a
    sign = 1 if b >= a else -1
    lo, hi = min(a, b), max(a, b)
    return sign * sum(1 for t in range(int(lo), int(hi)) if self.is_work(t))


def _days(value, unit, working, cal):
  unit = unit or "day"
  q = units.quantity(float(value), unit)
  if q.dimensionality != units.parse_unit("s").dimensionality:
    raise ScheduleError(f"{value} {unit} is not a duration")
  if working:
    u = units.parse_unit(unit)
    if units.same_unit(u, "week"):
      if cal.per_week() is None:
        raise ScheduleError("a duration in working weeks needs a calendar with workdays")
      return float(value) * cal.per_week()
    if not units.same_unit(u, "day"):
      raise ScheduleError(f"working durations must be in days or weeks, not {unit!r}")
    return float(value)
  return q.to("day").magnitude


def compute(entry, start_date=None, end_date=None):
  acts = {a["id"]: a for a in entry["activities"]}
  deps = entry.get("dependencies", [])
  order_ids = list(acts)
  try:
    order = graph.topo_order(order_ids, [(d["pred"], d["succ"]) for d in deps])
  except graph.CycleError as exc:
    raise ScheduleCycle(exc.nodes) from exc
  sd = start_date or (entry.get("start_date") or {}).get("date")
  ed = end_date or (entry.get("end_date") or {}).get("date")
  if sd is None and ed is not None:
    return _from_end(entry, _date(ed))
  start = _date(sd) if sd else None
  cal = Calendar(entry.get("calendar"), start)
  working = {i: a.get("duration_type", "working") == "working" for i, a in acts.items()}
  dur = {i: _days(a["duration"], a.get("unit"), working[i], cal) for i, a in acts.items()}
  for i, d in dur.items():
    if d < 0:
      raise ScheduleError(f"activity {i}: negative duration")
  lag = {}
  for d in deps:
    lw = d.get("lag_type", "working" if entry.get("calendar") else "calendar") == "working"
    lag[(d["pred"], d["succ"])] = (_days(d.get("lag", 0) or 0, d.get("lag_unit"), lw, cal), lw)
  preds = {i: [] for i in acts}
  succs = {i: [] for i in acts}
  for d in deps:
    preds[d["succ"]].append(d)
    succs[d["pred"]].append(d)
  ES, EF = {}, {}
  for i in order:
    w = working[i]
    cands = [0]
    for d in preds[i]:
      p, typ = d["pred"], d.get("type", "FS")
      lg, lw = lag[(p, i)]
      if typ == "FS":
        cands.append(cal.shift(EF[p], lg, lw))
      elif typ == "SS":
        cands.append(cal.shift(ES[p], lg, lw))
      elif typ == "FF":
        cands.append(cal.shift(cal.shift(EF[p], lg, lw), -dur[i], w))
      elif typ == "SF":
        cands.append(cal.shift(cal.shift(ES[p], lg, lw), -dur[i], w))
    ES[i] = cal.snap(max(cands), w)
    EF[i] = cal.shift(ES[i], dur[i], w)
  end = max(EF.values()) if EF else 0
  LS, LF = {}, {}
  for i in reversed(order):
    w = working[i]
    cands = [end]
    for d in succs[i]:
      s, typ = d["succ"], d.get("type", "FS")
      lg, lw = lag[(i, s)]
      if typ == "FS":
        cands.append(cal.shift(LS[s], -lg, lw))
      elif typ == "SS":
        cands.append(cal.shift(cal.shift(LS[s], -lg, lw), dur[i], w))
      elif typ == "FF":
        cands.append(cal.shift(LF[s], -lg, lw))
      elif typ == "SF":
        cands.append(cal.shift(cal.shift(LF[s], -lg, lw), dur[i], w))
    LF[i] = min(cands)
    LS[i] = cal.shift(LF[i], -dur[i], w)
  rows = []
  tf, ff = {}, {}
  for i in order:
    w = working[i]
    tf[i] = cal.count(ES[i], LS[i], w)
    slacks = []
    for d in succs[i]:
      s, typ = d["succ"], d.get("type", "FS")
      lg, lw = lag[(i, s)]
      if typ == "FS":
        slacks.append(cal.count(cal.shift(EF[i], lg, lw), ES[s], w))
      elif typ == "SS":
        slacks.append(cal.count(cal.shift(ES[i], lg, lw), ES[s], w))
      elif typ == "FF":
        slacks.append(cal.count(cal.shift(EF[i], lg, lw), EF[s], w))
      elif typ == "SF":
        slacks.append(cal.count(cal.shift(ES[i], lg, lw), EF[s], w))
    ff[i] = min(slacks) if slacks else cal.count(EF[i], end, w)
  critical = [i for i in order if tf[i] <= 1e-9]
  # one critical path: walk back from a critical activity ending the project
  path = []
  cur = next((i for i in reversed(order) if i in critical and math.isclose(EF[i], end)), None)
  while cur is not None:
    path.append(cur)
    nxt = None
    for d in preds[cur]:
      p, typ = d["pred"], d.get("type", "FS")
      if p not in critical:
        continue
      lg, lw = lag[(p, cur)]
      driving = {"FS": cal.shift(EF[p], lg, lw) >= ES[cur] - 1e-9 and
                 cal.snap(cal.shift(EF[p], lg, lw), working[cur]) == ES[cur],
                 "SS": cal.snap(cal.shift(ES[p], lg, lw), working[cur]) == ES[cur],
                 "FF": cal.shift(EF[p], lg, lw) == EF[cur],
                 "SF": cal.shift(ES[p], lg, lw) == EF[cur]}[typ]
      if driving:
        nxt = p
        break
    cur = nxt
  path.reverse()

  def last_day(t, w):
    d = t - 1
    while w and not cal.is_work(d) and d > -3660:
      d -= 1
    return d

  for i in order:
    w = working[i]
    row = {"id": i, "name": acts[i].get("name", i), "duration": dur[i],
           "duration_type": "working" if w else "calendar",
           "ES": ES[i], "EF": EF[i], "LS": LS[i], "LF": LF[i],
           "total_float": tf[i], "free_float": ff[i], "critical": i in critical}
    if start:
      row.update(
          early_start=cal.date(ES[i]).isoformat(),
          early_finish=cal.date(last_day(EF[i], w) if dur[i] else ES[i]).isoformat(),
          late_start=cal.date(LS[i]).isoformat(),
          late_finish=cal.date(last_day(LF[i], w) if dur[i] else LS[i]).isoformat())
    rows.append(row)
  out = {"activities": rows, "critical_activities": critical, "critical_path": path,
         "project_duration_days": end, "time_convention":
         "day indices from project start; EF/LF exclusive (start of the next day)"}
  if start:
    out["project_start"] = start.isoformat()
    finish_day = max((last_day(EF[i], working[i]) if dur[i] else ES[i]) for i in order)
    out["project_finish"] = cal.date(finish_day).isoformat()
  return out


def _from_end(entry, end):
  """Latest start date whose finish is on or before `end` (binary search)."""
  total = sum(float(a["duration"]) for a in entry["activities"]) * 3 + 400
  lo, hi = end - datetime.timedelta(days=int(total)), end
  best = None
  while lo <= hi:
    mid = lo + (hi - lo) // 2
    res = compute(entry, start_date=mid.isoformat())
    if _date(res["project_finish"]) <= end:
      best, lo = res, mid + datetime.timedelta(days=1)
    else:
      hi = mid - datetime.timedelta(days=1)
  if best is None:
    raise ScheduleError("no start date finishes by the end date")
  best["end_date_constraint"] = end.isoformat()
  return best


def schedule(registry, schedule_id, start_date=None, end_date=None):
  entry = registry.require([schedule_id], "schedule_input")[0]
  res = compute(entry, start_date, end_date)
  res["schedule_input"] = schedule_id
  return res


def as_table(result, table_id):
  cols = ["id", "name", "duration", "duration_type", "ES", "EF", "LS", "LF",
          "total_float", "free_float", "critical"]
  if "project_start" in result:
    cols += ["early_start", "early_finish", "late_start", "late_finish"]
  return {"id": table_id, "type": "table", "title": f"Schedule {result.get('schedule_input', '')}",
          "columns": cols, "units": {"duration": "day", "total_float": "day", "free_float": "day"},
          "rows": [[r.get(c) for c in cols] for r in result["activities"]]}


def gantt_png(result):
  import io

  import matplotlib
  matplotlib.use("Agg")
  import matplotlib.pyplot as plt
  acts = result["activities"]
  fig, ax = plt.subplots(figsize=(10, 0.4 * len(acts) + 1))
  for n, a in enumerate(reversed(acts)):
    ax.barh(n, a["EF"] - a["ES"], left=a["ES"], color="#c0392b" if a["critical"] else "#2c7fb8")
  ax.set_yticks(range(len(acts)), [a["name"] for a in reversed(acts)])
  ax.set_xlabel("day")
  fig.tight_layout()
  buf = io.BytesIO()
  fig.savefig(buf, format="png", dpi=120)
  plt.close(fig)
  return buf.getvalue()
