# -*- coding: utf-8 -*-
"""Regression: quality_loop Full-Rewrite path skipped the _pre_prose_rewrite
assignment, so the post-rewrite content-changed check raised UnboundLocalError
whenever a full rewrite did not shrink below 70% -- crashing Stage 2 of the
pipeline (best-of-3 -> quality loop). Static guard: the var must be assigned
on the common path BEFORE the if/else rewrite branch, not only inside the
targeted-optimize branch."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


class PreProseRewriteScopeRegression(unittest.TestCase):
    def test_pre_prose_rewrite_assigned_before_rewrite_branch(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "novel_generator", "quality_loop_controller.py",
        )
        src = open(path, encoding="utf-8").read()
        # the assignment must precede the _allow_full_rewrite branch gate
        idx_assign = src.find("_pre_prose_rewrite = current_content")
        self.assertGreater(idx_assign, 0, "missing _pre_prose_rewrite assignment")
        # the content-changed reference site
        idx_use = src.find("content_changed = new_content != _pre_prose_rewrite")
        self.assertGreater(idx_use, idx_assign, "assignment must precede the use site")
        # the assignment must come BEFORE the `if (_allow_full_rewrite` gate so
        # the Full-Rewrite path also has it defined (the original bug)
        idx_gate = src.find("if (\n                _allow_full_rewrite")
        self.assertGreater(
            idx_gate, 0, "could not locate the _allow_full_rewrite branch gate"
        )
        # at least one _pre_prose_rewrite assignment must sit before the gate
        self.assertLess(
            idx_assign, idx_gate,
            "_pre_prose_rewrite must be initialized before the rewrite branch "
            "so the Full-Rewrite path (which does not reassign it) is covered",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
