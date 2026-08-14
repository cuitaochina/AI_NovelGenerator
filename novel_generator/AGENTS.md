# AGENTS.md — novel_generator

**Updated:** 2026-06-14
**Module:** Core 4-stage novel generation pipeline + state management + validation
**Scale:** 57 source .py files, ~33,636 lines. Sub-dirs: validators/ (14), analyzers/ (2), core/ (2), config/ (JSON)

## OVERVIEW

Implements the complete novel generation pipeline: **Architecture** → **Blueprint** → **Chapter** → **Finalization**, with knowledge retrieval (ChromaDB), multi-layer validation (14 validators), and sophisticated state tracking (7 state managers).

## STRUCTURE

```
novel_generator/
├── __init__.py                    # __getattr__ lazy export via _ATTR_MAP (18 symbols)
├── pipeline.py                    # NovelGenerationPipeline + PipelineFactory (936 lines)
├── pipeline_interfaces.py         # 19 ABC classes for pipeline abstraction (542 lines)
│
├── architecture.py                # Stage 1: Novel architecture generation (207 lines)
├── blueprint.py                   # Stage 2: Chapter blueprint generation (5,165 lines!)
├── chapter.py                     # Stage 3: Chapter draft generation (1,715 lines)
├── finalization.py                # Stage 4: Chapter polishing + ledger write (364 lines)
│
├── knowledge.py                   # Knowledge file import + text splitting
├── vectorstore_utils.py           # ChromaDB vector storage + retrieval
│
├── schemas.py                     # Pydantic data schemas
├── schema_validator.py            # Schema validation logic
├── error_handler.py               # Centralized error handling
│
├── common.py                      # Shared utilities
├── llm_service.py                 # LLM call wrapper
├── chapter_utils.py               # Chapter-level helper functions
├── wordcount_utils.py             # Word count tracking
├── batch_pre_checker.py           # Pre-generation batch validation
│
├── quality_loop_controller.py     # Iterative quality improvement (3,013 lines)
├── consistency_checker.py         # Cross-chapter coherence (root duplicate)
├── strict_blueprint_generator.py  # Refactored strict blueprint logic (near-orphaned)
├── role_library.py                # Character role definitions (1,549 lines)
├── blueprint_repairer.py          # Blueprint repair logic (494 lines)
│
├── story_ledger.py                # JSON state persistence layer (469 lines)
├── state_manager.py               # WorldStateManager (224 lines)
├── hook_tracker.py                # HookTracker — hook_registry.json (174 lines)
├── narrative_threads.py           # NarrativeThreadTracker — 6 default threads (91 lines)
├── timeline_manager.py            # TimelineManager — timeline_state.json (265 lines)
├── character_voice_tracker.py     # CharacterVoiceTracker — voice fingerprints (291 lines)
│
├── text_optimizer.py              # Text optimization with ChapterQualityAnalyzer
├── batch_quality_check.py         # Batch quality checking utilities
│
├── analyzers/                     # Analysis modules (⚠️ ORPHANED — chapter_quality.py duplicates root chapter_quality_analyzer.py)
│   ├── __init__.py
│   └── chapter_quality.py         # 804 lines, zero external importers
│
├── core/                          # Lazy-indexed blueprint access + story rules (⚠️ NO __init__.py, namespace package)
│   ├── blueprint.py               # IndexedBlueprint, get_blueprint() — used by validators/ (160 lines)
│   └── rules.py                   # StoryRulesConfig singleton, loads config/story_rules.json (90 lines)
│
└── validators/                    # Blueprint + runtime validation (14 validators) — see validators/AGENTS.md
    ├── __init__.py                # Exports 7 blueprint validators + base (26 lines)
    ├── base.py                    # BaseValidator + ValidationContext (56 lines)
    │
    │  ── Blueprint-level (7, BaseValidator-based) ──
    ├── placeholder.py             # PlaceholderDetector (111 lines)
    ├── structure.py               # StructureValidator (158 lines)
    ├── duplicate.py               # DuplicateDetector (159 lines)
    ├── consistency.py             # ConsistencyValidator (240 lines)
    ├── female_growth.py           # FemaleGrowthValidator (64 lines)
    ├── romance.py                 # RomanceValidator (110 lines)
    ├── foreshadowing.py           # ForeshadowingValidator (94 lines)
    │
    │  ── Runtime standalone (5, NO BaseValidator) ──
    ├── blueprint_structure_validator.py  # ⚠️ ORPHANED (450 lines, zero importers)
    ├── chapter_continuity_validator.py  # HARD GATE: Jaccard bigram (158 lines)
    ├── character_lifecycle_validator.py # HARD GATE: dead char resurrection (127 lines)
    ├── character_uniqueness_validator.py # WARNING: weighted Jaccard (317 lines)
    └── cultivation_state_guard.py       # HARD GATE: cultivation jump (139 lines)
```

## WHERE TO LOOK

| Task | File | Key Symbols | Notes |
|------|------|-------------|-------|
| Pipeline API | `__init__.py` | `_ATTR_MAP`, lazy exports | 18 public symbols |
| Pipeline orchestration | `pipeline.py` | `NovelGenerationPipeline`, `PipelineFactory` | 936 lines |
| Architecture | `architecture.py` | `Novel_architecture_generate` | Stage 1 |
| Blueprint | `blueprint.py` | `Chapter_blueprint_generate` | Stage 2 — **5,165 lines** |
| Chapter draft | `chapter.py` | `generate_chapter_draft`, `build_chapter_prompt` | Stage 3 — uses ChromaDB |
| Finalization | `finalization.py` | `finalize_chapter` | Stage 4 — ledger write with 3-retry backoff |
| Quality loop | `quality_loop_controller.py` | `QualityLoopController`, `QualityLoopPolicy` | **3,013 lines**, 6 hard gates |
| State persistence | `story_ledger.py` | `StoryLedger`, `record_chapter_update` | character_abilities field |
| Knowledge import | `knowledge.py` | `import_knowledge_file` | File split → ChromaDB |
| Vector store | `vectorstore_utils.py` | ChromaDB ops | Search + filter + inject |
| Schemas | `schemas.py` | Pydantic models | Data shape definitions |
| Validation | `schema_validator.py` | Schema validation | Pre-generation checks |
| Error handling | `error_handler.py` | Centralized errors | ⚠️ Circular import risk with llm_adapters.py |
| Pipeline ABCs | `pipeline_interfaces.py` | 19 abstract classes | Extensible pipeline design |
| World state | `state_manager.py` | `WorldStateManager` | world_state.json |
| Hooks | `hook_tracker.py` | `HookTracker` | hook_registry.json |
| Timeline | `timeline_manager.py` | `TimelineManager` | timeline_state.json |
| Character voice | `character_voice_tracker.py` | `CharacterVoiceTracker` | Voice fingerprints |

## STATE MANAGEMENT HIERARCHY

```
StoryLedger (story_ledger.py, 469 lines — JSON persistence)
  └── GenerationStateFacade (110 lines — unified access)
        ├── WorldStateManager (state_manager.py, 224 lines)
        ├── HookTracker (hook_tracker.py, 174 lines)
        ├── NarrativeThreadTracker (narrative_threads.py, 91 lines)
        ├── TimelineManager (timeline_manager.py, 265 lines)
        └── CharacterVoiceTracker (character_voice_tracker.py, 291 lines)
```

## QUALITY LOOP CONTROLLER (quality_loop_controller.py — 3,013 lines)

The iterative quality improvement engine. Runs validation + LLM critique in a loop until quality thresholds met.

**6 Hard Gate Reasons** (block generation if triggered):
1. `hard_gate_rule_conflict` — consistency rule violations
2. `hard_gate_llm_consistency` — LLM-detected inconsistencies
3. `hard_gate_timeline_conflict` — timeline contradictions
4. `hard_gate_character_resurrection` — dead characters reappearing
5. `hard_gate_chapter_continuity` — 🆕 chapter opening/ending text repetition (Jaccard ≥ 0.7)
6. `hard_gate_cultivation_jump` — 🆕 cultivation level jumps >2 without breakthrough keywords

**QualityLoopPolicy dataclass** fields:
- `consistency_hard_gate: bool = True`
- `timeline_hard_gate: bool = True`
- `continuity_hard_gate: bool = True` (🆕)
- `cultivation_hard_gate: bool = True` (🆕)

**Integration points for validators** (line references):
- Import: L145-153 (try/except with AVAILABLE flags)
- Init: L414-458 (after character_lifecycle, before density_checker)
- Gate check: L1189-1270 (validate + append hard_gate_X to trigger_reasons)
- Hard gate eval: L1507-1515 (4 sequential `hard_gate_blocked or (...)` checks)
- Final status: L2117-2143 (6 hard_gate_reasons in both lists)

## VALIDATION LAYERS (4 levels)

1. **schema_validator.py** — Structural schema validation
2. **validators/ subpackage** — 14 specialized validators:
   - **Blueprint-level (7)**: PlaceholderDetector, StructureValidator, DuplicateDetector, ConsistencyValidator, FemaleGrowthValidator, RomanceValidator, ForeshadowingValidator
   - **Runtime (5)**: BlueprintValidator, ChapterContinuityValidator (🆕 hard gate), CharacterLifecycleValidator (hard gate), CharacterUniquenessValidator (🆕 WARNING only), CultivationStateGuard (🆕 hard gate)
3. **blueprint.py inline** — Inline validation in blueprint generation
4. **quality_loop_controller.py** — Iterative quality loop with 6 hard gates

### New Validator Details (🆕 2026-04-02)

| Validator | File | Lines | Level | Gate |
|-----------|------|-------|-------|------|
| ChapterContinuityValidator | `chapter_continuity_validator.py` | 158 | Hard | Jaccard bigram ≥ 0.7 = blocked |
| CultivationStateGuard | `cultivation_state_guard.py` | 139 | Hard | >2 level jump without breakthrough = blocked |
| CharacterUniquenessValidator | `character_uniqueness_validator.py` | 317 | Warning | Weighted Jaccard 0.7/0.3 feature/ability |

All 3 follow standalone class pattern (no BaseValidator inheritance) — validate raw chapter text, not blueprints.

## KNOWLEDGE RETRIEVAL FLOW

```
User file → knowledge.py (split into chunks)
         → vectorstore_utils.py (ChromaDB store)
         → chapter.py build_chapter_prompt (search + filter + inject into prompt)
```

## CORE EXPORTS (__init__.py)

Lazy-loaded via `__getattr__` with `_ATTR_MAP` (18 symbols):
- `Novel_architecture_generate`
- `Chapter_blueprint_generate` (Strict)
- `generate_chapter_draft`
- `finalize_chapter`
- `import_knowledge_file`
- `schemas`, `schema_validator`
- `error_handler`
- `pipeline_interfaces`, `pipeline`
- `StoryLedger`, `GenerationStateFacade`
- + more

## CONVENTIONS

- **Pipeline order is mandatory**: architecture → blueprint → chapter → finalization
- **Validation**: 14 validators run in sequence; never skip
- **Error handling**: Use `error_handler` for consistent error reporting
- **State management**: `GenerationStateFacade` tracks all generation state
- **Lazy imports**: `__init__.py` uses `__getattr__` to defer heavy imports
- **Prompt source**: Import prompts from `prompt_definitions.py` (which re-exports from `prompts/`)
- **Standalone validators**: New runtime validators (continuity, cultivation, uniqueness) are standalone classes, NOT in `validators/__init__.py`

## ANTI-PATTERNS

- Do NOT skip blueprint validation — 4 layers exist for a reason
- Do NOT generate chapters without architecture
- Do NOT ignore consistency warnings from `consistency_checker.py`
- Do NOT modify schemas directly — use `schema_validator.py`
- Do NOT bypass `error_handler` exceptions
- Do NOT add new files without updating `__init__.py` `_ATTR_MAP`
- Do NOT add validators to `validators/__init__.py` — new standalone pattern
- Do NOT trust `core/` subpackage — it has NO `__init__.py`

## KNOWN ISSUES

- **Blueprint fragmentation** (analyzed 2026-03-30): 6 files total 11,350 lines; only 3 active (5,819 lines). 4 orphaned (zero importers): `blueprint_debug.py` (1734), `strict_blueprint_generator_refactored.py` (837), `blueprint_preprocessor.py` (359), `simple_blueprint_fix.py` root (74). 2 near-orphaned (scripts/ only): `progressive_blueprint_generator.py` (932), root `strict_blueprint_generator.py` (1595). Active keep: `blueprint.py` (5165 canonical), `core/blueprint.py` (160), `blueprint_repairer.py` (494)
- **Root duplicates**: `consistency_checker.py` (9-line shim re-exporting novel_generator.consistency_review), `strict_blueprint_generator.py` (1,595 lines) exist at both root and here
- **Circular import risk** between `error_handler.py` and root `llm_adapters.py`
- **`blueprint_force_resume_skip_history_validation`** bypass flag — be cautious
- **12 confirmed orphaned modules** (zero importers): `architecture_consistency_validator.py`, `battle_style_selector.py`, `blueprint_debug.py`, `blueprint_preprocessor.py`, `chapter_utils.py`, `chapter_validator.py`, `language_quality.py`, `strict_blueprint_generator_refactored.py`, `validators/blueprint_structure_validator.py`, `simple_blueprint_fix.py`, `translation_mapping.py`, `ui/new_architecture_integration.py`

## NOTES

- `blueprint.py` at 5,165 lines is the single largest source file — edits require care
- `quality_loop_controller.py` at 3,022 lines is the #2 complexity hotspot
- `role_library.py` (1,549 lines, in ui/) is the #1 UI complexity hotspot; `generation_handlers.py` (1,109 lines) is #3
- Progressive generation and blueprint-repair workflow is a first-class pattern
- Quality loop provides iterative improvement via multiple critique agents + 6 hard gates
