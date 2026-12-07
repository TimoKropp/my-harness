"""Generate site plan and MB-1 interior plan figures for the conveyance study report."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import params
import design

def make_figures(out_dir="/tmp/project/results"):
    res = design.build_study()
    segs = res["Segments"]
    structs = res["Structures"]

    # ------------------------------------------------------------------
    # Figure 1: Site Conveyance Plan (C-101 Frame)
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(11, 7.5), dpi=180)
    ax.set_xlim(-20, 1940)
    ax.set_ylim(0, 1340)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.4, linewidth=0.5)
    ax.set_xlabel("Easting x (ft)")
    ax.set_ylabel("Northing y (ft)")
    ax.set_title("PCSFA 13.8 kV Site Distribution - Recommended Conveyance Routes (C-101 Frame)", fontsize=11, fontweight="bold")

    # Pavements
    for pname, (x0, y0, x1, y1, ok) in params.PAVEMENTS.items():
        col = "#d9d9d9" if not ok else "#eaeaea"
        ls = "-" if not ok else "--"
        ax.add_patch(patches.Rectangle((x0, y0), x1-x0, y1-y0, facecolor=col, edgecolor="#777777", linestyle=ls, linewidth=0.8, zorder=1))

    # Channel & buffer
    cx0, cy0, cx1, cy1 = params.CHANNEL_BUFFER
    ax.add_patch(patches.Rectangle((cx0, cy0), cx1-cx0, cy1-cy0, facecolor="#e6f2ff", edgecolor="#4da6ff", linestyle="--", linewidth=0.8, zorder=1))
    bx0, by0, bx1, by1 = params.CHANNEL_BOX
    ax.add_patch(patches.Rectangle((bx0, by0), bx1-bx0, by1-by0, facecolor="#99ccff", edgecolor="#0066cc", linewidth=1.0, zorder=2))
    ax.text(1620, 750, "DC-1", rotation=90, ha="center", va="center", fontsize=7, color="#004080")

    # Rail spur
    ax.plot([0, 1000], [1100, 1100], color="#444444", linewidth=2.0, zorder=2)
    ax.text(300, 1118, "RR-SPUR-2", fontsize=6.5, color="#333333")

    # Buildings
    bldgs = [
        ("SS-1", 80, 480, 200, 220),
        ("MB-1", 1100, 420, 400, 400),
        ("CUP-1", 420, 960, 180, 100),
        ("W-3", 700, 1150, 300, 110),
        ("GH-1", 1830, 100, 40, 40),
        ("LS-2", 1790, 1170, 40, 40),
    ]
    for bname, x0, y0, w, h in bldgs:
        ax.add_patch(patches.Rectangle((x0, y0), w, h, facecolor="#fff2cc", edgecolor="#8c6d1f", linewidth=1.2, zorder=3))
        ax.text(x0 + w/2, y0 + h/2, bname, ha="center", va="center", fontsize=8, fontweight="bold", zorder=4)

    # Retained trees (TPZ = 1 ft/in DBH)
    for tid, tx, ty, dbh in params.TREES_RETAINED:
        ax.add_patch(patches.Circle((tx, ty), dbh, facecolor="#c2f0c2", edgecolor="#2d862d", alpha=0.6, linewidth=0.8, zorder=2))
        ax.text(tx, ty + dbh + 8, tid, fontsize=5.5, ha="center", color="#1f5c1f")

    # Existing utilities
    ax.plot([775, 775], [90, 1300], color="#1f77b4", linestyle="-.", linewidth=0.9, alpha=0.7, label="W-12 (56 in)")
    ax.plot([0, 1900], [330, 330], color="#8c564b", linestyle="-.", linewidth=0.9, alpha=0.7, label="SS-8 (84 in)")
    ax.plot([300, 1150], [920, 920], color="#ff7f0e", linestyle="-.", linewidth=0.9, alpha=0.7, label="G-4 (36 in)")
    ax.plot([1060, 1060], [250, 1300], color="#17becf", linestyle="-.", linewidth=0.9, alpha=0.7, label="SD-30 (60 in)")
    ax.plot([300, 1100], [430, 430], color="#9467bd", linestyle="-.", linewidth=0.9, alpha=0.7, label="T-2 (30 in)")

    # Routes
    colors = {"C01": "#d62728", "C02": "#e377c2", "C03": "#2ca02c", "C04": "#9467bd", "C06": "#ff7f0e", "C07": "#1f77b4"}
    for iid in ["C01", "C02", "C03", "C04", "C06", "C07"]:
        isegs = [s for s in segs if s["item_id"] == iid]
        labeled = False
        for s in isegs:
            pts = [tuple(map(float, p.split(","))) for p in s["route"].split(";")]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            ls = "--" if s["method"] == "OH" else (":" if s["method"] == "HDD" else "-")
            lbl = f"{iid} ({isegs[0]['method'] if iid!='C06' else 'OH'})" if not labeled else None
            ax.plot(xs, ys, color=colors[iid], linestyle=ls, linewidth=2.2, label=lbl, zorder=5)
            labeled = True

    # Structures
    for st in structs:
        if st["item_id"] == "C05":
            continue
        mk = "s" if st["kind"] == "MH" else "^"
        col = "#111111" if st["kind"] == "MH" else "#cc5500"
        ax.scatter([st["x_ft"]], [st["y_ft"]], marker=mk, s=26, color=col, zorder=6)

    ax.legend(loc="upper right", fontsize=6.5, ncol=2, framealpha=0.9)
    fig1_path = f"{out_dir}/fig1_site_plan.png"
    plt.tight_layout()
    plt.savefig(fig1_path, dpi=180)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Figure 2: MB-1 Interior Plan (E-101 / A-501 Frame)
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=180)
    ax.set_xlim(1085, 1495)
    ax.set_ylim(585, 835)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.set_xlabel("Easting x (ft)")
    ax.set_ylabel("Northing y (ft)")
    ax.set_title("MB-1 Level 1 Electrical Plan - Item C05 Recommended RMC Route (E-101 Frame)", fontsize=10.5, fontweight="bold")

    rooms = [
        ("ER-A (48\", 2-hr)", 1100, 690, 60, 80, "#fff2cc"),
        ("COR-1 (20\", 1-hr)", 1160, 700, 120, 20, "#f2f2f2"),
        ("COR-1D (14\", 1-hr)", 1280, 700, 40, 20, "#ffd9b3"),
        ("COR-1E (20\", 1-hr)", 1320, 700, 160, 20, "#f2f2f2"),
        ("COR-2 (14\", 1-hr)", 1380, 720, 20, 100, "#ffd9b3"),
        ("MR-2 (16\", 1-hr)", 1160, 600, 240, 100, "#e6f2ff"),
        ("MR-1 (44\", 2-hr)", 1400, 600, 80, 100, "#fff2cc"),
        ("IT-1 SCIF (0\", 2-hr)", 1250, 720, 100, 80, "#ffcccc"),
        ("OF-1 (22\", 0-hr)", 1160, 720, 90, 100, "#f9f9f9"),
        ("OF-2 (22\", 0-hr)", 1350, 720, 30, 100, "#f9f9f9"),
    ]
    for rname, x0, y0, w, h, col in rooms:
        ax.add_patch(patches.Rectangle((x0, y0), w, h, facecolor=col, edgecolor="#333333", linewidth=1.0, zorder=1))
        ax.text(x0 + w/2, y0 + h/2, rname, ha="center", va="center", fontsize=6.5, zorder=2)

    # SCIF 10 ft keepout
    ax.add_patch(patches.Rectangle((1240, 710), 120, 100, facecolor="none", edgecolor="#cc0000", linestyle="--", linewidth=1.3, zorder=3))
    ax.text(1300, 814, "SCIF 10 ft Keep-Out (IEDS 5.1)", color="#cc0000", fontsize=7, ha="center")

    # C05 route
    c05_segs = [s for s in segs if s["item_id"] == "C05"]
    for s in c05_segs:
        pts = [tuple(map(float, p.split(","))) for p in s["route"].split(";")]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#0044cc", linewidth=2.5, zorder=4)
    ax.scatter([1130, 1440], [730, 640], color="#0044cc", s=45, zorder=5)
    ax.text(1130, 740, "MSG-A", ha="center", fontsize=7.5, fontweight="bold")
    ax.text(1440, 625, "USS-A1", ha="center", fontsize=7.5, fontweight="bold")
    ax.scatter([1300], [695], marker="s", color="#111111", s=45, zorder=6)
    ax.text(1300, 682, "PB-C05-1 (Pull Box)", ha="center", fontsize=7, fontweight="bold")

    fig2_path = f"{out_dir}/fig2_mb1_plan.png"
    plt.tight_layout()
    plt.savefig(fig2_path, dpi=180)
    plt.close(fig)
    return fig1_path, fig2_path

if __name__ == "__main__":
    print(make_figures())
