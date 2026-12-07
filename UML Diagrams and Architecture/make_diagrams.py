"""
Generates the five project diagrams as SVG (hand-laid-out, implementation-aligned) and exports PNG copies
with the locally installed Microsoft Edge through Playwright (no browser download).

Usage (from the project root):
    python "UML Diagrams and Architecture/make_diagrams.py"
"""
import os
from html import escape

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = "Segoe UI, Arial, Helvetica, sans-serif"

C = {
    "ui": ("#e8f0fe", "#1a56db"), "api": ("#fef3e2", "#c2410c"), "core": ("#ecfdf5", "#047857"),
    "data": ("#f3f4f6", "#374151"), "deploy": ("#faf5ff", "#7e22ce"), "plain": ("#ffffff", "#111827"),
    "warn": ("#fef2f2", "#b91c1c"),
}


class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.parts = w, h, []
        self.text(w / 2, 34, title, size=22, weight="700")

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=13, weight="400", anchor="middle", color="#111827", italic=False):
        style = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
                 f'text-anchor="{anchor}" fill="{color}"{style}>{escape(s)}</text>')

    def label(self, x, y, s, size=12, anchor="middle", italic=True):
        w = len(s) * size * 0.56 + 8
        x0 = x - w / 2 if anchor == "middle" else (x - 4 if anchor == "start" else x - w + 4)
        self.add(f'<rect x="{x0}" y="{y - size}" width="{w}" height="{size + 6}" fill="#ffffff"/>')
        self.text(x, y, s, size=size, anchor=anchor, italic=italic, color="#374151")

    def box(self, x, y, w, h, lines, kind="plain", title=None, rx=8, dashed=False, size=13):
        fill, stroke = C[kind]
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
                 f'stroke-width="1.6"{dash}/>')
        ty = y + 22
        if title:
            self.text(x + w / 2, ty, title, size=size + 1, weight="700", color=stroke)
            ty += 20
        for ln in lines:
            self.text(x + w / 2, ty, ln, size=size)
            ty += size + 5

    def group(self, x, y, w, h, label, kind):
        fill, stroke = C[kind]
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="none" stroke="{stroke}" '
                 f'stroke-width="1.4" stroke-dasharray="8 5"/>')
        self.text(x + 14, y + 20, label, size=13, weight="700", anchor="start", color=stroke)

    def arrow(self, pts, label=None, lx=None, ly=None, dashed=False, color="#374151", anchor="middle"):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{dash} marker-end="url(#ah)"/>')
        if label:
            if lx is None:
                (x1, y1), (x2, y2) = pts[0], pts[-1]
                lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 6
            self.text(lx, ly, label, size=12, color="#374151", anchor=anchor)

    def line(self, pts, color="#374151"):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"/>')

    def save(self, name):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}">'
               '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
               'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#374151"/></marker></defs>'
               f'<rect width="100%" height="100%" fill="#ffffff"/>' + "".join(self.parts) + "</svg>")
        path = os.path.join(OUT, name + ".svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
        return path


# ------------------------------------------------------------------ 1. System architecture
def architecture():
    s = SVG(1280, 930, "ASTRO: System Architecture (as implemented)")
    s.group(30, 60, 1220, 150, "Presentation layer: Codes/frontend (React 18 + Vite + Tailwind CSS, axios)", "ui")
    tabs = [("Code Scanner", "paste / upload .sol"), ("Sample Contracts", "5 bundled samples"),
            ("Audited Reference DB", "browse / add entry"), ("Audit History", "last 50 scans"),
            ("Graph Inspector", "target vs reference ACFG")]
    for i, (t, sub) in enumerate(tabs):
        s.box(55 + i * 238, 95, 218, 90, [sub], "ui", title=t)

    s.arrow([(640, 210), (640, 262)], "HTTP / JSON  (REST: /api/...)", 650, 242, anchor="start")
    s.arrow([(600, 262), (600, 212)], dashed=True)

    s.group(30, 265, 1220, 110, "API layer: Codes/backend/main.py (FastAPI + Uvicorn)", "api")
    eps = ["POST /api/analyze", "POST /api/analyze/upload", "GET /api/samples[/{id}]",
           "GET|POST /api/audit-db", "GET /api/history", "GET /api/health", "SPA static files"]
    for i, e in enumerate(eps):
        s.box(50 + i * 172, 297, 160, 60, [e], "api", size=12)

    s.group(30, 405, 1220, 260, "Analysis core (Python, CPU only)", "core")
    core = [
        ("1. Input validation", ["extractor.validate_solidity", "structural checks +", "solidity-parser (ANTLR4)", "grammar check"]),
        ("2. Structure extraction", ["extractor.SolidityExtractor", "regex + brace parser:", "contracts, modifiers,", "functions, state vars"]),
        ("3. Reference matching", ["match_candidate_functions", "signature, then name +", "arity, then function", "family (synonyms)"]),
        ("4. ACFG construction", ["graph_builder.ACFGBuilder", "(networkx): inline", "modifiers/helpers, IFNG", "normalize, prune emits"]),
        ("5. Similarity + voting", ["similarity_engine", "Hungarian (scipy LSA),", "Sim_orig / Sim_patch,", "Eq. 1 votes, alpha 0.80"]),
        ("6. Reporting", ["risk score + severity,", "localization (lines),", "remediation, tx.origin", "weak-guard notes"]),
    ]
    for i, (t, lines) in enumerate(core):
        x = 48 + i * 200
        s.box(x, 440, 184, 150, lines, "core", title=t, size=12)
        if i < 5:
            s.arrow([(x + 184, 515), (x + 200, 515)])
    s.text(640, 630, "Steps 3-5 run per candidate function (public/external and state-modifying); "
                     "unmatched functions stop at step 3 as INSUFFICIENT_REFERENCE.", size=12, italic=True)
    s.arrow([(640, 375), (640, 437)])

    s.group(30, 725, 790, 180, "Persistence: Codes/backend/storage.py (JSON files, no database server)", "data")
    stores = [("reference_contracts.json", ["31 references + ACFGs", "(audited / verbatim /", "manual / known-vuln)"]),
              ("history.json", ["scan results,", "last 50 kept"]),
              ("samples/*.sol", ["5 demo contracts"])]
    for i, (t, lines) in enumerate(stores):
        s.box(50 + i * 255, 760, 235, 125, lines, "data", title=t, size=12)
    s.arrow([(660, 665), (660, 722)], "read references / write history", 672, 698, anchor="start")

    s.group(850, 725, 400, 180, "Deployment (configuration files)", "deploy")
    s.box(870, 760, 170, 125, ["render.yaml:", "backend + built UI", "(Python 3.11.9)"], "deploy", title="Render", size=12)
    s.box(1060, 760, 170, 125, ["vercel.json:", "frontend only,", "API on Render"], "deploy", title="Vercel", size=12)
    return s.save("01_system_architecture")


# ------------------------------------------------------------------ 2. Use case diagram
def actor(s, x, y, name):
    s.add(f'<circle cx="{x}" cy="{y}" r="14" fill="#fff" stroke="#111827" stroke-width="1.6"/>')
    s.line([(x, y + 14), (x, y + 52)])
    s.line([(x - 22, y + 28), (x + 22, y + 28)])
    s.line([(x, y + 52), (x - 18, y + 80)])
    s.line([(x, y + 52), (x + 18, y + 80)])
    s.text(x, y - 26, name, size=14, weight="700")


def ellipse(s, cx, cy, rx, ry, label, kind="core"):
    fill, stroke = C[kind]
    s.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
    lines = label.split("\n")
    for i, ln in enumerate(lines):
        s.text(cx, cy + 5 + (i - (len(lines) - 1) / 2) * 17, ln, size=13)


def usecase():
    s = SVG(1180, 860, "ASTRO: Use Case Diagram")
    s.add('<rect x="250" y="60" width="680" height="770" rx="14" fill="none" stroke="#111827" stroke-width="1.6"/>')
    s.text(590, 86, "ASTRO Smart Contract Access Control Auditor", size=15, weight="700")
    actor(s, 110, 300, "Auditor / User")
    actor(s, 1070, 560, "Maintainer")
    s.text(1070, 668, "(local machine or", size=12, italic=True)
    s.text(1070, 684, "admin token)", size=12, italic=True)
    ucs = [
        (430, 140, "Submit Solidity code\n(paste or upload .sol)"),
        (430, 230, "Load a sample contract"),
        (430, 330, "Run access-control audit"),
        (430, 440, "View verdict, risk score\nand severity"),
        (430, 540, "View localization and\nrecommendations"),
        (430, 640, "Inspect ACFGs in\nGraph Inspector"),
        (430, 740, "View scan history"),
    ]
    for cx, cy, lbl in ucs:
        ellipse(s, cx, cy, 145, 38, lbl)
        s.line([(135, 360), (cx - 145, cy)])
    inc = [(790, 250, "Validate syntax\n(structure + grammar)"), (790, 345, "Build and compare\nACFGs (Hungarian)"),
           (790, 440, "Vote with audited\nreferences (Eq. 1)")]
    for cx, cy, lbl in inc:
        ellipse(s, cx, cy, 125, 36, lbl, "api")
        s.arrow([(575, 330), (cx - 125, cy)], dashed=True)
    s.label(622, 293, "«include»")
    s.label(622, 341, "«include»")
    s.label(622, 386, "«include»")
    ellipse(s, 790, 590, 125, 36, "Browse reference\ndatabase", "data")
    ellipse(s, 790, 700, 125, 36, "Add reference entry", "data")
    s.line([(135, 360), (230, 800), (640, 800), (665, 590)])
    s.line([(1040, 620), (915, 700)])
    s.line([(1040, 610), (915, 590)])
    return s.save("02_use_case_diagram")


# ------------------------------------------------------------------ 3. Activity diagram
def diamond(s, cx, cy, w, h, label):
    pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
    s.add(f'<polygon points="{pts}" fill="#fff7ed" stroke="#c2410c" stroke-width="1.6"/>')
    lines = label.split("\n")
    for i, ln in enumerate(lines):
        s.text(cx, cy + 5 + (i - (len(lines) - 1) / 2) * 16, ln, size=12)


def action(s, cx, cy, w, label, kind="core", h=44):
    lines = label.split("\n")
    h = max(h, 18 * len(lines) + 16)
    fill, stroke = C[kind]
    s.add(f'<rect x="{cx - w / 2}" y="{cy - h / 2}" width="{w}" height="{h}" rx="20" fill="{fill}" '
          f'stroke="{stroke}" stroke-width="1.6"/>')
    for i, ln in enumerate(lines):
        s.text(cx, cy + 5 + (i - (len(lines) - 1) / 2) * 17, ln, size=13)


def activity():
    s = SVG(1180, 1380, "ASTRO: Activity Diagram (one audit request)")
    X = 470
    s.add(f'<circle cx="{X}" cy="70" r="12" fill="#111827"/>')
    s.arrow([(X, 82), (X, 108)])
    action(s, X, 132, 360, "Submit Solidity source (paste / upload / sample)", "ui")
    s.arrow([(X, 154), (X, 186)])
    action(s, X, 210, 360, "Validate: structural checks + ANTLR4 grammar")
    s.arrow([(X, 232), (X, 262)])
    diamond(s, X, 300, 200, 76, "Valid\nSolidity?")
    s.arrow([(X + 100, 300), (840, 300)], "no", 720, 292)
    action(s, 940, 300, 200, "Reject: HTTP 400/422\nwith line and message", "warn")
    s.arrow([(X, 338), (X, 372)], "yes", X + 18, 360, anchor="start")
    action(s, X, 396, 400, "Extract contracts, modifiers, functions, state variables")
    s.arrow([(X, 418), (X, 452)])
    action(s, X, 476, 400, "Select candidates: public/external and state-modifying")
    s.arrow([(X, 498), (X, 528)])
    s.add(f'<rect x="60" y="530" width="760" height="600" rx="14" fill="none" stroke="#047857" '
          f'stroke-width="1.4" stroke-dasharray="8 5"/>')
    s.text(75, 552, "For each candidate function", size=13, weight="700", anchor="start", color="#047857")
    action(s, X, 580, 420, "Match references: signature, then name + arity, then family")
    s.arrow([(X, 602), (X, 632)])
    diamond(s, X, 670, 200, 76, "Matching\nreference?")
    s.arrow([(X - 100, 670), (230, 670), (230, 1086), (X - 212, 1086)], "no", 240, 660, anchor="start")
    s.text(145, 860, "INSUFFICIENT_", size=12, weight="700", color="#b45309")
    s.text(145, 876, "REFERENCE", size=12, weight="700", color="#b45309")
    s.text(145, 892, "(not assessed,", size=12, color="#b45309")
    s.text(145, 908, "risk 0)", size=12, color="#b45309")
    s.arrow([(X, 708), (X, 740)], "yes", X + 18, 728, anchor="start")
    action(s, X, 766, 420, "Build target ACFG: inline modifiers/helpers,\nIFNG normalization, prune emit nodes")
    s.arrow([(X, 794), (X, 826)])
    action(s, X, 852, 420, "Per reference: Sim_orig (Hungarian), insert the\nunmatched reference guard IFNG, Sim_patch")
    s.arrow([(X, 880), (X, 912)])
    action(s, X, 936, 420, "Vote (Eq. 1, alpha 0.80): +1 / -1 / 0")
    s.arrow([(X, 958), (X, 990)])
    action(s, X, 1014, 420, "Aggregate votes: VULNERABLE / SAFE / INCONCLUSIVE")
    s.arrow([(X, 1036), (X, 1062)])
    action(s, X, 1086, 420, "Risk score + severity, localization, remediation,\ntx.origin weak-guard note")
    s.arrow([(X, 1130), (X, 1170)])
    action(s, X, 1194, 420, "Contract verdict; save scan to history.json")
    s.arrow([(X, 1216), (X, 1246)])
    action(s, X, 1270, 420, "Return JSON; UI shows results and Graph Inspector", "ui")
    s.arrow([(X, 1292), (X, 1322)])
    s.add(f'<circle cx="{X}" cy="1336" r="13" fill="#fff" stroke="#111827" stroke-width="2"/>'
          f'<circle cx="{X}" cy="1336" r="8" fill="#111827"/>')
    s.arrow([(940, 324), (940, 1336), (X + 16, 1336)])
    return s.save("03_activity_diagram")


# ------------------------------------------------------------------ 4. Sequence diagram
def sequence():
    s = SVG(1340, 1040, "ASTRO: Sequence Diagram (POST /api/analyze)")
    parts = [("User", "ui"), ("React UI", "ui"), ("FastAPI main.py", "api"), ("validate_solidity", "core"),
             ("SolidityExtractor", "core"), ("storage.py", "data"), ("ACFGBuilder", "core"),
             ("SimilarityEngine", "core")]
    xs = [80 + i * 168 for i in range(len(parts))]
    for x, (p, k) in zip(xs, parts):
        s.box(x - 75, 60, 150, 44, [], k)
        s.text(x, 87, p, size=13, weight="700", color=C[k][1])
        s.add(f'<path d="M {x} 104 L {x} 1010" stroke="#9ca3af" stroke-width="1.2" stroke-dasharray="5 5"/>')

    msgs = [
        (0, 1, "paste / upload code, click Run"),
        (1, 2, "POST /api/analyze {source_code}"),
        (2, 3, "validate_solidity(source)"),
        (3, 2, "None, or error -> HTTP 422", True),
        (2, 4, "SolidityExtractor(source)"),
        (4, 2, "contracts, modifiers, candidates", True),
        (2, 5, "get_reference_contracts()"),
        (5, 2, "31 reference entries + ACFGs", True),
        (2, 2, "match_candidate_functions()"),
    ]
    y = 140
    for m in msgs:
        a, b, label = m[0], m[1], m[2]
        ret = len(m) > 3
        if a == b:
            s.arrow([(xs[a], y), (xs[a] + 50, y), (xs[a] + 50, y + 22), (xs[a] + 4, y + 22)])
            s.text(xs[a] + 58, y + 14, label, size=12, anchor="start")
            y += 48
            continue
        s.arrow([(xs[a], y), (xs[b] + (-4 if b > a else 4), y)], dashed=ret)
        s.text((xs[a] + xs[b]) / 2, y - 7, label, size=12)
        y += 42

    loop_top = y - 8
    inner = [
        (2, 6, "build_acfg(candidate)"),
        (6, 2, "target ACFG (IFNG, pruned)", True),
        (2, 7, "evaluate_against_audited_safe(ref) x N"),
        (7, 7, "Hungarian: Sim_orig, patch, Sim_patch"),
        (7, 2, "votes per reference", True),
        (2, 7, "aggregate_votes, risk, remediation, localization"),
        (7, 2, "verdict, risk, severity, fix", True),
    ]
    y += 18
    for m in inner:
        a, b, label = m[0], m[1], m[2]
        ret = len(m) > 3
        if a == b:
            s.arrow([(xs[a], y), (xs[a] + 50, y), (xs[a] + 50, y + 22), (xs[a] + 4, y + 22)])
            s.text(xs[a] - 10, y + 15, label, size=12, anchor="end")
            y += 48
            continue
        s.arrow([(xs[a], y), (xs[b] + (-4 if b > a else 4), y)], dashed=ret)
        s.text((xs[a] + xs[b]) / 2, y - 7, label, size=12)
        y += 42
    s.add(f'<rect x="{xs[2] - 30}" y="{loop_top}" width="{xs[7] - xs[2] + 110}" height="{y - loop_top}" '
          f'fill="none" stroke="#047857" stroke-width="1.4"/>')
    s.add(f'<rect x="{xs[2] - 30}" y="{loop_top}" width="250" height="22" fill="#ecfdf5" stroke="#047857"/>')
    s.text(xs[2] - 22, loop_top + 16, "loop: each matched candidate function", size=12, weight="700",
           anchor="start", color="#047857")
    y += 26
    for m in [(2, 5, "save_history_entry(scan)"), (2, 1, "200 OK: scan JSON", True), (1, 0, "results, Graph Inspector", True)]:
        a, b, label = m[0], m[1], m[2]
        s.arrow([(xs[a], y), (xs[b] + (-4 if b > a else 4), y)], dashed=len(m) > 3)
        s.text((xs[a] + xs[b]) / 2, y - 7, label, size=12)
        y += 42
    return s.save("04_sequence_diagram")


# ------------------------------------------------------------------ 5. Data flow diagram
def process(s, cx, cy, r, num, label):
    s.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#ecfdf5" stroke="#047857" stroke-width="1.6"/>')
    s.text(cx, cy - r + 26, num, size=13, weight="700", color="#047857")
    lines = label.split("\n")
    for i, ln in enumerate(lines):
        s.text(cx, cy + 6 + (i - (len(lines) - 1) / 2) * 16, ln, size=12)


def store(s, x, y, w, ident, label):
    s.add(f'<path d="M {x} {y} L {x + w} {y} M {x} {y + 40} L {x + w} {y + 40} M {x} {y} L {x} {y + 40}" '
          f'stroke="#374151" stroke-width="1.6" fill="none"/>')
    s.add(f'<rect x="{x}" y="{y}" width="46" height="40" fill="#f3f4f6" stroke="#374151" stroke-width="1.6"/>')
    s.text(x + 23, y + 25, ident, size=13, weight="700")
    s.text(x + 56, y + 25, label, size=13, anchor="start")


def dfd():
    s = SVG(1400, 880, "ASTRO: Data Flow Diagram (Level 1)")
    # D1 sits above the processes that read it, so no flow crosses another
    store(s, 820, 80, 420, "D1", "Reference DB (reference_contracts.json)")
    s.box(40, 380, 150, 70, [], "ui")
    s.text(115, 411, "User /", size=14, weight="700", color="#1a56db")
    s.text(115, 429, "Auditor", size=14, weight="700", color="#1a56db")
    P = {1: (330, 280), 2: (610, 280), 3: (890, 280), 4: (1170, 280), 5: (1170, 560), 6: (610, 560)}
    labels = {1: "Validate\ninput", 2: "Extract\nstructure", 3: "Match\nreferences",
              4: "Build ACFG +\nHungarian\nsimilarity", 5: "Vote and\nclassify", 6: "Report and\nrecord"}
    for k, (cx, cy) in P.items():
        process(s, cx, cy, 72, f"{k}.0", labels[k])
    s.arrow([(190, 395), (272, 322)])
    s.label(200, 342, "Solidity source", anchor="end")
    s.arrow([(280, 335), (192, 420)], dashed=True)
    s.label(250, 398, "error message", anchor="start")
    s.arrow([(402, 280), (536, 280)])
    s.label(469, 268, "valid source")
    s.arrow([(682, 280), (816, 280)])
    s.label(749, 268, "candidate functions")
    s.arrow([(962, 280), (1096, 280)])
    s.label(1029, 262, "function +")
    s.label(1029, 302, "matched refs")
    s.arrow([(1170, 352), (1170, 486)])
    s.label(1182, 424, "Sim_orig, Sim_patch", anchor="start")
    s.arrow([(1098, 560), (684, 560)])
    s.label(891, 548, "verdict, votes, risk")
    s.arrow([(540, 575), (192, 445)])
    s.label(300, 568, "report: verdict, risk, severity,")
    s.label(300, 586, "lines, fix, graphs")
    s.arrow([(890, 120), (890, 206)])
    s.label(898, 168, "references", anchor="start")
    s.arrow([(1130, 120), (1150, 210)])
    s.label(1150, 168, "reference ACFGs", anchor="start")
    store(s, 330, 720, 300, "D2", "Scan history (history.json)")
    store(s, 330, 810, 300, "D3", "Sample contracts (samples/*.sol)")
    s.arrow([(610, 632), (520, 718)])
    s.label(574, 690, "scan record", anchor="start")
    s.arrow([(330, 740), (160, 740), (160, 452)], dashed=True)
    s.label(168, 700, "history", anchor="start")
    s.arrow([(330, 830), (100, 830), (100, 452)])
    s.label(108, 800, "sample code", anchor="start")
    return s.save("05_data_flow_diagram")


def export_png(paths):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page(device_scale_factor=2)
        for path in paths:
            with open(path, encoding="utf-8") as f:
                svg = f.read()
            page.set_content(f'<html><body style="margin:0;background:#fff">{svg}</body></html>')
            page.locator("svg").screenshot(path=path[:-4] + ".png")
            print("exported", os.path.basename(path)[:-4] + ".png")
        b.close()


if __name__ == "__main__":
    export_png([architecture(), usecase(), activity(), sequence(), dfd()])
