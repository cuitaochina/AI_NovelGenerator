# -*- coding: utf-8 -*-
"""FIX-66: hook resolution detection for literary fiction."""
import os
import sys
import tempfile
import re

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))


def test_expanded_resolve_patterns_match_natural_language():
    from novel_generator.hook_tracker import HookTracker

    tmp = tempfile.mkdtemp()
    tracker = HookTracker(tmp)
    # Test that the new patterns match natural resolution language
    assert any(re.search(p, "真相浮现") for p in tracker.RESOLVE_PATTERNS)
    assert any(re.search(p, "他终于明白了") for p in tracker.RESOLVE_PATTERNS)
    assert any(re.search(p, "呼应了前文的线索") for p in tracker.RESOLVE_PATTERNS)
    assert any(re.search(p, "线索终于拼成了") for p in tracker.RESOLVE_PATTERNS)


def test_context_overlap_resolves_hooks():
    from novel_generator.hook_tracker import HookTracker

    tmp = tempfile.mkdtemp()
    tracker = HookTracker(tmp)
    tracker._arch_keywords = ["秦昭野", "残碑", "孟獠"]

    tracker.register_hooks(
        "秦昭野发现了一块残碑，究竟是什么来历？", chapter_num=1
    )
    assert len(tracker._registry["hooks"]) > 0
    assert tracker._registry["stats"]["total_resolved"] == 0

    resolved = tracker.check_resolutions(
        "秦昭野拿起残碑，终于看清了上面的纹路。孟獠站在一旁。",
        chapter_num=3
    )
    assert resolved > 0, (
        f"Context overlap should resolve hooks when architecture keywords "
        f"co-occur. Got resolved={resolved}"
    )
    assert tracker._registry["stats"]["total_resolved"] > 0


def test_immediate_continuation_not_resolved():
    from novel_generator.hook_tracker import HookTracker

    tmp = tempfile.mkdtemp()
    tracker = HookTracker(tmp)
    tracker._arch_keywords = ["秦昭野", "残碑"]

    tracker.register_hooks("秦昭野发现残碑", chapter_num=5)
    resolved = tracker.check_resolutions("秦昭野看着残碑", chapter_num=6)
