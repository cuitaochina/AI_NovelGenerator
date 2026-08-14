"""Regression test: semantic_dedup_validator imported but never invoked.

Audit finding (P0, generation-quality): ``quality_loop_controller.py:187-193``
imports ``semantic_dedup_validator`` and sets ``SEMANTIC_DEDUP_AVAILABLE = True``:

    from novel_generator.validators.semantic_dedup_validator import (
        ...
    )
    SEMANTIC_DEDUP_AVAILABLE = True
    except ImportError:
        SEMANTIC_DEDUP_AVAILABLE = False

But a full AST scan of the file finds ZERO call sites for any function or
method imported from that module. The ``SEMANTIC_DEDUP_AVAILABLE`` flag is
set and never read. The "duplicate detection" surface area is dead.

This test parses quality_loop_controller.py with the ``ast`` module and
asserts at least one call into the semantic_dedup_validator namespace
exists OUTSIDE of import statements.

Expected state: RED until quality_loop_controller.py actually invokes the
imported validator (e.g., inside the hard-gate evaluation block at L1189-1270
or L1507-1515).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


_SOURCE_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "novel_generator"
    / "quality_loop_controller.py"
)


def _collect_semantic_dedup_call_sites(source: str) -> list[tuple[int, str]]:
    """Return (line_no, snippet) for every call that targets semantic_dedup.

    A call is "into the semantic_dedup namespace" if:
      - it is a direct call to a name containing 'semantic_dedup', OR
      - it is an attribute call whose attribute matches /semantic_dedup/i,
        OR whose attribute matches /dedup/i AND is reached via an attribute
        chain whose root name contains 'semantic_dedup'.
    """
    tree = ast.parse(source)
    hits: list[tuple[int, str]] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        # Case A: direct name call like validate_semantic_dedup(...)
        if isinstance(node.func, ast.Name) and "semantic_dedup" in node.func.id.lower():
            hits.append((node.lineno, ast.unparse(node)))
            continue

        # Case B: attribute call like foo.validate_semantic_dedup(...) or
        # semantic_dedup_validator.validate(...)
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            # Reconstruct the receiver expression.
            receiver = ast.unparse(node.func.value)
            if "semantic_dedup" in attr.lower() or "semantic_dedup" in receiver.lower():
                hits.append((node.lineno, ast.unparse(node)))

    return hits


def test_quality_loop_controller_invokes_semantic_dedup() -> None:
    """At least one non-import call into semantic_dedup_validator must exist."""
    source = _SOURCE_PATH.read_text(encoding="utf-8")
    hits = _collect_semantic_dedup_call_sites(source)

    assert hits, (
        "semantic_dedup_validator is imported (L187-193) and "
        "SEMANTIC_DEDUP_AVAILABLE is set, but no code path in "
        "quality_loop_controller.py actually invokes any function from it. "
        "Duplicate detection is silently dead. Add a call inside the hard-gate "
        "evaluation block (e.g., L1189-1270 or L1507-1515) gated on "
        "SEMANTIC_DEDUP_AVAILABLE."
    )


def test_semantic_dedup_available_flag_is_read_somewhere() -> None:
    """The SEMANTIC_DEDUP_AVAILABLE flag must be read, not just written."""
    source = _SOURCE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Find every Name node that loads SEMANTIC_DEDUP_AVAILABLE.
    # Exclude the assignment targets (ctx=Store).
    reads: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "SEMANTIC_DEDUP_AVAILABLE":
            if isinstance(node.ctx, ast.Load):
                reads.append(node.lineno)

    assert reads, (
        "SEMANTIC_DEDUP_AVAILABLE is assigned but never read in any conditional. "
        "The flag is dead code — the import cannot have any runtime effect."
    )


def test_call_site_kwargs_match_function_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lock the call-site contract so signature drift can't crash the loop.

    Regression (ch25/ch28 batch): quality_loop_controller.py called
    check_semantic_duplication with ``current_chapter_label=``, a kwarg the
    function never accepted. Python raised TypeError, which the outer loop
    caught, so each affected chapter went straight to finalize WITHOUT any
    quality iteration -- silently defeating the quality-control feature.
    """
    import novel_generator.validators.semantic_dedup_validator as mod

    # Avoid loading the sentence_transformers model during the test.
    monkeypatch.setattr(mod, "_ensure_model", lambda: False)

    # Exact kwargs used at quality_loop_controller.py call site (semantic dedup).
    result = mod.check_semantic_duplication(
        current_chapter="placeholder current chapter text",
        previous_chapters=[],
    )
    assert isinstance(result, dict)

    # Exact kwargs used at quality_loop_controller.py call site (phrase dedup).
    phrase_result = mod.check_phrase_repetition(
        current_chapter="placeholder current chapter text",
        previous_chapters=[],
        min_repeats=3,
    )
    assert isinstance(phrase_result, dict)


def test_buggy_chapter_label_kwarg_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The removed ``current_chapter_label`` kwarg must stay rejected.

    If this ever stops raising TypeError, the call site has regressed back to
    passing a kwarg that crashes the quality loop.
    """
    import novel_generator.validators.semantic_dedup_validator as mod

    monkeypatch.setattr(mod, "_ensure_model", lambda: False)

    bad_kwargs = {
        "current_chapter": "x",
        "previous_chapters": [],
        "current_chapter_label": "1",
    }
    with pytest.raises(TypeError):
        mod.check_semantic_duplication(**bad_kwargs)
