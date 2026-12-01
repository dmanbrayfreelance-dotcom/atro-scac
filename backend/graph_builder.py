import networkx as nx
from typing import List, Dict, Any, Tuple, Optional
from collections import deque
import re

from extractor import FunctionDef, Statement, parse_statements, is_access_control_condition


class ACFGNode:
    def __init__(self, node_id: int, node_type: str, code: str,
                 is_guard: bool = False, reads_sender: bool = False,
                 modifies_state: bool = False, caller_scoped: bool = False):
        self.id = node_id
        self.type = node_type  # 'ENTRY', 'IF', 'REVERT', 'ENDIF', 'STATE_ASSIGN', 'CALL_EXTERNAL', 'RETURN', 'EXPR'
        self.code = code
        self.is_guard = is_guard
        self.reads_sender = reads_sender
        self.modifies_state = modifies_state
        # True when the node checks or writes state keyed by the caller (e.g. balances[msg.sender]):
        # the operation only concerns the caller's own funds/data, not contract-wide state.
        self.caller_scoped = caller_scoped

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "code": self.code,
            "is_guard": self.is_guard,
            "reads_sender": self.reads_sender,
            "modifies_state": self.modifies_state,
            "caller_scoped": self.caller_scoped
        }


_CALLER_KEY_RE = re.compile(r'\[\s*(msg\.sender|_msgSender\(\)|tx\.origin)\s*\]')


def _mark_caller_scoped(node: "ACFGNode") -> None:
    if node.type == "IF" and not node.is_guard:
        node.caller_scoped = bool(_CALLER_KEY_RE.search(node.code))
    elif node.type == "STATE_ASSIGN":
        lhs = re.split(r'(?<![=!<>])(?:\+|-|\*|/)?=(?!=)', node.code, maxsplit=1)[0]
        node.caller_scoped = bool(_CALLER_KEY_RE.search(lhs))


class ACFGBuilder:
    """
    Builds Attribute Control Flow Graphs (ACFG) for Solidity functions.
    Handles modifier inlining, If-Form Node Group (IFNG) normalization,
    pruning of non-access-control noise (emits/logs) with edge reconnection,
    sequential BFS re-indexing, and preserves comprehensive transformation metadata.
    """

    def __init__(self, modifiers_db: Dict[str, Dict[str, Any]] = None,
                 functions_db: Optional[Dict[str, FunctionDef]] = None):
        self.modifiers_db = modifiers_db or {}
        # Internal/private functions available for one-level helper inlining (e.g. _checkOwner()).
        self.functions_db = functions_db or {}

    def build_acfg(self, func: FunctionDef) -> Dict[str, Any]:
        """
        Constructs the ACFG for a given function definition with transformation summaries.
        """
        G = nx.DiGraph()
        node_counter = 0

        # Transformation tracking
        pruning_summary = {
            "removed_emits": [],
            "removed_noise": [],
            "reconnected_edges": 0
        }
        normalization_summary = {
            "inlined_modifiers": list(func.modifiers),
            "inlined_calls": list(func.internal_calls),
            "ifng_node_groups": []
        }

        # 1. Create ENTRY node
        entry_node = ACFGNode(
            node_id=node_counter,
            node_type="ENTRY",
            code=f"ENTRY {func.signature}",
            is_guard=False,
            reads_sender=False,
            modifies_state=False
        )
        G.add_node(entry_node.id, data=entry_node)
        node_counter += 1
        current_tail = entry_node.id

        # 2. Inline modifiers and internal authorization helpers (function-level normalization)
        inlined_statements, inlined_helpers = self._inline_modifiers(func)
        normalization_summary["inlined_calls"] = inlined_helpers

        # 3. Process statements into CFG with IFNG normalization
        for stmt in inlined_statements:
            current_tail, node_counter = self._add_statement_to_graph(
                G, stmt, current_tail, node_counter, normalization_summary
            )

        # 4. Add final RETURN node if not terminated
        return_node = ACFGNode(
            node_id=node_counter,
            node_type="RETURN",
            code="RETURN",
            is_guard=False,
            reads_sender=False,
            modifies_state=False
        )
        G.add_node(return_node.id, data=return_node)
        G.add_edge(current_tail, return_node.id)
        node_counter += 1

        # 4b. Node attribute: caller-scoped state checks/writes, then transfers whose amount is debited
        #     from caller-keyed state (pull-payment data flow: balances[msg.sender] -= x; send(x)).
        all_nodes = [d["data"] for _, d in G.nodes(data=True) if d.get("data") is not None]
        for node in all_nodes:
            _mark_caller_scoped(node)
        debited = set()
        for node in all_nodes:
            if node.type != "STATE_ASSIGN":
                continue
            parts = re.split(r'(?<![=!<>])(?:\+|-|\*|/)?=(?!=)', node.code, maxsplit=1)
            lhs, rhs = (parts[0], parts[-1]) if len(parts) == 2 else ("", "")
            if node.caller_scoped:
                # balances[msg.sender] -= amount  -> amount is debited from the caller
                debited |= set(re.findall(r'[A-Za-z_]\w*', rhs)) - {"msg", "sender", "value"}
            elif _CALLER_KEY_RE.search(rhs):
                # uint256 amt = credits[msg.sender] -> amt is read from the caller's own balance
                names = re.findall(r'[A-Za-z_]\w*', lhs)
                if names:
                    debited.add(names[-1])
        for node in all_nodes:
            if node.type == "CALL_EXTERNAL" and debited:
                m = re.search(r'(?:\.transfer|\.send)\s*\((.*)\)|value\s*:\s*([^}]*)\}', node.code)
                amount = (m.group(1) or m.group(2)) if m else ""
                node.caller_scoped = bool(set(re.findall(r'[A-Za-z_]\w*', amount)) & debited)

        # 5. Apply ASTRO Pruning Rules (remove emits & noise, reconnect control edges cleanly)
        G, pruning_summary = self._apply_pruning_rules(G, pruning_summary)

        # 6. Sequential BFS reordering
        graph_dict = self._reorder_graph_bfs(G, root_id=0)
        graph_dict["pruning_summary"] = pruning_summary
        graph_dict["normalization_summary"] = normalization_summary
        graph_dict["state_writes"] = func.state_writes
        graph_dict["external_calls"] = func.external_calls
        graph_dict["localization"] = {
            "function_name": func.name,
            "signature": func.signature,
            "start_line": func.start_line,
            "end_line": func.end_line
        }

        return graph_dict

    def _inline_modifiers(self, func: FunctionDef) -> List[Statement]:
        pre_statements = []
        post_statements = []

        for mod_call in func.modifiers:
            mod_match = re.match(r'([a-zA-Z0-9_]+)(?:\((.*?)\))?', mod_call.strip())
            if not mod_match:
                continue
            mod_name = mod_match.group(1)
            mod_args_raw = mod_match.group(2) or ""

            if mod_name in self.modifiers_db:
                mod_def = self.modifiers_db[mod_name]
                mod_body = mod_def.get("body", "")
                mod_stmts = self._extract_modifier_stmts(mod_body, mod_name, mod_args_raw)
                pre_statements.extend(mod_stmts)
            else:
                if mod_name == "onlyOwner":
                    pre_statements.append(Statement(
                        "require(msg.sender == owner, \"Ownable: caller is not the owner\")",
                        "REQUIRE",
                        {
                            "condition": "msg.sender == owner",
                            "error": "\"Ownable: caller is not the owner\"",
                            "is_guard": True
                        }
                    ))
                elif mod_name == "onlyRole":
                    role_arg = mod_args_raw.strip() if mod_args_raw else "DEFAULT_ADMIN_ROLE"
                    pre_statements.append(Statement(
                        f"require(hasRole({role_arg}, msg.sender), \"AccessControl: unauthorized\")",
                        "REQUIRE",
                        {
                            "condition": f"hasRole({role_arg}, msg.sender)",
                            "error": "\"AccessControl: unauthorized\"",
                            "is_guard": True
                        }
                    ))
                elif re.match(r'^only[A-Z_]', mod_name):
                    # Unresolvable (imported) `onlyX` modifier: normalized, by the near-universal Solidity
                    # naming convention, to a caller check against principal X. Similarity still decides.
                    principal = mod_name[4:].lstrip("_")
                    principal = principal[:1].lower() + principal[1:]
                    pre_statements.append(Statement(
                        f"require(msg.sender == {principal}, \"{mod_name}\")",
                        "REQUIRE",
                        {
                            "condition": f"msg.sender == {principal}",
                            "error": f"\"{mod_name}\"",
                            "is_guard": True
                        }
                    ))
                elif mod_name == "whenNotPaused":
                    pre_statements.append(Statement(
                        "require(!paused, \"Pausable: paused\")",
                        "REQUIRE",
                        {
                            "condition": "!paused",
                            "error": "\"Pausable: paused\"",
                            "is_guard": False
                        }
                    ))
                elif "auth" in mod_name.lower():
                    pre_statements.append(Statement(
                        "require(msg.sender == owner, \"UNAUTHORIZED\")",
                        "REQUIRE",
                        {
                            "condition": "msg.sender == owner",
                            "error": "\"UNAUTHORIZED\"",
                            "is_guard": True
                        }
                    ))

        pre_statements, inlined_in_modifiers = self._resolve_helper_calls(pre_statements, func)
        pre_statements = [s for s in pre_statements if self._is_check(s)]
        body_statements, inlined_helpers = self._resolve_helper_calls(func.statements, func)
        return pre_statements + body_statements + post_statements, inlined_in_modifiers + inlined_helpers

    _CHECK_TYPES = ("REQUIRE", "ASSERT")

    def _is_check(self, s: Statement) -> bool:
        return s.stmt_type in self._CHECK_TYPES or (
            s.stmt_type == "IF_BLOCK" and "revert" in s.details.get("inner_body", "").lower())

    def _resolve_helper_calls(self, statements: List[Statement], func: FunctionDef) -> Tuple[List[Statement], List[str]]:
        """
        One-level interprocedural normalization (used for function bodies and modifier bodies): a bare
        call statement to an internal/private helper (e.g. `_checkOwner();`) is replaced by the helper's
        checks (require/assert/if-revert). Calls recognised as authorization calls (`_checkOwner()`,
        `_checkRole(r)`) whose helper is unresolved, or resolved but without a direct check (it delegates
        to an overload), become an equivalent guard check. No recursion, no full interprocedural analysis.
        """
        out: List[Statement] = []
        inlined: List[str] = []
        for stmt in statements:
            m = re.match(r'^([A-Za-z_]\w*)\s*\((.*)\)\s*;?$', stmt.raw_code, re.DOTALL) if stmt.stmt_type == "EXPR" else None
            if not m:
                out.append(stmt)
                continue
            name = m.group(1)
            helper = self.functions_db.get(name)
            if helper is not None and helper is not func and helper.visibility in ("internal", "private"):
                checks = [s for s in helper.statements if self._is_check(s)]
                if checks:
                    out.extend(checks)
                    inlined.append(name)
                    continue
            if is_access_control_condition(stmt.raw_code.rstrip(";")):
                call = stmt.raw_code.rstrip(";").strip()
                out.append(Statement(f"require({call})", "REQUIRE",
                                     {"condition": call, "error": "\"unauthorized\"", "is_guard": True}))
                inlined.append(name)
                continue
            out.append(stmt)
        return out, inlined

    def _extract_modifier_stmts(self, body: str, mod_name: str, args_raw: str) -> List[Statement]:
        """
        Function-level normalization: inline the modifier's checks that run before the placeholder `_`.
        Reuses the extractor's statement parser, so require/assert and if(...) revert forms are all
        normalized into the same IFNG later.
        """
        clean = re.sub(r'/\*.*?\*/', '', body, flags=re.DOTALL)
        clean = re.sub(r'//.*', '', clean)
        pre_placeholder = re.split(r'(?<![\w.])_\s*;', clean, maxsplit=1)[0]
        # Keep checks and bare calls (e.g. OpenZeppelin's `_checkOwner();`); calls are resolved later and
        # anything that does not resolve to a check is dropped.
        return [
            s for s in parse_statements(pre_placeholder)
            if self._is_check(s)
            or (s.stmt_type == "EXPR" and re.match(r'^[A-Za-z_]\w*\s*\(.*\)\s*;?$', s.raw_code, re.DOTALL))
        ]

    def _add_statement_to_graph(self, G: nx.DiGraph, stmt: Statement,
                                tail_id: int, counter: int,
                                norm_summary: Dict[str, Any]) -> Tuple[int, int]:
        code = stmt.raw_code
        reads_sender = "msg.sender" in code or "tx.origin" in code or "_msgSender()" in code
        modifies_state = stmt.details.get("modifies_state", False) or \
                         any(op in code for op in ("=", "+=", "-=", "*=", "transfer(", "send("))

        if stmt.stmt_type in ("REQUIRE", "ASSERT"):
            cond = stmt.details.get("condition", code)
            is_guard = bool(stmt.details.get("is_guard", False)) or is_access_control_condition(cond)

            err = stmt.details.get("error", "Revert")

            if_id = counter
            revert_id = counter + 1
            endif_id = counter + 2

            # IF node
            if_node = ACFGNode(
                node_id=if_id,
                node_type="IF",
                code=f"IF ({cond})",
                is_guard=is_guard,
                reads_sender=reads_sender,
                modifies_state=False
            )
            G.add_node(if_node.id, data=if_node)
            G.add_edge(tail_id, if_node.id)

            # REVERT node
            revert_node = ACFGNode(
                node_id=revert_id,
                node_type="REVERT",
                code=f"REVERT {err}".strip(),
                is_guard=is_guard,
                reads_sender=reads_sender,
                modifies_state=False
            )
            G.add_node(revert_node.id, data=revert_node)
            G.add_edge(if_node.id, revert_node.id)

            # ENDIF node
            endif_node = ACFGNode(
                node_id=endif_id,
                node_type="ENDIF",
                code="ENDIF",
                is_guard=is_guard,
                reads_sender=False,
                modifies_state=False
            )
            G.add_node(endif_node.id, data=endif_node)
            G.add_edge(if_node.id, endif_node.id)

            norm_summary["ifng_node_groups"].append({
                "original_statement": code,
                "condition": cond,
                "if_node_id": if_id,
                "revert_node_id": revert_id,
                "endif_node_id": endif_id,
                "is_guard": is_guard
            })

            return endif_node.id, counter + 3

        elif stmt.stmt_type == "IF_BLOCK":
            is_guard = stmt.details.get("is_guard", False)
            cond = stmt.details.get("condition", "cond")
            inner_body = stmt.details.get("inner_body", "")

            if "revert" in inner_body.lower():
                if_id = counter
                revert_id = counter + 1
                endif_id = counter + 2

                if_node = ACFGNode(
                    node_id=if_id,
                    node_type="IF",
                    code=f"IF ({cond})",
                    is_guard=is_guard,
                    reads_sender=reads_sender,
                    modifies_state=False
                )
                G.add_node(if_node.id, data=if_node)
                G.add_edge(tail_id, if_node.id)

                revert_node = ACFGNode(
                    node_id=revert_id,
                    node_type="REVERT",
                    code="REVERT",
                    is_guard=is_guard,
                    reads_sender=reads_sender,
                    modifies_state=False
                )
                G.add_node(revert_node.id, data=revert_node)
                G.add_edge(if_node.id, revert_node.id)

                endif_node = ACFGNode(
                    node_id=endif_id,
                    node_type="ENDIF",
                    code="ENDIF",
                    is_guard=is_guard,
                    reads_sender=False,
                    modifies_state=False
                )
                G.add_node(endif_node.id, data=endif_node)
                G.add_edge(if_node.id, endif_node.id)

                norm_summary["ifng_node_groups"].append({
                    "original_statement": code,
                    "condition": cond,
                    "if_node_id": if_id,
                    "revert_node_id": revert_id,
                    "endif_node_id": endif_id,
                    "is_guard": is_guard
                })

                return endif_node.id, counter + 3
            else:
                generic_node = ACFGNode(
                    node_id=counter,
                    node_type="EXPR",
                    code=code,
                    is_guard=False,
                    reads_sender=reads_sender,
                    modifies_state=modifies_state
                )
                G.add_node(generic_node.id, data=generic_node)
                G.add_edge(tail_id, generic_node.id)
                return generic_node.id, counter + 1

        elif stmt.stmt_type == "EMIT":
            emit_node = ACFGNode(
                node_id=counter,
                node_type="EMIT",
                code=code,
                is_guard=False,
                reads_sender=False,
                modifies_state=False
            )
            G.add_node(emit_node.id, data=emit_node)
            G.add_edge(tail_id, emit_node.id)
            return emit_node.id, counter + 1

        elif stmt.stmt_type == "CALL_EXTERNAL":
            call_node = ACFGNode(
                node_id=counter,
                node_type="CALL_EXTERNAL",
                code=code,
                is_guard=False,
                reads_sender=reads_sender,
                modifies_state=True
            )
            G.add_node(call_node.id, data=call_node)
            G.add_edge(tail_id, call_node.id)
            return call_node.id, counter + 1

        elif stmt.stmt_type == "STATE_ASSIGN":
            assign_node = ACFGNode(
                node_id=counter,
                node_type="STATE_ASSIGN",
                code=code,
                is_guard=False,
                reads_sender=reads_sender,
                modifies_state=True
            )
            G.add_node(assign_node.id, data=assign_node)
            G.add_edge(tail_id, assign_node.id)
            return assign_node.id, counter + 1

        elif stmt.stmt_type == "RETURN":
            ret_node = ACFGNode(
                node_id=counter,
                node_type="RETURN",
                code=code,
                is_guard=False,
                reads_sender=False,
                modifies_state=False
            )
            G.add_node(ret_node.id, data=ret_node)
            G.add_edge(tail_id, ret_node.id)
            return ret_node.id, counter + 1

        else:
            expr_node = ACFGNode(
                node_id=counter,
                node_type="EXPR",
                code=code,
                is_guard=False,
                reads_sender=reads_sender,
                modifies_state=modifies_state
            )
            G.add_node(expr_node.id, data=expr_node)
            G.add_edge(tail_id, expr_node.id)
            return expr_node.id, counter + 1

    def _apply_pruning_rules(self, G: nx.DiGraph, pruning_summary: Dict[str, Any]) -> Tuple[nx.DiGraph, Dict[str, Any]]:
        nodes_to_prune = []
        for n, d in G.nodes(data=True):
            data: ACFGNode = d.get("data")
            if data and data.type == "EMIT":
                nodes_to_prune.append((n, data.code))

        for n, code in nodes_to_prune:
            preds = list(G.predecessors(n))
            succs = list(G.successors(n))
            for p in preds:
                for s in succs:
                    if p != s:
                        G.add_edge(p, s)
                        pruning_summary["reconnected_edges"] += 1
            G.remove_node(n)
            pruning_summary["removed_emits"].append(code)

        return G, pruning_summary

    def _reorder_graph_bfs(self, G: nx.DiGraph, root_id: int = 0) -> Dict[str, Any]:
        if root_id not in G:
            root_id = list(G.nodes())[0] if G.nodes() else 0

        visited = set()
        queue = deque([root_id])
        visited.add(root_id)
        bfs_order = []

        while queue:
            curr = queue.popleft()
            bfs_order.append(curr)
            for neighbor in sorted(G.successors(curr)):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        for n in G.nodes():
            if n not in visited:
                bfs_order.append(n)
                visited.add(n)

        old_to_new = {old: new for new, old in enumerate(bfs_order)}

        reordered_nodes = []
        for old_id in bfs_order:
            node_data: ACFGNode = G.nodes[old_id].get("data")
            if node_data:
                node_dict = node_data.to_dict()
                node_dict["id"] = old_to_new[old_id]
                reordered_nodes.append(node_dict)

        reordered_edges = []
        for u, v in G.edges():
            if u in old_to_new and v in old_to_new:
                reordered_edges.append([old_to_new[u], old_to_new[v]])

        return {
            "nodes": reordered_nodes,
            "edges": reordered_edges
        }

    @staticmethod
    def patch_graph_with_guard(graph_dict: Dict[str, Any], guard_condition: str = "msg.sender == owner",
                               revert_code: Optional[str] = None) -> Dict[str, Any]:
        """
        Two-step comparison, step 2: insert an access-control IFNG (IF -> REVERT / ENDIF) after ENTRY.
        `guard_condition` / `revert_code` are taken from the reference's own guard IFNG when available.
        """
        orig_nodes = graph_dict.get("nodes", [])
        orig_edges = graph_dict.get("edges", [])

        if not orig_nodes:
            return graph_dict

        reads_sender = bool(re.search(r'msg\.sender|_msgSender\(\)|tx\.origin', guard_condition))
        entry_node = orig_nodes[0]
        patched_nodes = [entry_node]
        patched_nodes.append({
            "id": 1,
            "type": "IF",
            "code": f"IF ({guard_condition})",
            "is_guard": True,
            "reads_sender": reads_sender,
            "modifies_state": False
        })
        patched_nodes.append({
            "id": 2,
            "type": "REVERT",
            "code": revert_code or "REVERT \"Unauthorized: caller is not authorized\"",
            "is_guard": True,
            "reads_sender": reads_sender,
            "modifies_state": False
        })
        patched_nodes.append({
            "id": 3,
            "type": "ENDIF",
            "code": "ENDIF",
            "is_guard": True,
            "reads_sender": False,
            "modifies_state": False
        })

        shift = 3
        for node in orig_nodes[1:]:
            new_node = dict(node)
            new_node["id"] = node["id"] + shift
            patched_nodes.append(new_node)

        patched_edges = [
            [0, 1],
            [1, 2],
            [1, 3]
        ]

        for u, v in orig_edges:
            if u == 0:
                patched_edges.append([3, v + shift])
            else:
                patched_edges.append([u + shift, v + shift])

        return {
            "nodes": patched_nodes,
            "edges": patched_edges,
            "pruning_summary": graph_dict.get("pruning_summary", {}),
            "normalization_summary": graph_dict.get("normalization_summary", {})
        }
