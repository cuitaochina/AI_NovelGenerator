# AGENTS.md — prompts

**Module:** Canonical prompt template modules for novel generation pipeline

**Source-of-truth:** This package is the canonical source for all prompt templates.

## OVERVIEW

`prompts/` contains structured prompt templates organized by pipeline stage. The root-level `prompt_definitions.py` re-exports these as a compatibility shim — the generation pipeline imports from `prompt_definitions.py`, which imports from here.

## STRUCTURE

```
prompts/
├── __init__.py              # Re-exports all prompt variables from sub-modules
├── constraints.py           # Format constraints, word count templates, anti-repetition rules
├── constants.py             # Genre constants: ending styles, battle styles, cultivation progress, volume mapping
├── chapter_prompts.py       # Chapter draft prompt templates (first + subsequent chapters)
├── summary_prompts.py       # Summary and knowledge retrieval prompts (4 templates)
├── snowflake_prompts.py     # Snowflake-method prompts: seed, characters, world, plot (4 templates)
├── character_prompts.py     # Character state create/update prompts
├── quality_control.py       # Scoring, improvement, hook system, pacing formula
└── blueprint_prompts.py     # ⚠️ DEPRECATED — all content commented out, points to prompt_definitions.py
```

## WHERE TO LOOK

| Task | File | Key Exports |
|------|------|-------------|
| Chapter format rules | `constraints.py` | `FORMAT_CONSTRAINTS`, `WORD_COUNT_TEMPLATE`, `LANGUAGE_PURITY`, `ANTI_REPETITION`, `get_common_constraints()`, `get_chapter_constraints()` |
| Genre constants | `constants.py` | `ENDING_STYLES`, `BATTLE_STYLE_POOL`, `CULTIVATION_PROGRESS_MAP`, `VOLUME_MAPPING`, `get_cultivation_constraint()`, `get_volume_info()` |
| First chapter prompt | `chapter_prompts.py` | `first_chapter_draft_prompt` |
| Next chapter prompt | `chapter_prompts.py` | `next_chapter_draft_prompt` |
| Summary prompts | `summary_prompts.py` | `summarize_recent_chapters_prompt`, `knowledge_search_prompt`, `knowledge_filter_prompt`, `summary_prompt` |
| Architecture prompts | `snowflake_prompts.py` | `core_seed_prompt`, `character_dynamics_prompt`, `world_building_prompt`, `plot_architecture_prompt` |
| Character state prompts | `character_prompts.py` | `create_character_state_prompt`, `update_character_state_prompt` |
| Quality scoring | `quality_control.py` | `SCORING_PROMPT`, `IMPROVEMENT_PROMPT`, `QUALITY_CONFIG`, `HOOK_SYSTEM`, `PACING_FORMULA`, `get_rhythm_position()` |

## CONVENTIONS

- All prompt templates are **Python f-string templates** using `.format()` for parameter injection
- Chapter prompts are very large (140+ lines each) with many `{placeholder}` fields
- No template engine — raw Python string formatting only
- Zero external dependencies — all modules are pure data (string constants + simple functions)
- `__init__.py` re-exports everything for convenient `from prompts import X` usage

## IMPORT CHAIN

```
novel_generator/*.py → prompt_definitions.py → prompts/*
```

- `prompt_definitions.py` (root, 506 lines) imports `prompts/` as `_canonical_prompts` and re-exports selected values
- 22 importers use `prompt_definitions.py`, only 1 (prompt_definitions itself) imports `prompts/` directly
- `prompt_definitions.py` still contains specialized content not yet migrated: style guides, blueprint templates

## ANTI-PATTERNS

- Do NOT edit prompts in `prompt_definitions.py` directly — edit the corresponding file in `prompts/` instead
- Do NOT use a template engine (Jinja, etc.) — stick with Python f-strings
- Do NOT add new prompt files without updating `__init__.py` exports
- `blueprint_prompts.py` is DEPRECATED — do not use it, do not revive it

## NOTES

- The dual-source problem (`prompt_definitions.py` vs `prompts/`) should be resolved by migrating remaining content from `prompt_definitions.py` into `prompts/` and making `prompt_definitions.py` a thin re-export shim
- `finalization.py` imports `summary_prompt` and `update_character_state_prompt` directly from `prompt_definitions.py`
- All prompt content is in Chinese (simplified) — maintain Chinese when editing
