"""Configuration of the git loop: defaults, overrides, ablation switches, hash.

Sources, later ones win:
  1. DEFAULTS below
  2. GITLOOP_CONFIG: a JSON object, or a path to a JSON file
  3. GITLOOP_SET: "a.b=value;c=value" (values parsed as JSON, else string)

Every component has a switch under "components". `all_off()` turns every
component off and sets one worker, one iteration and no refine round: the loop
then behaves like a single pass (one worker writes the solution, it is run and
published).
"""

import copy
import hashlib
import json
import os
import pathlib

ROLES = ("spec", "spec_review", "worker", "critic", "refiner", "judge")

DEFAULTS = {
    # model id per role (without "google-cloud/"); null = MODEL_NAME
    "models": {r: None for r in ROLES},
    # submission mode: every role calls MODEL_NAME, whatever "models" says.
    # In the evaluation the key only works for the declared model, and the
    # rules require model_api to name the model that is called.
    "submission_mode": True,
    "workers": 2,
    "max_iterations": 8,
    "patience": 3,          # iterations without improvement before the loop stops
    "refine_rounds": 1,
    "critic_k": 3,          # new attacks per critic round
    "agree_rtol": 0.02,     # relative tolerance for agreement of values
    "budget_usd": 6.0,      # list-price cost cap per task (n/a prices: time only)
    "reserve_sec": 1200,    # the loop stops when this much task time is left
    "worker_max_sec": 2400,
    "worker_max_turns": 60,
    # nudge per role: [first, rolling]. first: tool calls without any output before the first
    # nudge; rolling: tool calls since the last output (write, run, item) before the next one.
    # The Critic is also nudged when its remaining turns get close to the attacks still missing.
    "nudge": {"worker": [12, 15], "refiner": [12, 15], "critic": [8, 5], "spec": [6, 8], "eval": [6, 8]},
    "judge_veto": 2.0,
    # rank rules for the spec (specbook.problems): at most max_p1_share of the non-deliverable
    # items P1 on their own (dependency roots raised by a P1 item do not count), some P2/P3, value
    # items linked to what they depend on. Up to `rounds` re-prompts, then force_rank if `force`.
    "spec_rules": {"max_p1_share": 0.4, "min_items": 4, "rounds": 2, "force": True},
    "eval_value_rounds": 1,    # extra Eval rounds for value items without a check
    # score scheme: "weighted" = (gate, progress), progress a weighted mean of the parts
    # (checks with SCORE partial credit, continuous agreement, survived, judge/10); a candidate
    # needs progress >= main + min_gain. "lexicographic" = the 5-tuple of the first runs.
    "score": {"mode": "weighted", "min_gain": 0.01,
              "weights": {"checks": 0.35, "judge": 0.30, "agreement": 0.20, "survived": 0.15}},
    # calculation tools (calctools.py: calc_table, unit_check, unit_equation, plausibility)
    "calc_tools_roles": ["worker", "refiner"],
    "calc_tool_timeout_sec": 30,
    "verify_rtol": 0.01,   # a plausibility claim matches a reported value within this tolerance         # a gate-passing state the judge scores below this counts as gate 0
    "role_max_sec": 900,
    "role_max_turns": 25,
    "solution_timeout_sec": 600,
    "eval_timeout_sec": 300,
    "attack_timeout_sec": 60,
    "max_output_tokens": 32000,
    "reasoning_effort": None,   # null: "high" (Gemini) / "max" (Claude, GLM, GPT)
    "task_tmp": "/tmp/gitloop",  # scratch folder in the task container
    "components": {
        "spec": True,         # Spec phase (else spec.md = deliverables from task.md)
        "spec_review": True,  # Spec-Review role and one revision
        "llm_eval": True,     # Spec role writes eval.py + tests/ (else a default gate)
        "critic": True,       # Critic attacks; score part 3
        "agreement": True,    # score part 2
        "judge": True,        # score part 4
        "refine": True,       # Refine phase
        "checks_tiebreak": True,  # score part 5: share of eval checks passed
        "nudge": True,
        "calc_tools": True,     # calculation and unit tools for calc_tools_roles
        "verify_values": True,  # run_candidate lists value items not yet verified with plausibility          # controller nudges for roles that explore without writing
        "ratchet": True,      # keep only improvements (else every best candidate is merged)
        "early_publish": True,  # publish main after every accepted candidate
    },
}


def deep_merge(base, over):
  out = copy.deepcopy(base)
  for k, v in over.items():
    if isinstance(v, dict) and isinstance(out.get(k), dict):
      out[k] = deep_merge(out[k], v)
    else:
      out[k] = v
  return out


def parse_set(text):
  """'a.b=1;c="x"' -> nested dict."""
  out = {}
  for part in filter(None, (p.strip() for p in (text or "").split(";"))):
    key, _, raw = part.partition("=")
    try:
      val = json.loads(raw)
    except ValueError:
      val = raw
    cur = out
    keys = key.strip().split(".")
    for k in keys[:-1]:
      cur = cur.setdefault(k, {})
    cur[keys[-1]] = val
  return out


def all_off():
  """Overrides that turn the loop into a single pass."""
  return {"components": {k: False for k in DEFAULTS["components"]},
          "workers": 1, "max_iterations": 1, "refine_rounds": 0}


PRESETS = {"default": {}, "all_off": all_off()}


def validate(cfg):
  unknown = set(cfg) - set(DEFAULTS)
  unknown |= {f"components.{k}" for k in set(cfg["components"]) - set(DEFAULTS["components"])}
  unknown |= {f"models.{k}" for k in set(cfg["models"]) - set(ROLES)}
  if unknown:
    raise ValueError(f"unknown config keys: {sorted(unknown)}")
  if cfg["score"]["mode"] not in ("weighted", "lexicographic"):
    raise ValueError("score.mode must be 'weighted' or 'lexicographic'")
  if cfg["workers"] < 1 or cfg["max_iterations"] < 1:
    raise ValueError("workers and max_iterations must be >= 1")
  return cfg


def load(env=None):
  env = os.environ if env is None else env
  cfg = copy.deepcopy(DEFAULTS)
  raw = env.get("GITLOOP_CONFIG", "").strip()
  if raw:
    over = json.loads(raw if raw.startswith("{") else pathlib.Path(raw).read_text())
    preset = over.pop("preset", None)
    if preset:
      cfg = deep_merge(cfg, PRESETS[preset])
    cfg = deep_merge(cfg, over)
  cfg = deep_merge(cfg, parse_set(env.get("GITLOOP_SET", "")))
  return validate(cfg)


def config_hash(cfg):
  canon = json.dumps(cfg, sort_keys=True, separators=(",", ":"))
  return hashlib.sha256(canon.encode()).hexdigest()[:12]


def model_for(cfg, role, default_model):
  if cfg["submission_mode"]:
    return default_model
  return cfg["models"].get(role) or default_model
