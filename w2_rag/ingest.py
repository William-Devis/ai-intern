"""W2：把文档灌进索引（解析 → 切分 → 向量化 → 落盘）。

教学重点（这三个问题面试一定会问）：
1. 为什么按"段落合并到 500 字"切，而不是固定 500 字硬切？
   —— 硬切会把一句话劈开，检索回来的是半句，模型读不懂。
2. 为什么要 overlap？
   —— 防止答案恰好跨在两个块的边界上，两边都只拿到一半。
3. 为什么要留 page / source 元数据？
   —— 没有元数据就无法做引用溯源，"这句话出自第 12 页"就说不出来。

跑法：
    python w2_rag/ingest.py --src data/docs --out w2_rag/data
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import embed  # noqa: E402

CHUNK_SIZE = 500
OVERLAP = 80


def read_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def read_pdf(path: Path) -> list[tuple[int, str]]:
    """返回 [(页码, 文本)]，页码从 1 开始。没装 pymupdf 就跳过。"""
    try:
        import fitz  # pymupdf
    except ImportError:
        print(f"[skip] {path.name}：未安装 pymupdf（pip install pymupdf）")
        return []
    doc = fitz.open(path)
    return [(i + 1, page.get_text("text")) for i, page in enumerate(doc)]


def clean(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chunks(text: str, size: int = CHUNK_SIZE, overlap: int = OVERLAP) -> list[str]:
    """先按空行分段，再把段落贪心合并到 size，最后加 overlap 尾巴。"""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for p in paras:
        # 单段就超长：退化为按句号切
        if len(p) > size:
            if buf:
                chunks.append(buf)
                buf = ""
            sentences = re.split(r"(?<=[。！？；.!?;])", p)
            tmp = ""
            for s in sentences:
                if len(tmp) + len(s) <= size:
                    tmp += s
                else:
                    if tmp:
                        chunks.append(tmp)
                    tmp = s
            if tmp:
                chunks.append(tmp)
            continue
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}" if buf else p
        else:
            chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)

    # 加 overlap：把上一块最后 overlap 字拼到下一块开头
    out: list[str] = []
    for i, c in enumerate(chunks):
        if i == 0:
            out.append(c)
        else:
            tail = chunks[i - 1][-overlap:]
            out.append(tail + "\n" + c)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/docs", help="文档目录")
    ap.add_argument("--out", default="w2_rag/data", help="索引输出目录")
    args = ap.parse_args()

    src = Path(args.src)
    files = [p for p in src.rglob("*") if p.suffix.lower() in {".txt", ".md", ".pdf"}]
    if not files:
        raise SystemExit(f"{src} 里没有 .txt/.md/.pdf 文档，先放几篇进去")

    records: list[dict] = []
    for f in files:
        if f.suffix.lower() == ".pdf":
            pages = read_pdf(f)
        else:
            pages = [(0, read_txt(f))]
        for page_no, raw in pages:
            text = clean(raw)
            if len(text) < 30:
                continue
            for j, chunk in enumerate(split_chunks(text)):
                records.append({
                    "id": hashlib.md5(f"{f.name}-{page_no}-{j}".encode()).hexdigest()[:12],
                    "source": f.name,
                    "page": page_no,
                    "chunk_index": j,
                    "text": chunk,
                })

    print(f"共 {len(files)} 个文件 → {len(records)} 个块，开始向量化…")
    vectors = embed([r["text"] for r in records])

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "index.npz", vectors=np.array(vectors, dtype=np.float32))
    (out / "index.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"完成：{out/'index.npz'} / {out/'index.json'}（维度 {len(vectors[0])}）")


if __name__ == "__main__":
    main()
