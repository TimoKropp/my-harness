import os, pymupdf, openpyxl

terms = ['2,850.75', '2850.75', '0.25%', '30"', '30″', '30-inch', 'headwall', 'manhole', 'curb inlet', 'catch basin', 'type g', 'type a', 'type b', 'spillway', 'rip-rap', 'riprap', 'grouted', 'articulated', 'access ramp', 'gate', 'fencing', 'chain link', 'chain-link', 'perimeter maintenance', 'maintenance path', 'orifice', 'trash rack', 'junction', 'drop inlet', 's-15', 's-14']

for root, dirs, files in os.walk('/filesystem'):
    for f in sorted(files):
        p = os.path.join(root, f)
        if f.endswith('.pdf'):
            doc = pymupdf.open(p)
            for i, page in enumerate(doc):
                txt = page.get_text("text")
                for line in txt.splitlines():
                    low = line.lower()
                    if any(t in low for t in ['2,850.75', '2850.75', '0.25%', '30″ rcp', '30" rcp', '30-inch rcp', 'basin', 'spillway', 'rip-rap', 'riprap', 'articulated', 'maintenance path', 'access ramp']):
                        if 'dsr_ph3_improvement_plans' not in f.lower():
                            print(f"[{f} p.{i+1}]: {line.strip()}")
