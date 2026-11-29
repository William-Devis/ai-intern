"""W2/W3：检索 + 生成，带引用溯源。

跑法：
    python w2_rag/ask.py "LightRAG 的增量更新是怎么做的" --mode hybrid
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import chat  # noqa: E402
from w3_rag.retriever import Retriever  # noqa: E402

SYSTEM = """你是一个严谨的知识库问答助手。只能依据【参考资料】回答。

规则：
1. 每个结论后面用 [编号] 标注出处，例如：增量更新无需重建索引 [2]。
2. 资料里没有的信息，直接说"资料中未提及"，不要用常识补全。
3. 如果多个资料冲突，指出冲突并分别标注。
4. 回答用中文，先给结论，再给依据，控制在 250 字以内。
"""


def build_context(hits: list[dict]) -> str:
    parts = []
    for i, h in enumerate(hits, 1):
        loc = f"{h['source']}" + (f" 第 {h['page']} 页" if h.get("page") else "")
        parts.append(f"[{i}] 来源：{loc}\n{h['text']}")
    return "\n\n---\n\n".join(parts)


def ask(question: str, mode: str = "hybrid", top_k: int = 5, rt: Retriever | None = None) -> dict:
    rt = rt or Retriever()
    hits = rt.search(question, top_k=top_k, mode=mode)
    if not hits:
        return {"answer": "知识库里没检索到相关内容。", "hits": []}

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"【参考资料】\n{build_context(hits)}\n\n【问题】\n{question}"},
    ]
    answer = chat(messages, temperature=0.2, tag=f"rag-{mode}")
    return {"answer": answer, "hits": hits}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--mode", default="hybrid",
                    choices=["vector", "bm25", "hybrid", "hybrid_rerank"])
    ap.add_argument("--top-k", type=int, default=5)
    args = ap.parse_args()

    result = ask(args.question, args.mode, args.top_k)
    print("\n回答：\n" + result["answer"])
    print("\n命中的片段：")
    for i, h in enumerate(result["hits"], 1):
        print(f"  [{i}] {h['source']} p{h['page']} score={h['score']:.3f}")
