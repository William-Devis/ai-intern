# AI 应用开发 · 九周冲刺

从零搭建 LLM 应用的个人练手仓库：每周一个能跑的项目，从手写 Agent 循环到带评测集的 RAG 系统。

- **姓名**：孙润卿
- **学校 / 专业**：河南牧业经济学院 · 软件工程（本科）
- **毕业时间**：2028 年 6 月
- **求职方向**：AI 应用开发  实习
- **可实习时间**：寒假起每周 5 天，可持续 5 个月
- **联系**：sun_rq060406@163.com

软件工程专业在读，想在校招前把"会调 API"练成"能交付"：用九周时间把 LLM 应用这条链路自己走一遍，每周留一份可运行的记录。

## 这个仓库在做什么

九周的主线是三件事，一条比一条难：

1. **搞懂原理** —— 不依赖框架，自己手写一遍 ReAct 循环，看清 Agent 到底在干什么
2. **做出东西** —— 一个带评测集的 RAG 系统，用 hit@k 衡量效果，而不是"感觉还行"
3. **变成工程** —— 封装成 MCP 工具、多角色协作，并对成本和延迟记账

每个目录对应一周，代码都能直接跑，命令见下方表格。

**技术栈**：Python 3.12 · uv（环境与依赖）· DeepSeek `deepseek-chat`（对话）· 硅基流动 `bge-m3`（向量）· FastAPI · MCP

## 进度

- [x] **W0** 环境与工程骨架 —— uv + venv + 统一 LLM 入口（含重试与成本记账）
- [ ] **W1** 手写第一个 Agent —— 不用框架，实现 ReAct 循环与工具调用
- [ ] **W2** RAG 基线 —— 切分 / 向量化 / 检索生成，第一次跑出 hit@k 数字
- [ ] **W3** 检索优化 —— 混合检索 + rerank，把 hit@5 打上去
- [ ] **W4** 图谱增强 —— 用 LightRAG 补上多跳关系，做别人没有的亮点
- [ ] **W5** 项目一收尾 —— 能给别人用：界面、部署、演示视频
- [ ] **W6** 项目二 —— Agent + MCP，把数据库封装成工具接进多角色协作
- [ ] **W7** 工程化 —— 从"能跑"到"敢用"：缓存、限流、可观测
- [ ] **W8** 包装与冲刺 —— 简历、作品集、面试话术

每周更新一次。只勾真正跑通的，没跑通就留在未完成——进度落后不可怕，进度注水才是硬伤。

## 怎么跑（Windows / PowerShell）

```powershell
git clone https://github.com/William-Devis/ai-intern.git
cd ai-intern

uv venv --python 3.12 .venv
uv pip install -r requirements.txt

Copy-Item .env.example .env      # 填入 DeepSeek 与硅基流动的 key

uv run python common/llm.py      # 能打印一句话 + 成本，就说明环境通了
```

`uv` 会自动使用当前目录的 `.venv`，不需要手动激活。

## 目录与周次对应

| 目录                       | 周次    | 干什么                       | 一句话命令                                              |
| ------------------------ | ----- | ------------------------- | -------------------------------------------------- |
| `common/llm.py`          | W0    | 统一 LLM 入口：流式、重试、成本记账      | `uv run python common/llm.py`                      |
| `w1_mini_agent/agent.py` | W1    | 手写 ReAct 循环，不依赖框架         | `uv run python w1_mini_agent/agent.py "23的3次方是多少"` |
| `w2_rag/ingest.py`       | W2    | 文档 → 切分 → 向量 → 落盘         | `uv run python w2_rag/ingest.py --src data/docs`   |
| `w2_rag/ask.py`          | W2    | 检索 + 生成 + 引用              | `uv run python w2_rag/ask.py "你的问题"`               |
| `w3_rag/retriever.py`    | W3    | 四种检索模式可切换对比               | `uv run python w3_rag/retriever.py "关键词"`          |
| `eval/eval.py`           | W2–W4 | 跑评测集，出 hit@k / 关键词覆盖 / 延迟 | `uv run python eval/eval.py --mode hybrid`         |
| `w6_mcp/server.py`       | W6    | 把数据库封装成 MCP Server        | `uv run python w6_mcp/make_demo_db.py`             |
| `w6_agent/team.py`       | W6    | 双角色 Agent + handoff + 工具  | `uv run python w6_agent/team.py "北京有哪些 Agent 岗位"`  |

## 评测怎么做

评测集在 `eval/golden.jsonl`，一条长这样：

```json
{"id":"q1","question":"连接池默认最大值是多少？","source":"产品手册.md","must_contain":["200"],"answerable":true}
```

- `question` 用用户会问的口吻，不照抄文档标题
- `source` 填正确答案所在的文件名，用来算 hit@k
- `must_contain` 填答案里必须出现的关键词
- `answerable:false` 专门测幻觉：资料里没有的，模型必须说"未提及"

共 30 条，其中 5 条 `answerable:false`。改完检索策略就跑一次 `eval/eval.py`，  
数字变化会写进下面这张表（W2 之后再填）：

| 版本 | hit@5 | 关键词覆盖 | 平均延迟 |
| -- | ----- | ----- | ---- |
| 待填 |       |       |      |

## 常见报错

| 现象                     | 原因            | 处理                                                 |
| ---------------------- | ------------- | -------------------------------------------------- |
| `缺少 LLM_API_KEY`       | `.env` 不在运行目录 | 在项目根目录跑，确认装了 `python-dotenv`                       |
| `401 Unauthorized`     | key 错或过期      | 重新复制，注意别带空格                                        |
| `404 model not found`  | 模型名写错         | DeepSeek 用 `deepseek-chat`；硅基流动要带前缀如 `BAAI/bge-m3` |
| `No module named fitz` | 没装 pymupdf    | 先用 `.md` / `.txt` 跑通                               |
| 中文检索效果差                | 没装 jieba      | 会退化成字符二元组，装上即可                                     |

## 说明

`.env` 与 `.venv/` 已在 `.gitignore` 中排除，仓库内不含任何密钥。
