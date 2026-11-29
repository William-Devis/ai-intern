"""W6：把你的数据变成一个 MCP Server —— 让 Claude Desktop / Cursor / 自研 Agent 都能调。

为什么这个技能值得写进简历：
它是"工具开发能力"的最新标准表达。别人还在写 Python 函数给自家 agent 用，
你已经能交出一个跨客户端复用的标准工具。

跑法（三选一）：
  python w6_mcp/make_demo_db.py          # 先生成演示数据
  python w6_mcp/server.py                # stdio 模式，被客户端拉起
  mcp dev w6_mcp/server.py               # 官方调试器，浏览器里点着测
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DB = Path(os.getenv("JOB_DB", "w6_mcp/jobs.db"))

mcp = FastMCP("job-data")

# 安全边界三件套：只读连接 + 只允许 SELECT + 强制 LIMIT
FORBIDDEN = ("insert", "update", "delete", "drop", "alter", "attach", "pragma")
MAX_ROWS = 20


def _connect() -> sqlite3.Connection:
    if not DB.exists():
        raise RuntimeError(f"数据库不存在：{DB}，先跑 python w6_mcp/make_demo_db.py")
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True)


@mcp.tool()
def query_jobs(keyword: str, city: str = "", limit: int = 5) -> str:
    """按关键词（岗位名/技能）和城市查询岗位，返回岗位名、公司、城市、薪资、技能要求。

    Args:
        keyword: 岗位关键词，例如 "Agent"、"RAG"、"Python"
        city: 城市名，留空表示不限
        limit: 返回条数，最多 20
    """
    limit = max(1, min(int(limit), MAX_ROWS))
    sql = "SELECT title, company, city, salary, skills FROM jobs WHERE (title LIKE ? OR skills LIKE ?)"
    params: list = [f"%{keyword}%", f"%{keyword}%"]
    if city:
        sql += " AND city LIKE ?"
        params.append(f"%{city}%")
    sql += " LIMIT ?"
    params.append(limit)

    if any(w in sql.lower() for w in FORBIDDEN):
        return "拒绝执行：只允许查询"

    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        return f"没有找到与「{keyword}」相关的岗位"
    lines = [f"找到 {len(rows)} 条："]
    for i, (title, company, c, salary, skills) in enumerate(rows, 1):
        lines.append(f"{i}. {title} | {company} | {c} | {salary}\n   技能：{skills}")
    return "\n".join(lines)


@mcp.tool()
def count_by_city(keyword: str) -> str:
    """统计某个关键词的岗位在城市上的分布，用于判断哪个城市机会更多。"""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT city, COUNT(*) c FROM jobs WHERE title LIKE ? OR skills LIKE ? "
            "GROUP BY city ORDER BY c DESC",
            (f"%{keyword}%", f"%{keyword}%"),
        ).fetchall()
    if not rows:
        return "无数据"
    total = sum(r[1] for r in rows)
    lines = [f"「{keyword}」共 {total} 条，城市分布："]
    lines += [f"- {city}: {n} 条" for city, n in rows]
    return "\n".join(lines)


@mcp.resource("schema://jobs")
def jobs_schema() -> str:
    """把表结构暴露成 resource，模型就能知道有哪些字段可用。"""
    with _connect() as conn:
        rows = conn.execute("PRAGMA table_info(jobs)").fetchall()
    return "\n".join(f"{r[1]} {r[2]}" for r in rows)


if __name__ == "__main__":
    mcp.run()  # 默认 stdio
