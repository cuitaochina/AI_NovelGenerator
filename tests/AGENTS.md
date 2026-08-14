# AGENTS.md — tests

**Updated:** 2026-06-14
**Module:** 68+ test files across 8 sub-directories, dual pytest + unittest framework
**Dependencies:** pytest>=7.0, pytest-cov>=4.0, pytest-mock>=3.10, pytest-asyncio>=0.21

## OVERVIEW

Comprehensive test suite using **pytest** (mainstream) with **unittest.TestCase** for legacy regression. Global `conftest.py` provides module-level stubs for heavy dependencies (openai, langchain, azure, tkinter) — NOTE: conftest.py has ZERO `@pytest.fixture` definitions; fixtures live in individual test files. 8 pytest markers declared but sparsely used in practice.

## STRUCTURE

```
tests/
├── conftest.py                              # Global fixtures: module stubs for openai/langchain/azure/tkinter (180 lines)
├── pytest.ini                               # strict markers, 8 custom markers
│
├── test_blueprint_indexer.py                # Blueprint parsing/indexing
├── test_chapter_utils.py                    # Chapter utility tests
├── test_progressive_generator.py            # Progressive generation tests
├── test_root_cause_fixes.py                 # Regression tests for specific bugs
├── test_generation_handlers_batch_helpers.py # Batch handler tests (1787 lines)
├── test_blueprint_guardrails.py             # Blueprint safety guardrails (1644 lines)
├── test_consistency_checker.py              # Consistency checker tests
├── test_consistency_review.py               # Consistency review tests
├── test_critique_agent.py                   # Critique agent tests
├── test_timeline_manager.py                 # Timeline manager tests
│
├── contract/                                # Contract-based tests
│   └── (contract test files)
│
├── core_modules/                            # "Fixed" revision pattern — updated module tests
│   └── (module-specific test files)
│
├── data/                                    # Test data fixtures
├── dummy_novel/                             # Complete sample novel for testing
├── fixtures/                                # Shared test fixtures
│
├── gui/                                     # GUI-specific tests
├── integration/                             # End-to-end flow tests
└── unit/                                    # Isolated component tests (53 files)
    ├── test_chapter_continuity_validator.py     # 19 tests for ChapterContinuityValidator
    ├── test_cultivation_state_guard.py          # 25 tests for CultivationStateGuard
    ├── test_character_uniqueness_validator.py   # 22 tests for CharacterUniquenessValidator
    ├── test_quality_scoring_prompt_contract.py  # Quality scoring contract tests
    ├── test_chapter_directory_parser_novel_directory.py  # Chapter directory tests
    ├── test_chapter_blueprint_split_storage.py  # Blueprint split storage tests
    ├── test_quality_checker_step2_alignment.py  # Quality checker alignment
    ├── test_quality_checker_issue_caps.py       # Quality checker issue caps
    └── ... (45+ more unit test files)
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| Global stubs | `conftest.py` | Module stubs for heavy deps (openai, langchain, azure, tkinter) — NO `@pytest.fixture` defined; 5 `# type: ignore` for optional imports |
| Pytest config | `pytest.ini` | Strict markers, 8 markers defined |
| Blueprint tests | `test_blueprint_indexer.py` | Blueprint parsing/indexing |
| Chapter tests | `test_chapter_utils.py` | Chapter utilities |
| Progressive gen | `test_progressive_generator.py` | Incremental generation |
| Regression suite | `test_root_cause_fixes.py` | Bug regression tests |
| Batch handler tests | `test_generation_handlers_batch_helpers.py` | **1787 lines** |
| Blueprint guardrails | `test_blueprint_guardrails.py` | **1644 lines** |
| Consistency checker | `test_consistency_checker.py` | Consistency validation |
| Consistency review | `test_consistency_review.py` | Consistency review flow |
| Critique agent | `test_critique_agent.py` | Critique agent tests |
| Timeline manager | `test_timeline_manager.py` | Timeline management |
| **New validators (unit/)** | | |
| Chapter continuity | `unit/test_chapter_continuity_validator.py` | **19 tests** — Jaccard bigram similarity, hard gate |
| Cultivation state | `unit/test_cultivation_state_guard.py` | **25 tests** — 13-level hierarchy, hard gate |
| Character uniqueness | `unit/test_character_uniqueness_validator.py` | **22 tests** — weighted Jaccard, warning-level |
| Quality scoring | `unit/test_quality_scoring_prompt_contract.py` | Quality scoring contract tests |
| Chapter directory | `unit/test_chapter_directory_parser_novel_directory.py` | Chapter directory parsing |
| Blueprint split | `unit/test_chapter_blueprint_split_storage.py` | Blueprint split storage |
| Quality checker step2 | `unit/test_quality_checker_step2_alignment.py` | Step2 alignment tests |
| Quality checker caps | `unit/test_quality_checker_issue_caps.py` | Issue cap tests |
| Unit tests | `unit/` | 53 files — isolated component tests |
| Integration tests | `integration/` | End-to-end flows |
| GUI tests | `gui/` | CustomTkinter tests |
| Contract tests | `contract/` | Contract-based tests |
| Core module tests | `core_modules/` | "Fixed" revision pattern |

## PYTEST MARKERS (8 total)

```ini
@pytest.mark.unit          # Isolated unit tests
@pytest.mark.integration   # Integration tests (may need fixtures)
@pytest.mark.gui           # GUI-specific tests
@pytest.mark.slow          # Slow-running tests
@pytest.mark.network       # Network-dependent tests
@pytest.mark.external      # External service tests
@pytest.mark.smoke         # Smoke tests
@pytest.mark.regression    # Bug regression tests
```

## MOCKING STRATEGY

- **Primary:** `monkeypatch` dominates (349 uses across 19 files)
- **Secondary:** Minimal `unittest.mock.patch` usage (legacy)
- **Global stubs:** `conftest.py` provides module-level stubs for openai, langchain, azure, tkinter — these prevent import errors in all tests. **NOTE:** conftest.py has ZERO `@pytest.fixture` definitions; actual fixtures live in individual test files (18 `@pytest.fixture` across 10 files)
- **No real LLM calls:** All LLM interactions are mocked

## CONVENTIONS

- **Framework:** pytest (primary), unittest.TestCase (legacy regression only)
- **Test naming:** `test_<function_name>_<scenario>`
- **Fixtures:** Define in `conftest.py` for project-wide reuse
- **Test data:** Use `data/` and `fixtures/` directories
- **Isolation:** Unit tests are fully isolated; integration tests may depend on fixtures
- **"Fixed" pattern:** `core_modules/` uses a revision naming pattern for updated module tests

## UNIQUE PATTERNS

- **AST static analysis tests** — verify code structure without execution
- **Fail-closed safety tests** — ensure system fails safely on invalid input
- **"Fixed" revision pattern** in `core_modules/` — tracks module test updates
- **Dummy novel** — complete test novel in `dummy_novel/` for integration testing
- **Root cause tests** — dedicated regression suite (`test_root_cause_fixes.py`)

## ANTI-PATTERNS

- Do NOT use production data in tests — use `data/` and `fixtures/`
- Do NOT hardcode paths — use fixtures and `dummy_novel/`
- Do NOT skip tests without a comment explaining why
- Do NOT mock LLM calls in integration tests (they're already globally stubbed)
- Do NOT use `unittest.mock.patch` for new tests — use `monkeypatch` instead

## COMMANDS

```bash
# Run all tests
pytest tests/

# By marker
pytest -m unit              # Unit tests only
pytest -m integration       # Integration tests
pytest -m regression        # Regression tests
pytest -m "not slow"        # Skip slow tests

# With coverage
pytest tests/ --cov=novel_generator --cov=ui

# Specific file
pytest tests/test_blueprint_indexer.py -v
```

## NOTES

- 68 test files total across 8 sub-directories (excluding __pycache__)
- 66 new tests added for 3 new validators: `ChapterContinuityValidator` (19), `CultivationStateGuard` (25), `CharacterUniquenessValidator` (22)
- 100+ tests now pass (66 new validator tests + 34+ existing lifecycle/story_ledger tests)
- **3 fully-skipped test files in unit/** (dead test code, ~2000+ lines): `test_generation_handlers_batch_helpers.py` (1875L, `pytestmark = pytest.mark.skip` — "41/42 imports missing"), `test_generation_handlers_runtime_guard.py`, `test_generation_handlers_telemetry.py`
- `test_generation_handlers_batch_helpers.py` is in `unit/`, NOT root (despite some docs listing it as root)
- `data/` and `fixtures/` directories are **EMPTY** — only `dummy_novel/` has real test data
- GUI tests require display or virtual framebuffer (Xvfb)
- Integration tests may need `dummy_novel/` populated with test data
- `conftest.py` (180 lines) provides global stubs preventing import errors across all test files
- Coverage threshold 70% enforced in **CI** (`ci.yml` `--cov-fail-under=70`), NOT in `pytest.ini`
- Markers are sparsely used in practice: only 4 `@pytest.mark.*` decorator uses (3 files) + 6 module-level `pytestmark` — most tests have NO marker classification
- `gui` marker description references pytest-qt but it is NOT in test dependencies
