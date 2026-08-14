# AGENTS.md — ui

**Updated:** 2026-06-14
**Module:** CustomTkinter tabbed GUI — 8 top-level tabs, 18 source files, 10,087 total lines
**Scale:** role_library.py is the #1 complexity hotspot at 1,549 lines (character archetypes)

## OVERVIEW

CustomTkinter GUI with 8 top-level tabs. `NovelGeneratorGUI` (in `main_window.py`) IS the application state — no Model-View separation. All generation runs on 7 daemon threads with UI updates marshalled via 27 `.after()` calls across UI files.

## STRUCTURE

```
ui/
├── __init__.py                 # Lazy export via __getattr__ — defers heavy imports (18 lines)
├── role_library.py             # Pre-defined character roles (#1 hotspot, 1,549 lines)
├── config_tab.py               # LLM settings sub-tab (1,111 lines, nested in Main Functions)
├── generation_handlers.py      # 9 handler functions mixed into NovelGeneratorGUI (1,109 lines)
├── other_settings.py           # "Other Settings" tab (885 lines)
├── main_window.py              # NovelGeneratorGUI class — THE state container (689 lines)
├── quality_logs_tab.py         # "评分日志 Quality Logs" tab (496 lines)
├── new_architecture_integration.py  # ⚠️ Orphaned — no production importers (397 lines)
├── novel_params_tab.py         # Novel parameters sub-tab (251 lines)
├── main_tab.py                 # "Main Functions" tab (143 lines)
├── chapters_tab.py             # Chapters Manage tab (140 lines)
├── summary_tab.py              # Global Summary tab (57 lines)
├── setting_tab.py              # Novel Architecture tab (56 lines)
├── directory_tab.py            # Chapter Blueprint tab (56 lines)
├── character_tab.py            # Character State tab (56 lines)
├── proxy_utils.py              # Proxy configuration helper (55 lines, active)
├── context_menu.py             # Right-click context menus for chapters (54 lines)
└── helpers.py                  # UI utility functions (7 lines)
│
└── generation/                 # ⚠️ ORPHANED (2,958 lines) — decomposed but UNUSED
    ├── __init__.py             # Not imported by any production code (41 lines)
    ├── optimization_engine.py  # (593 lines)
    ├── progress_reporter.py    # (578 lines)
    ├── content_validator.py    # (528 lines)
    ├── chapter_generator.py    # (526 lines)
    ├── error_handler.py        # (377 lines)
    └── config_manager.py       # (315 lines)
```

## TAB STRUCTURE (8 top-level tabs)

1. **Main Functions** (main_tab.py) — Contains nested config sub-tabview:
   - LLM Model (config_tab.py, 1,111 lines)
   - Embedding settings
   - Config Choose
   - Proxy setting
2. **Novel Architecture** (setting_tab.py, 56 lines)
3. **Chapter Blueprint** (directory_tab.py, 56 lines)
4. **Character State** (character_tab.py, 56 lines)
5. **Global Summary** (summary_tab.py, 57 lines)
6. **Chapters Manage** (chapters_tab.py, 140 lines)
7. **Other Settings** (other_settings.py, 885 lines)
8. **评分日志 Quality Logs** (quality_logs_tab.py, 496 lines)

## WHERE TO LOOK

| Task | File | Key Symbols | Notes |
|------|------|-------------|-------|
| App entry | `main_window.py` | `NovelGeneratorGUI` | THE state container (689 lines) |
| Tab wiring | `main_window.py` L234-244 | Tab creation | All 8 build_*_tab() calls |
| Callback registration | `main_window.py` L662-689 | Method assignment | 27 methods assigned as class attrs |
| Generation triggers | `generation_handlers.py` | 9 handler functions | Mixed into GUI class (1,109 lines) |
| LLM config | `config_tab.py` | API keys, model selection | Nested in Main Functions (1,111 lines) |
| Novel params | `novel_params_tab.py` | Title, genre, word count | |
| Chapter operations | `chapters_tab.py` | Chapter list, actions | |
| Quality logs | `quality_logs_tab.py` | Quality scoring output | 496 lines |
| Context menus | `context_menu.py` | Right-click actions | |
| Character roles | `role_library.py` | Pre-defined archetypes | #1 hotspot (1,549 lines) |
| Proxy config | `proxy_utils.py` | Proxy settings helper | Active (55 lines) |
| UI utilities | `helpers.py` | Common helpers | 7 lines |

## GENERATION HANDLERS (generation_handlers.py — 1,109 lines)

9 handler functions mixed into `NovelGeneratorGUI` as class attributes:

| Function | Line | Purpose |
|----------|------|---------|
| `generate_novel_architecture_ui` | L26 | Stage 1 trigger |
| `generate_chapter_blueprint_ui` | L92 | Stage 2 trigger |
| `generate_chapter_draft_ui` | L152 | Stage 3 trigger |
| `finalize_chapter_ui` | L372 | Stage 4 trigger |
| `do_consistency_check` | L489 | Consistency validation |
| `generate_batch_ui` | L553 | Batch generation |
| `import_knowledge_handler` | L895 | Knowledge import |
| `clear_vectorstore_handler` | L967 | Vector store reset |
| `show_plot_arcs_ui` | L987 | Plot arc display |

## THREADING MODEL

- **7 daemon threads** — all fire-and-forget, no thread pooling
- **27 `.after()` calls** across UI files — ALL UI updates marshalled to main thread
- **Thread-safe methods**: `safe_log()`, `disable_button_safe()`, `enable_button_safe()`, `safe_log_quality_score_event()`, `safe_log_precheck_risk_event()`
- **No shared cancellation** — each thread runs independently
- **Pattern**: `threading.Thread(target=task, daemon=True).start()` + `self.master.after(0, callback)`

## CALLBACK PATTERN ("Mixin by class attribute assignment")

Standalone functions with `self` param imported and assigned as class attrs in `main_window.py` L662-689:
- 9 methods from `generation_handlers.py`
- 18 methods from other tab modules
- Pattern: `self.method_name = imported_function` at class level

## CONVENTIONS

- **CustomTkinter widgets**: Use `CTkButton`, `CTkLabel`, `CTkEntry`, etc.
- **Tab structure**: Each major feature = separate tab
- **Event handling**: Callbacks in `generation_handlers.py`
- **State**: `NovelGeneratorGUI` IS the state — no separate ViewModel
- **Config**: Loaded/saved via `config_manager.ConfigManager`
- **UI updates**: ALWAYS via `master.after(0, callback)` from background threads
- **Lazy loading**: `ui/__init__.py` uses `__getattr__` for deferred imports
- **Config auto-save**: `trace_add` with 500-2000ms debounce timers

## ANTI-PATTERNS

- **NEVER** block UI thread — always use daemon threads for generation
- **NEVER** update widgets directly from background threads — use `master.after()`
- **NEVER** hardcode paths — use `directory_tab` config
- **NEVER** bypass `generation_handlers.py` for backend calls
- **NEVER** wire into `ui/generation/` — it is ORPHANED and UNUSED
- Do NOT add to `generation_handlers.py` without strong justification — it's already 1,109 lines
- Do NOT use `print()` in UI code — use logging (violator: `other_settings.py:82`)

## KNOWN ISSUES

- **2 infinite `Event.wait()` without timeout** in `generation_handlers.py` — potential hang
- **No shared cancellation** mechanism between threads
- **No thread pooling** — all 7 threads are fire-and-forget
- **`ui/generation/` sub-package** (7 files, 2,958 lines) — ORPHANED, zero importers in production
- **`new_architecture_integration.py`** (397 lines) — no production importers; has regression test only
- **`cast(Any, value)` type suppression** in `ui/__init__.py:18`
- **`role_library.py:1152`** has bare `except:` (os.remove context)
- **`other_settings.py:82`** uses `print(e)` instead of logging

## NOTES

- `ui/generation/` sub-package was a decomposition attempt but is NOT wired into main flow — do not rely on it
- Config auto-save uses `trace_add` with debouncing — changes batch within 500-2000ms windows
- `role_library.py` (1,549 lines) contains pre-defined character archetypes for the character tab
- `generation_handlers.py` imports from root-level modules (`chapter_quality_analyzer`, `architecture_consistency_checker`, `chapter_directory_parser`) — cross-package dependency
- `proxy_utils.py` is active but was missing from prior AGENTS.md — imported by `main_window.py` and `config_tab.py`
