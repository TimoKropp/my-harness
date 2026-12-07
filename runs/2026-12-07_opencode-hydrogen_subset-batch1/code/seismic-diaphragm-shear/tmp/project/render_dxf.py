import ezdxf
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

DXF_PATH = "/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output/diaphragm_plan.dxf"
doc = ezdxf.readfile(DXF_PATH)
msp = doc.modelspace()

fig, ax = plt.subplots(figsize=(20, 10), dpi=150)
ax.set_facecolor("#ffffff")

color_map = {
    "GRID": "#cccccc",
    "DECK_ZONE": "#0088aa",
    "DIAPHRAGM_SHEAR": "#cc2222",
    "WALL_FORCE": "#007700",
    "CHORD": "#0033bb",
    "COLLECTOR": "#aa00aa",
    "TITLE": "#111111",
}

for e in msp:
    layer = e.dxf.layer
    col = color_map.get(layer, "#333333")
    if e.dxftype() == "LINE":
        ax.plot([e.dxf.start.x, e.dxf.end.x], [e.dxf.start.y, e.dxf.end.y], color=col, lw=0.8 if layer=="GRID" else 1.4)
    elif e.dxftype() == "LWPOLYLINE":
        pts = list(e.get_points("xy"))
        if e.closed:
            pts.append(pts[0])
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=col, lw=1.0 if layer=="DECK_ZONE" else 1.2)
    elif e.dxftype() == "CIRCLE":
        c = plt.Circle((e.dxf.center.x, e.dxf.center.y), e.dxf.radius, fill=False, color=col, lw=0.8)
        ax.add_patch(c)
    elif e.dxftype() == "TEXT":
        fs = max(4.5, e.dxf.height * 1.45)
        ax.text(
            e.dxf.insert.x,
            e.dxf.insert.y,
            e.dxf.text,
            color=col,
            fontsize=fs,
            rotation=e.dxf.rotation,
            va="bottom",
            ha="left",
            family="monospace",
        )

ax.set_aspect("equal")
ax.set_xlim(-35, 600)
ax.set_ylim(-90, 220)
ax.axis("off")
plt.tight_layout()
plt.savefig("/tmp/project/diaphragm_plan_preview.png", dpi=150)
print("Saved /tmp/project/diaphragm_plan_preview.png")
