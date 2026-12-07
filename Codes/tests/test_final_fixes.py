"""
Regression tests for the corrections made in the final round:
  F1  tx.origin is not accepted as authorization and is reported as a weak guard
  F2  exact function line numbers when names overlap (withdraw / withdrawAll) and with comments
  F3  grammar-based syntax validation (solidity-parser / ANTLR4) rejects invalid code with balanced brackets
  F4  Graph Inspector data: the API returns the matched reference's own graph and provenance, never the target's
  F5  reference database provenance classes
Run: python -m pytest Codes/tests -q
"""
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

import storage  # noqa: E402
import main  # noqa: E402
from extractor import SolidityExtractor, grammar_check, is_tx_origin_check, validate_solidity  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(main.app)
H = "// SPDX-License-Identifier: MIT\npragma solidity ^0.8.0;\n"


def analyze(src):
    r = client.post("/api/analyze", json={"source_code": src, "filename": "t.sol"})
    assert r.status_code == 200, r.text
    return {f["function_name"]: f for f in r.json()["function_results"]}, r.json()


# ---------------- F1 tx.origin ----------------
TX_ORIGIN_SRC = H + """contract TxWallet {
    address public owner;
    constructor() { owner = msg.sender; }
    function transferOwnership(address newOwner) public {
        require(tx.origin == owner, "not owner");
        owner = newOwner;
    }
}"""


def test_tx_origin_is_weak_guard_not_authorization():
    assert is_tx_origin_check("tx.origin == owner") and is_tx_origin_check("owner != tx.origin")
    assert not is_tx_origin_check("msg.sender == owner")
    fns, _ = analyze(TX_ORIGIN_SRC)
    fn = fns["transferOwnership"]
    assert fn["verdict"] == "VULNERABLE"
    assert fn["target_has_guard"] is False
    assert fn["weak_guards"] == ['require(tx.origin == owner, "not owner")']
    assert fn["vulnerability_localization"]["weak_guards"] == fn["weak_guards"]
    assert "tx.origin" in fn["secure_remediation"]["actionable_steps"][0]


def test_tx_origin_in_modifier_is_reported():
    src = H + """contract M { address owner;
      modifier onlyOrigin() { require(tx.origin == owner); _; }
      function setOwner(address o) public onlyOrigin { owner = o; } }"""
    fns, _ = analyze(src)
    assert fns["setOwner"]["weak_guards"] == ["require(tx.origin == owner)"]


# ---------------- F2 line numbers ----------------
def test_overlapping_function_names_get_their_own_lines():
    src = H + """contract V {
    mapping(address => uint) balances;
    // function withdraw() appears in this comment first
    function withdrawAll() public {
        balances[msg.sender] = 0;
    }
    /* multi-line
       comment */
    function withdraw(uint a) public {
        balances[msg.sender] -= a;
    }
}"""
    fns = {f.name: f for f in SolidityExtractor(src).all_functions}
    assert (fns["withdrawAll"].start_line, fns["withdrawAll"].end_line) == (6, 8)
    assert (fns["withdraw"].start_line, fns["withdraw"].end_line) == (11, 13)


def test_same_name_in_two_contracts_gets_distinct_lines():
    src = H + "contract A {\n function kill() public { x = 1; }\n uint x;\n}\ncontract B {\n uint y;\n function kill() public { y = 2; }\n}\n"
    lines = sorted(f.start_line for f in SolidityExtractor(src).all_functions if f.name == "kill")
    assert lines == [4, 9]


# ---------------- F3 grammar validation ----------------
@pytest.mark.parametrize("src", [
    H + "contract A { function f() public { uint x = ; } }",       # missing expression
    H + "contract A { uint x; function f() public { x = 1 } }",      # missing semicolon
    H + "contract A { funtion f() public { } }",                    # misspelled keyword
    H + "contract A { function f() public { x == = 2; } }",         # broken operator
])
def test_balanced_but_invalid_solidity_is_rejected(src):
    assert grammar_check(src)["status"] == "invalid"
    r = client.post("/api/analyze", json={"source_code": src})
    assert r.status_code == 422
    assert "Syntax error on line" in r.json()["detail"]


@pytest.mark.parametrize("src", [
    H + "contract A { error E(uint a); uint x; function f() public { unchecked { x++; } if (x > 9) revert E(x); } }",
    H + "contract A { function f() public { (bool ok,) = msg.sender.call{value: 1}(\"\"); require(ok); } receive() external payable {} }",
])
def test_modern_valid_syntax_is_accepted(src):
    assert grammar_check(src)["status"] == "valid"
    assert validate_solidity(src) is None


def test_unsupported_newer_syntax_is_reported_not_rejected():
    src = H.replace("^0.8.0", "^0.8.19") + (
        "type T is uint256;\nfunction add(T a, T b) pure returns (T) { return T.wrap(T.unwrap(a) + T.unwrap(b)); }\n"
        "using {add as +} for T global;\ncontract A { uint x; function f(uint v) public { x = v; } }")
    assert grammar_check(src)["status"] == "unsupported_syntax"
    assert validate_solidity(src) is None
    _, body = analyze(src)
    assert body["syntax_validation"]["status"] == "unsupported_syntax"


def test_all_bundled_contracts_pass_grammar_check():
    import glob
    files = glob.glob(os.path.join(ROOT, "test_contracts", "**", "*.sol"), recursive=True) + \
        glob.glob(os.path.join(ROOT, "data", "samples", "*.sol"))
    assert len(files) >= 20
    for f in files:
        with open(f, encoding="utf-8") as fh:
            assert grammar_check(fh.read())["status"] == "valid", f


# ---------------- F4 Graph Inspector data ----------------
def test_api_returns_reference_graph_not_target_graph():
    with open(os.path.join(ROOT, "data", "samples", "vuln_roi_transfer_ownership.sol"), encoding="utf-8") as f:
        fns, body = analyze(f.read())
    assert body["syntax_validation"]["status"] == "valid"
    refs = {r["id"]: r for r in storage.get_reference_contracts()}
    fn = fns["transferOwnership"]
    ref = fn["matched_audited_ref"]
    assert ref["acfg"] == refs[ref["ref_id"]]["acfg"]           # the stored reference graph itself
    assert ref["acfg"]["nodes"] != fn["acfg"]["nodes"]           # never the target graph
    assert ref["reference_class"] in ("audited_library", "upstream_verbatim", "manual_template")
    assert ref["node_mapping_orig"] and ref["node_mapping_patch"]
    assert ref["inserted_guard"]                                  # the IFNG actually inserted in Step 2
    assert fn["patched_acfg"] is not None


def test_unmatched_function_has_no_reference_graph():
    src = H + "contract C { uint votes; function castVote(uint v) public { votes += v; } }"
    fns, _ = analyze(src)
    fn = fns["castVote"]
    assert fn["verdict"] == "INSUFFICIENT_REFERENCE" and fn["risk_assessed"] is False
    assert fn["matched_audited_ref"] is None and fn["patched_acfg"] is None


# ---------------- F5 reference classes ----------------
def test_reference_classes_are_explicit_and_consistent():
    refs = storage.get_reference_contracts()
    classes = {r["reference_class"] for r in refs}
    assert classes <= {"audited_library", "upstream_verbatim", "manual_template", "known_vulnerable", "user_submitted"}
    for r in refs:
        if r["reference_class"] == "audited_library":
            assert r["template_origin"] == "verbatim" and "openzeppelin" in r["source_url"].lower()
            assert r["provenance_note"].startswith("Verbatim")
        if r["reference_class"] == "manual_template":
            assert r["template_origin"] in ("paraphrased", "synthetic")
            assert r["provenance_note"].startswith("Hand-written")
        if r["category"] == "known_vulnerable":
            assert r["reference_class"] == "known_vulnerable"
    ids = [r["id"] for r in refs]
    assert len(ids) == len(set(ids))
