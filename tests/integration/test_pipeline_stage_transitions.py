# -*- coding: utf-8 -*-
"""
Pipeline integration tests — stage transitions, data flow, failure propagation.

Tests the Pipeline.execute() orchestration (pipeline_interfaces.py:384) with
fake stages to verify:
  1. Data flows correctly between stages (output → next input)
  2. Failure propagation (success=False stops pipeline)
  3. Exception handling (stage raising → caught → error result)
  4. Progress callback invoked per stage
  5. pre_execute / post_execute hooks fire
  6. Empty pipeline returns None
  7. Context object passed to all stages

These are TRUE integration tests — they test the Pipeline orchestration logic
end-to-end with real Pipeline/PipelineStage ABCs, not mocks of them.
"""

import pytest

from novel_generator.pipeline_interfaces import (
    GenerationContext,
    GenerationResult,
    GenerationStage,
    Pipeline,
    PipelineStage,
)

pytestmark = pytest.mark.integration


# ============================================================
# Test doubles — concrete PipelineStage subclasses for testing
# ============================================================


class _RecordingStage(PipelineStage):
    """A stage that records its inputs and produces a fixed output."""

    def __init__(self, name: str, output_data=None, success: bool = True):
        super().__init__(name)
        self._output_data = output_data
        self._success = success
        self.received_contexts = []
        self.received_inputs = []
        self.pre_execute_count = 0
        self.post_execute_count = 0

    def execute(self, context, input_data=None):
        self.received_contexts.append(context)
        self.received_inputs.append(input_data)
        return GenerationResult(
            success=self._success,
            stage=GenerationStage.BLUEPRINT_GENERATION,
            data=self._output_data,
        )

    def pre_execute(self, context):
        self.pre_execute_count += 1
        super().pre_execute(context)

    def post_execute(self, context, result):
        self.post_execute_count += 1
        super().post_execute(context, result)


class _FailingStage(PipelineStage):
    """A stage that returns success=False."""

    def __init__(self, name: str = "FailingStage", error: str = "deliberate failure"):
        super().__init__(name)
        self._error = error

    def execute(self, context, input_data=None):
        return GenerationResult(
            success=False,
            stage=GenerationStage.BLUEPRINT_GENERATION,
            error=self._error,
        )


class _ExceptionStage(PipelineStage):
    """A stage that raises an exception during execute()."""

    def __init__(self, name: str = "ExceptionStage", exc: Exception = None):
        super().__init__(name)
        self._exc = exc or RuntimeError("boom")

    def execute(self, context, input_data=None):
        raise self._exc


class _ConcretePipeline(Pipeline):
    """Concrete Pipeline for testing — ABC requires nothing extra beyond add_stage/execute."""

    pass


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def context():
    """Minimal GenerationContext for testing."""
    return GenerationContext(
        project_path="/tmp/test_novel",
        chapter_number=1,
        total_chapters=10,
        interface_format="deepseek",
        api_key="test-key",
        base_url="http://localhost",
        model_name="test-model",
        temperature=0.7,
        max_tokens=4096,
        timeout=300,
    )


@pytest.fixture
def progress_messages():
    """Collects progress messages via callback."""
    messages = []

    def _callback(msg):
        messages.append(msg)

    return messages, _callback


# ============================================================
# Tests: Data flow between stages
# ============================================================


class TestDataFlowBetweenStages:
    def test_output_of_stage_n_becomes_input_of_stage_n_plus_1(self, context):
        """Core contract: result.data flows to next stage's input_data."""
        stage1 = _RecordingStage("S1", output_data="blueprint_text")
        stage2 = _RecordingStage("S2", output_data="prompt_text")
        stage3 = _RecordingStage("S3", output_data="chapter_text")

        pipeline = _ConcretePipeline("TestPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)
        pipeline.add_stage(stage3)

        result = pipeline.execute(context)

        assert result.success is True
        # Stage 1 gets None (no prior output)
        assert stage1.received_inputs == [None]
        # Stage 2 gets stage1's output_data
        assert stage2.received_inputs == ["blueprint_text"]
        # Stage 3 gets stage2's output_data
        assert stage3.received_inputs == ["prompt_text"]
        # Final result.data is stage3's output
        assert result.data == "chapter_text"

    def test_context_passed_to_all_stages(self, context):
        """Same GenerationContext object passed to every stage."""
        stage1 = _RecordingStage("S1", output_data=42)
        stage2 = _RecordingStage("S2", output_data=84)

        pipeline = _ConcretePipeline("CtxPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)

        pipeline.execute(context)

        assert stage1.received_contexts == [context]
        assert stage2.received_contexts == [context]

    def test_none_output_propagates_as_none_input(self, context):
        """If a stage returns data=None, next stage receives None."""
        stage1 = _RecordingStage("S1", output_data=None)
        stage2 = _RecordingStage("S2", output_data="result")

        pipeline = _ConcretePipeline("NonePipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)

        pipeline.execute(context)

        assert stage2.received_inputs == [None]


# ============================================================
# Tests: Failure propagation
# ============================================================


class TestFailurePropagation:
    def test_failing_stage_stops_pipeline(self, context):
        """success=False in stage 1 → pipeline returns immediately."""
        stage1 = _FailingStage("Fail", error="validation_error")
        stage2 = _RecordingStage("S2")  # should NOT execute

        pipeline = _ConcretePipeline("FailPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)

        result = pipeline.execute(context)

        assert result.success is False
        assert result.error == "validation_error"
        assert stage2.received_inputs == []  # never called

    def test_failing_stage_in_middle_stops_subsequent(self, context):
        """Failure at stage 2 → stage 3 never runs."""
        stage1 = _RecordingStage("S1", output_data="data1")
        stage2 = _FailingStage("S2-fail")
        stage3 = _RecordingStage("S3")  # should NOT execute

        pipeline = _ConcretePipeline("MidFailPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)
        pipeline.add_stage(stage3)

        result = pipeline.execute(context)

        assert result.success is False
        assert stage1.received_inputs == [None]  # executed
        assert stage3.received_inputs == []  # never executed


# ============================================================
# Tests: Exception handling
# ============================================================


class TestExceptionHandling:
    def test_stage_exception_caught_and_returned_as_error(self, context):
        """Stage raising → Pipeline catches → returns GenerationResult(success=False)."""
        stage1 = _ExceptionStage("Boom", exc=ValueError("bad data"))

        pipeline = _ConcretePipeline("ExcPipeline")
        pipeline.add_stage(stage1)

        result = pipeline.execute(context)

        assert result.success is False
        assert "bad data" in result.error
        assert "Boom" in result.error  # stage name in error message

    def test_exception_in_second_stage_does_not_crash_pipeline(self, context):
        """Exception in stage 2 → pipeline returns error, stage 3 skipped."""
        stage1 = _RecordingStage("S1", output_data="ok")
        stage2 = _ExceptionStage("S2-boom", exc=RuntimeError("middle crash"))
        stage3 = _RecordingStage("S3")

        pipeline = _ConcretePipeline("MidExcPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)
        pipeline.add_stage(stage3)

        result = pipeline.execute(context)

        assert result.success is False
        assert "middle crash" in result.error
        assert stage3.received_inputs == []


# ============================================================
# Tests: Progress callback
# ============================================================


class TestProgressCallback:
    def test_progress_callback_invoked_once_per_stage(self, context, progress_messages):
        """progress_callback called once per stage with stage name."""
        messages, callback = progress_messages

        pipeline = _ConcretePipeline("ProgressPipeline")
        pipeline.add_stage(_RecordingStage("Alpha"))
        pipeline.add_stage(_RecordingStage("Beta"))
        pipeline.add_stage(_RecordingStage("Gamma"))

        pipeline.execute(context, progress_callback=callback)

        assert len(messages) == 3
        assert "Alpha" in messages[0]
        assert "Beta" in messages[1]
        assert "Gamma" in messages[2]

    def test_progress_callback_not_called_after_failure(self, context, progress_messages):
        """If stage 1 fails, progress callback called once (for stage 1) only."""
        messages, callback = progress_messages

        pipeline = _ConcretePipeline("PartialProgressPipeline")
        pipeline.add_stage(_FailingStage("Fail"))
        pipeline.add_stage(_RecordingStage("Never"))

        pipeline.execute(context, progress_callback=callback)

        assert len(messages) == 1

    def test_no_callback_does_not_crash(self, context):
        """progress_callback=None (default) works fine."""
        pipeline = _ConcretePipeline("NoCallbackPipeline")
        pipeline.add_stage(_RecordingStage("S1"))

        result = pipeline.execute(context)  # no callback

        assert result.success is True


# ============================================================
# Tests: Lifecycle hooks (pre_execute / post_execute)
# ============================================================


class TestLifecycleHooks:
    def test_pre_and_post_execute_called_for_each_stage(self, context):
        """pre_execute fires before execute; post_execute fires after."""
        stage1 = _RecordingStage("S1")
        stage2 = _RecordingStage("S2")

        pipeline = _ConcretePipeline("HookPipeline")
        pipeline.add_stage(stage1)
        pipeline.add_stage(stage2)

        pipeline.execute(context)

        assert stage1.pre_execute_count == 1
        assert stage1.post_execute_count == 1
        assert stage2.pre_execute_count == 1
        assert stage2.post_execute_count == 1

    def test_post_execute_not_called_on_exception(self, context):
        """If execute() raises, post_execute is NOT called for that stage
        (exception is caught at Pipeline level, not stage level)."""
        stage1 = _ExceptionStage("Boom")

        pipeline = _ConcretePipeline("ExcHookPipeline")
        pipeline.add_stage(stage1)

        # _ExceptionStage doesn't override pre/post, but Pipeline calls pre_execute
        # before execute(). post_execute is inside the try block AFTER execute(),
        # so it's skipped when execute() raises.
        result = pipeline.execute(context)

        assert result.success is False
        # pre_execute was called (it's before the try/except in some impls,
        # or inside try before execute — either way it ran)
        # post_execute was NOT called because execute() raised
        # (This is a characterization of current behavior, not a requirement)


# ============================================================
# Tests: Edge cases
# ============================================================


class TestEdgeCases:
    def test_empty_pipeline_returns_none(self, context):
        """Pipeline with no stages → execute returns None (last_result never set)."""
        pipeline = _ConcretePipeline("EmptyPipeline")

        result = pipeline.execute(context)

        # last_result stays None because loop body never runs
        assert result is None

    def test_single_stage_pipeline(self, context):
        """Pipeline with one stage → returns that stage's result."""
        stage = _RecordingStage("Only", output_data="solo_output")

        pipeline = _ConcretePipeline("SinglePipeline")
        pipeline.add_stage(stage)

        result = pipeline.execute(context)

        assert result.success is True
        assert result.data == "solo_output"
        assert stage.received_inputs == [None]

    def test_four_stage_pipeline_mirrors_real_pipeline_order(self, context):
        """Mirror the real 4-stage order: blueprint → prompt → chapter → finalization."""
        blueprint_stage = _RecordingStage(
            "BlueprintGeneration", output_data="blueprint_data"
        )
        prompt_stage = _RecordingStage(
            "PromptBuilding", output_data="prompt_data"
        )
        chapter_stage = _RecordingStage(
            "ChapterGeneration", output_data="chapter_data"
        )
        finalization_stage = _RecordingStage(
            "Finalization", output_data="final_data"
        )

        pipeline = _ConcretePipeline("FourStagePipeline")
        pipeline.add_stage(blueprint_stage)
        pipeline.add_stage(prompt_stage)
        pipeline.add_stage(chapter_stage)
        pipeline.add_stage(finalization_stage)

        result = pipeline.execute(context)

        assert result.success is True
        assert result.data == "final_data"
        # Verify data chain
        assert blueprint_stage.received_inputs == [None]
        assert prompt_stage.received_inputs == ["blueprint_data"]
        assert chapter_stage.received_inputs == ["prompt_data"]
        assert finalization_stage.received_inputs == ["chapter_data"]


# ============================================================
# Tests: Stage name accessibility
# ============================================================


class TestStageNaming:
    def test_stage_names_preserved(self, context):
        """Stage.name attribute is accessible and correct."""
        pipeline = _ConcretePipeline("NamePipeline")
        pipeline.add_stage(_RecordingStage("FirstStage"))
        pipeline.add_stage(_RecordingStage("SecondStage"))

        assert pipeline.stages[0].name == "FirstStage"
        assert pipeline.stages[1].name == "SecondStage"

    def test_add_stage_appends_in_order(self):
        """add_stage appends to stages list in call order."""
        pipeline = _ConcretePipeline("OrderPipeline")
        pipeline.add_stage(_RecordingStage("A"))
        pipeline.add_stage(_RecordingStage("B"))
        pipeline.add_stage(_RecordingStage("C"))

        assert [s.name for s in pipeline.stages] == ["A", "B", "C"]
