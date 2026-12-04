"""Einheiten- und Normen-Register mit Gate.

Drei Eintragstypen (value, table, schedule_input) mit Prüfungen. Nur Einträge
mit Status `verified` passieren das Gate (`require`), alles andere wird mit
Begründung abgelehnt.

Das Register kennt weder Modell noch Task-Container direkt: es bekommt
  - reader: `async text(file, page) -> str | None` (PDFs als extrahierter Text)
  - checker: `async (request: dict) -> dict` (die Rolle UNIT_CHECKER)
  - tracer: lab.trace.Tracer
"""

import asyncio
import json
import math
import pathlib
import random
import re
import unicodedata
import zlib

from lab import units
from lab.trace import CHECK_CATEGORY, NULL, excerpt

STATUSES = ("pending", "verified", "conflict", "rejected")
LOOKUP_RULES = ("exact", "next_higher", "next_lower", "linear_interpolation")
INDEPENDENT_TOL = 0.005  # 0.5 %
ROUNDTRIP_TOL = 1e-9
SAMPLE_MIN, SAMPLE_MAX = 3, 5
DEP_TYPES = ("FS", "SS", "FF", "SF")
CELL_BATCH = 40  # cells per UNIT_CHECKER call


class GateError(Exception):
  """An input did not pass the gate; the message says why."""

  def __init__(self, message, ids=()):
    super().__init__(message)
    self.ids = list(ids)


class EntryError(ValueError):
  """A register entry is malformed."""


# ---------------------------------------------------------------- text helpers

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"',
           ord("”"): '"', ord("­"): None}


def norm_text(text):
  text = unicodedata.normalize("NFKC", str(text)).translate(_DASHES).translate(_QUOTES)
  return " ".join(text.lower().split())


_NUM = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:[, ' ]\d{3})+|\d+)?(?:[.,]\d+)?(?:[eE][-+]?\d+)?")


def numbers_in(text):
  """All numbers in `text`, reading 1,200 as 1200 and 1,5 also as 1.5."""
  out = []
  for m in _NUM.finditer(unicodedata.normalize("NFKC", text)):
    s = m.group(0)
    if not any(ch.isdigit() for ch in s):
      continue
    cands = {s.replace(",", "").replace(" ", "").replace("'", "").replace(" ", "")}
    if re.fullmatch(r"[-+]?\d+,\d+", s):
      cands.add(s.replace(",", "."))
    for c in cands:
      try:
        out.append(float(c))
      except ValueError:
        pass
  return out


def number_in(value, text):
  try:
    v = float(value)
  except (TypeError, ValueError):
    return False
  return any(math.isclose(n, v, rel_tol=1e-9, abs_tol=1e-12) for n in numbers_in(text))


def unit_in(unit, text):
  """True if `unit` (or a spelling pint reads as the same unit) is in `text`."""
  if unit in (None, "", "1", "-", "dimensionless"):
    return True
  t = norm_text(text)
  if norm_text(unit) in t:
    return True
  if unit in ("percent", "%") and "%" in t:
    return True
  plain = unicodedata.normalize("NFKC", text).replace("%", " percent ")
  tokens = re.findall(r"[A-Za-z°Ω][A-Za-z0-9°Ω/*.^·\-]*", plain)
  cands = set(tokens)
  cands.update(f"{a} {b}" for a, b in zip(tokens, tokens[1:]))
  for c in cands:
    c = c.strip(".").replace("·", "*").replace("^", "**").replace("°", "deg")
    try:
      if units.same_unit(c, unit):
        return True
    except Exception:
      continue
  return False


def _check(name, result, reason=""):
  return {"name": name, "result": result, "reason": reason}


# -------------------------------------------------------------------- registry

class Registry:
  """Register of inputs for one task, stored as JSON."""

  def __init__(self, path=None, reader=None, checker=None, tracer=None):
    self.path = pathlib.Path(path) if path else None
    self.reader = reader
    self.checker = checker
    self.tracer = tracer or NULL
    self.entries = {}
    self._text_cache = {}
    self._lock = asyncio.Lock()
    if self.path and self.path.is_file():
      self.entries = json.loads(self.path.read_text())

  # ------------------------------------------------------------ persistence
  def save(self):
    if self.path:
      self.path.parent.mkdir(parents=True, exist_ok=True)
      tmp = self.path.with_suffix(".tmp")
      tmp.write_text(json.dumps(self.entries, indent=1, default=str))
      tmp.replace(self.path)

  def get(self, entry_id):
    if entry_id not in self.entries:
      raise GateError(f"{entry_id!r} is not in the register", [entry_id])
    return self.entries[entry_id]

  def summary(self):
    rows = []
    for e in self.entries.values():
      row = {"id": e["id"], "type": e["type"], "status": e["status"]}
      if e["type"] == "value":
        row.update(quantity=e.get("quantity"), value=e.get("value"), unit=e.get("unit"))
      if e.get("derived"):
        row["derived"] = True
      rows.append(row)
    return rows

  # ------------------------------------------------------------------- gate
  def require(self, ids, kind=None):
    """Returns the entries if all are verified, else raises GateError."""
    bad, out = [], []
    for i in ids:
      e = self.entries.get(i)
      if e is None:
        bad.append(f"{i}: not registered")
      elif kind and e["type"] != kind:
        bad.append(f"{i}: is a {e['type']}, not a {kind}")
      elif e["status"] != "verified":
        reasons = "; ".join(
            f"{c['name']}: {c['reason']}" for c in e.get("checks", [])
            if c["result"] == "fail") or "checks not passed"
        bad.append(f"{i}: status {e['status']} ({reasons})")
      else:
        out.append(e)
    if bad:
      msg = "refused, unverified input: " + " | ".join(bad)
      self.tracer.emit("gate_reject", "unverified_input", ids=list(ids), reason=msg[:1000])
      raise GateError(msg, ids)
    return out

  # ------------------------------------------------------------------ reads
  async def _text(self, source):
    key = (source.get("file"), source.get("page"))
    if key not in self._text_cache:
      text = None
      if self.reader and key[0]:
        try:
          text = await self.reader.text(key[0], key[1])
        except Exception as exc:  # unreadable file counts as not found
          text = None
          self.tracer.emit("error", None, what="read source", file=key[0], error=str(exc)[:300])
      self._text_cache[key] = text
    return self._text_cache[key]

  async def _quote_found(self, source):
    """(ok, reason, text) for a {file, page, quote} source."""
    if not isinstance(source, dict) or not source.get("file") or not source.get("quote"):
      return False, "missing source (file and quote are required)", None
    text = await self._text(source)
    if text is None:
      return False, f"cannot read {source.get('file')}", None
    if norm_text(source["quote"]) not in norm_text(text):
      where = f"{source['file']}" + (f" p.{source['page']}" if source.get("page") else "")
      return False, f"quote not found in {where}", text
    return True, "", text

  # ---------------------------------------------------------------- logging
  def _log(self, entry, check):
    entry.setdefault("checks", []).append(check)
    cat = CHECK_CATEGORY.get(check["name"])
    detail = dict(id=entry["id"], check=check["name"], reason=check["reason"][:500])
    if check["result"] == "fail":
      self.tracer.emit("check_fail", cat, **detail)
    elif check["result"] == "warn":
      self.tracer.emit("check_warn", cat, **detail)
    else:
      self.tracer.emit("check_pass", None, **detail)

  def _set_status(self, entry, status, reason=""):
    entry["status"] = status
    if status == "conflict":
      check = reason.split(":")[0]
      self.tracer.emit("conflict", CHECK_CATEGORY.get(check, "independent_mismatch"),
                       id=entry["id"], reason=reason[:500])

  # --------------------------------------------------------------- register
  async def register(self, entry):
    """Adds or replaces an entry and runs its checks. Returns the entry."""
    if not isinstance(entry, dict):
      raise EntryError("an entry must be a JSON object")
    kind = entry.get("type")
    if kind not in ("value", "table", "schedule_input"):
      raise EntryError("type must be value, table or schedule_input")
    if not entry.get("id") or not isinstance(entry["id"], str):
      raise EntryError("id (string) is required")
    entry = json.loads(json.dumps(entry))  # own copy
    entry["checks"], entry["status"] = [], "pending"
    entry.pop("derived", None)  # only tools create derived entries
    async with self._lock:
      self.entries[entry["id"]] = entry
    self.tracer.emit("tool_call", None, tool="register_input", id=entry["id"], type=kind)
    if kind == "value":
      await self._check_value(entry)
    elif kind == "table":
      await self._check_table(entry)
    else:
      await self._check_schedule(entry)
    async with self._lock:
      self.save()
    return entry

  async def recheck(self, entry_id):
    e = self.get(entry_id)
    if e.get("derived"):
      return e
    clean = {k: v for k, v in e.items() if k not in ("checks", "status", "si_value", "verified_cells")}
    return await self.register(clean)

  def add_derived(self, entry):
    """Stores a tool result computed only from verified entries."""
    entry = {**entry, "status": "verified", "checks": [_check("derived", "pass", "computed from verified inputs")]}
    if entry["type"] == "value":
      entry["si_value"] = units.to_si(entry["value"], entry.get("unit"))
    if entry["type"] == "table":
      entry["verified_cells"] = "all"
    self.entries[entry["id"]] = entry
    self.save()
    return entry

  # ------------------------------------------------------------ value checks
  async def _check_value(self, e):
    for k in ("quantity", "value", "unit"):
      if k not in e:
        e[k] = e.get(k)
    # 1 source_check
    ok, reason, _ = await self._quote_found(e.get("source"))
    if ok:
      q = e["source"]["quote"]
      if not number_in(e["value"], q):
        ok, reason = False, f"value {e['value']} does not occur in the quote"
      elif not unit_in(e["unit"], q):
        ok, reason = False, f"unit {e['unit']!r} does not occur in the quote"
    self._log(e, _check("source_check", "pass" if ok else "fail",
                        reason or f"found: {excerpt(e['source'].get('quote'))}"))
    src_ok = ok
    # 2 dimension_check
    problem = units.dimension_problem(e.get("quantity"), e.get("unit"))
    self._log(e, _check("dimension_check", "fail" if problem else "pass", problem or ""))
    dim_ok = problem is None
    # 4 roundtrip_check (before range: range needs the SI value)
    rt_ok = False
    try:
      v = float(e["value"])
      si = units.to_si(v, e["unit"])
      back = units.from_si(si, e["unit"])
      err = abs(back - v) / abs(v) if v else abs(back)
      rt_ok = err < ROUNDTRIP_TOL
      e["si_value"] = si
      e["si_unit"] = str(units.quantity(1, e["unit"]).to_base_units().units)
      self._log(e, _check("roundtrip_check", "pass" if rt_ok else "fail",
                          f"relative error {err:.2e}"))
    except Exception as exc:
      self._log(e, _check("roundtrip_check", "fail", f"conversion failed: {exc}"))
    # 3 range_check (warning only)
    rng = units.RANGES.get(e.get("quantity"))
    if rng and "si_value" in e:
      inside = rng["min_si"] <= abs(e["si_value"]) <= rng["max_si"] if e.get("quantity") != "temperature" \
          else rng["min_si"] <= e["si_value"] <= rng["max_si"]
      self._log(e, _check("range_check", "pass" if inside else "warn",
                          "" if inside else f"{e['si_value']:.6g} {e.get('si_unit')} outside typical "
                          f"{rng['min_si']}..{rng['max_si']}"))
    # 6 norm_consistency
    norm_ok = self._check_norm(e)
    if not (src_ok and dim_ok and rt_ok):
      self._log(e, _check("independent_check", "skipped", "earlier checks failed"))
      self._set_status(e, "rejected")
      return
    if norm_ok is False:
      self._log(e, _check("independent_check", "skipped", "norm edition conflict open"))
      return
    # 5 independent_check
    await self._independent_value(e)

  def _check_norm(self, e):
    norm = e.get("norm")
    if not norm:
      return True
    if not norm.get("name") or not norm.get("edition"):
      self._log(e, _check("norm_consistency", "fail", "norm name and edition are required"))
      self._set_status(e, "rejected")
      return False
    name, ed = norm_text(norm["name"]), norm_text(norm["edition"])
    clash = [o for o in self.entries.values()
             if o is not e and o.get("norm") and norm_text(o["norm"].get("name", "")) == name
             and o["norm"].get("edition") and norm_text(o["norm"]["edition"]) != ed]
    if not clash:
      self._log(e, _check("norm_consistency", "pass", ""))
      return True
    for o in [e, *clash]:
      others = [x["id"] for x in [e, *clash] if x is not o]
      self._log(o, _check("norm_consistency", "fail",
                          f"{norm['name']}: edition {o['norm']['edition']!r} vs "
                          f"{', '.join(others)}"))
      self._set_status(o, "conflict", "norm_consistency: editions differ")
    self.save()
    return False

  async def _ask(self, request):
    if self.checker is None:
      return None, "no UNIT_CHECKER available"
    try:
      reply = await self.checker(request)
    except Exception as exc:
      return None, f"UNIT_CHECKER failed: {exc}"
    items = reply.get("items") if isinstance(reply, dict) else reply
    if not isinstance(items, list):
      return None, "UNIT_CHECKER reply has no item list"
    return items, ""

  def _compare(self, ours_value, ours_unit, item):
    """(result, reason) of an independent extraction against ours."""
    if not isinstance(item, dict) or item.get("found") is False or "value" not in item:
      reason = item.get("reason", "not found") if isinstance(item, dict) else "no answer"
      return "not_found", f"UNIT_CHECKER: {reason}"
    if not units.same_unit(item.get("unit"), ours_unit):
      return "mismatch", f"unit {item.get('unit')!r} vs registered {ours_unit!r}"
    try:
      theirs = units.to_si(float(item["value"]), item.get("unit"))
      ours = units.to_si(float(ours_value), ours_unit)
    except Exception as exc:
      return "mismatch", f"value not comparable: {exc}"
    dev = abs(theirs - ours) / abs(ours) if ours else abs(theirs)
    if dev > INDEPENDENT_TOL:
      return "mismatch", f"independent value {item['value']} {item.get('unit')} deviates {dev:.2%}"
    return "match", f"independent value agrees ({dev:.3%})"

  async def _independent_value(self, e):
    src = e["source"]
    items, err = await self._ask({
        "kind": "value",
        "items": [{"id": e["id"], "quantity": e["quantity"],
                   "description": e.get("description", "")}],
        "source": {"file": src.get("file"), "page": src.get("page"),
                   "locator": src.get("locator", "")},
    })
    if items is None:
      self._log(e, _check("independent_check", "fail", err))
      return  # stays pending
    item = next((i for i in items if isinstance(i, dict) and i.get("id") == e["id"]),
                items[0] if items else None)
    result, reason = self._compare(e["value"], e["unit"], item or {})
    if isinstance(item, dict) and e.get("norm") and item.get("edition") and \
        norm_text(item["edition"]) != norm_text(e["norm"].get("edition", "")):
      result, reason = "mismatch", f"edition {item['edition']!r} vs registered {e['norm']['edition']!r}"
    if result == "match":
      self._log(e, _check("independent_check", "pass", reason))
      self._set_status(e, "verified")
    elif result == "mismatch":
      self._log(e, _check("independent_check", "fail", reason))
      self._set_status(e, "conflict", "independent_check: " + reason)
    else:
      self._log(e, _check("independent_check", "fail", reason))

  # ------------------------------------------------------------ table checks
  @staticmethod
  def cell_unit(t, row, col):
    u = t["units"].get(t["columns"][col], "")
    if isinstance(u, str) and u.startswith("@"):
      ref = u[1:]
      return row[t["columns"].index(ref)] if ref in t["columns"] else ""
    return u

  @staticmethod
  def key_column(t):
    return t.get("key_column") or t["columns"][0]

  def numeric_cells(self, t):
    key = t["columns"].index(self.key_column(t))
    out = []
    for r, row in enumerate(t["rows"]):
      for c, v in enumerate(row):
        if c == key or isinstance(t["units"].get(t["columns"][c], ""), str) and \
            t["units"].get(t["columns"][c], "") == "" and not isinstance(v, (int, float)):
          continue
        if isinstance(v, bool):
          continue
        if isinstance(v, (int, float)) or (isinstance(v, str) and numbers_in(v) and
                                           re.fullmatch(r"\s*[-+]?[\d.,eE+-]+\s*", v)):
          out.append((r, c))
    return out

  async def _check_table(self, t):
    try:
      cols, rows = t["columns"], t["rows"]
      t.setdefault("units", {})
      if not cols or not isinstance(rows, list) or any(len(r) != len(cols) for r in rows):
        raise EntryError("every row needs one value per column")
    except (KeyError, TypeError, EntryError) as exc:
      self._log(t, _check("source_check", "fail", f"malformed table: {exc}"))
      self._set_status(t, "rejected")
      return
    t["verified_cells"] = []
    # source_check: title, header, units
    src = t.get("source") or {}
    reasons = []
    text = await self._text(src) if src.get("file") else None
    if text is None:
      reasons.append("missing or unreadable source file")
    else:
      nt = norm_text(text)
      if not t.get("title") or norm_text(t["title"]) not in nt:
        reasons.append(f"title {t.get('title')!r} not found")
      for c in cols:
        if norm_text(c) not in nt:
          reasons.append(f"column {c!r} not found")
      for c, u in t["units"].items():
        if u and not str(u).startswith("@") and not unit_in(u, text):
          reasons.append(f"unit {u!r} of column {c!r} not found")
    self._log(t, _check("source_check", "fail" if reasons else "pass", "; ".join(reasons)))
    # dimension_check per column
    dim_reasons = []
    for c in cols:
      u = t["units"].get(c, "")
      q = (t.get("column_quantities") or {}).get(c)
      if isinstance(u, str) and u.startswith("@"):
        for r, row in enumerate(rows):
          try:
            units.parse_unit(self.cell_unit(t, row, cols.index(c)))
          except Exception as exc:
            dim_reasons.append(f"{c} row {r}: {exc}")
        continue
      if q:
        p = units.dimension_problem(q, u)
        if p:
          dim_reasons.append(f"{c}: {p}")
      elif u:
        try:
          units.parse_unit(u)
        except Exception as exc:
          dim_reasons.append(f"{c}: unit {u!r} cannot be parsed ({exc})")
    self._log(t, _check("dimension_check", "fail" if dim_reasons else "pass", "; ".join(dim_reasons)))
    # lookup rule with its own source
    rule = t.get("lookup_rule") or {}
    if rule.get("method") not in LOOKUP_RULES:
      self._log(t, _check("lookup_rule", "fail",
                          f"lookup_rule.method must be one of {', '.join(LOOKUP_RULES)}"))
      rule_ok = False
    else:
      rule_ok, why, _ = await self._quote_found(rule.get("source"))
      self._log(t, _check("lookup_rule", "pass" if rule_ok else "fail",
                          why if not rule_ok else f"{rule['method']}"))
    if not rule_ok:
      self._set_status(t, "rejected")
      self._log(t, _check("independent_check", "skipped", "no lookup rule"))
      return
    if reasons or dim_reasons:
      self._set_status(t, "rejected")
      self._log(t, _check("independent_check", "skipped", "earlier checks failed"))
      return
    cells = self.numeric_cells(t)
    rng = random.Random(zlib.crc32(t["id"].encode()))
    k = min(len(cells), SAMPLE_MAX) if len(cells) >= SAMPLE_MIN else len(cells)
    sample = sorted(rng.sample(cells, k)) if k else []
    ok, reason = await self._verify_cells(t, sample)
    if ok:
      self._log(t, _check("independent_check", "pass", f"{len(sample)} cells agree"))
      self._set_status(t, "verified")
    elif ok is None:
      self._log(t, _check("independent_check", "fail", reason))
    else:
      self._log(t, _check("independent_check", "fail", reason))
      self._set_status(t, "conflict", "independent_check: " + reason)

  async def _verify_cells(self, t, cells):
    """True if all agree, False on a mismatch, None if not all were found."""
    if not cells:
      return True, ""
    kc = self.key_column(t)
    ki = t["columns"].index(kc)
    items = []
    for r, c in cells:
      items.append({"id": f"r{r}c{c}", "row_key": {kc: t["rows"][r][ki]},
                    "column": t["columns"][c]})
    src = t.get("source") or {}
    answers = []
    for i in range(0, len(items), CELL_BATCH):
      part, err = await self._ask({
          "kind": "table_cells", "table_title": t.get("title"), "items": items[i:i + CELL_BATCH],
          "source": {"file": src.get("file"), "page": src.get("page")}})
      if part is None:
        return None, err
      answers += part
    by_id = {a.get("id"): a for a in answers if isinstance(a, dict)}
    missing, mismatch = [], []
    for n, (r, c) in enumerate(cells):
      a = by_id.get(f"r{r}c{c}") or (answers[n] if n < len(answers) else {})
      unit = self.cell_unit(t, t["rows"][r], c)
      res, why = self._compare(t["rows"][r][c], unit, a)
      label = f"{t['columns'][c]} @ {kc}={t['rows'][r][ki]}"
      if res == "match":
        if [r, c] not in t["verified_cells"]:
          t["verified_cells"].append([r, c])
      elif res == "mismatch":
        mismatch.append(f"{label}: {why}")
      else:
        missing.append(f"{label}: {why}")
    if mismatch:
      return False, "; ".join(mismatch)
    if missing:
      return None, "; ".join(missing)
    return True, ""

  async def ensure_cells(self, table_id, cells):
    """Checks unverified cells before a lookup result is released."""
    t = self.require([table_id], "table")[0]
    if t.get("verified_cells") == "all":
      return
    todo = [list(c) for c in cells if list(c) not in t["verified_cells"]]
    if not todo:
      return
    numeric = [c for c in todo if tuple(c) in set(self.numeric_cells(t)) or
               isinstance(t["rows"][c[0]][c[1]], (int, float))]
    ok, reason = await self._verify_cells(t, [tuple(c) for c in numeric])
    self._log(t, _check("independent_check", "pass" if ok else "fail",
                        f"re-check of {len(numeric)} looked-up cell(s): {reason or 'agree'}"))
    self.save()
    if ok is False:
      self._set_status(t, "conflict", "independent_check: " + reason)
      self.save()
      raise GateError(f"refused: looked-up cells of {table_id} disagree with the source: {reason}",
                      [table_id])
    if ok is None:
      self.tracer.emit("gate_reject", "unverified_input", ids=[table_id], reason=reason[:500])
      raise GateError(f"refused: looked-up cells of {table_id} could not be verified: {reason}",
                      [table_id])

  # --------------------------------------------------------- schedule checks
  async def _check_schedule(self, s):
    acts = s.get("activities") or []
    deps = s.get("dependencies") or []
    src_fail, dim_fail = [], []
    if not acts:
      src_fail.append("no activities")
    ids = {a.get("id") for a in acts}
    for a in acts:
      ok, why, _ = await self._quote_found(a.get("source"))
      if ok and not number_in(a.get("duration"), a["source"]["quote"]):
        ok, why = False, f"duration {a.get('duration')} not in the quote"
      if not ok:
        src_fail.append(f"activity {a.get('id')}: {why}")
      try:
        u = units.parse_unit(a.get("unit") or "day")
        if u.dimensionality != units.parse_unit("s").dimensionality:
          dim_fail.append(f"activity {a.get('id')}: {a.get('unit')!r} is not a time")
      except Exception as exc:
        dim_fail.append(f"activity {a.get('id')}: unit {a.get('unit')!r}: {exc}")
      if a.get("duration_type", "working") not in ("working", "calendar"):
        dim_fail.append(f"activity {a.get('id')}: duration_type must be working or calendar")
    for d in deps:
      if d.get("pred") not in ids or d.get("succ") not in ids:
        src_fail.append(f"dependency {d.get('pred')}->{d.get('succ')}: unknown activity")
        continue
      if d.get("type", "FS") not in DEP_TYPES:
        dim_fail.append(f"dependency {d['pred']}->{d['succ']}: type must be one of {DEP_TYPES}")
      ok, why, _ = await self._quote_found(d.get("source"))
      lag = d.get("lag", 0) or 0
      if ok and lag and not number_in(abs(float(lag)), d["source"]["quote"]):
        ok, why = False, f"lag {lag} not in the quote"
      if not ok:
        src_fail.append(f"dependency {d['pred']}->{d['succ']}: {why}")
      if lag:
        try:
          u = units.parse_unit(d.get("lag_unit") or "day")
          if u.dimensionality != units.parse_unit("s").dimensionality:
            dim_fail.append(f"dependency {d['pred']}->{d['succ']}: lag unit is not a time")
        except Exception as exc:
          dim_fail.append(f"dependency {d['pred']}->{d['succ']}: lag unit: {exc}")
    for key in ("calendar", "start_date", "end_date"):
      if s.get(key):
        ok, why, _ = await self._quote_found((s[key] or {}).get("source"))
        if not ok:
          src_fail.append(f"{key}: {why}")
    self._log(s, _check("source_check", "fail" if src_fail else "pass", "; ".join(src_fail)))
    self._log(s, _check("dimension_check", "fail" if dim_fail else "pass", "; ".join(dim_fail)))
    if src_fail or dim_fail:
      self._set_status(s, "rejected")
      self._log(s, _check("independent_check", "skipped", "earlier checks failed"))
      return
    rng = random.Random(zlib.crc32(s["id"].encode()))
    k = min(len(acts), SAMPLE_MAX) if len(acts) >= SAMPLE_MIN else len(acts)
    sample = rng.sample(acts, k)
    by_file = {}
    for a in sample:
      by_file.setdefault((a["source"]["file"], a["source"].get("page")), []).append(a)
    mismatch, missing = [], []
    for (f, p), group in by_file.items():
      answers, err = await self._ask({
          "kind": "schedule_activities",
          "items": [{"id": a["id"], "activity": a.get("name", a["id"]), "ask_for": "duration"}
                    for a in group],
          "source": {"file": f, "page": p}})
      if answers is None:
        missing.append(err)
        continue
      by_id = {x.get("id"): x for x in answers if isinstance(x, dict)}
      for n, a in enumerate(group):
        x = by_id.get(a["id"]) or (answers[n] if n < len(answers) else {})
        res, why = self._compare(a["duration"], a.get("unit") or "day", x)
        if res == "mismatch":
          mismatch.append(f"{a['id']}: {why}")
        elif res == "not_found":
          missing.append(f"{a['id']}: {why}")
    if mismatch:
      self._log(s, _check("independent_check", "fail", "; ".join(mismatch)))
      self._set_status(s, "conflict", "independent_check: " + "; ".join(mismatch))
    elif missing:
      self._log(s, _check("independent_check", "fail", "; ".join(missing)))
    else:
      self._log(s, _check("independent_check", "pass", f"{len(sample)} activities agree"))
      self._set_status(s, "verified")
