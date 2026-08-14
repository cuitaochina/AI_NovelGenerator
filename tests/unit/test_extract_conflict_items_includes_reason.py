# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.consistency_review import extract_conflict_items

REVIEW_WITH_REASON_AND_FIX = (
    "\u7ecf\u8be6\u7ec6\u6838\u5bf9\uff0c\u6700\u65b0\u7ae0\u8282\u4e0e\u5c0f\u8bf4\u8bbe\u5b9a\u6574\u4f53\u5951\u5408\u3002\n\n"
    "\u4f46\u4ecd\u5b58\u5728\u4e00\u5904\u884c\u52a8\u8f68\u8ff9\u7684\u903b\u8f91\u8854\u63a5\u65ad\u88c2\uff1a\n\n"
    "**\u95ee\u9898\uff1a\u79e6\u662d\u91ce\u7684\u884c\u52a8\u8f68\u8ff9\u4e0e\u524d\u7f6e\u72b6\u6001\u603b\u7ed3\u5b58\u5728\u8f7b\u5fae\u51b2\u7a81\u3002**\n"
    "- **\u539f\u56e0**\uff1a\u6839\u636e\u3010\u89d2\u8272\u72b6\u6001\u8d26\u672c\u3011\uff0c\u79e6\u662d\u91ce\u51b3\u5b9a\u524d\u5f80\u987e\u781a\u79cb\u5c45\u6240\u5f53\u9762\u786e\u8ba4\u3002\u7136\u800c\u5728\u6700\u65b0\u7ae0\u8282\u4e2d\uff0c\u4e24\u4eba\u5374\u5728\u987e\u781a\u79cb\u52a0\u73ed\u7684\u5e93\u9601\u76f8\u9047\uff0c\u79e6\u662d\u91ce\u624b\u91cc\u62ff\u7740\u8fc7\u671f\u7684\u534f\u67e5\u6728\u724c\u3002\n"
    "- **\u5efa\u8bae\u4fee\u590d**\uff1a\u5728\u6700\u65b0\u7ae0\u8282\u5f00\u5934\u8865\u5145\u8f6c\u573a\u8bf4\u660e\uff0c\u4f8b\u5982\u79e6\u662d\u91ce\u539f\u672c\u76f4\u5954\u987e\u781a\u79cb\u7684\u5c45\u6240\uff0c\u5374\u5728\u534a\u9014\u8f6c\u9053\u6df1\u5e93\u3002\n"
)
REVIEW_WITH_REASON_NO_FIX = (
    "\u7ecf\u6838\u5bf9\u5b58\u5728\u5982\u4e0b\u51b2\u7a81\uff1a\n\n"
    "\u95ee\u9898\uff1a\u89d2\u8272\u5883\u754c\u8de8\u8d8a\u3002\n"
    "- \u539f\u56e0\uff1a\u4e0a\u4e00\u7ae0\u89d2\u8272\u5c1a\u5728\u7ec3\u6c14\u671f\uff0c\u672c\u7ae0\u76f4\u63a5\u7a81\u7834\u81f3\u5143\u5a74\u3002\n"
)

def test_conflict_item_includes_reason_and_suggestion():
    items = extract_conflict_items(REVIEW_WITH_REASON_AND_FIX, limit=3)
    assert len(items) >= 1, "expected >=1 item, got " + repr(items)
    combined = "\n".join(items)
    assert "\u5c45\u6240" in combined or "\u5e93\u9601" in combined, "dropped cause detail: " + repr(items)
    assert "\u8f6c\u9053" in combined or "\u8f6c\u573a" in combined, "dropped suggested fix: " + repr(items)

def test_conflict_item_includes_reason_without_suggestion():
    items = extract_conflict_items(REVIEW_WITH_REASON_NO_FIX, limit=3)
    assert len(items) >= 1
    combined = "\n".join(items)
    assert "\u7ec3\u6c14" in combined, "reason detail dropped: " + repr(items)
