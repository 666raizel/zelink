from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any


def _safe_eval_js_expr(expr: str, env: dict[str, Any]) -> Any:
    """Safely evaluate restricted JS-like array/call expressions used in the form script."""
    py_expr = re.sub(r"\.\.\.([A-Za-z_]\w*)", r"*\1", expr)
    tree = ast.parse(py_expr, mode="eval")

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise ValueError(f"Unknown identifier: {node.id}")
        if isinstance(node, ast.List):
            out: list[Any] = []
            for elt in node.elts:
                if isinstance(elt, ast.Starred):
                    out.extend(_eval(elt.value))
                else:
                    out.append(_eval(elt))
            return out
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return _eval(node.left) + _eval(node.right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "T":
            args = [_eval(a) for a in node.args]
            t, g, k, w, f = args
            return {"t": t, "g": g, "k": k, "w": int(w), "f": int(f)}
        raise ValueError(f"Unsupported syntax node: {type(node).__name__}")

    return _eval(tree)


def _extract_balanced(text: str, start_idx: int, open_ch: str, close_ch: str) -> str:
    depth = 0
    in_str: str | None = None
    escaped = False
    for i in range(start_idx, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ('"', "'"):
            in_str = ch
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start_idx : i + 1]
    raise ValueError(f"Unbalanced delimiter {open_ch}{close_ch}")


def extract_from_html(html_path: str | Path, course: str = "DE") -> dict[str, Any]:
    course = course.upper()
    html = Path(html_path).read_text(encoding="utf-8")

    se_m = re.search(r"const\s+SE\s*=\s*(\"(?:\\.|[^\"\\])*\")\s*;", html)
    ks_m = re.search(r"const\s+KS\s*=\s*(\[[^\]]+\])\s*;", html)
    c_m = re.search(r"const\s+C\s*=\s*", html)
    d_m = re.search(r"const\s+D\s*=\s*", html)
    pq_m = re.search(r"const\s+PQ\s*=\s*", html)

    if not all([se_m, ks_m, c_m, d_m, pq_m]):
        raise RuntimeError("Could not locate C/SE/KS/D/PQ definitions in HTML.")

    se_val = json.loads(se_m.group(1))
    ks_val = json.loads(ks_m.group(1))
    c_raw = _extract_balanced(html, c_m.end(), "[", "]")
    c_val = _safe_eval_js_expr(c_raw, {"SE": se_val, "KS": ks_val})

    d_raw = _extract_balanced(html, d_m.end(), "{", "}")
    course_block_m = re.search(rf"\b{course}\s*:\s*", d_raw)
    if not course_block_m:
        raise ValueError(f"Course '{course}' not found in HTML.")
    course_obj = _extract_balanced(d_raw, course_block_m.end(), "{", "}")

    name_m = re.search(r'n\s*:\s*"([^"]+)"', course_obj)
    course_name = name_m.group(1) if name_m else course

    s_m = re.search(r"\bs\s*:\s*", course_obj)
    if not s_m:
        raise RuntimeError(f"Steps array not found for {course}.")
    s_raw = _extract_balanced(course_obj, s_m.end(), "[", "]")
    raw_steps = _safe_eval_js_expr(s_raw, {"C": c_val, "SE": se_val, "KS": ks_val})

    pq_raw = _extract_balanced(html, pq_m.end(), "{", "}")
    pq_c_m = re.search(rf"\b{course}\s*:\s*", pq_raw)
    ref_questions: list[str] = []
    if pq_c_m:
        pq_arr = _extract_balanced(pq_raw, pq_c_m.end(), "[", "]")
        ref_questions = json.loads(pq_arr)

    steps: list[dict[str, Any]] = []
    for idx, st in enumerate(raw_steps):
        questions = [q.strip() for q in st["g"].split("|") if q.strip()]
        combined_q = " ".join(questions).lower()
        needs_60 = "60 papers" in st["t"].lower() or "paste the table" in combined_q
        table_q_index = None
        if needs_60:
            for qi, qtxt in enumerate(questions):
                if "paste the table" in qtxt.lower():
                    table_q_index = qi
                    break
            if table_q_index is None:
                table_q_index = len(questions) - 1

        twist_opts = (
            ["RS", "D", "JK", "T"]
            if (idx == 6 and course == "DE")
            else ([6, 8, 10] if (idx == 6 and course == "SPS") else [])
        )
        steps.append(
            {
                "step_index": idx,
                "step_number": idx + 1,
                "title": st["t"],
                "questions": questions,
                "required_keywords": st["k"],
                "min_words": st["w"],
                "requires_file": bool(st["f"]),
                "has_pseudocode": idx >= 3,
                "needs_60_papers_table": needs_60,
                "table_question_index": table_q_index,
                "personal_twist_options": twist_opts,
            }
        )

    return {
        "course": course,
        "course_name": course_name,
        "source_html": str(html_path),
        "steps": steps,
        "reference_questions": ref_questions,
    }


def make_sandbox(html_path: str | Path, out_path: str | Path = "sandbox_lab.html") -> Path:
    html = Path(html_path).read_text(encoding="utf-8")

    # 1. Disable remote endpoint so post()/flush()/pushEv() never touch Apps Script
    html, n1 = re.subn(
        r"const\s+CFG\s*=\s*\{url:'[^']*'\};",
        "const CFG={url:''};",
        html,
        count=1,
    )
    if n1 == 0:
        raise RuntimeError("CFG url declaration not found.")

    # 2. Bypass remote schedule fetch and unlock 120-min local session
    html = re.sub(
        r"async function loadCfg\(\)\{[^\n]+\}",
        "async function loadCfg(){cfgUI();if(typeof pkRender=='function')pkRender();}",
        html,
        count=1,
    )
    html = html.replace(
        "{min:60,start:null,end:null,hard:0,on:1,scr:0}",
        "{min:120,start:null,end:null,hard:0,on:1,scr:0}",
    )
    html = html.replace("cfTried=0", "cfTried=1")

    out = Path(out_path)
    out.write_text(html, encoding="utf-8")
    return out