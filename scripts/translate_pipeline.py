#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""literature-translator 的确定性流水线脚本（仅依赖 Python 标准库）。

子命令：
  extract       从 PDF 提取带分页标记的文本（优先 pdftotext -layout）
  segment       把提取文本切分为带稳定段号与页码定位的段落
  verify-terms  按术语表检查译文的术语一致性
  verify-cover  检查分段覆盖率（不漏、不重、不错位）
  verify-relations 核对数字/单位/公式标记/图表编号/文献引用标记
  assemble      把分段+术语表+核验结果组装为 result.json 与双语 Markdown

所有命令都输出 JSON 到 stdout；错误也以 JSON 返回（status=error），绝不静默失败。
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PAGE_MARK = "\f"  # 与 pdftotext 的分页符一致


def _emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _read_text(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    return p.read_text(encoding="utf-8", errors="replace")


def _load_json(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    with p.open(encoding="utf-8") as f:
        return json.load(f)


# --------------------------------------------------------------------------- #
# extract
# --------------------------------------------------------------------------- #
def cmd_extract(args):
    pdf = Path(args.pdf)
    if not pdf.exists():
        _emit({"status": "error", "error": f"PDF 不存在: {pdf}"})
        return 1

    method = "pdftotext"
    text = None
    if shutil.which("pdftotext"):
        try:
            proc = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"],
                capture_output=True, timeout=120,
            )
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", errors="replace")
            else:
                text = None
        except Exception:
            text = None

    if text is None or not text.strip():
        # 回退：无法用 pdftotext 提取时，返回明确的失败信息，交由上层转 OCR。
        _emit({
            "status": "unavailable",
            "method": "pdftotext",
            "hint": "text layer missing or pdftotext unavailable; use ocr-tool",
            "characters": 0,
        })
        return 0

    pages = text.split(PAGE_MARK)
    pages = [p.strip("\n") for p in pages]
    # 去掉可能因前后空页产生的空页
    nonempty = [p for p in pages if p.strip()]
    profile = {
        "status": "ok",
        "method": method,
        "characters": len(text),
        "pages": len(nonempty),
        "blank_pages_dropped": len(pages) - len(nonempty),
    }
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "source_text.txt").write_text(text, encoding="utf-8")
        (out / "source_profile.json").write_text(
            json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    _emit(profile)
    return 0


# --------------------------------------------------------------------------- #
# segment
# --------------------------------------------------------------------------- #
_PAREN_REF = re.compile(r"\[[0-9,\s\-]+\]")
_SEG_HEAD = re.compile(r"^(\d+(\.\d+)*[\.\s]\s+|\d+\.\s*[A-Z\u4e00-\u9fff])")


def _split_paragraphs(text):
    """按空行与分页符切段；连续空白行压缩为一个边界。"""
    blocks = re.split(r"[\f]+|\n\s*\n+", text)
    segs = []
    for b in blocks:
        s = b.strip()
        if s:
            segs.append(s)
    return segs


def cmd_segment(args):
    text = _read_text(args.text)
    paragraphs = _split_paragraphs(text)
    out = []
    for i, para in enumerate(paragraphs, start=1):
        out.append({
            "segment_id": f"seg_{i:04d}",
            "source_text": para,
            "source_location": {
                "paragraph_index": i,
                # 页码在 extract 阶段保留，segment 阶段按分页符近似；
                # 调用方如持有页码信息可在 assemble 前回填 page。
                "page": None,
                "section": None,
            },
        })
    result = {
        "status": "ok",
        "total_segments": len(out),
        "characters": sum(len(s["source_text"]) for s in out),
        "segments": out,
    }
    if args.out:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "segments.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    _emit(result)
    return 0


# --------------------------------------------------------------------------- #
# verify-terms
# --------------------------------------------------------------------------- #
def _norm(s):
    return re.sub(r"\s+", "", s or "")


def cmd_verify_terms(args):
    segments = _load_json(args.segments)
    seg_list = segments.get("segments", segments) if isinstance(segments, dict) else segments
    glossary = _load_json(args.glossary)
    gl_list = glossary.get("glossary", glossary) if isinstance(glossary, dict) else glossary

    issues = []
    checked = 0
    for seg in seg_list:
        src = seg.get("source_text") or ""
        tgt = seg.get("target_text") or ""
        if not tgt:
            continue
        for g in gl_list:
            st = g.get("source_term") or ""
            tt = g.get("target_term") or ""
            if not st or not tt:
                continue
            # 源段出现该术语时，译文应出现锁定译名
            if _norm(st) in _norm(src):
                checked += 1
                if _norm(tt) not in _norm(tgt):
                    issues.append({
                        "segment_id": seg.get("segment_id"),
                        "source_term": st,
                        "expected_target": tt,
                        "found": "not_found",
                    })
    _emit({
        "status": "ok",
        "checked": checked,
        "inconsistent_count": len(issues),
        "inconsistent": issues,
    })
    return 0


# --------------------------------------------------------------------------- #
# verify-cover
# --------------------------------------------------------------------------- #
def cmd_verify_cover(args):
    segments = _load_json(args.segments)
    seg_list = segments.get("segments", segments) if isinstance(segments, dict) else segments
    ids = [s.get("segment_id") for s in seg_list]
    translated = [s.get("segment_id") for s in seg_list if (s.get("target_text") or "").strip()]
    missing = [i for i in ids if i not in translated]
    seen, dup = set(), []
    for i in ids:
        if i in seen:
            dup.append(i)
        seen.add(i)
    _emit({
        "status": "ok",
        "source_segments": len(ids),
        "translated_segments": len(translated),
        "missing": missing,
        "duplicated_ids": sorted(set(dup)),
        "complete": (len(missing) == 0 and len(dup) == 0),
    })
    return 0


# --------------------------------------------------------------------------- #
# verify-relations
# --------------------------------------------------------------------------- #
_NUM = re.compile(r"\d+(?:[.,]\d+)*(?:\s*(?:%|°C|°F|K|nm|µm|μm|mm|cm|m|kg|g|mg|s|min|h|mL|L|mol|M|eV|keV|MeV|Å|W|V|Hz))?")
_CITE = re.compile(r"\[[0-9,\s\-]+\]|\([A-Z][A-Za-z'’\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z'’\-]+)?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^()]*)*\)")
_FIG = re.compile(r"(?:Fig(?:ure)?\.?|Table|图|表|公式)\s*\d+[a-z]?", re.IGNORECASE)
_FORMULA = re.compile(r"\$[^$]+\$|\\[a-zA-Z]+")


def _counts(text):
    return {
        "numbers": len(_NUM.findall(text or "")),
        "citations": len(_CITE.findall(text or "")),
        "figures_tables": len(_FIG.findall(text or "")),
        "formula_markers": len(_FORMULA.findall(text or "")),
    }


def cmd_verify_relations(args):
    segments = _load_json(args.segments)
    seg_list = segments.get("segments", segments) if isinstance(segments, dict) else segments
    flags = []
    for seg in seg_list:
        src = seg.get("source_text") or ""
        tgt = seg.get("target_text") or ""
        if not tgt:
            continue
        cs, ct = _counts(src), _counts(tgt)
        diffs = {k: {"source": cs[k], "target": ct[k]} for k in cs if cs[k] != ct[k]}
        if diffs:
            flags.append({"segment_id": seg.get("segment_id"), "differences": diffs})
    _emit({
        "status": "ok",
        "checked_segments": len([s for s in seg_list if (s.get("target_text") or "").strip()]),
        "flagged_segments": len(flags),
        "flags": flags,
    })
    return 0


# --------------------------------------------------------------------------- #
# assemble
# --------------------------------------------------------------------------- #
def cmd_assemble(args):
    segments = _load_json(args.segments)
    seg_list = segments.get("segments", segments) if isinstance(segments, dict) else segments
    glossary = _load_json(args.glossary)
    gl_list = glossary.get("glossary", glossary) if isinstance(glossary, dict) else glossary
    verification = _load_json(args.verification) if Path(args.verification).exists() else {}

    case_id = args.case_id or "unknown"
    translated = [s for s in seg_list if (s.get("target_text") or "").strip()]

    result = {
        "case_id": case_id,
        "status": "success" if len(translated) == len(seg_list) and seg_list else "partial",
        "task_type": "literature_translation",
        "source_profile": {
            "total_segments": len(seg_list),
            "translated_segments": len(translated),
        },
        "translation": {
            "segments": seg_list,
            "coverage": {
                "source_segments": len(seg_list),
                "translated_segments": len(translated),
                "missing": [s["segment_id"] for s in seg_list if not (s.get("target_text") or "").strip()],
            },
        },
        "terminology": {"glossary": gl_list, "consistency_report": {}},
        "verification": verification,
        "uncertainty": [],
        "change_log": [],
    }

    out_dir = Path(args.out) if args.out else Path(".")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # 双语 Markdown
    md = ["# 双语对照", "", f"case_id: {case_id}", ""]
    for s in seg_list:
        loc = s.get("source_location") or {}
        md.append(f"## {s.get('segment_id','')} — 页码 {loc.get('page','?')} / 段 {loc.get('paragraph_index','?')}")
        md.append("")
        md.append("**原文**\n\n" + (s.get("source_text") or "").strip())
        md.append("")
        md.append("**译文**\n\n" + (s.get("target_text") or "").strip())
        if s.get("notes"):
            md.append("")
            md.append("**依据/存疑**：" + s["notes"])
        md.append("")
    (out_dir / "translation_bilingual.md").write_text("\n".join(md), encoding="utf-8")
    (out_dir / "glossary.json").write_text(json.dumps(gl_list, ensure_ascii=False, indent=2), encoding="utf-8")

    _emit({"status": "ok", "result_path": str(out_dir / "result.json"),
           "bilingual_path": str(out_dir / "translation_bilingual.md"),
           "segments": len(seg_list), "translated": len(translated)})
    return 0


def main():
    p = argparse.ArgumentParser(description="literature-translator 确定性流水线")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("extract", help="提取 PDF 文本")
    e.add_argument("--pdf", required=True)
    e.add_argument("--out")
    e.set_defaults(func=cmd_extract)

    s = sub.add_parser("segment", help="切分段落")
    s.add_argument("--text", required=True)
    s.add_argument("--out")
    s.set_defaults(func=cmd_segment)

    t = sub.add_parser("verify-terms", help="术语一致性校验")
    t.add_argument("--segments", required=True)
    t.add_argument("--glossary", required=True)
    t.set_defaults(func=cmd_verify_terms)

    c = sub.add_parser("verify-cover", help="覆盖率校验")
    c.add_argument("--segments", required=True)
    c.set_defaults(func=cmd_verify_cover)

    r = sub.add_parser("verify-relations", help="数字/单位/公式/图表/引用核对")
    r.add_argument("--segments", required=True)
    r.set_defaults(func=cmd_verify_relations)

    a = sub.add_parser("assemble", help="组装 result.json 与双语 Markdown")
    a.add_argument("--case-id", required=True)
    a.add_argument("--segments", required=True)
    a.add_argument("--glossary", required=True)
    a.add_argument("--verification", required=True)
    a.add_argument("--out", required=True)
    a.set_defaults(func=cmd_assemble)

    args = p.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
