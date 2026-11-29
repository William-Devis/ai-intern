# AI 应用开发实习 · 九周起步工程

这是配套《九周执行手册》的骨架代码。不是让你"读"的，是让你**改**的。
每个文件都对应手册里的某一周，打开就能跑，跑通再改。

## 三分钟启动（Windows / Git Bash）

```bash
cd /d/workbuddy-AI/ai-intern-starter

# 1. 建虚拟环境（用 uv 最快；没有 uv 就 pip install uv）
uv venv .venv
source .venv/Scripts/activate      # Git Bash 下是这个路径
uv pip install -r requirements.txt

# 2. 配密钥
cp .env.example .env
# 用编辑器打开 .env，填入 DeepSeek 和硅基流动的 key

# 3. 冒烟测试：能打印一句话就说明通了
python common/llm.py
```

如果第 3 步报 `缺少 LLM_API_KEY`，说明 `.env` 没放在当前目录，或者没装 `python-dotenv`。
如果报 `401`，是 key 错了；报 `Connection error`，是网络或 base_url 写错了（注意结尾要带 `/v1`）。

## 目录与周次对应

| 目录 | 周次 | 干什么 | 一句话命令 |
| --- | --- | --- | --- |
| `common/llm.py` | W0 | 统一 LLM 入口：流式、重试、成本记账 | `python common/llm.py` |
| `w1_mini_agent/agent.py` | W1 | 手写 ReAct 循环，不依赖框架 | `python w1_mini_agent/agent.py "23的3次方是多少"` |
| `w2_rag/ingest.py` | W2 | 文档 → 切分 → 向量 → 落盘 | `python w2_rag/ingest.py --src data/docs` |
| `w2_rag/ask.py` | W2 | 检索 + 生成 + 引用 | `python w2_rag/ask.py "你的问题"` |
| `w3_rag/retriever.py` | W3 | 四种检索模式可切换对比 | `python w3_rag/retriever.py "关键词"` |
| `eval/eval.py` | W2–W4 | 跑评测集，出 hit@k / 关键词覆盖 / 延迟 | `python eval/eval.py --mode hybrid` |
| `w6_mcp/server.py` | W6 | 把数据库封装成 MCP Server | `python w6_mcp/make_demo_db.py` 然后 `mcp dev w6_mcp/server.py` |
| `w6_agent/team.py` | W6 | 双角色 Agent + handoff + 工具 | `python w6_agent/team.py "北京有哪些 Agent 岗位"` |

## 先放文档

`w2_rag/ingest.py` 默认读 `data/docs`。先把你真正要用的资料丢进去，建议选一个**你真的关心**的领域，
比如：某个开源项目的全部文档、某个行业的标准文件、你自己专业的教材章节。
**不要在"随便找的 PDF"上做项目** —— 面试官一问"你为什么选这批文档"，你就答不上来。

```bash
mkdir -p data/docs
# 把 30–300 篇 .md/.txt/.pdf 放进去
python w2_rag/ingest.py --src data/docs --out w2_rag/data
```

## 评测集怎么写（这是整个项目最重要的文件）

打开 `eval/golden.jsonl`，按真实文档改写。一条长这样：

```json
{"id":"q1","question":"连接池默认最大值是多少？","source":"产品手册.md","must_contain":["200"],"answerable":true}
```

- `question` 用**用户会问的口吻**，不要照抄文档标题
- `source` 填正确答案所在的文件名（用来算 hit@k）
- `must_contain` 填 2–3 个答案里必须出现的关键词
- `answerable:false` 专门用来测幻觉：资料里没有的，模型必须说"未提及"

**至少 30 条，其中 5 条是 answerable:false。** 这一步花 2 小时，后面所有数字都靠它。

## 常见报错对照

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `缺少 LLM_API_KEY` | `.env` 不在运行目录 / 没装 dotenv | 在项目根目录跑，确认 `pip install python-dotenv` |
| `401 Unauthorized` | key 错或过期 | 重新复制 key，注意别带空格 |
| `404 model not found` | 模型名写错 | DeepSeek 用 `deepseek-chat`，硅基流动要带前缀如 `BAAI/bge-m3` |
| `No module named fitz` | 没装 pymupdf | `pip install pymupdf`，或用 .md/.txt 先跑通 |
| rerank 报 warn | 没配额或模型名不对 | 不影响主流程，会自动退回融合排序 |
| 中文检索效果差 | 没装 jieba | `pip install jieba`，否则退化为字符二元组 |

## 提交前检查

- [ ] `.env` 没进 git（`.gitignore` 里要有 `.env`）
- [ ] README 里贴了评测报告截图 / 表格
- [ ] `logs/llm_cost.jsonl` 里的累计成本写进了 README（"本项目一个月消耗 xx 元"是好细节）
- [ ] 别人 clone 下来能按 README 跑通（找个同学试一次）
