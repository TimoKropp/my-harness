"""Architecture diagram: plain opencode vs. our extension (changes highlighted).

Writes runs/charts/architecture.svg and architecture.png (rendered with resvg).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1680, 1090

GREY_FILL, GREY_LINE, GREY_TEXT = "#f2f3f5", "#8a94a6", "#333333"
NEW_FILL, NEW_LINE, NEW_TEXT = "#e3f6fd", "#0abbf0", "#035a78"
KEY_FILL, KEY_LINE = "#d8f0e8", "#00644b"
OFF_LINE = "#b0b6c0"

out = []


def esc(s: str) -> str:
  return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def box(x, y, w, h, title, lines=(), kind="shared", title_size=17, line_size=13.5, rx=10, badge=None):
  fill, line, text = {"shared": (GREY_FILL, GREY_LINE, GREY_TEXT), "new": (NEW_FILL, NEW_LINE, NEW_TEXT),
                      "key": (KEY_FILL, KEY_LINE, KEY_LINE), "off": ("#ffffff", OFF_LINE, "#8a94a6")}[kind]
  dash = ' stroke-dasharray="7 5"' if kind == "off" else ""
  sw = 3.2 if kind == "key" else (2.2 if kind == "new" else 1.6)
  out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{line}" stroke-width="{sw}"{dash}/>')
  ty = y + 26
  tx = x + 14
  if badge:
    out.append(f'<circle cx="{x + 22}" cy="{y + 21}" r="13" fill="{line}"/>')
    out.append(f'<text x="{x + 22}" y="{y + 26}" font-size="14" font-weight="700" fill="#fff" text-anchor="middle">{badge}</text>')
    tx = x + 44
  out.append(f'<text x="{tx}" y="{ty}" font-size="{title_size}" font-weight="700" fill="{text}">{esc(title)}</text>')
  for i, l in enumerate(lines):
    out.append(f'<text x="{x + 14}" y="{ty + 24 + i * (line_size + 6)}" font-size="{line_size}" fill="{GREY_TEXT if kind != "off" else "#8a94a6"}">{esc(l)}</text>')


def arrow(x1, y1, x2, y2, color=GREY_LINE, width=2, label=None, lx=None, ly=None, dash=False, anchor="middle", lcolor=None):
  d = ' stroke-dasharray="6 5"' if dash else ""
  mid = {"#8a94a6": "ag", NEW_LINE: "ab", KEY_LINE: "ak"}.get(color, "ag")
  out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{d} marker-end="url(#{mid})"/>')
  if label:
    out.append(f'<text x="{lx if lx is not None else (x1 + x2) / 2}" y="{ly if ly is not None else (y1 + y2) / 2 - 8}" '
               f'font-size="13" fill="{lcolor or GREY_TEXT}" text-anchor="{anchor}">{esc(label)}</text>')


def main() -> None:
  out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
             'font-family="DejaVu Sans">')
  out.append("<defs>")
  for mid, c in (("ag", GREY_LINE), ("ab", NEW_LINE), ("ak", KEY_LINE)):
    out.append(f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
  out.append("</defs>")
  out.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
  out.append(f'<text x="40" y="48" font-size="26" font-weight="700" fill="{GREY_TEXT}">opencode harness on the PLE benchmark: plain opencode vs. our extension</text>')
  out.append(f'<text x="40" y="76" font-size="14" fill="#555">Same model (Gemini 4 Hydrogen), same OpenCode 1.19.6 loop, tools and cost/time limits. '
             f'Grey: identical in both. Blue: added by our extension. Green: the one change with a measured score effect.</text>')

  # zones
  out.append('<rect x="30" y="100" width="1080" height="760" rx="14" fill="none" stroke="#d0d4da" stroke-width="1.5"/>')
  out.append('<text x="48" y="126" font-size="14" font-weight="700" fill="#8a94a6">SERVE CONTAINER (the harness)</text>')
  out.append('<rect x="1150" y="100" width="500" height="760" rx="14" fill="none" stroke="#d0d4da" stroke-width="1.5"/>')
  out.append('<text x="1168" y="126" font-size="14" font-weight="700" fill="#8a94a6">TASK CONTAINER</text>')

  # column A: kit, serve.py (with continue gate), skills (off)
  box(48, 160, 300, 80, "PLE kit", ["task instruction, grading"])
  box(48, 300, 320, 250, "serve.py  (wrapper)", ["writes opencode.json, starts OpenCode", "cost ledger per model step",
      "soft note / hard refusal / watchdog", "$3.50 / $4.00 · 50 / 60 min"])
  box(64, 440, 288, 94, "Continue gate", ["no final answer: resume the same", "session, up to 3 times"], kind="key", badge="4", title_size=16)
  box(48, 620, 320, 96, "Skills + required-check gate", ["4 skills (orientation, signs, symbols,", "units): in the package, switched off"],
      kind="off", title_size=15, line_size=12.5)

  # column B: preamble
  box(410, 300, 260, 170, "Preamble (prompt)", ["plain: 7-line environment note"], title_size=16)
  box(422, 366, 236, 92, "+ working rules", [".py files, edit not rewrite, batch", "reads, params.py, deliver early"],
      kind="new", badge="2", title_size=14.5, line_size=12.5)

  # column C: model, OpenCode, task_mcp
  box(720, 160, 370, 80, "Model endpoint", ["Gemini 4 Hydrogen, image input on"])
  box(720, 300, 370, 150, "OpenCode CLI  (agent loop)", ["opencode run --format json",
      "built-in tools denied (bash, edit, web, ...)", "MCP client"])
  box(720, 530, 370, 260, "task_mcp.py  (MCP server)", ["task_shell · task_read_file",
      "task_write_file · task_edit_file", "budget notes on every result"])
  box(736, 646, 338, 130, "+ tool feedback", ["took N s, slow-script hint", "time notes at 50 % / 75 %",
      "repeated-output note, rewrite guard", "code archive (logging only)"], kind="new", badge="3", title_size=14.5, line_size=12.5)

  # task container
  box(1170, 160, 460, 270, "Prepared before the model starts", [], kind="new", badge="1", title_size=16)
  box(1186, 200, 428, 66, "Document extracts  /tmp/doc_extract", ["PDF, xlsx, docx, DXF, IFC to text; index in prompt"], kind="new", title_size=14, line_size=12.5)
  box(1186, 276, 428, 66, "Project folder  /tmp/project", ["on Python's path: params.py, results/, make_*.py"], kind="new", title_size=14, line_size=12.5)
  box(1186, 352, 428, 66, "deliver.py, pandas wheel, package probe", ["xlsx / pdf / docx helpers; packages listed"], kind="new", title_size=14, line_size=12.5)
  box(1170, 530, 460, 96, "Task files + task MCP servers", ["drawings, specs, spreadsheets, models;", "deliverables are written here"])
  box(1170, 670, 460, 96, "Shell / Python", ["commands and scripts the model runs", "(plain: mostly inline python heredocs)"])

  # flows
  arrow(198, 240, 198, 296)
  out.append(f'<text x="208" y="274" font-size="13" fill="{GREY_TEXT}">task</text>')
  arrow(368, 330, 406, 330)
  arrow(670, 330, 716, 330)
  arrow(880, 296, 880, 244)
  arrow(930, 244, 930, 296)
  out.append(f'<text x="942" y="276" font-size="13" fill="{GREY_TEXT}">requests / replies</text>')
  arrow(905, 450, 905, 526)
  out.append(f'<text x="916" y="502" font-size="13" fill="{GREY_TEXT}">tool calls (MCP)</text>')
  arrow(1090, 580, 1166, 580)
  arrow(1090, 718, 1166, 718)
  out.append(f'<text x="1128" y="650" font-size="12" fill="{GREY_TEXT}" text-anchor="middle">relay</text>')
  # continue gate loop (green)
  out.append(f'<path d="M 352 500 L 760 500 L 760 454" fill="none" stroke="{KEY_LINE}" stroke-width="3" marker-end="url(#ak)"/>')
  out.append(f'<text x="380" y="526" font-size="13" font-weight="700" fill="{KEY_LINE}">OpenCode exited without a final answer:</text>')
  out.append(f'<text x="380" y="544" font-size="13" font-weight="700" fill="{KEY_LINE}">opencode run --session &lt;id&gt; "continue ..."</text>')
  # prepare_task (blue dashed): serve.py -> prepared folder, routed above everything
  out.append(f'<path d="M 330 300 L 330 140 L 1130 140 L 1130 300 L 1166 300" fill="none" stroke="{NEW_LINE}" '
             f'stroke-width="2.4" stroke-dasharray="8 5" marker-end="url(#ab)"/>')
  out.append(f'<text x="560" y="132" font-size="13" font-weight="700" fill="{NEW_TEXT}">prepare_task (about 20-40 s, before OpenCode starts)</text>')

  # legend + evidence
  ly = 895
  out.append(f'<text x="40" y="{ly + 6}" font-size="16" font-weight="700" fill="{GREY_TEXT}">Measured on the 25 dev tasks with model responses on both sides (1 run each, same judge and limits)</text>')
  rows = [
      (KEY_LINE, "4", "Continue gate", "final answer on 27/27 tasks vs 21/25 for plain (Fisher p = 0.047); explains the whole score lead (+0.07 overall, p = 0.23)"),
      (NEW_LINE, "1", "Prepared container", "share of cost spent reading inputs 26 % vs 39 %; no measurable score effect"),
      (NEW_LINE, "2", "Working rules", "17 .py files per task vs 0.1, first deliverable at 38 % vs 54 % of runtime; no measurable score effect"),
      (NEW_LINE, "3", "Tool feedback", "failed commands 2.6 vs 2.3 per task, runtime about equal; no measurable score effect"),
  ]
  for i, (c, b, name, txt) in enumerate(rows):
    y = ly + 34 + i * 34
    out.append(f'<circle cx="54" cy="{y - 5}" r="12" fill="{c}"/>')
    out.append(f'<text x="54" y="{y}" font-size="13" font-weight="700" fill="#fff" text-anchor="middle">{b}</text>')
    out.append(f'<text x="76" y="{y}" font-size="14.5" font-weight="700" fill="{c if c == KEY_LINE else NEW_TEXT}">{esc(name)}</text>')
    out.append(f'<text x="270" y="{y}" font-size="14.5" fill="{GREY_TEXT}">{esc(txt)}</text>')
  out.append(f'<text x="40" y="{ly + 34 + 4 * 34 + 6}" font-size="12.5" fill="#777">All three non-gate layers together: cost +13 % ($2.24 vs $1.99 per task); '
             f'score on the 21 tasks both answered 0.417 vs 0.430 (p = 0.82).</text>')
  out.append("</svg>")
  svg = os.path.join(HERE, "architecture.svg")
  open(svg, "w", encoding="utf-8").write("\n".join(out))
  png = os.path.join(HERE, "architecture.png")
  import matplotlib  # only for its bundled DejaVu fonts
  import resvg_py
  fonts = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data/fonts/ttf")
  open(png, "wb").write(bytes(resvg_py.svg_to_bytes(svg_path=svg, zoom=2, font_dirs=[fonts], background="#ffffff")))
  print("->", svg, png)


if __name__ == "__main__":
  sys.exit(main())
