"""W6：用 openai-agents 做一个"分诊 + 分析"的双角色 Agent。

这一版刻意只做三件事，但每件都是面试考点：
1. handoff：主 agent 判断出"这问题该专家答"，把控制权交出去（而不是自己硬答）。
2. guardrail 思路：主 agent 的 instructions 里写死"不回答薪资以外的话题"。
3. tool：把数据库查询封装成一个函数工具 —— 和 MCP server 里是同一段 SQL 逻辑，
   区别只是"给自家 agent 用"还是"给所有客户端用"。

跑法：
    python w6_mcp/make_demo_db.py     # 先有数据
    python w6_agent/team.py "北京有哪些 Agent 岗位，薪资大概什么水平"
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from agents import (  # noqa: E402
    Agent,
    Runner,
    function_tool,
    set_default_openai_api,
    set_default_openai_client,
)

DB = Path(os.getenv("JOB_DB", "w6_mcp/jobs.db"))

# 用 OpenAI 兼容端点（DeepSeek / 通义 / Ollama）时必须显式切换协议
try:
    from openai import AsyncOpenAI

    _client = AsyncOpenAI(
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
    )
    set_default_openai_client(_client, use_responses=False)
    set_default_openai_api("chat_completions")
except Exception as e:  # noqa: BLE001
    print(f"[warn] 自定义端点设置失败，将尝试使用默认配置：{e}")


@function_tool
def query_jobs(keyword: str, city: str = "", limit: int = 5) -> str:
    """查询岗位数据库。

    Args:
        keyword: 岗位关键词，例如 Agent、RAG、Python
        city: 城市，留空表示不限
        limit: 返回条数，最多 10
    """
    if not DB.exists():
        return "数据库不存在，请先运行 python w6_mcp/make_demo_db.py"
    limit = max(1, min(int(limit), 10))
    sql = "SELECT title, company, city, salary, skills FROM jobs WHERE title LIKE ? OR skills LIKE ?"
    params: list = [f"%{keyword}%", f"%{keyword}%"]
    if city:
        sql += " AND city LIKE ?"
        params.append(f"%{city}%")
    sql += " LIMIT ?"
    params.append(limit)
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as conn:
        rows = conn.execute(sql, params).fetchall()
    if not rows:
        return "没有匹配的岗位"
    return "\n".join(f"{t} | {c} | {city_} | {s} | {sk}" for t, c, city_, s, sk in rows)


analyst = Agent(
    name="岗位分析师",
    model=os.getenv("AGENT_MODEL", "deepseek-chat"),
    instructions=(
        "你是岗位分析师。必须先用 query_jobs 查数据，再基于查询结果回答。"
        "回答格式：1) 数量与城市分布 2) 薪资区间 3) 技能高频词 4) 一句建议。"
        "禁止编造数据；查不到就说查不到。"
    ),
    tools=[query_jobs],
)

triage = Agent(
    name="分诊员",
    model=os.getenv("AGENT_MODEL", "deepseek-chat"),
    instructions=(
        "你是入口分诊员。只处理与岗位、薪资、技能要求相关的咨询。"
        "如果用户问的是岗位/薪资/技能，立刻移交给「岗位分析师」，不要自己查数据。"
        "其他话题（写代码、闲聊、情感问题）一律回复：这个问题不在我的服务范围。"
    ),
    handoffs=[analyst],
)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "北京有哪些 Agent 岗位，薪资大概什么水平"
    result = Runner.run_sync(triage, q)
    print("\n最终回答：\n" + str(result.final_output))
    print(f"\n（执行链路可在 tracing 面板查看，共 {len(result.new_items)} 个中间步骤）")
