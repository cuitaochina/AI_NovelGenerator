# AGENTS.md — novel_generator/validators

**Module:** 14 validators (7 blueprint-level + 5 runtime + 1 orphaned), 2,209 lines total
**Role:** Pre-generation blueprint checks + runtime hard-gate enforcement

## OVERVIEW

Two distinct validation patterns coexist: **BaseValidator-based blueprint checks** (pre-generation) and **standalone runtime validators** (hard gates during chapter generation). Adding a validator requires choosing the correct pattern.

## STRUCTURE

```
validators/
├── __init__.py                         # Exports 7 blueprint validators + base (26 lines)
├── base.py                             # BaseValidator ABC + ValidationContext (56 lines)
│
│  ── Blueprint-level (7, BaseValidator-based, in __init__.py) ──
├── placeholder.py                      # PlaceholderDetector — placeholder text (111 lines)
├── structure.py                        # StructureValidator — required modules (158 lines)
├── duplicate.py                        # DuplicateDetector — cross-chapter duplication (159 lines)
├── consistency.py                      # ConsistencyValidator — cross-section logic (240 lines)
├── female_growth.py                    # FemaleGrowthValidator — female character arcs (64 lines)
├── romance.py                          # RomanceValidator — romance plot density (110 lines)
├── foreshadowing.py                    # ForeshadowingValidator — foreshadowing consistency (94 lines)
│
│  ── Runtime standalone (4, NO BaseValidator, NOT in __init__.py) ──
├── chapter_continuity_validator.py     # HARD GATE: Jaccard bigram ≥0.7 (158 lines)
├── cultivation_state_guard.py          # HARD GATE: cultivation jump >2 levels (139 lines)
├── character_lifecycle_validator.py    # HARD GATE: dead character resurrection (127 lines)
├── character_uniqueness_validator.py   # WARNING: weighted Jaccard 0.7/0.3 (317 lines)
│
│  ── Orphaned ──
└── blueprint_structure_validator.py    # ⚠️ ZERO IMPORTERS — 450 lines, do not use (BlueprintValidator class)
```

## TWO VALIDATION PATTERNS

### Pattern A — Blueprint BaseValidator (pre-generation)

- Inherits `BaseValidator` from `base.py`, takes `ValidationContext` as `__init__` param
- Implements `.validate()` → returns standardized dict: `{name, passed, score, issues, warnings}`
- Optional `.scan_all_chapters()` for batch checks
- Registered in `__init__.py`, invoked by `batch_pre_checker.py` (`BatchPreChecker` class)
- Results aggregated into `report["checks"]` + `report["deep_checks"]` + per-chapter risk profiles

### Pattern B — Runtime standalone (hard gates during generation)

- NO shared base class; each has custom `__init__(novel_path | ledger_dir | None)`
- Operates on raw chapter text + story ledger JSON (NOT ValidationContext)
- Returns validator-specific structures; severity enforced by caller
- NOT in `__init__.py`; imported via `try/except` + `AVAILABLE` flags in `quality_loop_controller.py` (L147-177)
- Feeds 6 `hard_gate_*` reasons into `trigger_reasons`

## WHERE TO LOOK

| Task | File | Notes |
|------|------|-------|
| Base class + context | `base.py` | `BaseValidator(ABC)` + `ValidationContext` — the shared contract |
| Add blueprint validator | Pattern A | Inherit BaseValidator, implement `.validate()`, register in `__init__.py` |
| Add runtime validator | Pattern B | Standalone class, import in `quality_loop_controller.py` with AVAILABLE flag |
| Blueprint invocation | `../batch_pre_checker.py` | `BatchPreChecker` — instantiates 7 validators, aggregates report |
| Runtime invocation | `../quality_loop_controller.py` L147-177 | `try/except` imports + AVAILABLE flags + hard_gate reasons |
| Character lifecycle | Also in `../chapter.py:1056` | Second import site beyond quality_loop |

## DECISION GUIDE: Which pattern to use?

```
Is this a pre-generation blueprint structural check?
  → YES: Pattern A (BaseValidator, register in __init__.py)
  → NO: Is this a runtime hard gate / warning during chapter generation?
         → YES: Pattern B (standalone, import in quality_loop_controller.py)
         → NO: Put the logic elsewhere, not in validators/
```

## ANTI-PATTERNS

- Do NOT implement `pipeline_interfaces.Validator` (L290) — it's a **paper interface** with different method signatures (`validate_blueprint`/`validate_chapter`); NO validator uses it. Implement BaseValidator or standalone instead.
- Do NOT use `blueprint_structure_validator.py` (450 lines) — it's **orphaned** (zero importers). The active structure validator is `structure.py` (158 lines).
- Do NOT add runtime validators to `__init__.py` — runtime validators stay standalone (Pattern B)
- Do NOT skip the `try/except AVAILABLE` pattern when importing runtime validators — missing dependencies should degrade gracefully

## NOTES

- `ValidationContext` delegates to `novel_generator.core.blueprint` (`IndexedBlueprint`, `get_blueprint()`) for lazy blueprint access
- Blueprint validators have a `risk_score` attribute (0-100) used by `BatchPreChecker` to compute `chapter_risk_profiles`
- The orphaned `blueprint_structure_validator.py` (450 lines) is a candidate for deletion or merge into `structure.py` (158 lines)
- `pipeline_interfaces.Validator` (L290) creates confusion — contributors may implement the wrong interface
