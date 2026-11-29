"""统一 LLM 客户端 —— 9 周里所有代码都走这一个入口。

设计要点（面试可以直接讲）：
1. 懒加载 client：没配 .env 也能 import，方便语法检查。
2. 重试带指数退避：把 429 / 5xx / 超时统一处理成"可重试"。
3. 成本记账：每次调用把 token 与估算成本追加到 logs/llm_cost.jsonl，
   这样"我的项目单次问答成本 0.003 元"这种话你才说得出来。
4. 所有模型都走 OpenAI 兼容协议（DeepSeek / 通义 / 硅基流动 / Ollama 都支持），
   换模型只改 .env，不改代码 —— 这是"多模型适配"最朴素也最实用的做法。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# ---------- 配置 ----------
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")

EMBED_BASE_URL = os.getenv("EMBED_BASE_URL", "https://api.siliconflow.cn/v1")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-m3")
EMBED_API_KEY = os.getenv("EMBED_API_KEY", "")

PRICE_IN = float(os.getenv("PRICE_IN_PER_M", "1.0"))    # 元 / 百万 input token
PRICE_OUT = float(os.getenv("PRICE_OUT_PER_M", "2.0"))  # 元 / 百万 output token

COST_LOG = Path(os.getenv("COST_LOG", "logs/llm_cost.jsonl"))

_llm_client: OpenAI | None = None
_embed_client: OpenAI | None = None


def get_llm() -> OpenAI:
    global _llm_client
    if _llm_client is None:
        if not LLM_API_KEY:
            raise RuntimeError("缺少 LLM_API_KEY，请复制 .env.example 为 .env 并填写")
        _llm_client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
    return _llm_client


def get_embedder() -> OpenAI:
    global _embed_client
    if _embed_client is None:
        key = EMBED_API_KEY or LLM_API_KEY
        if not key:
            raise RuntimeError("缺少 EMBED_API_KEY（可直接填 LLM_API_KEY 同款 key）")
        _embed_client = OpenAI(api_key=key, base_url=EMBED_BASE_URL)
    return _embed_client


def _log_cost(prompt_tokens: int, completion_tokens: int, tag: str) -> float:
    cost = prompt_tokens / 1_000_000 * PRICE_IN + completion_tokens / 1_000_000 * PRICE_OUT
    COST_LOG.parent.mkdir(parents=True, exist_ok=True)
    with COST_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": LLM_MODEL,
            "tag": tag,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "cost": round(cost, 6),
        }, ensure_ascii=False) + "\n")
    return cost


def chat(
    messages: list[dict],
    *,
    temperature: float = 0.3,
    max_tokens: int = 2000,
    tag: str = "default",
    retries: int = 3,
) -> str:
    """普通调用，返回纯文本。失败自动重试。"""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resp = get_llm().chat.completions.create(
                model=LLM_MODEL,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            usage = resp.usage
            if usage:
                _log_cost(usage.prompt_tokens, usage.completion_tokens, tag)
            return resp.choices[0].message.content or ""
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 * (2 ** attempt))
    raise RuntimeError(f"LLM 调用失败（已重试 {retries} 次）：{last_err}")


def stream(messages: list[dict], *, temperature: float = 0.3, max_tokens: int = 2000):
    """流式调用，逐块 yield 文本。前端的打字机效果就靠它。"""
    resp = get_llm().chat.completions.create(
        model=LLM_MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
        stream_options={"include_usage": True},
    )
    for chunk in resp:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


def embed(texts: list[str], *, batch_size: int = 16, retries: int = 3) -> list[list[float]]:
    """批量向量化。分批是为了避免单次请求过长被拒。"""
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        last_err: Exception | None = None
        for attempt in range(retries):
            try:
                resp = get_embedder().embeddings.create(model=EMBED_MODEL, input=batch)
                out.extend([d.embedding for d in resp.data])
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                time.sleep(1.5 * (2 ** attempt))
        else:
            raise RuntimeError(f"embedding 失败：{last_err}")
    return out


def total_cost() -> dict:
    """读日志汇总成本，写在 README 里很好看。"""
    if not COST_LOG.exists():
        return {"calls": 0, "cost": 0.0, "tokens": 0}
    calls = cost = tokens = 0
    for line in COST_LOG.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        calls += 1
        cost += d.get("cost", 0)
        tokens += d.get("prompt_tokens", 0) + d.get("completion_tokens", 0)
    return {"calls": calls, "cost": round(cost, 4), "tokens": tokens}


if __name__ == "__main__":
    print(chat([{"role": "user", "content": "用一句话解释什么是 RAG"}], tag="smoke"))
    print("累计成本：", total_cost())
