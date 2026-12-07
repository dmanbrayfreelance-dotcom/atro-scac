import numpy as np
import networkx as nx
from scipy.optimize import linear_sum_assignment
from typing import Dict, Any, List, Tuple, Optional
import re

from graph_builder import ACFGBuilder


class ASTROSimilarityEngine:
    """
    Two-step Bipartite Graph Similarity Engine using the Hungarian Algorithm
    (scipy.optimize.linear_sum_assignment) for detecting missing access control guards.
    Evaluates candidates against both audited secure reference templates and known vulnerable patterns.
    """

    ALPHA_THRESHOLD = 0.80   # paper value, not tuned
    EDGE_WEIGHT = 0.20       # share of the control-flow (edge) term in graph similarity; fixed a priori
    IFNG_TYPES = {"IF", "REVERT", "ENDIF"}
    SCOPED_TYPES = {"IF", "STATE_ASSIGN", "CALL_EXTERNAL"}

    @classmethod
    def compute_node_similarity(cls, node_t: Dict[str, Any], node_r: Dict[str, Any]) -> float:
        score = 0.0

        # 1. Type Match (0.35)
        type_t = node_t.get("type", "")
        type_r = node_r.get("type", "")
        if type_t == type_r:
            score += 0.35
        elif {type_t, type_r} <= {"EXPR", "STATE_ASSIGN", "CALL_EXTERNAL"}:
            score += 0.20
        elif {type_t, type_r} <= {"IF", "REQUIRE"}:
            score += 0.25

        # 2. Guard Flag Match (0.25)
        guard_t = node_t.get("is_guard", False)
        guard_r = node_r.get("is_guard", False)
        if guard_t == guard_r:
            score += 0.25

        # 3. Flags: reads_sender, modifies_state, caller_scoped (0.25 total)
        flags_score = 0.0
        for flag in ("reads_sender", "modifies_state", "caller_scoped"):
            if node_t.get(flag, False) == node_r.get(flag, False):
                flags_score += 0.25 / 3
        score += flags_score

        # 4. Token Overlap in code (0.15)
        tokens_t = set(re.findall(r'[a-zA-Z0-9_]+', node_t.get("code", "").lower()))
        tokens_r = set(re.findall(r'[a-zA-Z0-9_]+', node_r.get("code", "").lower()))
        if tokens_t and tokens_r:
            jaccard = len(tokens_t & tokens_r) / len(tokens_t | tokens_r)
            score += 0.15 * jaccard
        else:
            score += 0.05

        # 5. An access-control IFNG and an ordinary validation IFNG are semantically different nodes:
        # halve the score when the guard flag differs on IF/REVERT/ENDIF, so a validation check cannot
        # stand in for a missing authorization check.
        if guard_t != guard_r and (type_t in cls.IFNG_TYPES or type_r in cls.IFNG_TYPES):
            score *= 0.5
        # Same rule for operation scope: a check/write/transfer on the caller's own funds and one on
        # contract-wide funds are different security classes (pull payment vs. privileged withdrawal).
        if node_t.get("caller_scoped", False) != node_r.get("caller_scoped", False) and \
                (type_t in cls.SCOPED_TYPES or type_r in cls.SCOPED_TYPES):
            score *= 0.5

        return min(max(score, 0.0), 1.0)

    @classmethod
    def compute_graph_similarity(
        cls,
        graph_t: Dict[str, Any],
        graph_r: Dict[str, Any]
    ) -> Tuple[float, List[Dict[str, Any]]]:
        nodes_t = graph_t.get("nodes", [])
        nodes_r = graph_r.get("nodes", [])

        if not nodes_t or not nodes_r:
            return 0.0, []

        n_t = len(nodes_t)
        n_r = len(nodes_r)
        dim = max(n_t, n_r)

        cost_matrix = np.ones((dim, dim), dtype=float)
        sim_matrix = np.zeros((dim, dim), dtype=float)

        for i in range(n_t):
            for j in range(n_r):
                sim = cls.compute_node_similarity(nodes_t[i], nodes_r[j])
                sim_matrix[i, j] = sim
                cost_matrix[i, j] = 1.0 - sim

        row_ind, col_ind = linear_sum_assignment(cost_matrix)

        total_sim = 0.0
        node_mapping = []
        t_to_r: Dict[Any, Any] = {}

        for r, c in zip(row_ind, col_ind):
            if r < n_t and c < n_r:
                sim = float(sim_matrix[r, c])
                total_sim += sim
                t_to_r[nodes_t[r].get("id")] = nodes_r[c].get("id")
                node_mapping.append({
                    "target_node_id": nodes_t[r].get("id"),
                    "target_code": nodes_t[r].get("code"),
                    "reference_node_id": nodes_r[c].get("id"),
                    "reference_code": nodes_r[c].get("code"),
                    "similarity": round(sim, 3)
                })
            elif r < n_t:
                node_mapping.append({
                    "target_node_id": nodes_t[r].get("id"),
                    "target_code": nodes_t[r].get("code"),
                    "reference_node_id": None,
                    "reference_code": "UNMATCHED",
                    "similarity": 0.0
                })
            elif c < n_r:
                node_mapping.append({
                    "target_node_id": None,
                    "target_code": "UNMATCHED",
                    "reference_node_id": nodes_r[c].get("id"),
                    "reference_code": nodes_r[c].get("code"),
                    "similarity": 0.0
                })

        # Node term: Dice-style normalisation by the *average* graph size (symmetric GED-style), instead of
        # the larger size, which made any insertion (e.g. the patch IFNG) or size difference dominate.
        node_sim = total_sim / ((n_t + n_r) / 2.0)

        # Edge term: control-flow order consistency of the node mapping, in both directions. An edge u->v is
        # consistent if its mapped endpoints keep the same order (reachability) in the other graph. Unlike
        # strict edge matching this tolerates inserted/missing IFNGs, which the two-step comparison relies on.
        edge_sim = cls._order_consistency(graph_t, graph_r, t_to_r)

        normalized_sim = (1.0 - cls.EDGE_WEIGHT) * node_sim + cls.EDGE_WEIGHT * edge_sim
        return round(float(normalized_sim), 4), node_mapping

    @staticmethod
    def _order_consistency(graph_a: Dict[str, Any], graph_b: Dict[str, Any], a_to_b: Dict[Any, Any]) -> float:
        def reach(graph: Dict[str, Any]) -> Dict[Any, set]:
            g = nx.DiGraph()
            g.add_nodes_from(n.get("id") for n in graph.get("nodes", []))
            g.add_edges_from(tuple(e) for e in graph.get("edges", []))
            return {n: nx.descendants(g, n) for n in g.nodes}

        def directional(edges, mapping, reach_other) -> float:
            ok = total = 0
            for u, v in edges:
                mu, mv = mapping.get(u), mapping.get(v)
                if mu is None or mv is None:
                    continue
                total += 1
                ok += mv in reach_other.get(mu, ())
            return ok / total if total else 1.0

        b_to_a = {v: k for k, v in a_to_b.items()}
        forward = directional(graph_a.get("edges", []), a_to_b, reach(graph_b))
        backward = directional(graph_b.get("edges", []), b_to_a, reach(graph_a))
        return (forward + backward) / 2.0

    @classmethod
    def evaluate_against_audited_safe(
        cls,
        cand_func: Dict[str, Any],
        cand_acfg: Dict[str, Any],
        ref_entry: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Step 1 (sim_orig) and Step 2 (sim_patch) against audited safe template.
        """
        ref_acfg = ref_entry.get("acfg", {})
        guard_code = ref_entry.get("guard_code", "require(msg.sender == owner);")
        guard_type = ref_entry.get("guard_type", "onlyOwner")
        alpha = cls.ALPHA_THRESHOLD

        # Display-only attribute (never used for the decision).
        target_has_guard = any(n.get("is_guard", False) for n in cand_acfg.get("nodes", []))

        # Step 1: sim_orig and node mapping
        sim_orig, mapping_orig = cls.compute_graph_similarity(cand_acfg, ref_acfg)

        # Step 2: find insertion points from the mapping (reference guard IFNGs left unmatched by
        # target guard IFNGs). No insertion point => Sim_patch = 0, exactly as in the paper.
        insert_ifng = cls.find_guard_insert_ifng(cand_acfg, ref_acfg, mapping_orig)
        if insert_ifng:
            patched_acfg = ACFGBuilder.patch_graph_with_guard(cand_acfg, insert_ifng["condition"], insert_ifng["revert_code"])
            sim_patch, mapping_patch = cls.compute_graph_similarity(patched_acfg, ref_acfg)
        else:
            patched_acfg, sim_patch, mapping_patch = None, 0.0, []

        delta_sim = round(sim_patch - sim_orig, 4)

        # Step 3: IEEE TSE ASTRO Eq. (1)
        if sim_patch >= alpha and sim_patch >= sim_orig:
            vote, verdict = 1, "VULNERABLE"
            reason = (f"Inserting the reference `{guard_type}` IFNG raises similarity with audited "
                      f"`{ref_entry.get('function_name')}` to {sim_patch:.2f} (>= alpha {alpha}, from {sim_orig:.2f}): "
                      f"the target appears to lack this access control.")
        elif sim_orig >= alpha and sim_orig > sim_patch:
            vote, verdict = -1, "SAFE"
            reason = (f"Original graph already matches audited `{ref_entry.get('function_name')}` "
                      f"({sim_orig:.2f} >= alpha {alpha}); patching does not improve alignment.")
        else:
            vote, verdict = 0, "INCONCLUSIVE"
            reason = (f"Neither original ({sim_orig:.2f}) nor patched ({sim_patch:.2f}) similarity reaches "
                      f"alpha {alpha}: structurally incompatible with this reference.")

        structural_comparison = (
            f"Sim_orig = {sim_orig:.2f}; "
            + (f"Sim_patch = {sim_patch:.2f} after inserting IFNG `{insert_ifng['condition']}` (delta {delta_sim:+.2f})."
               if insert_ifng else "no unmatched reference guard IFNG, so no patch was applied (Sim_patch = 0).")
        )

        return {
            "ref_id": ref_entry.get("id"),
            "category": "audited_safe",
            "ref_contract": ref_entry.get("contract_name"),
            "ref_function": ref_entry.get("function_name"),
            "ref_guard_type": guard_type,
            "ref_guard_code": guard_code,
            "sim_orig": sim_orig,
            "sim_patch": sim_patch,
            "delta_sim": delta_sim,
            "vote": vote,
            "verdict": verdict,
            "reason": reason,
            "structural_comparison": structural_comparison,
            "target_has_guard": target_has_guard,
            "mapping_orig": mapping_orig,
            "mapping_patch": mapping_patch,
            "patched_acfg": patched_acfg,
            # Reported for display only: the reference IFNG condition actually inserted in Step 2 (None if no patch).
            "inserted_guard": insert_ifng["condition"] if insert_ifng else None
        }

    @staticmethod
    def find_guard_insert_ifng(cand_acfg: Dict[str, Any], ref_acfg: Dict[str, Any],
                               mapping: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
        """
        Lightweight FindInsertPoints: return the reference guard IFNG (condition + revert code) whose
        IF node is not mapped onto a target guard IF node, or None if every reference guard is matched
        (or the reference has no guard at all).
        """
        ref_nodes = {n.get("id"): n for n in ref_acfg.get("nodes", [])}
        tgt_nodes = {n.get("id"): n for n in cand_acfg.get("nodes", [])}
        ref_to_tgt = {m.get("reference_node_id"): m.get("target_node_id") for m in mapping}
        ref_edges = ref_acfg.get("edges", [])
        for rid, rnode in ref_nodes.items():
            if rnode.get("type") != "IF" or not rnode.get("is_guard"):
                continue
            tnode = tgt_nodes.get(ref_to_tgt.get(rid))
            if tnode and tnode.get("type") == "IF" and tnode.get("is_guard"):
                continue
            code = rnode.get("code", "")
            condition = code[4:-1] if code.startswith("IF (") and code.endswith(")") else code
            revert_code = next(
                (ref_nodes[v].get("code") for u, v in ref_edges
                 if u == rid and ref_nodes.get(v, {}).get("type") == "REVERT"),
                None
            )
            return {"condition": condition, "revert_code": revert_code}
        return None

    @classmethod
    def evaluate_against_vulnerable_pattern(
        cls,
        cand_func: Dict[str, Any],
        cand_acfg: Dict[str, Any],
        vuln_entry: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Supplementary evidence only: direct graph similarity with a known exploit pattern.
        This never changes the verdict produced by the audited-reference voting (paper Eq. 1).
        """
        vuln_acfg = vuln_entry.get("acfg", {})
        sim_orig, mapping = cls.compute_graph_similarity(cand_acfg, vuln_acfg)

        is_direct_match = sim_orig >= cls.ALPHA_THRESHOLD

        comparison_notes = (
            f"Supplementary evidence: {int(sim_orig*100)}% similarity (>= alpha) with known exploit pattern "
            f"'{vuln_entry.get('vulnerability_type', 'Missing Access Control')}'. Not used for the verdict."
            if is_direct_match else
            f"Supplementary evidence: {int(sim_orig*100)}% similarity with known exploit pattern "
            f"'{vuln_entry.get('vulnerability_type')}' (below alpha). Not used for the verdict."
        )

        return {
            "ref_id": vuln_entry.get("id"),
            "category": "known_vulnerable",
            "contract_name": vuln_entry.get("contract_name"),
            "function_name": vuln_entry.get("function_name"),
            "vulnerability_type": vuln_entry.get("vulnerability_type", "Missing Access Control"),
            "severity": vuln_entry.get("severity", "Critical"),
            "sim_orig": sim_orig,
            "is_direct_pattern_match": is_direct_match,
            "comparison_notes": comparison_notes,
            "node_mapping": mapping
        }

    @classmethod
    def aggregate_votes(
        cls,
        evaluations: List[Dict[str, Any]]
    ) -> Tuple[str, int, float, Optional[Dict[str, Any]]]:
        """
        Paper aggregation: keep the M non-zero votes; if M is even drop the one with the lowest
        similarity; sum > 0 => VULNERABLE, otherwise SAFE. With M = 0 there is no evidence either way,
        so we report INCONCLUSIVE instead of assuming the function is protected.
        """
        if not evaluations:
            return "INSUFFICIENT_REFERENCE", 0, 0.0, None

        def sim_of(e: Dict[str, Any]) -> float:
            return max(e.get("sim_orig", 0), e.get("sim_patch", 0))

        non_zero_evals = [e for e in evaluations if e.get("vote", 0) != 0]
        if not non_zero_evals:
            best_eval = max(evaluations, key=sim_of)
            return "INCONCLUSIVE", 0, round(sim_of(best_eval), 3), best_eval

        if len(non_zero_evals) % 2 == 0:
            non_zero_evals = sorted(non_zero_evals, key=sim_of)[1:]

        vote_sum = sum(e["vote"] for e in non_zero_evals)
        final_verdict = "VULNERABLE" if vote_sum > 0 else "SAFE"
        supporting = [e for e in non_zero_evals if (e["vote"] > 0) == (vote_sum > 0)]
        best_eval = max(supporting, key=sim_of)
        return final_verdict, vote_sum, round(sim_of(best_eval), 3), best_eval

    @classmethod
    def calculate_risk_score(
        cls,
        function_name: str,
        verdict: str,
        confidence: float,
        best_eval: Optional[Dict[str, Any]],
        evaluations: Optional[List[Dict[str, Any]]] = None
    ) -> Tuple[int, str]:
        """
        Evidence-based risk (function names are not used):
          50 % patched similarity of the strongest supporting reference (how well the
               "guard-added" version matches audited code),
          30 % similarity gain from adding the guard (delta / 0.30, capped at 1),
          20 % vote agreement (positive votes / non-zero votes across matched references).
        SAFE -> 0 / "None". INCONCLUSIVE / INSUFFICIENT_REFERENCE -> 0 / "Not Assessed"
        (the API also sets risk_assessed = false, so 0 is not read as "low risk").
        """
        if verdict == "SAFE":
            return 0, "None"
        if verdict != "VULNERABLE" or not best_eval:
            return 0, "Not Assessed"

        sim_patch = float(best_eval.get("sim_patch", 0.0))
        gain = max(0.0, min(1.0, float(best_eval.get("delta_sim", 0.0)) / 0.30))
        votes = [e.get("vote", 0) for e in (evaluations or [best_eval]) if e.get("vote", 0) != 0]
        agreement = (sum(1 for v in votes if v > 0) / len(votes)) if votes else 1.0

        score = int(round(100 * (0.5 * sim_patch + 0.3 * gain + 0.2 * agreement)))
        score = max(0, min(100, score))
        severity = "Critical" if score >= 85 else "High" if score >= 70 else "Medium" if score >= 50 else "Low"
        return score, severity

    @classmethod
    def generate_remediation(
        cls,
        function_name: str,
        best_eval: Optional[Dict[str, Any]],
        signature: str
    ) -> Dict[str, Any]:
        guard_type = best_eval.get("ref_guard_type", "onlyOwner") if best_eval else "onlyOwner"
        ref_guard_code = best_eval.get("ref_guard_code", "require(msg.sender == owner);") if best_eval else "require(msg.sender == owner);"

        explanation = (
            f"The function `{function_name}` is publicly callable and mutates sensitive state, "
            f"but lacks caller authorization. In the audited reference template (`{(best_eval or {}).get('ref_contract', 'OpenZeppelin')}`), "
            f"this execution path is safeguarded by the `{guard_type}` access control guard. "
            f"Without this check, any unauthenticated external caller can invoke this privileged routine."
        )

        patch_code = (
            f"// Recommended Security Remediation Patch:\n"
            f"// Option 1: Attach standard access control modifier\n"
            f"function {signature} public {guard_type} {{\n"
            f"    // ... existing function implementation ...\n"
            f"}}\n\n"
            f"// Option 2: Add inline caller authentication check\n"
            f"{ref_guard_code}\n"
        )

        actionable_steps = [
            f"Step 1: Import and inherit verified OpenZeppelin Ownable or AccessControl contracts.",
            f"Step 2: Add `{guard_type}` modifier or inline `{ref_guard_code}` at the very beginning of `{function_name}`.",
            f"Step 3: Verify all parameter zero-address validations precede state variable writes."
        ]

        return {
            "explanation": explanation,
            "patch_code": patch_code,
            "recommended_guard": guard_type,
            "actionable_steps": actionable_steps
        }

    @classmethod
    def localize_vulnerability(
        cls,
        cand_func: Dict[str, Any]
    ) -> Dict[str, Any]:
        return {
            "contract_name": cand_func.get("contract_name", "Contract"),
            "function_name": cand_func.get("name", "function"),
            "signature": cand_func.get("signature", ""),
            "start_line": cand_func.get("start_line", 1),
            "end_line": cand_func.get("end_line", 1),
            "missing_guard_location": "Function entry block (before the first state change)",
            "state_writes": cand_func.get("state_writes", []),
            "external_calls": cand_func.get("external_calls", [])
        }
