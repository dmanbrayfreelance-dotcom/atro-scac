import re
from functools import lru_cache
from typing import List, Dict, Any, Optional, Tuple


class Statement:
    def __init__(self, raw_code: str, stmt_type: str, details: Dict[str, Any] = None):
        self.raw_code = raw_code.strip()
        self.stmt_type = stmt_type
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw_code": self.raw_code,
            "stmt_type": self.stmt_type,
            "details": self.details
        }


class FunctionDef:
    def __init__(self, name: str, params: List[Dict[str, str]], visibility: str,
                 mutability: str, modifiers: List[str], body_raw: str,
                 contract_name: str, start_line: int = 1, end_line: int = 1):
        self.name = name
        self.params = params
        self.visibility = visibility
        self.mutability = mutability  # 'view', 'pure', 'payable', 'nonpayable'
        self.modifiers = modifiers
        self.body_raw = body_raw
        self.contract_name = contract_name
        self.start_line = start_line
        self.end_line = end_line
        self.statements: List[Statement] = []
        self.state_writes: List[str] = []
        self.internal_calls: List[str] = []
        self.external_calls: List[str] = []

    @property
    def signature(self) -> str:
        param_types = [p.get("type", "uint256") for p in self.params]
        return f"{self.name}({','.join(param_types)})"

    @property
    def is_externally_callable(self) -> bool:
        return self.visibility in ("public", "external")

    @property
    def is_state_modifying(self) -> bool:
        return self.mutability not in ("view", "pure")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "signature": self.signature,
            "contract_name": self.contract_name,
            "visibility": self.visibility,
            "mutability": self.mutability,
            "modifiers": self.modifiers,
            "params": self.params,
            "is_externally_callable": self.is_externally_callable,
            "is_state_modifying": self.is_state_modifying,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "body_raw": self.body_raw,
            "state_writes": self.state_writes,
            "internal_calls": self.internal_calls,
            "external_calls": self.external_calls,
            "statements": [s.to_dict() for s in self.statements]
        }


class StateVariable:
    def __init__(self, name: str, var_type: str, visibility: str = "internal"):
        self.name = name
        self.var_type = var_type
        self.visibility = visibility
        self.written_by: List[str] = []
        self.guarded_by: List[str] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.var_type,
            "visibility": self.visibility,
            "written_by": list(set(self.written_by)),
            "guarded_by": list(set(self.guarded_by))
        }


class SolidityExtractor:
    """
    Robust Solidity source parser and AST extractor.
    Extracts contracts, state variables, modifiers, functions, and maps their
    structural relationships (calls, state writes, modifier guards).
    """

    def __init__(self, source_code: str):
        self.source_code = source_code
        self.contracts: Dict[str, Dict[str, Any]] = {}
        self.modifiers: Dict[str, Dict[str, Any]] = {}
        self.state_variables: Dict[str, List[StateVariable]] = {}
        self.candidate_functions: List[FunctionDef] = []
        self.all_functions: List[FunctionDef] = []
        self.contract_relationships: Dict[str, List[Dict[str, Any]]] = {}
        self._parse()

    def _strip_comments(self, code: str) -> str:
        # Comments are blanked out (newlines kept) instead of removed, so every character offset in the
        # cleaned code equals its offset in the original source and line numbers stay exact.
        def blank(m):
            return re.sub(r'[^\n]', ' ', m.group(0))
        code = re.sub(r'/\*.*?\*/', blank, code, flags=re.DOTALL)
        code = re.sub(r'//[^\n]*', blank, code)
        return code

    def _parse(self):
        clean_code = self._strip_comments(self.source_code)

        # 1. Extract modifiers globally
        modifier_pattern = re.compile(
            r'modifier\s+([a-zA-Z0-9_]+)\s*(?:\((.*?)\))?\s*\{',
            re.MULTILINE
        )
        for match in modifier_pattern.finditer(clean_code):
            mod_name = match.group(1)
            params_raw = match.group(2) or ""
            start_pos = match.end()
            body = self._extract_balanced_block(clean_code, start_pos - 1)
            self.modifiers[mod_name] = {
                "name": mod_name,
                "params": self._parse_param_list(params_raw),
                "body": body,
                "guarded_functions": []
            }

        # 2. Extract Contracts
        contract_pattern = re.compile(
            r'\b(contract|abstract\s+contract|library|interface)\s+([a-zA-Z0-9_]+)(?:\s+is\s+([^{]+))?\s*\{',
            re.MULTILINE
        )
        for match in contract_pattern.finditer(clean_code):
            kind = match.group(1).strip()
            name = match.group(2).strip()
            inherits = [b.strip() for b in match.group(3).split(",")] if match.group(3) else []
            start_pos = match.end()
            contract_body = self._extract_balanced_block(clean_code, start_pos - 1)

            # Calculate contract start line in original source
            start_line = self.source_code[:match.start()].count('\n') + 1

            self.contracts[name] = {
                "kind": kind,
                "name": name,
                "inherits": inherits,
                "body": contract_body,
                "start_line": start_line
            }

            if "interface" not in kind:
                # Extract state variables
                state_vars = self._parse_state_variables(contract_body)
                self.state_variables[name] = state_vars

                # Extract functions
                self._parse_contract_functions(name, contract_body, state_vars, body_offset=start_pos)

                # Build relationships for this contract
                self._build_relationships(name)

    def _extract_balanced_block(self, text: str, open_brace_pos: int) -> str:
        depth = 0
        in_string = False
        string_char = ''
        i = open_brace_pos

        while i < len(text):
            c = text[i]
            if in_string:
                if c == '\\':
                    i += 2
                    continue
                elif c == string_char:
                    in_string = False
            else:
                if c in ("'", '"'):
                    in_string = True
                    string_char = c
                elif c == '{':
                    depth += 1
                elif c == '}':
                    depth -= 1
                    if depth == 0:
                        return text[open_brace_pos + 1:i]
            i += 1
        return text[open_brace_pos + 1:]

    def _parse_param_list(self, raw_params: str) -> List[Dict[str, str]]:
        params = []
        if not raw_params or not raw_params.strip():
            return params
        for part in raw_params.split(","):
            part = part.strip()
            if not part:
                continue
            tokens = part.split()
            clean_tokens = [t for t in tokens if t not in ("memory", "calldata", "storage")]
            if len(clean_tokens) >= 2:
                params.append({"type": clean_tokens[0], "name": clean_tokens[-1]})
            elif len(clean_tokens) == 1:
                params.append({"type": clean_tokens[0], "name": ""})
        return params

    @staticmethod
    def _top_level_text(body: str) -> str:
        """Contract body with every nested {...} block (function/modifier/constructor/struct/enum bodies)
        replaced by ';', so only top-level declarations remain. Local variables are therefore never
        mistaken for state variables."""
        out, depth, i, n = [], 0, 0, len(body)
        while i < n:
            c = body[i]
            if c in ('"', "'"):
                j = i + 1
                while j < n and body[j] != c:
                    j += 2 if body[j] == "\\" else 1
                if depth == 0:
                    out.append(body[i:j + 1])
                i = j + 1
                continue
            if c == "{":
                depth += 1
                if depth == 1:
                    out.append(";")
            elif c == "}":
                depth = max(0, depth - 1)
            elif depth == 0:
                out.append(c)
            i += 1
        return "".join(out)

    _NON_VARIABLE_KEYWORDS = ("function", "modifier", "event", "struct", "enum", "constructor", "error",
                              "using", "receive", "fallback", "pragma", "import")
    _VISIBILITY = ("public", "private", "internal")

    def _parse_state_variables(self, body: str) -> List[StateVariable]:
        state_vars = []
        for decl in self._top_level_text(body).split(";"):
            decl = re.sub(r'\s+', ' ', decl).strip()
            if not decl or decl.split(" ")[0].split("(")[0] in self._NON_VARIABLE_KEYWORDS:
                continue
            decl = re.split(r'=(?!>)', decl, maxsplit=1)[0].strip()  # drop initializer (keep mapping '=>')
            if decl.startswith("mapping"):
                # greedy match handles nested mappings: mapping(address => mapping(address => uint))
                m = re.match(r'^mapping\s*\(.*\)\s*((?:\w+\s+)*)(\w+)$', decl)
                if m:
                    mods = m.group(1).split()
                    vis = next((v for v in mods if v in self._VISIBILITY), "internal")
                    state_vars.append(StateVariable(m.group(2), "mapping", vis))
                continue
            # <type>[arrays] <modifiers...> <name>; type may be elementary or a user-defined type
            m = re.match(r'^((?:address(?: payable)?|u?int\d*|bool|bytes\d*|string|[A-Za-z_]\w*)(?:\[[^\]]*\])*)'
                         r'((?: \w+)*) (\w+)$', decl)
            if m:
                mods = m.group(2).split()
                vis = next((v for v in mods if v in self._VISIBILITY), "internal")
                state_vars.append(StateVariable(m.group(3), m.group(1), vis))
        return state_vars

    def _parse_contract_functions(self, contract_name: str, body: str, state_vars: List[StateVariable],
                                  body_offset: int = 0):
        fn_pattern = re.compile(
            r'\bfunction\s+([a-zA-Z0-9_]+)\s*\((.*?)\)\s*([^{;]*)(?:\{|;)',
            re.MULTILINE | re.DOTALL
        )

        for match in fn_pattern.finditer(body):
            fn_name = match.group(1).strip()
            raw_params = match.group(2).strip()
            attrs_raw = match.group(3).strip()

            visibility = "public"
            if re.search(r'\bexternal\b', attrs_raw):
                visibility = "external"
            elif re.search(r'\bpublic\b', attrs_raw):
                visibility = "public"
            elif re.search(r'\binternal\b', attrs_raw):
                visibility = "internal"
            elif re.search(r'\bprivate\b', attrs_raw):
                visibility = "private"

            mutability = "nonpayable"
            if re.search(r'\bview\b', attrs_raw):
                mutability = "view"
            elif re.search(r'\bpure\b', attrs_raw):
                mutability = "pure"
            elif re.search(r'\bpayable\b', attrs_raw):
                mutability = "payable"

            clean_attrs = re.sub(
                r'\b(public|external|internal|private|view|pure|payable|virtual|override)\b',
                '',
                attrs_raw
            )
            clean_attrs = re.sub(r'returns\s*\([^)]*\)', '', clean_attrs)
            modifiers = [m.strip() for m in re.findall(r'[a-zA-Z0-9_]+(?:\([^)]*\))?', clean_attrs) if m.strip()]

            end_match = match.end()
            if body[end_match - 1] == '{':
                fn_body = self._extract_balanced_block(body, end_match - 1)
            else:
                fn_body = ""

            # Exact line numbers from this match's own offset. Comments are blanked (not removed), so offsets
            # in the cleaned contract body map 1:1 onto the original source. Previously the first textual
            # occurrence of "function <name>" was used, so `withdraw` could get the lines of `withdrawAll`.
            abs_start = body_offset + match.start()
            abs_end = body_offset + end_match + len(fn_body)  # closing '}' (or ';' for bodiless declarations)
            start_line = self.source_code[:abs_start].count('\n') + 1
            end_line = self.source_code[:abs_end].count('\n') + 1

            params = self._parse_param_list(raw_params)
            fn_obj = FunctionDef(
                name=fn_name,
                params=params,
                visibility=visibility,
                mutability=mutability,
                modifiers=modifiers,
                body_raw=fn_body,
                contract_name=contract_name,
                start_line=start_line,
                end_line=end_line
            )

            # Track modifiers applied
            for mod in modifiers:
                mod_name = mod.split('(')[0].strip()
                if mod_name in self.modifiers:
                    self.modifiers[mod_name]["guarded_functions"].append(fn_name)

            # Parse statements
            fn_obj.statements = self._parse_statements(fn_body)

            # Analyze state writes and calls
            for sv in state_vars:
                # Check if this function modifies this state variable
                # name / name[k] / name[k][j] followed by an assignment operator (not a comparison), or ++/--
                name = re.escape(sv.name)
                pattern = (rf'(?<![\w.]){name}\s*(?:\[[^\]]*\]\s*)*(?:=(?!=)|\+=|-=|\*=|/=|\+\+|--|\.(?:push|pop)\s*\()'
                           rf'|\bdelete\s+{name}\b')
                if re.search(pattern, fn_body):
                    fn_obj.state_writes.append(sv.name)
                    sv.written_by.append(fn_name)
                    if modifiers:
                        sv.guarded_by.extend(modifiers)

            # Detect external calls
            for call_kw in (".transfer(", ".send(", ".call{", ".call(", "IERC20("):
                if call_kw in fn_body:
                    fn_obj.external_calls.append(call_kw)

            self.all_functions.append(fn_obj)
            if fn_obj.is_externally_callable and fn_obj.is_state_modifying:
                self.candidate_functions.append(fn_obj)

        # Internal call relationships, resolved after *all* functions of the contract are known
        # (previously only functions declared earlier in the file were visible).
        contract_fns = [f for f in self.all_functions if f.contract_name == contract_name]
        for fn_obj in contract_fns:
            fn_obj.internal_calls = [
                other.name for other in contract_fns
                if other.name != fn_obj.name and re.search(rf'(?<![\w.]){re.escape(other.name)}\s*\(', fn_obj.body_raw)
            ]

    def _build_relationships(self, contract_name: str):
        rels = []
        c_funcs = [f for f in self.all_functions if f.contract_name == contract_name]
        c_state_vars = self.state_variables.get(contract_name, [])

        for fn in c_funcs:
            # Modifiers applied
            for mod in fn.modifiers:
                rels.append({
                    "source": fn.name,
                    "target": mod,
                    "type": "APPLIES_MODIFIER",
                    "description": f"Function `{fn.name}` is guarded by modifier `{mod}`."
                })
            # State writes
            for sw in fn.state_writes:
                rels.append({
                    "source": fn.name,
                    "target": sw,
                    "type": "MODIFIES_STATE",
                    "description": f"Function `{fn.name}` mutates state variable `{sw}`."
                })
            # External calls
            for ec in fn.external_calls:
                rels.append({
                    "source": fn.name,
                    "target": ec.replace("(", "").strip(),
                    "type": "EXTERNAL_CALL",
                    "description": f"Function `{fn.name}` performs external call `{ec}`."
                })
            # Internal calls
            for ic in fn.internal_calls:
                rels.append({
                    "source": fn.name,
                    "target": ic,
                    "type": "CALLS_INTERNAL",
                    "description": f"Function `{fn.name}` invokes internal routine `{ic}`."
                })

        self.contract_relationships[contract_name] = rels

    def _parse_statements(self, code_block: str) -> List[Statement]:
        statements = []
        if not code_block or not code_block.strip():
            return statements

        chunks = self._split_statements(code_block)
        for chunk in chunks:
            chunk = chunk.strip()
            if not chunk:
                continue

            if chunk.startswith("require(") or chunk.startswith("require ("):
                inner = self._extract_parenthesized_content(chunk, "require")
                parts = self._split_comma_args(inner)
                cond = parts[0] if parts else inner
                err = parts[1] if len(parts) > 1 else ""
                statements.append(Statement(chunk, "REQUIRE", {
                    "condition": cond,
                    "error": err,
                    "is_guard": self._is_access_control_condition(cond)
                }))

            elif chunk.startswith("assert(") or chunk.startswith("assert ("):
                inner = self._extract_parenthesized_content(chunk, "assert")
                statements.append(Statement(chunk, "ASSERT", {
                    "condition": inner,
                    "is_guard": self._is_access_control_condition(inner)
                }))

            elif chunk.startswith("if (") or chunk.startswith("if("):
                cond = self._extract_parenthesized_content(chunk, "if")
                body_idx = chunk.find(")")
                rest = chunk[body_idx + 1:].strip() if body_idx != -1 else ""
                statements.append(Statement(chunk, "IF_BLOCK", {
                    "condition": cond,
                    "inner_body": rest,
                    "is_guard": self._is_access_control_condition(cond)
                }))

            elif chunk.startswith("emit ") or chunk.startswith("emit("):
                statements.append(Statement(chunk, "EMIT", {"event": chunk}))

            elif chunk.startswith("return ") or chunk == "return" or chunk.startswith("return;"):
                statements.append(Statement(chunk, "RETURN", {"expr": chunk}))

            elif chunk.startswith("revert(") or chunk.startswith("revert ") or chunk == "revert;":
                statements.append(Statement(chunk, "REVERT", {"reason": chunk}))

            elif re.match(r'^\(?[^=]*\)?\s*=\s*[\w.\[\]()]+\.call\s*[{(]', chunk):
                # `(bool ok, ) = to.call{value: x}("")`: a low-level external call whose result is
                # captured, not a state assignment.
                statements.append(Statement(chunk, "CALL_EXTERNAL", {
                    "call": chunk,
                    "is_transfer": True,
                    "modifies_state": True
                }))

            elif any(op in chunk for op in ("=", "+=", "-=", "*=", "/=")):
                statements.append(Statement(chunk, "STATE_ASSIGN", {
                    "assignment": chunk,
                    "modifies_state": True
                }))

            elif any(call in chunk for call in (".transfer(", ".send(", ".call{", ".call(")):
                statements.append(Statement(chunk, "CALL_EXTERNAL", {
                    "call": chunk,
                    "is_transfer": True,
                    "modifies_state": True
                }))

            else:
                statements.append(Statement(chunk, "EXPR", {"code": chunk}))

        return statements

    def _split_statements(self, block: str) -> List[str]:
        statements = []
        current = []
        depth_paren = 0
        depth_brace = 0
        in_string = False
        string_char = ''

        i = 0
        while i < len(block):
            c = block[i]
            if in_string:
                current.append(c)
                if c == '\\':
                    i += 1
                    if i < len(block):
                        current.append(block[i])
                elif c == string_char:
                    in_string = False
            else:
                if c in ('"', "'"):
                    in_string = True
                    string_char = c
                    current.append(c)
                elif c == '(':
                    depth_paren += 1
                    current.append(c)
                elif c == ')':
                    depth_paren -= 1
                    current.append(c)
                elif c == '{':
                    depth_brace += 1
                    current.append(c)
                elif c == '}':
                    depth_brace -= 1
                    current.append(c)
                    # A '}' closes a statement only if it ends a block, not call options such as
                    # `addr.call{value: x}("")` where the expression continues.
                    rest = block[i + 1:].lstrip()
                    continues_expr = rest[:1] in ("(", ".", ")", ",", ";") or rest.startswith("else")
                    if depth_brace == 0 and depth_paren == 0 and not continues_expr:
                        statements.append(''.join(current).strip())
                        current = []
                elif c == ';' and depth_brace == 0 and depth_paren == 0:
                    current.append(c)
                    statements.append(''.join(current).strip())
                    current = []
                else:
                    current.append(c)
            i += 1

        if current:
            rem = ''.join(current).strip()
            if rem:
                statements.append(rem)
        return statements

    def _extract_parenthesized_content(self, text: str, prefix: str) -> str:
        idx = text.find(prefix)
        if idx == -1:
            return ""
        open_pos = text.find("(", idx)
        if open_pos == -1:
            return ""
        depth = 0
        for i in range(open_pos, len(text)):
            if text[i] == '(':
                depth += 1
            elif text[i] == ')':
                depth -= 1
                if depth == 0:
                    return text[open_pos + 1:i].strip()
        return text[open_pos + 1:].strip()

    def _split_comma_args(self, text: str) -> List[str]:
        args = []
        current = []
        depth = 0
        in_str = False
        str_c = ''
        for c in text:
            if in_str:
                current.append(c)
                if c == str_c:
                    in_str = False
            else:
                if c in ('"', "'"):
                    in_str = True
                    str_c = c
                    current.append(c)
                elif c in ('(', '[', '{'):
                    depth += 1
                    current.append(c)
                elif c in (')', ']', '}'):
                    depth -= 1
                    current.append(c)
                elif c == ',' and depth == 0:
                    args.append(''.join(current).strip())
                    current = []
                else:
                    current.append(c)
        if current:
            args.append(''.join(current).strip())
        return args

    def _is_access_control_condition(self, cond: str) -> bool:
        return is_access_control_condition(cond)

    def get_contract_summary(self, contract_name: str) -> Dict[str, Any]:
        """
        Returns structural representation of contract, state variables, and relationships.
        """
        state_vars = [sv.to_dict() for sv in self.state_variables.get(contract_name, [])]
        rels = self.contract_relationships.get(contract_name, [])
        c_funcs = [
            f.to_dict() for f in self.all_functions if f.contract_name == contract_name
        ]
        return {
            "contract_name": contract_name,
            "state_variables": state_vars,
            "relationships": rels,
            "functions": c_funcs,
            "modifiers": [
                {"name": name, "guarded_functions": data.get("guarded_functions", [])}
                for name, data in self.modifiers.items()
            ]
        }


# ---------------------------------------------------------------------------
# Access-control condition detection (shared by extractor and graph builder)
# ---------------------------------------------------------------------------
# tx.origin is deliberately NOT accepted: `require(tx.origin == owner)` can be bypassed by phishing (SWC-115).
# Such checks are reported separately as weak guards (is_tx_origin_check).
_SENDER_RE = re.compile(r'^(msg\.sender|_msgsender\(\))$')
_AUTH_CALL_RE = re.compile(
    r'\b(hasrole|hasanyrole|isowner|isadmin|isauthorized|isauthorised|_checkowner|_checkrole|cancall)\s*\('
)
_SENDER_ANYWHERE_RE = re.compile(r'msg\.sender|_msgsender\(\)')
_TX_ORIGIN_AUTH_RE = re.compile(r'tx\.origin\s*(==|!=)|(==|!=)\s*tx\.origin|\[\s*tx\.origin\s*\]')
_NON_PRINCIPAL_RE = re.compile(r'^(address\(0\)|0x0*|0|true|false|\d+)$')


def _strip_outer_parens(expr: str) -> str:
    expr = expr.strip()
    while expr.startswith("(") and expr.endswith(")"):
        depth = 0
        balanced_outer = True
        for i, ch in enumerate(expr):
            depth += ch == "("
            depth -= ch == ")"
            if depth == 0 and i < len(expr) - 1:
                balanced_outer = False
                break
        if not balanced_outer:
            break
        expr = expr[1:-1].strip()
    return expr


def is_access_control_condition(cond: str) -> bool:
    """
    True only for conditions that authorize the *caller*:
      * caller identity compared (== / !=) with a principal, e.g. msg.sender == owner, owner() != _msgSender()
      * role/ownership helper calls, e.g. hasRole(R, msg.sender), isOwner(), _checkOwner()
      * boolean permission lookups keyed by the caller, e.g. authorized[msg.sender]
    Merely mentioning msg.sender (balances[msg.sender] >= x, transfers, msg.value checks) is NOT authorization.
    """
    if not cond:
        return False
    c = re.sub(r'\s+', ' ', cond.strip().lower())
    if _AUTH_CALL_RE.search(c):
        return True
    if not _SENDER_ANYWHERE_RE.search(c):
        return False
    for atom in re.split(r'&&|\|\|', c):
        atom = _strip_outer_parens(atom)
        m = re.match(r'^(.+?)\s*(==|!=)\s*(.+)$', atom)
        if m:
            left, right = _strip_outer_parens(m.group(1)), _strip_outer_parens(m.group(3))
            for a, b in ((left, right), (right, left)):
                if _SENDER_RE.match(a) and not _NON_PRINCIPAL_RE.match(b) and not _SENDER_ANYWHERE_RE.search(b):
                    return True
            continue
        # Bare boolean permission lookup keyed by caller: authorized[msg.sender] (not negated, no comparison)
        if re.match(r'^[a-z_]\w*\s*\[\s*(msg\.sender|_msgsender\(\))\s*\]$', atom):
            return True
    return False


def is_tx_origin_check(cond: str) -> bool:
    """True for identity checks based on tx.origin (e.g. require(tx.origin == owner)): weak, phishable guard."""
    return bool(cond) and bool(_TX_ORIGIN_AUTH_RE.search(cond.lower()))


# Module-level statement parser reused for modifier bodies (the parsing helpers hold no instance state).
def parse_statements(code_block: str) -> List[Statement]:
    return SolidityExtractor._parse_statements(object.__new__(SolidityExtractor), code_block)


# ---------------------------------------------------------------------------
# Solidity input validation (lightweight structural check, no compiler needed)
# ---------------------------------------------------------------------------
MAX_SOURCE_BYTES = 200_000


def validate_solidity(source: str) -> Optional[str]:
    """Return a user-facing error message if `source` is not analysable Solidity, else None."""
    if not source or not source.strip():
        return "Solidity source code cannot be empty."
    if len(source.encode("utf-8", errors="ignore")) > MAX_SOURCE_BYTES:
        return f"Source exceeds the {MAX_SOURCE_BYTES // 1000} KB analysis limit."

    # Single pass: drop comments and string literals while checking bracket balance.
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: List[Tuple[str, int]] = []
    code_chars: List[str] = []
    i, n, line = 0, len(source), 1
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            end = source.find("*/", i + 2)
            if end == -1:
                return f"Unterminated block comment starting on line {line}."
            line += source.count("\n", i, end)
            i = end + 2
            continue
        if ch in ('"', "'"):
            j = i + 1
            while j < n and source[j] != ch:
                if source[j] == "\\":
                    j += 1
                elif source[j] == "\n":
                    return f"Unterminated string literal on line {line}."
                j += 1
            if j >= n:
                return f"Unterminated string literal on line {line}."
            code_chars.append('""')
            i = j + 1
            continue
        if ch in "([{":
            stack.append((ch, line))
        elif ch in ")]}":
            if not stack or stack[-1][0] != pairs[ch]:
                return f"Syntax error: unexpected '{ch}' on line {line}."
            stack.pop()
        code_chars.append(ch)
        i += 1
    if stack:
        opener, at = stack[-1]
        return f"Syntax error: '{opener}' opened on line {at} is never closed."

    code = "".join(code_chars)
    if not re.search(r'\b(contract|library|interface)\s+[A-Za-z_]\w*[^{;]*\{', code):
        return "No Solidity contract, library or interface declaration was found."

    # Grammar check with the solidity-parser library (ANTLR4 Solidity grammar).
    result = grammar_check(source)
    if result["status"] == "invalid":
        line, col, msg = result["errors"][0]
        return f"Syntax error on line {line}, column {col + 1}: {msg}"
    return None


# ---------------------------------------------------------------------------
# Grammar-based syntax validation (solidity-parser / ANTLR4 Solidity grammar)
# ---------------------------------------------------------------------------
# Only the library's ANTLR lexer + parser are used (a full parse of the source unit). Its AST builder is
# not used: it raises on valid constructs such as `addr.call{value: x}("")`, and its `strict` flag does
# not turn syntax errors into exceptions. The existing extractor still builds the function model.
GRAMMAR_ENGINE = "solidity-parser 0.1.1 (ANTLR4 Solidity grammar)"
# Newer syntax that this grammar predates. Sources using it are not rejected on grammar errors; the
# structural checks above still apply and the response reports that the grammar check was skipped.
_UNSUPPORTED_SYNTAX_RE = re.compile(
    r'\busing\s*\{[^}]*\bas\s*[^\w\s]'      # user-defined operators (0.8.19)
    r'|\btransient\b'                       # transient storage (0.8.27)
    r'|\blayout\s+at\b'                     # custom storage layout (0.8.29)
)

try:
    from antlr4 import InputStream, CommonTokenStream
    from antlr4.error.ErrorListener import ErrorListener
    from solidity_parser.solidity_antlr4.SolidityLexer import SolidityLexer
    from solidity_parser.solidity_antlr4.SolidityParser import SolidityParser

    class _CollectErrors(ErrorListener):
        def __init__(self):
            super().__init__()
            self.errors: List[Tuple[int, int, str]] = []

        def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
            self.errors.append((line, column, msg if len(msg) <= 160 else msg[:157] + "..."))

    GRAMMAR_AVAILABLE = True
except Exception:  # library missing: fall back to the structural checks only
    GRAMMAR_AVAILABLE = False


@lru_cache(maxsize=16)
def grammar_check(source: str) -> Dict[str, Any]:
    """
    Parse `source` with the Solidity grammar. Returns {engine, status, errors} where status is
    'valid', 'invalid', 'unsupported_syntax' (grammar errors, but the source uses syntax newer than the
    grammar, so it is not rejected) or 'unavailable' (library not installed).
    """
    if not GRAMMAR_AVAILABLE:
        return {"engine": GRAMMAR_ENGINE, "status": "unavailable", "errors": []}
    listener = _CollectErrors()
    lexer = SolidityLexer(InputStream(source))
    lexer.removeErrorListeners()
    lexer.addErrorListener(listener)
    parser = SolidityParser(CommonTokenStream(lexer))
    parser.removeErrorListeners()
    parser.addErrorListener(listener)
    parser.sourceUnit()
    if not listener.errors:
        status = "valid"
    elif _UNSUPPORTED_SYNTAX_RE.search(source):
        status = "unsupported_syntax"
    else:
        status = "invalid"
    return {"engine": GRAMMAR_ENGINE, "status": status, "errors": listener.errors[:5]}


# ---------------------------------------------------------------------------
# Reference function matching
# ---------------------------------------------------------------------------
_TYPE_ALIASES = {"uint": "uint256", "int": "int256", "byte": "bytes1"}

# Functionally equivalent privileged-operation names. A generic synonym table (not tied to any sample):
# a target is only compared with references that implement the same kind of operation.
FUNCTION_FAMILIES = {
    "ownership": {"transferownership", "setowner", "changeowner", "updateowner"},
    "withdraw": {"withdraw", "withdrawfunds", "withdrawall", "withdraweth", "withdrawether",
                 "emergencywithdraw", "withdrawtreasury", "withdrawbalance"},
    "rescue": {"transferanyerc20token", "recovererc20", "rescuetokens", "rescuetoken", "recovertokens", "sweep",
               "sweeptokens", "rescueerc20"},
    "mint": {"mint", "mintto", "minttokens"},
    "burn": {"burn", "burnfrom"},
    "pause": {"pause", "unpause", "setpaused", "setpause", "togglepause"},
    "fee": {"setfee", "updatefee", "setfees", "setfeebps", "setprotocolfee", "changefee", "setfeeto"},
    "role": {"setrole", "grantrole", "revokerole", "setadmin", "changeadmin", "addadmin", "removeadmin"},
    "escrow_refund": {"refund"},
    "escrow_release": {"release"},
    "upgrade": {"upgradeto", "upgradetoandcall", "setimplementation"},
    "destroy": {"kill", "destroy", "selfdestruct"},
    "deposit": {"deposit"},
    "ownership_renounce": {"renounceownership"},
}
_NAME_TO_FAMILY = {name: fam for fam, names in FUNCTION_FAMILIES.items() for name in names}

# Leading camelCase verb -> family (e.g. refundToBuyer, withdrawFunds, upgradeImplementation).
# Restricted to verbs that denote privileged operations; user verbs (claim, deposit, vote, stake...) are absent.
_VERB_TO_FAMILY = {
    "refund": "escrow_refund", "release": "escrow_release", "withdraw": "withdraw", "mint": "mint",
    "burn": "burn", "pause": "pause", "unpause": "pause", "upgrade": "upgrade", "kill": "destroy",
    "destroy": "destroy", "rescue": "rescue", "recover": "rescue", "sweep": "rescue",
}


def function_family(name: str) -> Optional[str]:
    """Privileged-operation family of a function name (exact synonym first, then leading verb)."""
    if not name:
        return None
    fam = _NAME_TO_FAMILY.get(name.lower())
    if fam:
        return fam
    verb = re.match(r'^_*([a-z]+)', name)
    return _VERB_TO_FAMILY.get(verb.group(1)) if verb else None


def _normalize_signature(sig: str) -> Tuple[str, Tuple[str, ...]]:
    sig = sig.strip().lower()
    name, _, rest = sig.partition("(")
    params = []
    for p in rest.rstrip(")").split(","):
        tokens = [t for t in p.split() if t not in ("memory", "calldata", "storage", "payable")]
        if tokens:
            params.append(_TYPE_ALIASES.get(tokens[0], tokens[0]))
    return name.strip(), tuple(params)


def match_candidate_functions(
    candidates: List[FunctionDef],
    reference_entries: List[Dict[str, Any]]
) -> List[Tuple[FunctionDef, List[Dict[str, Any]]]]:
    """
    Tiered matching; only the best non-empty tier is kept:
      1. identical normalized signature
      2. identical name and same parameter count
      3. same privileged-operation family (FUNCTION_FAMILIES)
    Functions with no counterpart get an empty list (=> INSUFFICIENT_REFERENCE), never the whole DB.
    """
    matches = []
    for cand in candidates:
        c_name, c_params = _normalize_signature(cand.signature)
        c_family = function_family(cand.name)
        tiers: Dict[int, List[Dict[str, Any]]] = {1: [], 2: [], 3: []}
        for ref in reference_entries:
            r_name, r_params = _normalize_signature(ref.get("signature") or f"{ref.get('function_name', '')}()")
            if (r_name, r_params) == (c_name, c_params):
                tiers[1].append(ref)
            elif r_name == c_name and len(r_params) == len(c_params):
                tiers[2].append(ref)
            elif c_family and function_family(ref.get("function_name", "")) == c_family:
                tiers[3].append(ref)
        best = next((tiers[t] for t in (1, 2, 3) if tiers[t]), [])
        matches.append((cand, best))
    return matches
