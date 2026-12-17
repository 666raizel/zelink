from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image

from .builder import sanitize_ascii
from .llm import generate_json_with_fallback

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _compact_payload_context(payload_path: Path) -> str:
    if not payload_path.exists():
        return "(No active payload.json found)"
    items = json.loads(payload_path.read_text(encoding="utf-8"))
    lines: list[str] = []
    for it in items:
        lbl = it.get("label", "")
        txt = it.get("text", "")
        if "60 papers" in lbl.lower() or len(txt) > 3500:
            lines.append(f"[{lbl}]: <60 papers table omitted for brevity; {len(txt)} chars>")
        else:
            lines.append(f"[{lbl}]:\n{txt}")
    return "\n\n".join(lines)


def solve_folder(
    imgs_dir: str | Path = "captures",
    course: str = "DE",
    payload_path: str | Path = "payload.json",
    schema_path: str | Path = "form_schema.json",
    evidence_dir: str | Path | None = None,
    out_path: str | Path = "payload_final.json",
    profile: str = "steady",
) -> list[dict[str, Any]]:
    folder = Path(imgs_dir)
    img_files = sorted(
        [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS],
        key=lambda p: p.stat().st_mtime,
    )
    if not img_files:
        raise RuntimeError(f"No screenshots found in {folder}")

    payload_ctx = _compact_payload_context(Path(payload_path))
    kb_file = Path("kb") / f"{course.lower()}_kb.md"
    kb_text = "" if payload_ctx != "(No active payload.json found)" else (
        kb_file.read_text(encoding="utf-8") if kb_file.exists() else ""
    )

    ref_qs: list[str] = []
    sp = Path(schema_path)
    if sp.exists():
        ref_qs = json.loads(sp.read_text(encoding="utf-8")).get("reference_questions", [])

    ev_files: list[str] = []
    if evidence_dir and Path(evidence_dir).exists():
        ev_files = sorted(p.name for p in Path(evidence_dir).iterdir() if p.is_file())

    prompt = f"""Read every numbered question visible across the attached screenshots (in order Question 1..N; deduplicate if a question appears in two overlapping screenshots).

Use ONLY the project facts below to answer each question clearly, concisely, and accurately in English as if explaining your own lab design to a lecturer:

=== KNOWLEDGE BASE ===
{kb_text}

=== ACTIVE STEP ANSWERS & PSEUDOCODE ===
{payload_ctx}

=== UPLOADED EVIDENCE FILENAMES ===
{ev_files or ['(none provided)']}

=== REFERENCE THEORY BANK ===
{json.dumps(ref_qs, indent=2)}

OUTPUT RULES:
1. Return ONLY a JSON array of objects: [{{"label": "Final Q1", "text": "..."}}, ...], strictly ordered Q1..QN.
2. Strict ASCII only (ord < 128). No markdown formatting (** or ```).
3. If a question quotes a specific pseudocode line, uploaded filename, or sentence from the steps, address that exact item directly using the context above.
4. Keep each answer concise and concrete (3-5 sentences max) with exact numbers, pinouts, or paper references from the context.
"""

    images = []
    for p in img_files:
        im = Image.open(p).convert("RGB")
        im.thumbnail((1280, 1280))
        images.append(im)
    try:
        raw_items, _ = generate_json_with_fallback([prompt, *images], temperature=0.2)
    finally:
        for im in images:
            im.close()

    if isinstance(raw_items, dict):
        for val in raw_items.values():
            if isinstance(val, list):
                raw_items = val
                break

    cleaned: list[dict[str, Any]] = []
    for idx, it in enumerate(raw_items, 1):
        cleaned.append(
            {
                "label": sanitize_ascii(str(it.get("label", f"Final Q{idx}"))),
                "text": sanitize_ascii(str(it.get("text", ""))),
                "profile": profile,
            }
        )

    out = Path(out_path)
    out.write_text(json.dumps(cleaned, indent=2, ensure_ascii=True), encoding="utf-8")
    return cleaned