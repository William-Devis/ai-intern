"""W2/W3 的核心武器：评测脚本。没有它，你后面所有"提升 xx%"都是空话。

四个指标（都能在简历里讲）：
- hit@k      期望来源是否出现在 top-k 里  → 衡量"检索"行不行
- keyword    答案是否覆盖关键词          → 衡量"生成"有没有答到点上
- refuse     无答案问题是否老实说不知道    → 衡量幻觉控制
- latency    端到端耗时                  → 工程指标

跑法：
    python eval/eval.py --mode hybrid --top-k 5           # 跑一次
    python eval/eval.py --mode vector --out eval/vector.md # 存档对比
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from w2_rag.ask import ask  # noqa: E402
from w3_rag.retriever import Retriever  # noqa: E402


def load_golden(path: str) -> list[dict]:
    items = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            items.append(json.loads(line))
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default="eval/golden.jsonl")
    ap.add_argument("--mode", default="hybrid")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    items = load_golden(args.golden)
    rt = Retriever()
    rows, latencies = [], []

    for it in items:
        t0 = time.perf_counter()
        res = ask(it["question"], mode=args.mode, top_k=args.top_k, rt=rt)
        latencies.append(time.perf_counter() - t0)

        sources = [h["source"] for h in res["hits"]]
        hit = any(it.get("source") == s for s in sources) if it.get("source") else None

        answer = res["answer"]
        if it.get("answerable", True):
            kws = it.get("must_contain", [])
            kw = sum(1 for k in kws if k in answer) / len(kws) if kws else None
            ok = bool(kw is not None and kw >= 0.6)
            rows.append({"id": it["id"], "hit": hit, "kw": kw, "ok": ok})
        else:
            refused = ("未提及" in answer) or ("没有" in answer and len(answer) < 60)
            rows.append({"id": it["id"], "hit": None, "kw": None, "ok": refused})

    n = len(rows)
    hit_rate = sum(1 for r in rows if r["hit"]) / max(sum(1 for r in rows if r["hit"] is not None), 1)
    kw_rows = [r["kw"] for r in rows if r["kw"] is not None]
    kw_rate = sum(kw_rows) / len(kw_rows) if kw_rows else 0.0
    pass_rate = sum(1 for r in rows if r["ok"]) / n
    p50 = statistics.median(latencies)
    p95 = sorted(latencies)[max(int(len(latencies) * 0.95) - 1, 0)]

    print(f"\nmode={args.mode}  top_k={args.top_k}  n={n}")
    print(f"hit@{args.top_k}  : {hit_rate:.1%}")
    print(f"关键词覆盖    : {kw_rate:.1%}")
    print(f"整体通过率    : {pass_rate:.1%}")
    print(f"延迟 p50/p95  : {p50:.2f}s / {p95:.2f}s")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f"# 评测报告 · mode={args.mode} · top_k={args.top_k} · n={n}",
            "",
            "| 指标 | 数值 |",
            "| --- | --- |",
            f"| hit@{args.top_k} | {hit_rate:.1%} |",
            f"| 关键词覆盖 | {kw_rate:.1%} |",
            f"| 整体通过率 | {pass_rate:.1%} |",
            f"| 延迟 p50 / p95 | {p50:.2f}s / {p95:.2f}s |",
            "",
            "| 题号 | 命中来源 | 关键词覆盖 | 通过 |",
            "| --- | --- | --- | --- |",
        ]
        for r in rows:
            hit_s = "Y" if r["hit"] else ("N" if r["hit"] is False else "-")
            kw_s = "-" if r["kw"] is None else f"{r['kw']:.0%}"
            ok_s = "通过" if r["ok"] else "未通过"
            lines.append(f"| {r['id']} | {hit_s} | {kw_s} | {ok_s} |")
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"报告已写入 {out}")


if __name__ == "__main__":
    main()
