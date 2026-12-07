import pymupdf

doc = pymupdf.open('/filesystem/Design-Drafting/Phase 3/DSR_Ph3_Improvement_Plans_C1-C9.pdf')
full_text = "\n".join([f"[P{i+1}]\n" + p.get_text("text") for i, p in enumerate(doc)])

keywords = ['inlet', 'catch', 'manhole', 'sd-inl', 'headwall', 'junction', 'riprap', 'rip-rap', 'weir', 'spillway', 'fenc', 'gate', 'ramp', 'path', 'excavat', 'rcp', 'topsoil', 'hydroseed', 'orifice', 'trash', 'block', 'stub', 'cleanout']

for pno, page in enumerate(doc):
    lines = page.get_text("text").splitlines()
    for line in lines:
        low = line.lower()
        if any(k in low for k in keywords):
            print(f"P{pno+1:02d}: {line.strip()}")
