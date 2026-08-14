# Blueprint.py 拆分计划

**Created:** 2026-07-11
**Status:** 计划已制定；P1-#1d 概念验证已完成（提取 2 个纯函数）
**Target:** `novel_generator/blueprint.py`（5438 行，115 符号，1 个超大类 `StrictChapterGenerator`）

---

## 1. 现状

### 1.1 规模指标

| 指标 | 当前 | 目标（AGENTS.md 上限） | 超限倍数 |
|---|---|---|---|
| 行数 | 5438 | 250 | **21.8×** |
| 单一类方法数 | ~100+ | — | — |
| 模块符号数 | 115 | — | — |

### 1.2 符号分类（115 个）

| 类别 | 数量 | 提取优先级 |
|---|---|---|
| `StrictChapterGenerator` 主类 | 1 | 保留（瘦身后） |
| `ArchitectureMappingGapError` 异常 | 1 | 保留 |
| `Strict_Chapter_blueprint_generate` 工厂函数 | 1 | 保留（公共 API） |
| 纯文本处理方法（不引用 `self`） | **11** | **立即可提取** |
| LLM 调用方法（引用 `self.adapter`） | ~15 | 第二阶段提取 |
| 状态管理方法（引用 `self._xxx` 状态） | ~30 | 第三阶段提取 |
| `_format_cleanup_content` 内的闭包 | 5 | 需先解耦闭包变量 |
| Module-level helper (`_collect_lines`, `_attach_reason`) | 2 | 立即可提取 |

### 1.3 活跃外部消费者

| 消费者 | 用途 |
|---|---|
| `novel_generator/pipeline.py:209` | 主流程入口（`Strict_Chapter_blueprint_generate`） |
| `strict_blueprint_generator.py:1578` | 近孤儿（仅 scripts/ 引用） |
| `scripts/debug_prompt.py:7` | 调试脚本 |
| 4 个测试文件 | 单元测试 |

**公共 API 契约**：`StrictChapterGenerator` / `Strict_Chapter_blueprint_generate` / `ArchitectureMappingGapError` 三个符号必须保持向后兼容。

### 1.4 已有测试网（P1-#1b 建立）

`tests/unit/test_blueprint_characterization.py`（43 测试）覆盖 11 个纯文本方法的 golden master 行为，作为拆分时的回归网。

---

## 2. 拆分策略：三阶段渐进式

### 阶段 1：纯文本工具提取（最低风险，已部分完成）

**目标**：把 11 个不引用 `self` 的纯文本处理方法 + 2 个 module-level helper 提取到独立模块。

**目标模块**：`novel_generator/blueprint_text_utils.py`

**方法清单**：

| 方法 | 行数 | 测试覆盖 | PoC 状态 |
|---|---|---|---|
| `_hash_text` | 3 | 3 测试 | 待提取 |
| `_extract_directory_chapter_numbers` | ~20 | 6 测试 | 待提取 |
| `_iter_chapter_blocks` | ~15 | 3 测试 | 待提取 |
| `_extract_chapter_titles_only` | ~15 | 3 测试 | 待提取 |
| `_detect_location_placeholder_tokens` | ~20 | 5 测试 | 待提取 |
| `_normalize_consistency_text` | 13 | 5 测试 | **✅ 已提取（PoC）** |
| `_compute_token_jaccard` | 10 | 4 测试 | **✅ 已提取（PoC）** |
| `_extract_chapter_number_from_content` | ~25 | 5 测试 | 待提取 |
| `_extract_single_chapter` | ~15 | （含在 range 测试） | 待提取 |
| `_extract_chapter_range_content` | ~20 | 5 测试 | 待提取 |
| `_dedupe_required_sections_in_block` | ~30 | 4 测试 | 待提取 |
| `_collect_lines` (module helper) | ~10 | 无 | 待提取（需补测试） |
| `_attach_reason` (module helper) | ~5 | 无 | 待提取（需补测试） |

**提取模式（向后兼容）**：

```python
# novel_generator/blueprint_text_utils.py
def normalize_consistency_text(text: str) -> str:
    normalized = str(text or "").strip()
    replacements = {
        "陨落": "身死",
        # ...
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def compute_token_jaccard(tokens_a, tokens_b):
    set_a = {token for token in tokens_a if token}
    # ...
    return len(overlap) / union_size, overlap
```

```python
# novel_generator/blueprint.py（保留瘦身后方法作为薄包装）
from novel_generator.blueprint_text_utils import (
    normalize_consistency_text,
    compute_token_jaccard,
)

class StrictChapterGenerator:
    def _normalize_consistency_text(self, text: str) -> str:
        return normalize_consistency_text(text)

    def _compute_token_jaccard(self, tokens_a, tokens_b):
        return compute_token_jaccard(tokens_a, tokens_b)
```

**收益**：~200 行从 blueprint.py 移出；纯函数可在其他模块复用；测试可直接对模块函数跑。

### 阶段 2：LLM 调用方法提取（中等风险）

**目标**：把 LLM 调用相关的 ~15 个方法（`_call_llm_with_retry`、`_generate_chapter_blueprint`、`_regenerate_section` 等）提取到 `blueprint_llm_driver.py`。

**风险点**：
- 这些方法引用 `self.adapter`（LLM 适配器）、`self.config`、`self.logger`
- 需要传 `adapter` 参数或建立 `BlueprintLLMDriver` 类

**前置条件**：阶段 1 完成 + 至少 5 个 LLM 路径的集成测试。

### 阶段 3：状态管理方法提取（最高风险）

**目标**：把 ~30 个状态管理方法（`_check_architecture_consistency`、`_inject_required_keywords_into_chapter` 等）拆分为独立的 validator / injector 类。

**风险点**：
- 这些方法互相调用密集（`_extract_progression_clauses` 调 `_normalize_consistency_text` + `_extract_progression_tokens` + `_compute_token_jaccard`）
- 共享 `self._progression_cache` 等状态
- 需要重构为独立的 validator 类（如 `BlueprintProgressionValidator`、`BlueprintArchitectureChecker`）

**前置条件**：阶段 1+2 完成 + 完整的端到端集成测试。

### 闭包问题（特殊处理）

`_format_cleanup_content`（line 4410）内的 5 个「函数」实际是闭包，使用闭包变量 `re_module` / `fixes_made` / `deduped_required_sections`，且 `ensure_required_sections` 调用 `self._promote_section1_metadata_block` 和 `self._dedupe_required_sections_in_block`。

**解耦方案**：
1. 把闭包变量改为传参（`fixes_made` 改为返回值列表）
2. 把 `self.xxx` 调用改为类方法显式调用
3. 然后才能提取为模块级函数或独立的 `BlueprintCleanupProcessor` 类

---

## 3. 风险评估

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| 提取后行为改变（回归） | 中 | 高 | 43 个 characterization 测试 + 全量回归 |
| 公共 API 破坏 | 低 | 高 | 薄包装方法保留 + `__all__` 显式声明 |
| 循环导入 | 低 | 中 | 新模块只依赖 stdlib；blueprint.py 单向 import |
| 闭包解耦引入 bug | 高 | 中 | 推迟到阶段 3，先有集成测试 |
| LLM 调用路径回归 | 中 | 高 | 阶段 2 前补 5+ 集成测试 |

---

## 4. 验证策略

每个阶段提取后：

1. **py_compile** 所有修改的文件
2. **Characterization tests**（43 个）全部 PASSED
3. **全量回归**（109+ 测试）不退化
4. **AST 静态检查**：新模块函数存在 + blueprint.py 方法仍可调用 + 公共 API 符号未变
5. **行数度量**：blueprint.py 应每次减少

---

## 5. 阶段 1 PoC 结论

P1-#1d 已成功提取 `_normalize_consistency_text` + `_compute_token_jaccard` 到 `blueprint_text_utils.py`，证明：

- ✅ 提取模式可行（薄包装 + 模块函数）
- ✅ 向后兼容（43 个 characterization 测试 0 修改通过）
- ✅ 测试可直接对模块函数跑（新增 N 个 module-level 测试）
- ✅ 无循环导入
- ✅ py_compile + 全量回归 PASSED

**建议**：阶段 1 剩余 9 个方法可在后续 PR 中按相同模式提取，每个方法约 15-30 分钟。

---

## 6. 不做的事

- **不**在本阶段做阶段 2/3（LLM 调用 + 状态管理提取）
- **不**重命名公共 API 符号（`StrictChapterGenerator` / `Strict_Chapter_blueprint_generate`）
- **不**改变任何方法的行为（纯结构重构）
- **不**删除「薄包装」方法（向后兼容）

---

## 附录：blueprint.py 内部依赖图（部分）

```
_extract_progression_clauses
├── _normalize_consistency_text  ← 阶段 1 已提取
├── _extract_progression_tokens
│   └── _normalize_consistency_text  ← 阶段 1 已提取
├── _normalize_progression_clause
│   └── _normalize_consistency_text  ← 阶段 1 已提取
├── _compute_token_jaccard  ← 阶段 1 已提取
└── _check_range_progression_uniqueness
    ├── _normalize_consistency_text  ← 阶段 1 已提取
    └── _compute_token_jaccard  ← 阶段 1 已提取
```

提取后这些调用路径不变（仍通过 `self._xxx`），但底层实现已在独立模块。
