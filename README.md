# zelink

Windows CLI automation toolkit for structured lab form filling, validated payload generation, and background Vision solving using the Gemini API.

## Features

- **HTML Schema & Payload Builder**: Parses form structure and generates strict ASCII answers validated against word-count and keyword constraints.
- **Multi-Model Failover (zelink/llm.py)**: Automatic fallback across Gemini models (gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-3.5-flash, 3.6, 3.7, 3.8) with 90s timeout, single-attempt fast failover on 503/504/429/ReadTimeout, and sticky preferred model per session.
- **Vision Solver (zelink/solver.py)**: Silent screenshot capture (captures/) with automatic 1280px image resizing and compact payload context for low-latency question solving.
- **Win32 Typing Engine (zelink/typer_engine.py)**: Native typing with Focus Guard auto-pause, per-item speed profiles (steady, natural, fast, kilat, hyper), and a non-intrusive status toast HUD.

## Setup

1. Install in editable mode (Python 3.11+ on Windows):

```powershell
pip install -e .
```

2. Copy .env.example to .env and add your API key:

```powershell
Copy-Item .env.example .env
```

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite,gemini-3.5-flash,gemini-3.6-flash,gemini-3.7-flash,gemini-3.8-flash
```

## Usage

Build payload.json from a lab HTML form and knowledge base (kb/):

```powershell
zelink build --html sandbox_lab.html --course DE
```

Run the typing engine (minimize the terminal manually so logs remain accessible):

```powershell
zelink run --profile fast --course DE
```

Optional flags:
- --profile <steady|natural|fast|kilat|hyper>: Default typing speed (items locked to kilat keep their override).
- --evidence-dir "<path>": Include uploaded evidence filenames in Vision solver context.
- --admin: Elevate privileges if UIPI blocks keystrokes on the target window.

## Hotkeys

| Hotkey | Action |
| :--- | :--- |
| F9 / F6 | Start, pause, or resume typing in the active input field |
| F8 | Stop and reset character index to the start of the current item |
| F7 / F10 | Previous / next item in queue |
| F4 | Cycle typing speed profile |
| F2 | Show active queue status and profile toast |
| F3 | Capture screenshot silently to captures/ |
| Shift+F3 | Run Vision solver on captures/ and load payload_final.json |
| Ctrl+F3 | Clear all images in captures/ |
| F5 / Shift+F5 | Reload payload.json / switch to payload_final.json |
| Ctrl+F8 | Toggle PowerShell window visibility |
| Shift+ESC | Exit zelink |

## Project Layout

```text
zelink/
  cli.py           # CLI entry points (build, run)
  extractor.py     # HTML form schema parser
  builder.py       # Step-by-step payload generator & ASCII/keyword validator
  llm.py           # Gemini client wrapper with multi-model fallback
  solver.py        # Vision pipeline for captured question screenshots
  typer_engine.py  # Win32 SendInput typer, Focus Guard, and hotkey listener
```

## Notes

- Keep .env, captures/, .zelink_state.json, and payload_final*.json out of version control (handled by .gitignore).
- Before capturing multi-question pages with F3, zoom out the browser to ~75-80% and hide any floating screen-sharing bar so fewer screenshots are needed and no text is obscured.
