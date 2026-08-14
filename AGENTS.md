# AGENTS.md — AI Novel Generator (Root)

**Updated:** 2026-06-14
**Project:** AI小说生成工具 — CustomTkinter + multi-LLM desktop novel pipeline
**Stack:** Python 3.11+, CustomTkinter, ChromaDB, OpenAI/Gemini/Azure/更多 LLM providers
**Scale:** 341 .py files, ~56,552 source lines (excl tests/scripts), 33 large files (>500 lines)
**Linting:** ruff (line-length 100, py311 target, 7 rules ignored incl RUF001-003 for Chinese text)
**CI:** GitHub Actions (lint+test blocking, typecheck+security advisory)
**Build:** PyInstaller COLLECT mode via main.spec (V1.4.4, debug=True)

## OVERVIEW

Desktop novel-generation app with a clear split between UI (`ui/`) and generation engine (`novel_generator/`). Runtime flow: `main.py` → `ui/main_window.py` → `ui/generation_handlers.py` → `novel_generator/*`.

4-stage pipeline: **Architecture** → **Blueprint** → **Chapter Draft** → **Finalization**, with knowledge retrieval (ChromaDB) and multi-layer validation woven throughout.

## STRUCTURE

```
./
├── main.py                        # GUI entrypoint — creates CTk app, launches NovelGeneratorGUI
├── config_manager.py              # ConfigManager class + normalize_config_data() + test_llm_config()
├── llm_adapters.py                # 12 adapter classes, create_llm_adapter factory, with_intelligent_retry
├── embedding_adapters.py          # Embedding provider adapters
├── prompt_definitions.py          # 506-line prompt bank (re-exports from prompts/)
├── quality_checker.py             # Quality scoring / analysis (483 lines, 9 importers)
├── consistency_checker.py         # 9-line shim → re-exports novel_generator.consistency_review
├── chapter_quality_analyzer.py    # Chapter-level quality analysis (1380 lines, 11 importers)
├── chapter_directory_parser.py    # Chapter info parsing utilities (922 lines, 11 importers)
├── architecture_consistency_checker.py  # Architecture consistency validation (465 lines, 5 importers)
├── chapter_title_utils.py         # Chapter title dedup utilities (127 lines, active)
├── fix_chapter_title_duplication.py  # Title fix logic (239 lines, 20 print() calls)
├── tooltips.py                    # UI tooltip helper (42 lines, 3 importers)
├── optimized_rate_limiter.py      # Rate limiter (14 lines, near-orphaned)
├── test_anthropic_kimi.py         # ⚠️ Orphaned test file at root (34 lines, zero importers)
├── novel_generator/               # Core 4-stage pipeline + state management + validation
├── ui/                            # CustomTkinter tabbed GUI (8 top-level tabs + 4 nested)
├── prompts/                       # Canonical prompt templates (constraints, chapter, summary, etc.)
├── tests/                         # 68 test files, pytest + unittest dual framework
├── scripts/                       # 68 operational/repair/analysis scripts
├── config/                        # JSON rule packs
├── knowledge/                     # KB helper modules (⚠️ ORPHANED — not imported by any code)
├── security/                      # Security utilities (⚠️ ORPHANED — zero imports)
├── templates/                     # Template logic (⚠️ ORPHANED — zero consumers)
├── utils.py + utils/              # ⚠️ File AND directory coexist — confusing, prefer utils/
└── docs/                          # Manuals + archival investigation reports
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| App startup | `main.py` | Creates CTk app → NovelGeneratorGUI |
| Main window wiring | `ui/main_window.py` | Tab creation + callback registration |
| UI → backend bridge | `ui/generation_handlers.py` | **1,109 lines** — 9 handler functions |
| UI complexity #1 | `ui/role_library.py` | **1,549 lines** — character archetypes (current #1 hotspot) |
| Core API surface | `novel_generator/__init__.py` | `__getattr__` lazy export with `_ATTR_MAP` |
| Pipeline orchestration | `novel_generator/pipeline.py` | Stage-based generation flow |
| Config persistence | `config_manager.py` | Reads/writes `config.json`, self-normalizing |
| LLM providers | `llm_adapters.py` | 12 adapters: OpenAI, Gemini, Azure, VolcanoEngine, SiliconFlow, Grok, MLStudio, etc. |
| Prompt templates | `prompts/` | Canonical source; `prompt_definitions.py` is compatibility shim |
| Tests | `tests/` | 68 files, 8 sub-dirs, dual pytest+unittest |
| Operational scripts | `scripts/` | 68 scripts: cleanup, repair, diagnostics |

## CODE MAP

**Core generation flow:**
```
Novel_architecture_generate → Chapter_blueprint_generate → generate_chapter_draft → finalize_chapter
```

**Core subdomains:**
- Pipeline stages: `architecture.py`, `blueprint.py`, `chapter.py`, `finalization.py`
- Knowledge: `knowledge.py`, `vectorstore_utils.py` (ChromaDB)
- State: `StoryLedger` → `GenerationStateFacade` → `WorldStateManager`, `HookTracker`, `NarrativeThreadTracker`, `TimelineManager`, `CharacterVoiceTracker` (character_voice_tracker.py, 291 lines)
- Validation: `schemas.py`, `schema_validator.py`, `validators/` (14 validators: 7 blueprint-level + 5 runtime + base). Standalone classes: `ChapterContinuityValidator` (Jaccard bigram similarity, hard gate), `CultivationStateGuard` (13-level cultivation hierarchy, hard gate), `CharacterUniquenessValidator` (weighted Jaccard, warning-level)
- Pipeline abstractions: `pipeline_interfaces.py` (19 ABCs), `pipeline.py` (concrete)

**Root-level stray modules** (20 files — architectural debt):
- `quality_checker.py` (483 lines, 9 importers — borderline active, mostly scripts/)
- `consistency_checker.py` — **9-line shim** re-exporting `novel_generator.consistency_review`
- `chapter_quality_analyzer.py` (1380 lines, 11 importers) — **ACTIVE** quality scoring
- `chapter_directory_parser.py` (922 lines, 11 importers) — **ACTIVE** chapter parsing
- `architecture_consistency_checker.py` (465 lines, 5 importers) — **ACTIVE** architecture validation
- `chapter_title_utils.py` (127 lines) — **ACTIVE** (imported by novel_generator/chapter.py)
- `fix_chapter_title_duplication.py` (239 lines) — active via chapter_title_utils (20 print() calls — should use logging)
- `tooltips.py` (42 lines, 3 importers) — **ACTIVE** UI helper
- `embedding_adapters.py` (331 lines) — embedding providers
- `prompt_definitions.py` (506 lines) — prompt bank compatibility layer
- `optimized_rate_limiter.py` (14 lines) — **near-orphaned** (only consumed by near-orphaned blueprint generators)
- `strict_blueprint_generator.py` (1595 lines) — **near-orphaned duplicate** of `novel_generator/strict_blueprint_generator_refactored.py`
- `test_anthropic_kimi.py` (34 lines) — **orphaned** test file misplaced at root
- **Truly orphaned (zero importers):** `translation_mapping.py` (497 lines), `simple_blueprint_fix.py` (74 lines), `architecture_consistency_validator.py` (938 lines)

## CONVENTIONS

- **Naming:** PascalCase classes, snake_case functions, UPPER_CASE constants
- **Type hints & docstrings** on all public functions
- **UI / business logic separation:** UI-only in `ui/`, generation logic in `novel_generator/`
- **Config-driven:** prefer `config.json` values over hardcoded runtime values
- **Lazy loading:** both `ui/__init__.py` and `novel_generator/__init__.py` use `__getattr__` for deferred imports
- **Threading:** all generation runs on daemon threads; UI updates via `master.after(0, callback)`
- **Chinese text:** RUF001-003 ignored in ruff.toml to allow Chinese characters in source
- **Prompts:** Edit prompts in `prompts/`, NOT in `prompt_definitions.py`
- **Utils:** Both `utils.py` (file, 73 lines) and `utils/` (directory) coexist — prefer `utils/`
- **Ruff config** (`ruff.toml`, NOT pyproject.toml — none exists): line-length 100, py311 target. Ignores 7 rules: E501, B008, B905, SIM108, RUF001-003. Selects E/W/F/I/B/C4/UP/SIM/TCH/RUF. Per-file: tests allow B011/F401/F811; scripts allow B011; docs/archive ignores all.
- **isort known-first-party:** `novel_generator`, `ui`, `config_manager`, `llm_adapters`
- **mypy is ADVISORY only:** CI runs with `continue-on-error: true`, only `--ignore-missing-imports`, no strict config file. Never blocks CI or commits.
- **bandit scope limited:** Pre-commit scans only `novel_generator/`, `ui/`, `main.py`, `config_manager.py`, `llm_adapters.py`. CI scans all but advisory (`|| true`). Skips B101/B601, level `-ll`.
- **CI gates:** Only `lint` (ruff check+format) and `test` (pytest, 70% coverage threshold) block PRs. `typecheck` and `security` are advisory.
- **pytest:** `pytest.ini` with `--strict-markers --strict-config`. 8 markers: unit, integration, gui, slow, network, external, smoke, regression.

## ANTI-PATTERNS

- **NEVER** commit secrets/API keys
- **NEVER** bypass validation/consistency stages in generation flow
- **NEVER** block UI thread for long-running generation tasks
- **NEVER** make root-level refactors while shipping targeted bugfixes
- **NEVER** suppress type errors with `# type: ignore` or `cast()` in production code (tests/conftest.py stubs excepted)
- Do NOT add to the 20 stray root modules — new code goes in appropriate packages
- Do NOT edit prompts in `prompt_definitions.py` — edit `prompts/` instead
- Do NOT trust `security/`, `knowledge/`, or `templates/` packages — they are orphaned dead code
- Do NOT add files to orphaned packages (`knowledge/`, `security/`, `templates/`)
- Do NOT trust `ui/generation/` sub-package — decomposed but UNUSED (file names: chapter_generator, content_validator, optimization_engine, progress_reporter, error_handler, config_manager)
- Do NOT use bare `except:` — use specific exception types
- Do NOT use `print()` in production code — use `logging.getLogger(__name__)` (violators: `fix_chapter_title_duplication.py` 20 sites, `ui/other_settings.py:82`)

## KNOWN ISSUES

- **22 `except` swallow sites** total — 8 bare `except: pass`, 14 `except Exception: pass`. NOT 20 as previously stated.
- **2 infinite `Event.wait()` without timeout** in `generation_handlers.py` — potential hang
- **`blueprint_force_resume_skip_history_validation`** — validation bypass flag exists
- **ALL 11 LLM adapters swallow exceptions** (not just 5). Every adapter returns `""` on any exception.
- **Circular import risk** between `llm_adapters.py` and `novel_generator/error_handler.py`
- **12 confirmed orphaned modules** (zero importers): `architecture_consistency_validator.py`, `battle_style_selector.py`, `blueprint_debug.py`, `blueprint_preprocessor.py`, `chapter_utils.py`, `chapter_validator.py`, `language_quality.py`, `strict_blueprint_generator_refactored.py`, `validators/blueprint_structure_validator.py`, `simple_blueprint_fix.py`, `translation_mapping.py`, `ui/new_architecture_integration.py`
- **`cast()` type suppression** in 4 source sites: `ui/__init__.py:18` (`cast(Any, value)`), `prompt_definitions.py:26` (`cast(Callable, ...)`), `novel_generator/blueprint.py:647,683` (`cast(Exception, err)`)
- **2 root-level duplicates:** `consistency_checker.py` (root ≈ novel_generator/), `strict_blueprint_generator.py` (root ≈ novel_generator/strict_blueprint_generator_refactored.py)
- **`ui/generation/`** decomposed sub-package exists but is UNUSED — not wired into main flow
- **Blueprint fragmentation** (analyzed 2026-03-30): 6 files total 11,350 lines; only 3 active (5,819 lines). 4 orphaned (zero importers): `blueprint_debug.py` (1734), `strict_blueprint_generator_refactored.py` (837), `blueprint_preprocessor.py` (359), `simple_blueprint_fix.py` root (74). 2 near-orphaned (scripts/ only): `progressive_blueprint_generator.py` (932), root `strict_blueprint_generator.py` (1595). Active keep: `blueprint.py` (5165 canonical), `core/blueprint.py` (160), `blueprint_repairer.py` (494)

## COMMANDS

```bash
# Install dependencies
pip install -r requirements.txt
pre-commit install          # Optional: set up git hooks

# Run app
python main.py

# Run tests (CI matches: 70% coverage threshold, 3.11+3.12 matrix)
pytest tests/
pytest tests/ --cov=. --cov-fail-under=70 -v   # With coverage gate

# Run specific test markers (8 total: unit integration gui slow network external smoke regression)
pytest -m unit          # Unit tests only
pytest -m integration   # Integration tests
pytest -m regression    # Regression tests

# Build executable (COLLECT mode → dist/AI_NovelGenerator_V1.4.4/)
pyinstaller main.spec

# Lint (both enforced in CI)
ruff check .
ruff format --check .

# Type check (advisory in CI, never blocks)
mypy . --ignore-missing-imports

# Security (advisory in CI)
bandit -r . -ll --skip B101,B601
```

## SUBMODULE AGENTS

- `novel_generator/AGENTS.md` — Core pipeline, state management, validation
- `novel_generator/validators/AGENTS.md` — 14 validators, two-pattern split, hard gates
- `ui/AGENTS.md` — GUI tabs, threading model, handlers
- `tests/AGENTS.md` — Test framework, patterns, markers
- `prompts/AGENTS.md` — Prompt template organization
- `scripts/AGENTS.md` — Operational scripts
- `docs/AGENTS.md` — Documentation structure

## NOTES

- Large generated output/log trees (`wxhyj/`) dominate file count — treat as runtime artifacts
- Python 3.14 triggers dependency warnings in LLM/vector stack; Python 3.12 is safer
- `docs/archive/scripts/one_off_root/` contains 48 archived root-level scripts
- Max directory depth: 5 levels
- Logging: 54 files use `logging.getLogger(__name__)`, but 47 scripts call `basicConfig()` — no centralized logging config. `llm_adapters.py` uses bare `logging.warning()` (anti-pattern). `utils.py` uses `print()` instead of logging.
- LLM Adapters (12): DeepSeek, OpenAI, Gemini, AzureOpenAI, Ollama, MLStudio, AzureAI, VolcanoEngine, SiliconFlow, ZhipuAI, Grok, 阿里云百炼(alias)
- Embedding Adapters (6): OpenAI, AzureOpenAI, Ollama, MLStudio, Gemini, SiliconFlow
