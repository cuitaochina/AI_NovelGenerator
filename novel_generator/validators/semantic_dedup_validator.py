# -*- coding: utf-8 -*-
"""
语义去重验证器 (WARNING)
使用 sentence_transformers 检测跨章节的语义级重复——"换皮重写"

字符级 bigram Jaccard（ChapterContinuityValidator）只能抓逐字复制，
对同义改写（"他拔剑斩向敌人"→"他挥刀劈向对手"）完全无感。
此验证器用句向量余弦相似度补上这个缺口。
"""

import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

_model: Any = None
_available: bool = False
_tried: bool = False


def _ensure_model() -> bool:
    global _model, _available, _tried
    if _tried:
        return _available
    _tried = True
    try:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
        _available = True
        logger.info("语义去重模型加载成功: paraphrase-multilingual-MiniLM-L12-v2")
    except ImportError:
        logger.warning("sentence_transformers 未安装，语义去重验证器降级跳过")
    except Exception as e:
        logger.warning("语义去重模型加载失败: %s", e)
    return _available


def _split_paragraphs(text: str, max_chars: int = 200) -> List[str]:
    paragraphs: List[str] = []
    raw_paras = text.split("\n\n")
    for para in raw_paras:
        para = para.strip()
        if not para:
            continue
        while len(para) > max_chars:
            cut = max_chars
            for punct in ["。", "！", "？", "…", "\n"]:
                pos = para[:max_chars].rfind(punct)
                if pos > cut // 2:
                    cut = pos + 1
                    break
            paragraphs.append(para[:cut].strip())
            para = para[cut:].strip()
        if para:
            paragraphs.append(para)
    return paragraphs


def check_semantic_duplication(
    current_chapter: str,
    previous_chapters: List[str],
    threshold: float = 0.85,
    max_prev_chapters: int = 5,
    min_paragraph_len: int = 50,
) -> Dict[str, Any]:
    """
    检测当前章节与之前章节的语义级重复。

    Args:
        current_chapter: 当前章节全文
        previous_chapters: 前序章节文本列表（按时间正序）
        threshold: 余弦相似度阈值，>= 此值判为重复段落
        max_prev_chapters: 最多对比多少个前序章节（节省算力）
        min_paragraph_len: 最短段落长度，过滤碎片
    """
    if not _ensure_model():
        return {
            "available": False,
            "violations": [],
            "max_similarity": 0.0,
            "passed": True,
        }

    from sentence_transformers import util as st_util

    prev_chapters = previous_chapters[-max_prev_chapters:]

    curr_paras = [
        p for p in _split_paragraphs(current_chapter, max_chars=200) if len(p) >= min_paragraph_len
    ]
    prev_paras: List[str] = []
    for ch in prev_chapters:
        prev_paras.extend(
            p for p in _split_paragraphs(ch, max_chars=200) if len(p) >= min_paragraph_len
        )

    if not curr_paras or not prev_paras:
        return {
            "available": True,
            "violations": [],
            "max_similarity": 0.0,
            "passed": True,
        }

    curr_emb = _model.encode(curr_paras, convert_to_tensor=True, show_progress_bar=False)
    prev_emb = _model.encode(prev_paras, convert_to_tensor=True, show_progress_bar=False)

    sim_matrix = st_util.cos_sim(curr_emb, prev_emb)

    violations: List[Dict[str, Any]] = []
    max_sim = 0.0
    for i in range(len(curr_paras)):
        for j in range(len(prev_paras)):
            score = sim_matrix[i][j].item()
            if score > max_sim:
                max_sim = score
            if score >= threshold:
                violations.append(
                    {
                        "current_excerpt": curr_paras[i][:100],
                        "similar_to": prev_paras[j][:100],
                        "similarity": round(score, 3),
                    }
                )

    if violations:
        logger.warning(
            "语义去重检查发现 %d 处疑似重复段落（最高相似度 %.3f）",
            len(violations),
            max_sim,
        )

    return {
        "available": True,
        "violations": violations,
        "max_similarity": round(max_sim, 3),
        "passed": len(violations) == 0,
    }


def check_phrase_repetition(
    current_chapter: str,
    previous_chapters: List[str],
    min_phrase_len: int = 5,
    max_phrase_len: int = 25,
    min_repeats: int = 3,
    max_prev_chapters: int = 5,
) -> Dict[str, Any]:
    """Detect cross-chapter repetition of short micro-expression phrases.

    The paragraph-level semantic check above filters paragraphs shorter than
    50 chars, so short "talking-head" beats — micro-expressions, reaction
    beats, philosophical aphorisms — slip through. This function catches the
    recurring mannerism phrases (e.g. a character "did not answer
    immediately" appearing verbatim across 4+ chapters) that drag down the
    critic's character-voice and repetition scores.

    Uses exact n-gram matching (no model required) so it is cheap and never
    blocked by sentence_transformers availability.

    Args:
        current_chapter: Current chapter full text.
        previous_chapters: Prior chapter texts (chronological order).
        min_phrase_len: Minimum phrase length in characters to consider.
        max_phrase_len: Maximum phrase length in characters.
        min_repeats: Minimum number of chapters (including current) in which
            a phrase must appear to count as a repetition.
        max_prev_chapters: How many prior chapters to scan.
    """
    import re
    from collections import defaultdict

    # Pattern: a complete short utterance/sentence ending in Chinese or
    # western sentence punctuation.  We capture the full sentence (including
    # the closing punctuation) so that "he did not answer." and "he did not
    # answer!" are treated as different beats.
    _sentence_re = re.compile(
        r"[^\n。！？""" + "\u201d" + r"]{" + str(min_phrase_len) + r"," + str(max_phrase_len) + r"}[。！？\u201d]"
    )

    def _extract_phrases(text: str) -> Dict[str, int]:
        """Return {phrase: count} for short complete sentences in text."""
        counts: defaultdict = defaultdict(int)
        # Split on Chinese sentence-ending punctuation. This is simpler and
        # more robust than a bounded char-class regex, which mis-counts when
        # punctuation appears mid-phrase (e.g. inside a dialogue tag).
        raw_sentences = re.split(r"[。！？]", text)
        for sent in raw_sentences:
            phrase = sent.strip()
            # Strip leading dialogue quote so "Name said" beats are
            # normalized regardless of whether they opened a quote.
            if phrase and phrase[0] in "\u201c\u201d\"":
                phrase = phrase[1:]
            phrase = phrase.strip()
            if not (min_phrase_len <= len(phrase) <= max_phrase_len):
                continue
            phrase = phrase + "\u3002"  # normalize: treat as sentence
            # Skip pure-dialogue tags — structurally unavoidable.
            if re.match(r"^[\u4e00-\u9fff]{2,4}(说|道|问|答|喊|叫|笑道|问道|说道)$", phrase.rstrip("\u3002")):
                continue
            # Skip bare reaction verbs (too generic to be actionable).
            if re.match(r"^[\u4e00-\u9fff]{2,4}(点头|摇头|微笑|叹气|皱眉)$", phrase.rstrip("\u3002")):
                continue
            counts[phrase] += 1
        return counts

    prev_chapters = previous_chapters[-max_prev_chapters:] if previous_chapters else []
    if not current_chapter or not prev_chapters:
        return {"violations": [], "passed": True}

    curr_phrases = _extract_phrases(current_chapter)

    # Build a map: phrase -> set of chapter indices it appears in
    phrase_chapters: Dict[str, set] = defaultdict(set)
    for phrase in curr_phrases:
        phrase_chapters[phrase].add(0)  # 0 = current chapter

    for idx, ch_text in enumerate(prev_chapters, start=1):
        ch_phrases = _extract_phrases(ch_text)
        for phrase in ch_phrases:
            if phrase in curr_phrases:
                phrase_chapters[phrase].add(idx)

    violations: List[Dict[str, Any]] = []
    for phrase, ch_indices in phrase_chapters.items():
        if len(ch_indices) >= min_repeats:
            violations.append({
                "phrase": phrase,
                "chapter_count": len(ch_indices),
            })

    violations.sort(key=lambda v: -v["chapter_count"])

    if violations:
        logger.warning(
            "短语去重检查发现 %d 处跨章节高频重复短语（最高 %d 章）",
            len(violations),
            violations[0]["chapter_count"] if violations else 0,
        )

    return {
        "violations": violations[:10],  # cap to keep feedback concise
        "total": len(violations),
        "passed": len(violations) == 0,
    }

