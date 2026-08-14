# AGENTS.md — scripts

**Updated:** 2026-06-14
**Module:** 68 operational scripts for repair, verification, analysis, and batch operations
**Role:** Operator tools — NOT part of core runtime pipeline

## OVERVIEW

`scripts/` contains ad-hoc maintenance utilities for directory repair, blueprint fixes, chapter checks, diagnostics, and batch operations. Treat scripts as operator tools, not core runtime API. Many are historical incident tooling.

## STRUCTURE

```
scripts/
├── cleanup_*.py / fix_*.py / repair_*.py   # Directory and content repair
├── analyze_*.py / diagnose_*.py            # Investigation and quality analysis
├── verify_*.py / check_*.py / test_*.py    # Validation and smoke checks
├── generate_*.py                            # Targeted generation helpers
├── batch_*.py                               # Batch processing operations
├── migrate_*.py / convert_*.py             # Data migration and format conversion
└── llm_logs/                                # Script-produced logs
```

## WHERE TO LOOK

| Task | File Pattern | Notes |
|------|-------------|-------|
| Directory cleanup | `cleanup_*.py`, `clean_*.py` | File-system-level cleanup helpers |
| Blueprint repair | `auto_repair_*.py`, `fix_blueprint_*.py` | Repair low-quality or malformed blueprints |
| Parser/format checks | `verify_*.py`, `finalize_*.py` | Validate/normalize directory structure |
| Chapter diagnostics | `chapter_*_analyzer.py`, `diagnose_*.py` | Root-cause analysis for weak chapters |
| Prompt debugging | `debug_prompt.py`, `verify_prompts.py` | Prompt-level troubleshooting |
| Batch operations | `batch_*.py` | Batch generation/processing |
| Migration | `migrate_*.py`, `convert_*.py` | Data format conversion |

## CONVENTIONS

- Prefer reading `config.json` over embedding runtime constants
- Use project-relative paths; avoid hardcoded machine-specific absolute paths
- Keep scripts **idempotent** where possible (safe to rerun)
- Log explicit **before/after counts** when mutating files
- No external dependencies beyond project requirements.txt

## ANTI-PATTERNS

- Do NOT run destructive cleanup scripts without backup files
- Do NOT treat scripts as canonical production pipeline behavior
- Do NOT commit scripts with real API keys or local absolute user paths
- Do NOT add scripts to fix issues that should be fixed in the core pipeline

## NOTES

- 48 additional archived scripts in `docs/archive/scripts/one_off_root/`
- Many scripts are historical incident tooling; check `docs/archive/` for corresponding reports
- Prefer `main.py` + UI workflow for standard usage; use `scripts/` for targeted ops only
- Scripts are not tested in CI — run with caution
- Scripts import from root-level stray modules (`chapter_quality_analyzer`, `chapter_directory_parser`, `architecture_consistency_checker`) — these are safe to use from scripts/
