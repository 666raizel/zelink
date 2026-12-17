from __future__ import annotations

import argparse
import json
from pathlib import Path

from .builder import (
    build_from_html,
    build_payload,
    export_manual_prompt,
    import_manual_json,
    init_kb_from_payload,
)
from .extractor import extract_from_html, make_sandbox
from .solver import solve_folder
from .typer_engine import PROFILES, ZelinkEngine, is_admin, relaunch_as_admin


def main() -> None:
    parser = argparse.ArgumentParser(prog="zelink", description="Adaptive payload compiler & Win32 queue typer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Migrate existing payload.json into kb/ files")
    p_init.add_argument("--payload", default="payload.json")
    p_init.add_argument("--course", default="DE", choices=["DE", "SPS"])

    p_sb = sub.add_parser("sandbox", help="Create offline sandbox_lab.html without remote URL")
    p_sb.add_argument("--html", required=True)
    p_sb.add_argument("--out", default="sandbox_lab.html")

    p_ex = sub.add_parser("extract", help="Extract form_schema.json from HTML")
    p_ex.add_argument("--html", required=True)
    p_ex.add_argument("--course", default="DE", choices=["DE", "SPS"])
    p_ex.add_argument("--out", default="form_schema.json")

    p_bd = sub.add_parser("build", help="Compile payload.json via Gemini API or web fallback")
    p_bd.add_argument("--html", help="Source HTML form")
    p_bd.add_argument("--schema", default="form_schema.json")
    p_bd.add_argument("--course", default="DE", choices=["DE", "SPS"])
    p_bd.add_argument("--out", default="payload.json")
    p_bd.add_argument("--twist", default=None, help="Step 7 twist (e.g. RS, D, JK, T)")
    p_bd.add_argument("--export-prompt", action="store_true")
    p_bd.add_argument("--import-json", default=None)

    p_sv = sub.add_parser("solve", help="Solve screenshots in folder into payload_final.json")
    p_sv.add_argument("--imgs", default="captures")
    p_sv.add_argument("--course", default="DE", choices=["DE", "SPS"])
    p_sv.add_argument("--payload", default="payload.json")
    p_sv.add_argument("--evidence-dir", default=None)
    p_sv.add_argument("--out", default="payload_final.json")

    p_rn = sub.add_parser("run", help="Start Win32 queue typer")
    p_rn.add_argument("--payload", default="payload.json")
    p_rn.add_argument("--profile", default="steady", choices=list(PROFILES.keys()))
    p_rn.add_argument("--start", type=int, default=None, help="1-based item index")
    p_rn.add_argument("--resume", action="store_true")
    p_rn.add_argument("--background", "--stealth", dest="background", action="store_true")
    p_rn.add_argument("--admin", action="store_true")
    p_rn.add_argument("--course", default="DE", choices=["DE", "SPS"])
    p_rn.add_argument("--evidence-dir", default=None)

    args = parser.parse_args()

    if args.cmd == "init":
        init_kb_from_payload(args.payload, course=args.course)
        print(f"[init] KB ready in kb/{args.course.lower()}_kb.md and kb/papers_60_{args.course.lower()}.txt")

    elif args.cmd == "sandbox":
        out = make_sandbox(args.html, args.out)
        print(f"[sandbox] Created offline test copy: {out}")

    elif args.cmd == "extract":
        schema = extract_from_html(args.html, course=args.course)
        Path(args.out).write_text(json.dumps(schema, indent=2), encoding="utf-8")
        print(f"[extract] Extracted {len(schema['steps'])} steps + {len(schema['reference_questions'])} ref Qs -> {args.out}")

    elif args.cmd == "build":
        if args.html:
            schema = extract_from_html(args.html, course=args.course)
            Path(args.schema).write_text(json.dumps(schema, indent=2), encoding="utf-8")
        else:
            schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))

        if args.export_prompt:
            out = export_manual_prompt(schema, twist=args.twist)
            print(f"[build] Exported web prompt to {out}")
        elif args.import_json:
            import_manual_json(args.import_json, schema, out_path=args.out)
            print(f"[build] Imported and validated -> {args.out}")
        elif args.html:
            build_from_html(args.html, course=args.course, out_path=args.out, schema_out=args.schema, twist=args.twist)
        else:
            build_payload(schema, out_path=args.out, twist=args.twist)

    elif args.cmd == "solve":
        items = solve_folder(
            imgs_dir=args.imgs,
            course=args.course,
            payload_path=args.payload,
            evidence_dir=args.evidence_dir,
            out_path=args.out,
        )
        print(f"[solve] Wrote {len(items)} answers -> {args.out}")

    elif args.cmd == "run":
        if args.admin and not is_admin():
            relaunch_as_admin()
        engine = ZelinkEngine(
            payload_path=args.payload,
            profile=args.profile,
            background=args.background,
            start_index=args.start,
            resume=args.resume,
            course=args.course,
            evidence_dir=args.evidence_dir,
        )
        engine.start()


if __name__ == "__main__":
    main()