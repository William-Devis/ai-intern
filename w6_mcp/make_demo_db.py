"""生成演示数据库，让 MCP server 第一天就能跑通。

跑法：python w6_mcp/make_demo_db.py
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB = Path(__file__).parent / "jobs.db"

ROWS = [
    ("AI应用开发", "某制造业集团", "苏州", "200-400/天", "Python, Java, MySQL, Redis, RAG, 微调"),
    ("AI应用开发实习生", "某内容科技公司", "杭州", "200-250/天", "ComfyUI, Stable Diffusion, 提示词工程, Coze, Dify"),
    ("AI Agent全栈研发实习生", "某互联网大厂", "北京", "450-500/天", "Python, Go, RAG, MCP, Agent, 数据结构"),
    ("AI应用及工程化实习生", "某快消企业", "宜宾", "210-280/天", "Python, LangChain, Dify, 数据分析, 数学建模"),
    ("AI应用开发", "某软件服务商", "苏州", "280-400/天", "LangChain, CrewAI, RAG, FastAPI, Kafka, Benchmark"),
    ("AI应用开发实习生", "某设计平台", "深圳", "300-400/天", "TypeScript, Python, Function Calling, MCP, 飞书API"),
    ("大模型应用工程师", "某金融科技", "上海", "350-450/天", "Python, RAG, 向量数据库, 召回优化, rerank"),
    ("Agent算法实习生", "某AI创业公司", "北京", "400-600/天", "Python, PyTorch, Agent, 强化学习, 评测"),
    ("提示词工程师", "某电商公司", "杭州", "250-350/天", "提示词工程, AIGC, 文案生成, 数据分析"),
    ("AI产品开发实习生", "某SaaS公司", "广州", "220-320/天", "Python, FastAPI, RAG, 前后端联调, Docker"),
    ("多模态算法实习生", "某视频平台", "北京", "400-550/天", "Python, 多模态, OCR, 语音识别, 视频理解"),
    ("知识库构建实习生", "某咨询公司", "上海", "200-300/天", "文档解析, 切分策略, Embedding, 向量库, RAG"),
    ("AI应用开发", "某医疗信息化", "南京", "260-380/天", "Java, Python, RAG, 私有化部署, 数据治理"),
    ("Agent平台开发", "某云厂商", "杭州", "380-500/天", "Go, Python, MCP, Agent编排, K8s, 可观测"),
    ("LLM应用实习生", "某教育科技", "成都", "180-260/天", "Python, LangChain, Prompt, 评测集构建"),
]


def main() -> None:
    if DB.exists():
        DB.unlink()
    conn = sqlite3.connect(DB)
    conn.execute(
        "CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT, company TEXT, "
        "city TEXT, salary TEXT, skills TEXT)"
    )
    conn.executemany(
        "INSERT INTO jobs (title, company, city, salary, skills) VALUES (?,?,?,?,?)", ROWS
    )
    conn.commit()
    print(f"已生成 {DB}，{len(ROWS)} 条记录")
    conn.close()


if __name__ == "__main__":
    main()
