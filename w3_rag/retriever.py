"""W3：三种检索策略，用同一套接口，方便做 A/B 对比。

mode = vector      纯向量（基线）
mode = bm25        纯关键词（看它能救回多少"专有名词 / 型号 / 编号"类问题）
mode = hybrid      向量 + BM25，用 RRF 融合（不需要调权重，工程上最省事）
mode = hybrid_rerank  再叠一层 rerank 交叉编码器（精度涨、延迟涨）

面试要能说出这句话：
"向量擅长语义相似，BM25 擅长精确匹配；RRF 只依赖排名不依赖分数刻度，
所以两个模型的分数量纲不同也能直接融合，权重还不用调。"
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import embed  # noqa: E402


# ---------------- 分词 ----------------
def tokenize(text: str) -> list[str]:
    try:
        import jieba  # type: ignore
        return [t.strip().lower() for t in jieba.lcut(text) if t.strip()]
    except ImportError:
        # 没装 jieba 就用字符二元组，中文检索的土办法但有效
        t = re.sub(r"\s+", "", text.lower())
        return [t[i:i + 2] for i in range(max(len(t) - 1, 0))] + list(t)


# ---------------- 索引加载 ----------------
class Retriever:
    def __init__(self, index_dir: str = "w2_rag/data"):
        d = Path(index_dir)
        self.records: list[dict] = json.loads((d / "index.json").read_text(encoding="utf-8"))
        self.vectors = np.load(d / "index.npz")["vectors"]
        # 归一化，之后点积就等于余弦相似度
        norm = np.linalg.norm(self.vectors, axis=1, keepdims=True)
        self.vectors = self.vectors / np.clip(norm, 1e-9, None)
        self._build_bm25()

    def _build_bm25(self) -> None:
        self.docs_tokens = [tokenize(r["text"]) for r in self.records]
        self.df = Counter()
        for toks in self.docs_tokens:
            self.df.update(set(toks))
        self.avg_len = sum(len(t) for t in self.docs_tokens) / max(len(self.docs_tokens), 1)
        self.N = len(self.docs_tokens)

    def _bm25_scores(self, query: str, k1: float = 1.5, b: float = 0.75) -> np.ndarray:
        q_tokens = tokenize(query)
        scores = np.zeros(self.N)
        for term in q_tokens:
            if term not in self.df:
                continue
            idf = math.log(1 + (self.N - self.df[term] + 0.5) / (self.df[term] + 0.5))
            for i, toks in enumerate(self.docs_tokens):
                tf = toks.count(term)
                if tf == 0:
                    continue
                dl = len(toks)
                scores[i] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / self.avg_len))
        return scores

    # ---------------- 对外接口 ----------------
    def search(self, query: str, top_k: int = 5, mode: str = "vector") -> list[dict]:
        if mode == "vector":
            return self._top_by(self._vector_scores(query), top_k)

        if mode == "bm25":
            return self._top_by(self._bm25_scores(query), top_k)

        if mode in {"hybrid", "hybrid_rerank"}:
            v = self._vector_scores(query)
            b = self._bm25_scores(query)
            merged = self._rrf([self._ranks(v), self._ranks(b)])
            cand = self._top_by(merged, 20 if mode == "hybrid_rerank" else top_k)
            if mode == "hybrid_rerank":
                cand = self._rerank(query, cand, top_k)
            return cand[:top_k]

        raise ValueError(f"未知 mode: {mode}")

    # ---------------- 内部 ----------------
    def _vector_scores(self, query: str) -> np.ndarray:
        qv = np.array(embed([query])[0], dtype=np.float32)
        qv = qv / max(float(np.linalg.norm(qv)), 1e-9)
        return self.vectors @ qv

    @staticmethod
    def _ranks(scores: np.ndarray) -> dict[int, int]:
        order = np.argsort(-scores)
        return {int(idx): rank + 1 for rank, idx in enumerate(order)}

    @staticmethod
    def _rrf(rank_maps: list[dict[int, int]], k: int = 60) -> np.ndarray:
        """Reciprocal Rank Fusion：score = Σ 1/(k + rank)"""
        all_idx = set()
        for m in rank_maps:
            all_idx |= set(m)
        out = {i: 0.0 for i in all_idx}
        for m in rank_maps:
            for idx, r in m.items():
                out[idx] += 1.0 / (k + r)
        arr = np.zeros(max(all_idx) + 1 if all_idx else 0)
        for i, s in out.items():
            arr[i] = s
        return arr

    def _top_by(self, scores: np.ndarray, top_k: int) -> list[dict]:
        idx = np.argsort(-scores)[:top_k]
        res = []
        for i in idx:
            if scores[i] <= 0:
                continue
            item = dict(self.records[int(i)])
            item["score"] = float(scores[i])
            res.append(item)
        return res

    @staticmethod
    def _rerank(query: str, cands: list[dict], top_k: int) -> list[dict]:
        """调用 rerank API；没配 key 就原样返回（保证流程不中断）。"""
        key = os.getenv("EMBED_API_KEY") or os.getenv("LLM_API_KEY")
        if not key or not cands:
            return cands
        try:
            import requests
            base = os.getenv("EMBED_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
            r = requests.post(
                f"{base}/rerank",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3"),
                    "query": query,
                    "documents": [c["text"] for c in cands],
                    "top_n": top_k,
                },
                timeout=20,
            )
            r.raise_for_status()
            order = [x["index"] for x in r.json()["results"]]
            return [cands[i] for i in order]
        except Exception as e:  # noqa: BLE001
            print(f"[warn] rerank 不可用，退回融合排序：{e}")
            return cands


if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else "怎么配置数据库连接池"
    rt = Retriever()
    for mode in ("vector", "bm25", "hybrid", "hybrid_rerank"):
        print(f"\n=== {mode} ===")
        for hit in rt.search(q, top_k=3, mode=mode):
            print(f"  {hit['score']:.4f} [{hit['source']} p{hit['page']}] {hit['text'][:50]}…")
