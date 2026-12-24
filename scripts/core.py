"""FormSy V5.5 standalone. Adapted from v55_core, rule_ir and declarative_extract."""
import ast, hashlib, json, re, yaml
from typing import Dict, Any, Optional, List
ENGINE_VERSION = "formsy-ir-5.5.4-us7.1"
ALLOWED_VERDICTS = {"P","F","U","N","NEEDS_CONTEXT"}
def sha256_text(text):
    return "sha256:"+hashlib.sha256(text.encode()).hexdigest()

def eval_expr(expr: dict, facts: dict) -> bool:
    op = expr["op"]
    if op == "compare_fields":
        a,b=facts[expr["field"]],facts[expr["other"]]
        return {"ge":a>=b, "le":a<=b, "eq":a==b, "gt":a>b, "lt":a<b, "ne":a!=b}[expr["cmp"]]
    if op == "cmp":
        v = facts[expr["field"]]
        t = expr["value"]
        # 严格类型检查：防止 int 2 与 str "2" 或 bool True 与 int 1 混淆
        if type(v) is not type(t):
            return False
        c = expr["cmp"]
        return {
            "eq": v == t, "ne": v != t,
            "lt": v < t, "le": v <= t,
            "gt": v > t, "ge": v >= t,
        }[c]
    if op == "keys_exact":
        return set(facts[expr["field"]]) == set(expr["keys"])
    if op == "set_eq":
        return set(facts[expr["field"]]) == set(facts[expr["target_field"]])
    if op == "all_true":
        return all(x is True for x in facts[expr["field"]])
    if op == "in_set":
        return facts[expr["field"]] in expr["values"]
    if op == "not_in_set":
        return facts[expr["field"]] not in expr["values"]
    if op == "ceil_div_eq":
        w, u = facts[expr["num"]], expr["unit"]
        return type(facts[expr["out"]]) is int and facts[expr["out"]] == (w + u - 1) // u
    if op == "floor_div_eq":
        w, u = facts[expr["num"]], expr["unit"]
        return type(facts[expr["out"]]) is int and facts[expr["out"]] == w // u
    if op == "mul_eq":
        return type(facts[expr["out"]]) is int and facts[expr["out"]] == facts[expr["src"]] * expr["mul"]
    if op == "map_bool":
        expected = expr["on_true"] if facts[expr["cond"]] else expr["on_false"]
        return facts[expr["out"]] == expected
    if op == "luma_proof":
        w, amt = facts[expr["wait"]], facts[expr["amount"]]
        u, b, mul, inc = expr["unit"], expr["bound"], expr["mul"], expr["inc"]
        trig = (amt > b) if expr["cmp"] == "gt" else (amt >= b)
        expected = ((w + u - 1) // u) * mul + (inc if trig else 0)
        return type(facts[expr["out"]]) is int and facts[expr["out"]] == expected
    if op == "override_priority":
        sp = facts.get(expr["special"])
        expected = sp if sp is not None else facts[expr["fallback"]]
        return facts[expr["out"]] == expected
    if op == "and":
        return all(eval_expr(a, facts) for a in expr["args"])
    if op == "or":
        return any(eval_expr(a, facts) for a in expr["args"])
    if op == "not":
        return not eval_expr(expr["arg"], facts)
    raise ValueError(f"Unsupported IR op: {op}")


def _lean_lit(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    return json.dumps(v, ensure_ascii=False)


def _infer_vars(expr: dict, env: dict):
    op = expr["op"]
    if op=="compare_fields":
        env[expr["field"]]=env[expr["other"]]="Int"
    if op == "cmp":
        v = expr["value"]
        tp = "Bool" if isinstance(v, bool) else "Nat" if isinstance(v, int) else "String"
        env[expr["field"]] = tp
    elif op == "keys_exact":
        env[expr["field"]] = "List String"
    elif op == "set_eq":
        env[expr["field"]] = "List String"
        env[expr["target_field"]] = "List String"
    elif op == "all_true":
        env[expr["field"]] = "List Bool"
    elif op in ("in_set", "not_in_set"):
        sample = expr["values"][0]
        env[expr["field"]] = "Nat" if isinstance(sample, int) else "String"
    elif op in ("ceil_div_eq", "floor_div_eq"):
        env[expr["out"]] = "Nat"
        env[expr["num"]] = "Nat"
    elif op == "mul_eq":
        env[expr["out"]] = "Nat"
        env[expr["src"]] = "Nat"
    elif op == "map_bool":
        env[expr["out"]] = "String"
        env[expr["cond"]] = "Bool"
    elif op == "luma_proof":
        env[expr["out"]] = "Nat"
        env[expr["wait"]] = "Nat"
        env[expr["amount"]] = "Nat"
    elif op == "override_priority":
        env[expr["out"]] = "String"
        env[expr["special"]] = "Option String"
        env[expr["fallback"]] = "String"
    elif op in ("and", "or"):
        for a in expr["args"]:
            _infer_vars(a, env)
    elif op == "not":
        _infer_vars(expr["arg"], env)


def compile_expr_to_lean(expr: dict) -> str:
    op = expr["op"]
    if op=="compare_fields":
        cmp={"ge":"≥", "le":"≤", "eq":"=", "ne":"≠","gt":">","lt":"<"}[expr["cmp"]]
        return f"({expr['field']} {cmp} {expr['other']})"
    if op == "cmp":
        sym = {"eq": "=", "ne": "≠", "lt": "<", "le": "≤", "gt": ">", "ge": "≥"}[expr["cmp"]]
        return f"({expr['field']} {sym} {_lean_lit(expr['value'])})"
    if op == "keys_exact":
        ks = ", ".join(_lean_lit(k) for k in expr["keys"])
        return equal_sets(expr["field"],"(["+ks+"] : List String)")
    if op == "set_eq":
        return equal_sets(expr["field"],expr["target_field"])
    if op == "all_true":
        return f"({expr['field']}.all (fun x => x) = true)"
    if op == "in_set":
        vs = ", ".join(_lean_lit(v) for v in expr["values"])
        return f"({expr['field']} ∈ [{vs}])"
    if op == "not_in_set":
        vs = ", ".join(_lean_lit(v) for v in expr["values"])
        return f"(¬ ({expr['field']} ∈ [{vs}]))"
    if op == "ceil_div_eq":
        u = expr["unit"]
        return f"({expr['out']} = ({expr['num']} + {u - 1}) / {u})"
    if op == "floor_div_eq":
        return f"({expr['out']} = {expr['num']} / {expr['unit']})"
    if op == "mul_eq":
        return f"({expr['out']} = {expr['src']} * {expr['mul']})"
    if op == "map_bool":
        return f"({expr['out']} = (if {expr['cond']} then {_lean_lit(expr['on_true'])} else {_lean_lit(expr['on_false'])}))"
    if op == "luma_proof":
        u, b, mul, inc = expr["unit"], expr["bound"], expr["mul"], expr["inc"]
        sym = ">" if expr["cmp"] == "gt" else "≥"
        return f"({expr['out']} = (({expr['wait']} + {u - 1}) / {u}) * {mul} + (if {expr['amount']} {sym} {b} then {inc} else 0))"
    if op == "override_priority":
        return f"({expr['out']} = ({expr['special']}).getD {expr['fallback']})"
    if op == "and":
        return "(" + " ∧ ".join(compile_expr_to_lean(a) for a in expr["args"]) + ")"
    if op == "or":
        return "(" + " ∨ ".join(compile_expr_to_lean(a) for a in expr["args"]) + ")"
    if op == "not":
        return f"(¬ {compile_expr_to_lean(expr['arg'])})"
    raise ValueError(f"Unsupported IR op: {op}")


_SENTINEL = object()


def query_path(doc: Any, path: str) -> Any:
    """
    支持：
    - $.a.b.c
    - $.a.b[0].c
    - $.a[*].id                      -> 返回列表
    - $.edges[?kind=='timeout'].sourceHandle -> 按条件过滤后提取字段
    """
    assert path.startswith("$"), f"JSONPath must start with $: {path}"
    tokens = re.findall(r"\[\?[^\]]+\]|\[\d+\]|\[\*\]|[^.\[\]]+", path[1:])

    def step(curr, idx):
        if idx >= len(tokens):
            return curr
        tok = tokens[idx]
        if tok == "[*]":
            if not isinstance(curr, list):
                return _SENTINEL
            out = []
            for el in curr:
                v = step(el, idx + 1)
                if v is not _SENTINEL:
                    out.append(v)
                else:
                    return _SENTINEL
            return out
        if tok.startswith("[?"):
            if not isinstance(curr, list):
                return _SENTINEL
            m = re.match(r"^\[\?([A-Za-z0-9_]+)==['\"]([^'\"]+)['\"]\]$", tok)
            if not m:
                return _SENTINEL
            fk, fv = m.group(1), m.group(2)
            matched = [el for el in curr if isinstance(el, dict) and str(el.get(fk)) == fv]
            if not matched:
                return _SENTINEL
            vals = [step(el, idx + 1) for el in matched]
            vals = [v for v in vals if v is not _SENTINEL]
            return vals[0] if len(vals) == 1 else vals
        if tok.startswith("[") and tok.endswith("]"):
            i = int(tok[1:-1])
            if not isinstance(curr, list) or i >= len(curr):
                return _SENTINEL
            return step(curr[i], idx + 1)
        if not isinstance(curr, dict) or tok not in curr:
            return _SENTINEL
        return step(curr[tok], idx + 1)

    return step(doc, 0)


# ======================== 3. 声明式 Transform 与主提取入口 ========================

def _apply_transform(val: Any, transform: Optional[str]) -> Any:
    if transform is None or val is _SENTINEL:
        return val
    if transform == "image_tag":
        s = str(val)
        return s.rsplit(":", 1)[1] if ":" in s else "latest"
    if transform == "parse_mi":
        s = str(val).strip()
        if s.endswith("Gi"):
            return int(float(s[:-2]) * 1024)
        if s.endswith("Mi"):
            return int(float(s[:-2]))
        if s.isdigit():
            return int(s)
        return _SENTINEL
    if transform == "len":
        return len(val) if hasattr(val, "__len__") else _SENTINEL
    if transform == "max_len":
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            return _SENTINEL
        return max(map(len, val), default=0)
    if transform == "str_set_list":
        return [str(x) for x in val] if isinstance(val, list) else _SENTINEL
    raise ValueError(f"Unknown transform: {transform}")


TEMPLATE_RE = re.compile(r"(?<!\$)\{\{\s*\.")


def _match_doc_filter(doc: Any, doc_filter: Optional[Dict[str, Any]]) -> bool:
    if not doc_filter:
        return True
    if not isinstance(doc, dict):
        return False
    return all(doc.get(k) == v for k, v in doc_filter.items())


def _py_type_label(v: Any) -> str:
    if isinstance(v, bool):
        return "Bool"
    if isinstance(v, int):
        return "Nat"
    if isinstance(v, str):
        return "String"
    if isinstance(v, list):
        if v and all(isinstance(x, bool) for x in v):
            return "List Bool"
        return "List String"
    return type(v).__name__


def extract_fact_bundle_yaml(
    artifact_name: str,
    raw_text: str,
    bind_spec: Dict[str, Dict[str, Any]],
    doc_filter: Optional[Dict[str, Any]] = None,
    contrast=None,
) -> Dict[str, Any]:
    """
    从 YAML/JSON 文本提取带完整来源留痕的 FactBundle：
      - 每条 fact 记录 value / type / path / status
      - 遇到未渲染 Helm 模板或损坏 YAML 时诚实标记 bundle_status (UNRENDERED_TEMPLATE / PARSE_ERROR)
    """
    fhash = sha256_text(raw_text)
    extractor = f"pyyaml-{yaml.__version__}+jsonpath-v5.5"

    if TEMPLATE_RE.search(raw_text):
        return {
            "artifact": artifact_name,
            "file_sha256": fhash,
            "extractor": extractor,
            "bundle_status": "UNRENDERED_TEMPLATE",
            "error": "检测到未渲染 Helm/Go 模板表达式 `{{ . ... }}`",
            "facts": {},
            "slices": [],
        }

    try:
        if artifact_name.lower().endswith('.json'):
            def unique(pairs):
                if len(dict(pairs))!=len(pairs):
                    raise ValueError("duplicate JSON key")
                return dict(pairs)
            def invalid(s):
                raise ValueError('invalid JSON value')
            docs=[json.loads(raw_text,object_pairs_hook=unique,parse_constant=invalid)]
        else:
            docs = list(yaml.load_all(raw_text, Loader=UniqueLoader))
    except (yaml.YAMLError,ValueError,TypeError) as e:
        ln = e.problem_mark.line + 1 if getattr(e, "problem_mark", None) else "?"
        return {
            "artifact": artifact_name,
            "file_sha256": fhash,
            "extractor": extractor,
            "bundle_status": "PARSE_ERROR",
            "error": f"Input syntax error at line {ln}: {getattr(e, 'problem', str(e))}",
            "facts": {},
            "slices": [],
        }

    matched = [(i, d) for i, d in enumerate(docs) if _match_doc_filter(d, doc_filter)]
    if len(matched) != 1 or matched[0][1] is None:
        return {
            "artifact": artifact_name,
            "file_sha256": fhash,
            "extractor": extractor,
            "bundle_status": "AMBIGUOUS_OR_NO_DOC",
            "error": f"没有唯一匹配的 doc_filter={doc_filter} 的文档切片",
            "facts": {},
            "slices": [],
        }

    doc_idx, doc = matched[0]
    facts_out: Dict[str, Dict[str, Any]] = {}
    for field, spec in bind_spec.items():
        src_kind = spec["from"]
        path_expr = spec.get("path", "$")
        full_path = f"doc[{doc_idx}]{path_expr}"
        val = _SENTINEL
        if src_kind == "path":
            val = query_path(doc, path_expr)
            if contrast and spec.get("transform") == "len" and val is not _SENTINEL:
                # Character count, item count and key count are different units.
                # Never issue a length verdict for an untested unit in an existing package.
                kinds = {type(query_path(yaml.load(case["raw"], Loader=UniqueLoader), path_expr))
                         for case in contrast.values()}
                if type(val) not in kinds:
                    val = _SENTINEL
            val = _apply_transform(val, spec.get("transform"))
        elif src_kind == "path_exists":
            v = query_path(doc, path_expr)
            val = (v is not _SENTINEL and v is not None)  # V5.5 presence means non-null.
        elif src_kind == "path_keys":
            v = query_path(doc, path_expr)
            if isinstance(v, dict):
                val = list(v.keys())
        elif src_kind == "path_max_len":
            v = query_path(doc, path_expr)
            val = _apply_transform(v, "max_len")

        if val is _SENTINEL:
            if "default" in spec:
                dv = spec["default"]
                facts_out[field] = {
                    "value": dv,
                    "type": _py_type_label(dv),
                    "path": full_path,
                    "status": "defaulted",
                }
            else:
                facts_out[field] = {
                    "value": None,
                    "type": None,
                    "path": full_path,
                    "status": "missing",
                }
        else:
            facts_out[field] = {
                "value": val,
                "type": _py_type_label(val),
                "path": full_path,
                "status": "observed",
            }

    return {
        "artifact": artifact_name,
        "file_sha256": fhash,
        "extractor": extractor,
        "bundle_status": "OK",
        "error": None,
        "facts": facts_out,
        "slices": [],
    }


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def extract_fact_bundle_python_ast(
    artifact_name: str,
    raw_text: str,
    bind_spec: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """通过 Python stdlib ast 提取带精确行号路径留痕的 FactBundle（忽略注释与字符串）。"""
    fhash = sha256_text(raw_text)
    extractor = "python-stdlib-ast-v5.5"
    try:
        tree = ast.parse(raw_text)
    except SyntaxError as e:
        return {
            "artifact": artifact_name,
            "file_sha256": fhash,
            "extractor": extractor,
            "bundle_status": "PARSE_ERROR",
            "error": f"Python syntax error at line {e.lineno}: {e.msg}",
            "facts": {},
            "slices": [],
        }

    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    facts_out: Dict[str, Dict[str, Any]] = {}
    for field, spec in bind_spec.items():
        kind = spec["from"]
        if kind == "ast_call_exists":
            target = spec["func"]
            hit_lines = sorted(c.lineno for c in calls if _call_name(c.func) == target)
            facts_out[field] = {
                "value": len(hit_lines) > 0,
                "type": "Bool",
                "path": f"ast:Call({target})@lines={hit_lines}",
                "status": "observed",
            }
        elif kind == "ast_call_kwarg_eq":
            target, kw_name, expected = spec["func"], spec["kwarg"], spec["value"]
            hit_lines = []
            for c in calls:
                if _call_name(c.func) == target:
                    for kw in c.keywords:
                        if kw.arg == kw_name and isinstance(kw.value, ast.Constant) and type(kw.value.value) is type(expected) and kw.value.value == expected:
                            hit_lines.append(c.lineno)
            hit_lines = sorted(hit_lines)
            facts_out[field] = {
                "value": len(hit_lines) > 0,
                "type": "Bool",
                "path": f"ast:Call({target},{kw_name}={expected})@lines={hit_lines}",
                "status": "observed",
            }

    return {
        "artifact": artifact_name,
        "file_sha256": fhash,
        "extractor": extractor,
        "bundle_status": "OK",
        "error": None,
        "facts": facts_out,
        "slices": [],
    }


def evaluate_rule_v55(
    rule: Dict[str, Any],
    ctx: List[str],
    bundle: Dict[str, Any],
    external_evidence: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """
    V5.5 严格五态判定引擎，产出 4 字段轻量审计回执 DecisionLog：
      1. scope 不匹配 → N
      2. bundle 解析错误/未渲染模板 → U（绝不判 F/P）
      3. 无 formal_expr (L3) → NEEDS_CONTEXT
      4. 缺必需客观事实 → U（绝不判 F/P）
      5. formal_expr 求值为 False → F
      6. formal_expr 求值为 True，但缺规则显式要求的外部证据 (evidence_requirements) 或含 residual → NEEDS_CONTEXT（若 evidence_req 指定 missing_verdict='U' 则返 U）
      7. 事实与证据齐全且成立 → P
    """
    rule_ref = f"{rule['rule_id']}@{rule['version']}"
    fhash = bundle.get("file_sha256", "")
    fact_paths = [
        f"{k}:{meta['path']}" for k, meta in bundle.get("facts", {}).items()
    ]
    ext_ev = external_evidence or {}

    def _log(verdict: str, reason: str, failed: Optional[List[str]] = None) -> Dict[str, Any]:
        assert verdict in ALLOWED_VERDICTS
        return {
            "rule_ref": rule_ref,
            "file_sha256": fhash,
            "fact_paths": fact_paths,
            "engine_ver": ENGINE_VERSION,
            "verdict": verdict,
            "reason": reason,
            "failed_obligations": failed or [],
        }

    # 1. Scope 判定
    if rule["scope"] != "always" and not ctx:
        return _log("U", "no scope supplied")
    if rule["scope"] != "always" and rule["scope"] not in ctx:
        return _log("N", f"scope `{rule['scope']}` not in ctx={ctx}")

    # 2. 提取层异常守卫（铁律：U ≠ F, U ≠ P）
    bstat = bundle.get("bundle_status", "OK")
    if bstat != "OK":
        return _log("U", f"fact extraction status={bstat}: {bundle.get('error')}")

    # 3. L3 纯语境规则
    for ev in rule.get("evidence_requirements", []):
        if ev.get("missing_verdict")=="U" and not ext_ev.get(ev["kind"]) and rule["formal_expr"] is None:
            return _log("U","missing evidence: "+ev["kind"])
    if rule.get("formal_expr") is None:
        return _log("NEEDS_CONTEXT", f"L3 context-only rule; residual={rule.get('residual', '')}")

    # 4. 组装扁平 facts 并检查缺失客观字段（missing → U）
    flat_facts: Dict[str, Any] = {}
    missing_fields: List[str] = []
    for k, meta in bundle.get("facts", {}).items():
        if meta.get("status") == "missing":
            missing_fields.append(k)
        else:
            flat_facts[k] = meta["value"]

    # A proven false conjunct decides an AND even with incomplete siblings.
    # Never infer a violation from absence, bad types, negated leaves or OR arms.
    e = rule["formal_expr"]
    if e["op"] == "and":
        unknown = {f for f, spec in rule["bind"].items()
                   if f not in flat_facts or not type_ok(flat_facts[f], spec["type"])}
        if unknown:
            failed = set()
            for term in e["args"]:
                used = {}
                _infer_vars(term, used)
                if used and unknown.isdisjoint(used) and not eval_expr(term, flat_facts):
                    failed.update(used)
            if failed:
                return _log("F", f"failed conjunct on {sorted(failed)}; unknown: {sorted(unknown)}",
                            [rule["rule_id"]])
            return _log("U", f"missing or invalid facts: {sorted(unknown)}")

    for f, spec in rule["bind"].items():
        if f not in flat_facts:
            return _log("U","missing fact: "+f)
        if not type_ok(flat_facts[f],spec["type"]):
            # A directly observed literal cannot equal a constant of a different type.
            # Do not extend this rule to negation, transformed values or compound logic.
            e=rule["formal_expr"]
            if (e.get("op")=="cmp" and e.get("cmp")=="eq" and e["field"]==f
                    and spec["from"]=="path" and not spec.get("transform")
                    and not spec.get("measurement")
                    and "[*]" not in spec["path"] and bundle["facts"][f]["status"]=="observed"
                    and type(flat_facts[f]) is not type(e["value"])):
                return _log("F",f"{f}: observed {type(flat_facts[f]).__name__}, expected {spec['type']} literal",
                            [rule["rule_id"]])
            return _log("U","invalid fact type: "+f)
    try:
        ok = eval_expr(rule["formal_expr"], flat_facts)
    except KeyError as e:
        return _log("U", f"missing required objective fact: {e}")

    if not ok:
        # 严格校验是否其实是缺失字段引发的误判
        if missing_fields:
            return _log("U", f"missing required objective facts: {missing_fields}")
        return _log("F", f"formal_expr failed for {rule_ref}", failed=[rule["rule_id"]])

    # 5. 检查规则显式要求的外部证据（evidence_requirements）
    for ev_req in sorted(rule.get("evidence_requirements") or [],key=lambda e:e.get("missing_verdict")!="U"):
        ev_kind = ev_req["kind"]
        if not ext_ev.get(ev_kind, False):
            mv = ev_req.get("missing_verdict", "NEEDS_CONTEXT")
            return _log(mv, f"missing required evidence `{ev_kind}`: {ev_req.get('description', '')}")

    # 6. L2 混合规则残留语义
    if rule.get("residual"):
        return _log("NEEDS_CONTEXT", f"deterministic skeleton passed; residual={rule['residual']}")

    return _log("P", f"all formal obligations & evidence satisfied for {rule_ref}")


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self,node,deep=False):
        keys=[self.construct_object(k,deep=deep) for k,_ in node.value]
        if len(set(keys))!=len(keys):
            raise yaml.YAMLError("duplicate key")
        return super().construct_mapping(node,deep)

# Do not turn GitHub Actions' "on" into a boolean.
UniqueLoader.yaml_implicit_resolvers={k:[v for v in a if v[0]!='tag:yaml.org,2002:bool']
                                     for k,a in yaml.SafeLoader.yaml_implicit_resolvers.items()}
UniqueLoader.add_implicit_resolver('tag:yaml.org,2002:bool',re.compile('^(?:true|false)$',re.I),list('tTfF'))

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def type_ok(v,t):
    if t.startswith('List '):
        return isinstance(v,list) and all(type_ok(i,t[5:]) for i in v)
    return {'Int':type(v) is int,'Nat':type(v) is int and v>=0,'Bool':type(v) is bool,'String':type(v) is str,
            'Option String':v is None or type(v) is str}.get(t,False)

def equal_sets(a,b):
    return f"(({a}.all (fun x => {b}.contains x) = true) ∧ ({b}.all (fun x => {a}.contains x) = true))"

def leaves(e):
    if e['op'] in ('and','or'):
        need(len(e['args'])>=2,'empty or unary combination')
        for a in e['args']:
            yield from leaves(a)
    elif e['op']=='not':
        yield from leaves(e['arg'])
    else:
        yield e

def infer_tier(r):
    """Describe the encoded condition, independently of risk or publication."""
    e=r['formal_expr']
    if e is None:
        return 'L3_context'
    if r['residual'] or r['evidence_requirements']:
        return 'L2_hybrid'
    simple=(e['op'] in ('in_set','not_in_set') or
            (e['op']=='cmp' and e['cmp'] in ('eq','ne')))
    return 'L1_light' if simple else 'L1_lean'

def check_ir(r):
    e=r['formal_expr']
    need(r['tier'] in ('L1_light','L1_lean','L2_hybrid','L3_context'),'tier')
    need(r['role'] in ('must','forbid','should','may','procedure','judgment','definition'),'role')
    need(isinstance(r['scope'],str) and r['scope'].strip(),'scope')
    need(isinstance(r['bind'],dict) and isinstance(r['residual'],str),'bind or residual')
    need(isinstance(r['evidence_requirements'],list),'evidence list')
    for item in r['evidence_requirements']:
        need(item['kind'] and item.get('missing_verdict','NEEDS_CONTEXT') in ('U','NEEDS_CONTEXT'),'bad evidence')
    need((e is None)==(r['tier']=='L3_context'),'formal expression required except L3')
    if r['tier'].startswith('L1'):
        need(not r['residual'] and not r['evidence_requirements'],'use L2 for residual or evidence')
    else:
        need(r['residual'].strip() or r['evidence_requirements'],'unrepresented contextual content')
    if not e:
        need(e is None and not r['bind'] and r['residual'].strip(),'L3 requires a complete judgment procedure')
        return
    env={}
    for leaf in leaves(e):
        fields={}
        op=leaf['op']
        _infer_vars(leaf,fields)
        need(fields,'unknown IR operator '+op)
        for f,t in fields.items():
            need(re.fullmatch('[A-Za-z][A-Za-z0-9_]*',f) and env.setdefault(f,t)==t,'inconsistent variable '+f)
        if op=='cmp':
            need(type_ok(leaf['value'],fields[leaf['field']]),'bad comparison value')
            need(leaf['cmp'] in ('eq','ne') or (fields[leaf['field']]=='Nat' and leaf['cmp'] in ('lt','le','gt','ge')),'bad comparator')
        if op in ('in_set','not_in_set','keys_exact'):
            values=leaf.get('values',leaf.get('keys'))
            need(isinstance(values,list) and all(type_ok(v,'String' if op=='keys_exact' else fields[leaf['field']]) for v in values),'mixed types')
        for key in ['unit','bound','mul','inc']:
            if key in leaf:
                need(type_ok(leaf[key],'Nat') and (key!='unit' or leaf[key]>0),'invalid '+key)
        if op=='luma_proof':
            need(leaf['cmp'] in ('gt','ge'),'amount comparator')
        if op=='map_bool':
            need(all(isinstance(leaf[k],str) for k in ('on_true','on_false')),'map_bool branches')
    need(set(env)==set(r['bind']),'bind and formula must use the same facts')
    kinds=set()
    for f,s in r['bind'].items():
        k=s['from']
        need(s['type']==env[f] and 'default' not in s and not s.get('optional'),'wrong type or implicit fallback '+f)
        need(k in ('path','path_keys','path_exists','path_max_len','ast_call_exists','ast_call_kwarg_eq'),'unsupported binding')
        if 'measurement' in s:
            need(s['measurement'] is True and k=='path' and s['type'] in ('Nat','Int') and not s.get('transform'),'bad measurement '+f)
        kinds.add(k.startswith('ast_'))
        if not k.startswith('ast_'):
            need(re.fullmatch(r'\$(?:\.[\w-]+|\[(?:\d+|\*)\])*',s['path']),'bad path')
            need(s.get('transform') in (None,'len','max_len','image_tag','parse_mi'),'unsupported transform')
        else:
            need(s['func'] and s['type']=='Bool','bad ast binding')
    need(len(kinds)==1,'split artifact types')
    compile_expr_to_lean(e)

def facts_for(r,raw,name):
    if not r['bind']:
        return dict(artifact=name,file_sha256=sha256_text(raw),extractor='context',facts={},bundle_status='OK',slices=[])
    try:
        if next(iter(r['bind'].values()))['from'].startswith('ast_'):
            bundle=extract_fact_bundle_python_ast(name,raw,r['bind'])
        else:
            bundle=extract_fact_bundle_yaml(name,raw,r['bind'],contrast=r.get('contrast'))
        for key,item in bundle['facts'].items():
            if item['status']=='observed' and type_ok(item['value'],r['bind'][key]['type']):
                item['type']=r['bind'][key]['type']
        return bundle
    except (ValueError,TypeError,OverflowError,RecursionError,yaml.YAMLError) as e:
        return dict(artifact=name,file_sha256=sha256_text(raw),extractor='v55',facts={},bundle_status='PARSE_ERROR',error=str(e),slices=[])

def lean_val(v,t):
    if t=='Option String':
        return '(none : Option String)' if v is None else '(some '+_lean_lit(v)+')'
    if t.startswith('List '):
        return '(['+', '.join(_lean_lit(a) for a in v)+'] : '+t+')'
    return '('+_lean_lit(v)+' : '+t+')'

def theorem(expr,facts,truth):
    # Generated identifiers and type names only. Never interpolate original code into Lean.
    env={}
    _infer_vars(expr,env)
    aliases={f:'v'+str(i) for i,f in enumerate(env)}
    import copy
    safe=copy.deepcopy(expr)
    for x in leaves(safe):
        for k in ('field','other','target_field','out','num','src','cond','wait','amount','special','fallback'):
            if k in x:x[k]=aliases[x[k]]
    form=compile_expr_to_lean(safe)
    body=''.join('let '+aliases[f]+' := '+lean_val(facts[f],t)+'; ' for f,t in env.items())
    return 'example : ('+body+('' if truth else '¬ ')+form+') := by decide\n'
