"""
Build function-level labels for the SmartBugs-curated `access_control` set from its own inline annotations
(`// <yes> <report> ACCESS_CONTROL` marks the next line as vulnerable). Function boundaries come from the
ANTLR4 Solidity grammar parse tree (solidity-parser), not from the ASTRO extractor or detector.

  VULNERABLE      a function/modifier containing an annotated line (confirmed positive, from SmartBugs)
  SAFE_ASSUMED    every other function: SmartBugs only marks vulnerable lines, so these negatives are an
                  ASSUMPTION, not confirmed. No function in this set is a confirmed negative.

Also checks exact and near-duplicate overlap between every SmartBugs function and (a) all reference sources,
(b) all other bundled test contracts.

Usage: python Codes/docs/build_smartbugs_labels.py
"""
import glob
import hashlib
import json
import os
import re
import sys

CODES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CODES, "backend"))
SB_DIR = os.path.join(CODES, "test_contracts", "smartbugs_access_control")
LABELS = os.path.join(CODES, "test_contracts", "labels_smartbugs.json")

from antlr4 import InputStream, CommonTokenStream, ParseTreeWalker  # noqa: E402
from solidity_parser.solidity_antlr4.SolidityLexer import SolidityLexer  # noqa: E402
from solidity_parser.solidity_antlr4.SolidityParser import SolidityParser  # noqa: E402
from solidity_parser.solidity_antlr4.SolidityListener import SolidityListener  # noqa: E402
import storage  # noqa: E402
from extractor import SolidityExtractor  # noqa: E402


class _Collect(SolidityListener):
    def __init__(self):
        self.units = []  # (kind, name, start_line, end_line, contract)
        self.contract = None

    def enterContractDefinition(self, ctx):
        self.contract = ctx.identifier().getText()

    def enterFunctionDefinition(self, ctx):
        name = ctx.functionDescriptor().getText()
        name = re.sub(r'^function', '', name) or "<fallback>"
        self.units.append(("function", name, ctx.start.line, ctx.stop.line, self.contract))

    def enterModifierDefinition(self, ctx):
        self.units.append(("modifier", ctx.identifier().getText(), ctx.start.line, ctx.stop.line, self.contract))


def parse_units(src):
    parser = SolidityParser(CommonTokenStream(SolidityLexer(InputStream(src))))
    parser.removeErrorListeners()
    listener = _Collect()
    ParseTreeWalker().walk(listener, parser.sourceUnit())
    return listener.units


def norm_tokens(code):
    code = re.sub(r'/\*.*?\*/', ' ', code, flags=re.S)
    code = re.sub(r'//[^\n]*', ' ', code)
    return re.findall(r'[A-Za-z_]\w*|\d+|[^\s\w]', code)


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def function_bodies(src):
    try:
        return {f.name: f.body_raw for f in SolidityExtractor(src).all_functions if f.body_raw.strip()}
    except Exception:
        return {}


def main():
    files = sorted(glob.glob(os.path.join(SB_DIR, "*.sol")))
    contracts, notes = {}, {}
    for path in files:
        src = open(path, encoding="utf-8").read()
        lines = src.split("\n")
        vuln_lines = [i + 2 for i, l in enumerate(lines) if "<yes> <report> ACCESS_CONTROL" in l]  # 1-based next line
        units = parse_units(src)
        labels, outside = {}, []
        for kind, name, s, e, contract in units:
            if kind == "function":
                labels.setdefault(name, "SAFE_ASSUMED")
        for ln in vuln_lines:
            hit = [u for u in units if u[2] <= ln <= u[3]]
            if not hit:
                outside.append(ln)
                continue
            kind, name, *_ = min(hit, key=lambda u: u[3] - u[2])  # innermost unit
            if kind == "function":
                labels[name] = "VULNERABLE"
            else:  # vulnerable modifier: every function using it is vulnerable
                for k2, n2, s2, e2, c2 in units:
                    if k2 == "function" and re.search(rf'\b{re.escape(name)}\b', "\n".join(lines[s2 - 1:s2 + 1])):
                        labels[n2] = "VULNERABLE"
        rel = os.path.relpath(path, CODES).replace("\\", "/")
        contracts[rel] = labels
        if outside:
            notes[rel] = f"annotated line(s) {outside} are outside any function (e.g. a state variable)"

    # ---- overlap checks (exact + near-duplicate, token Jaccard >= 0.8) ----
    ref_bodies = []
    for r in storage.get_reference_contracts():
        src = r.get("source_code", "")
        if not re.search(r'\b(contract|library)\s+\w+', src):
            src = f"contract W {{\n{src}\n}}"
        for n, b in function_bodies(src).items():
            ref_bodies.append((f"ref:{r['id']}::{n}", norm_tokens(b)))
    other = [p for p in glob.glob(os.path.join(CODES, "test_contracts", "**", "*.sol"), recursive=True)
             if os.path.dirname(p) != SB_DIR] + glob.glob(os.path.join(CODES, "data", "samples", "*.sol"))
    for p in other:
        for n, b in function_bodies(open(p, encoding="utf-8").read()).items():
            ref_bodies.append((f"test:{os.path.basename(p)}::{n}", norm_tokens(b)))
    overlaps = []
    for path in files:
        for n, b in function_bodies(open(path, encoding="utf-8").read()).items():
            tb = norm_tokens(b)
            if len(tb) < 6:
                continue  # trivial one-liners (e.g. `owner = msg.sender;`) are not meaningful duplicates
            for other_id, ob in ref_bodies:
                j = jaccard(tb, ob)
                if tb == ob or j >= 0.8:
                    overlaps.append({"smartbugs": f"{os.path.basename(path)}::{n}", "other": other_id,
                                     "exact": tb == ob, "jaccard": round(j, 3)})

    n_vuln = sum(v == "VULNERABLE" for l in contracts.values() for v in l.values())
    n_neg = sum(v == "SAFE_ASSUMED" for l in contracts.values() for v in l.values())
    out = {
        "_doc": ("SmartBugs-curated dataset/access_control (commit 230e649123477eff332742a59a1c7cc6dc286cab, "
                 "Apache-2.0). Labels built ONLY from the dataset's inline '<yes> <report> ACCESS_CONTROL' "
                 "annotations, before any ASTRO run on these files. VULNERABLE = confirmed by the dataset; "
                 "SAFE_ASSUMED = not annotated (assumed negative, NOT confirmed). Function boundaries from the "
                 "ANTLR4 grammar parse tree. Never used for design or tuning."),
        "confirmed_positive_functions": n_vuln,
        "assumed_negative_functions": n_neg,
        "confirmed_negative_functions": 0,
        "annotation_notes": notes,
        "overlap_check": {"method": "exact token sequence or token-set Jaccard >= 0.8 against all reference "
                                    "sources and all other bundled test/sample contracts",
                          "overlaps": overlaps},
        "contracts": contracts,
    }
    with open(LABELS, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"{len(files)} contracts, {n_vuln} confirmed vulnerable, {n_neg} assumed-safe functions")
    print("notes:", notes)
    print("overlaps:", overlaps)
    print("labels sha256:", hashlib.sha256(open(LABELS, "rb").read()).hexdigest())


if __name__ == "__main__":
    main()
