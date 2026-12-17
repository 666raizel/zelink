from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .extractor import extract_from_html
from .llm import generate_json_with_fallback

ASCII_REPLACEMENTS = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2264": "<=",
    "\u2265": ">=",
    "\u2260": "!=",
    "\u2248": "~=",
    "\u2192": "->",
    "\u2190": "<-",
    "\u00d7": "x",
    "\u00b7": "*",
    "\u00b1": "+/-",
    "\u03a9": "Ohm",
    "\u03bc": "u",
    "\u03c0": "pi",
    "\u03c9": "omega",
    "\u00b0": " deg",
    "\u00a0": " ",
}


def sanitize_ascii(text: str) -> str:
    out = text
    for bad, good in ASCII_REPLACEMENTS.items():
        out = out.replace(bad, good)
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(ch if ord(ch) < 128 else " " for ch in out).strip()


def is_strict_ascii(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def validate_step_items(
    step: dict[str, Any], items: list[dict[str, Any]]
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    expected_q = len(step["questions"])
    expected_total = expected_q + (1 if step["has_pseudocode"] else 0)
    if len(items) != expected_total:
        errors.append(f"Expected {expected_total} items, got {len(items)}.")

    qa_texts = [it["text"] for it in items[:expected_q]]
    combined = "\n\n".join(qa_texts)
    words = len([w for w in combined.split() if w])
    target_words = math.ceil(step["min_words"] * 1.25)
    if words < target_words:
        errors.append(f"Word count {words} < target {target_words} (min {step['min_words']}).")

    low = combined.lower()
    missing_kw = [kw for kw in step["required_keywords"] if kw.lower() not in low]
    if missing_kw:
        errors.append(f"Missing keywords: {', '.join(missing_kw)}")

    for it in items:
        if not is_strict_ascii(it["text"]):
            errors.append(f"Non-ASCII characters found in {it['label']}.")

    return (len(errors) == 0, errors)


def _kb_paths(course: str) -> tuple[Path, Path]:
    c = course.lower()
    return Path("kb") / f"{c}_kb.md", Path("kb") / f"papers_60_{c}.txt"


def init_kb_from_payload(payload_path: str | Path = "payload.json", course: str = "DE") -> None:
    kb_path, papers_path = _kb_paths(course)
    kb_path.parent.mkdir(parents=True, exist_ok=True)
    src = Path(payload_path)

    if not src.exists():
        if not kb_path.exists():
            kb_path.write_text(
                f"# {course.upper()} Project Knowledge Base\n\n"
                "Fill in your theme, gap, 3 sensors, 3 actuators, truth table, K-map/QM,\n"
                "FSM/flip-flops, quantum mapping, integration, and STM32F4 pinouts here.\n",
                encoding="utf-8",
            )
        if not papers_path.exists():
            papers_path.write_text("# Paste your validated 60 papers table here.\n", encoding="utf-8")
        return

    data = json.loads(src.read_text(encoding="utf-8"))
    kb_sections: list[str] = [f"# {course.upper()} Project Knowledge Base (Migrated)\n"]
    papers_found = False

    for idx, item in enumerate(data, 1):
        label = item.get("label", f"Item {idx}")
        text = sanitize_ascii(item.get("text", ""))
        doi_hits = len(re.findall(r"10\.\d{4,9}/", text))
        if (not papers_found) and (doi_hits >= 10 or ("60" in label.lower() and len(text) > 2500)):
            papers_path.write_text(text + "\n", encoding="utf-8")
            papers_found = True
            kb_sections.append(f"## {label}\n\n[Stored verbatim in {papers_path}]\n")
        else:
            kb_sections.append(f"## {label}\n\n{text}\n")

    kb_path.write_text("\n".join(kb_sections), encoding="utf-8")
    if not papers_path.exists():
        papers_path.write_text("# Paste your validated 60 papers table here.\n", encoding="utf-8")


def _build_step_prompt(
    step: dict[str, Any],
    kb_text: str,
    twist: str | None = None,
    retry_feedback: list[str] | None = None,
) -> str:
    skip_idx = step["table_question_index"] if step["needs_60_papers_table"] else None
    q_lines = []
    for qi, qtxt in enumerate(step["questions"]):
        tag = " [SKIP - RETURN EMPTY STRING; INJECTED LOCALLY]" if qi == skip_idx else ""
        q_lines.append(f"  - Q{qi + 1}: {qtxt}{tag}")

    twist_note = ""
    if step["personal_twist_options"]:
        if twist:
            twist_note = (
                f"\nPERSONAL TWIST REQUIREMENT: Build the memory FIRST with {twist} flip-flop, "
                "then redo it cleanly with the other three (RS, D, JK, T)."
            )
        else:
            twist_note = (
                "\nPERSONAL TWIST COVERAGE: Cover all four flip-flop derivations "
                "(RS, D, JK, and T) explicitly with state and excitation tables."
            )

    retry_note = ""
    if retry_feedback:
        retry_note = "\nPREVIOUS ATTEMPT FAILED VALIDATION. FIX ALL ISSUES BELOW:\n- " + "\n- ".join(
            retry_feedback
        )

    target_words = math.ceil(step["min_words"] * 1.3)
    return f"""You are compiling technical engineering documentation in English for Step {step['step_number']}: "{step['title']}".

GROUND TRUTH KNOWLEDGE BASE (do NOT invent new DOIs, pin numbers, or hardware specs outside this):
---
{kb_text}
---

QUESTIONS TO ANSWER IN ORDER:
{chr(10).join(q_lines)}
- Has pseudocode box: {step['has_pseudocode']}
- Required keywords that MUST appear verbatim (case-insensitive) across Q1..Q{len(step['questions'])}: {step['required_keywords']}
- Target combined word count across Q1..Q{len(step['questions'])}: at least {target_words} words (minimum is {step['min_words']}).
{twist_note}
{retry_note}

STRICT RULES:
1. Return ONLY a JSON object with keys:
   - "answers": list of {len(step['questions'])} strings matching Q1..Q{len(step['questions'])} in order.
   - "pseudocode": string (non-empty plain-step pseudocode if has_pseudocode is true, else "").
2. Strict ASCII only (ord < 128). Use >=, <=, ->, x, Ohm, uF, etc. No curly quotes, no em-dashes, no markdown bolding (**).
3. Explain concretely: exact method, values, pinouts, equations, and reasoning grounded in the Knowledge Base.
"""


def build_payload(
    schema: dict[str, Any],
    out_path: str | Path = "payload.json",
    twist: str | None = None,
    default_profile: str = "steady",
) -> list[dict[str, Any]]:
    course = schema["course"]
    kb_path, papers_path = _kb_paths(course)
    kb_text = kb_path.read_text(encoding="utf-8")
    papers_text = sanitize_ascii(papers_path.read_text(encoding="utf-8")) if papers_path.exists() else ""

    all_items: list[dict[str, Any]] = []

    for step in schema["steps"]:
        step_num = step["step_number"]
        print(f"[build] Step {step_num}/10: {step['title']} ...")
        feedback: list[str] | None = None
        step_items: list[dict[str, Any]] = []

        for attempt in range(1, 4):
            prompt = _build_step_prompt(step, kb_text, twist=twist, retry_feedback=feedback)
            parsed, used_model = generate_json_with_fallback(prompt, temperature=0.25)
            if not isinstance(parsed, dict):
                feedback = ["Output must be a JSON object with 'answers' and 'pseudocode'."]
                continue

            answers = parsed.get("answers", [])
            pseudocode = sanitize_ascii(str(parsed.get("pseudocode", "")))

            step_items = []
            for qi in range(len(step["questions"])):
                if step["needs_60_papers_table"] and qi == step["table_question_index"]:
                    if not papers_text:
                        raise RuntimeError(f"Missing 60-papers content in {papers_path}")
                    step_items.append(
                        {
                            "label": f"Step {step_num} Q{qi + 1} (60 Papers Table)",
                            "text": papers_text,
                            "profile": "kilat",
                        }
                    )
                else:
                    ans = sanitize_ascii(str(answers[qi])) if qi < len(answers) else ""
                    step_items.append(
                        {
                            "label": f"Step {step_num} Q{qi + 1}",
                            "text": ans,
                            "profile": default_profile,
                        }
                    )

            if step["has_pseudocode"]:
                step_items.append(
                    {
                        "label": f"Step {step_num} Pseudocode",
                        "text": pseudocode,
                        "profile": default_profile,
                    }
                )

            ok, errs = validate_step_items(step, step_items)
            if ok:
                print(f"  [OK] Step {step_num} lolos validasi ({used_model}, attempt {attempt}).")
                break
            print(f"  [RETRY {attempt}/3] Step {step_num} ({used_model}): {'; '.join(errs)}")
            feedback = errs
        else:
            print(f"  [WARN] Step {step_num} disimpan dengan warning: {'; '.join(feedback or [])}")

        all_items.extend(step_items)

    out = Path(out_path)
    out.write_text(json.dumps(all_items, indent=2, ensure_ascii=True), encoding="utf-8")
    print(f"[done] Wrote {len(all_items)} items to {out}")
    return all_items


def export_manual_prompt(
    schema: dict[str, Any], out_path: str | Path = "manual_prompt.txt", twist: str | None = None
) -> Path:
    kb_path, _ = _kb_paths(schema["course"])
    kb_text = kb_path.read_text(encoding="utf-8")

    spec_steps = []
    for s in schema["steps"]:
        spec_steps.append(
            {
                "step_number": s["step_number"],
                "title": s["title"],
                "questions": s["questions"],
                "skip_question_index_for_local_table": s["table_question_index"]
                if s["needs_60_papers_table"]
                else None,
                "has_pseudocode": s["has_pseudocode"],
                "min_words": math.ceil(s["min_words"] * 1.3),
                "required_keywords": s["required_keywords"],
            }
        )

    prompt = (
        "Generate a single valid JSON object mapping step numbers (\"1\"..\"10\") to "
        "{\"answers\": [...], \"pseudocode\": \"...\"}.\n"
        "Rules: strict ASCII only, English, no markdown bolding, ground all numbers/pinouts/DOIs "
        "in the Knowledge Base below, satisfy every min_words and required_keywords constraint, "
        "and return empty string for any question marked skip_question_index_for_local_table.\n"
        + (f"Step 7 personal twist: start with {twist} flip-flop then redo RS, D, JK, T.\n" if twist else "")
        + "\n=== FORM SCHEMA ===\n"
        + json.dumps(spec_steps, indent=2)
        + "\n\n=== KNOWLEDGE BASE ===\n"
        + kb_text
    )
    out = Path(out_path)
    out.write_text(prompt, encoding="utf-8")
    return out


def import_manual_json(
    raw_json_path: str | Path,
    schema: dict[str, Any],
    out_path: str | Path = "payload.json",
    default_profile: str = "steady",
) -> list[dict[str, Any]]:
    _, papers_path = _kb_paths(schema["course"])
    papers_text = sanitize_ascii(papers_path.read_text(encoding="utf-8")) if papers_path.exists() else ""
    raw = json.loads(Path(raw_json_path).read_text(encoding="utf-8"))

    all_items: list[dict[str, Any]] = []
    for step in schema["steps"]:
        sn = step["step_number"]
        entry = raw.get(str(sn)) or raw.get(sn) or {}
        answers = entry.get("answers", [])
        pseudocode = sanitize_ascii(str(entry.get("pseudocode", "")))
        step_items: list[dict[str, Any]] = []

        for qi in range(len(step["questions"])):
            if step["needs_60_papers_table"] and qi == step["table_question_index"]:
                step_items.append(
                    {
                        "label": f"Step {sn} Q{qi + 1} (60 Papers Table)",
                        "text": papers_text,
                        "profile": "kilat",
                    }
                )
            else:
                ans = sanitize_ascii(str(answers[qi])) if qi < len(answers) else ""
                step_items.append(
                    {"label": f"Step {sn} Q{qi + 1}", "text": ans, "profile": default_profile}
                )

        if step["has_pseudocode"]:
            step_items.append(
                {"label": f"Step {sn} Pseudocode", "text": pseudocode, "profile": default_profile}
            )

        ok, errs = validate_step_items(step, step_items)
        status = "OK" if ok else f"WARN: {'; '.join(errs)}"
        print(f"[import] Step {sn}: {status}")
        all_items.extend(step_items)

    Path(out_path).write_text(json.dumps(all_items, indent=2, ensure_ascii=True), encoding="utf-8")
    return all_items


def build_from_html(
    html_path: str | Path,
    course: str = "DE",
    out_path: str | Path = "payload.json",
    schema_out: str | Path = "form_schema.json",
    twist: str | None = None,
) -> list[dict[str, Any]]:
    schema = extract_from_html(html_path, course=course)
    Path(schema_out).write_text(json.dumps(schema, indent=2), encoding="utf-8")
    return build_payload(schema, out_path=out_path, twist=twist)