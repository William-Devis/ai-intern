"""W1：不看任何框架，手写一个 ReAct Agent（约 150 行）。

为什么第一步要做这个？
因为面试必问"Agent 的本质是什么"。你亲手写过循环、截断、报错回灌，
答案就会很具体：一个 while 循环 + 工具表 + 上下文管理 + 终止判断。

跑法：
    python w1_mini_agent/agent.py "北京到上海高铁大概几小时？顺便算一下 128*7"
"""
from __future__ import annotations

import ast
import json
import operator
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.llm import chat  # noqa: E402

MAX_OBS_CHARS = 800      # 单条观察结果截断长度（上下文要省着花）
MAX_STEPS = 6            # 硬性终止，防死循环

SYSTEM = f"""你是一个会使用工具的助手。每一步只能输出一个 JSON 对象，不要输出任何其他内容。

可用工具：
- calculator: 计算四则运算表达式。参数 {{"expression": "128*7"}}
- read_file: 读取本地文本文件前 2000 字。参数 {{"path": "相对路径"}}
- final_answer: 当你已经有答案时使用。参数 {{"answer": "最终回答"}}

输出格式（二选一）：
{{"thought": "我现在的推理", "action": "calculator", "action_input": {{"expression": "1+1"}}}}
{{"thought": "我得出答案了", "action": "final_answer", "action_input": {{"answer": "..."}}}}

规则：
1. 不确定就先用工具查，不要编造。
2. 最多 {MAX_STEPS} 步，请高效。
"""


# ---------------- 工具实现 ----------------
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _safe_eval(node):
    """只允许数字和四则运算，避免 eval 被注入。"""
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("表达式里只允许数字和 + - * / % **")


def tool_calculator(expression: str) -> str:
    try:
        return str(_safe_eval(ast.parse(expression, mode="eval")))
    except Exception as e:  # noqa: BLE001
        return f"计算失败：{e}"


def tool_read_file(path: str) -> str:
    p = Path(path)
    if not p.exists():
        return f"文件不存在：{path}"
    if p.stat().st_size > 2_000_000:
        return "文件过大，请换个思路"
    return p.read_text(encoding="utf-8", errors="ignore")[:2000]


TOOLS = {"calculator": tool_calculator, "read_file": tool_read_file}


# ---------------- 解析模型输出 ----------------
def parse_action(raw: str) -> dict | None:
    """模型经常在 JSON 外面包 ```json ``` 或加解释，这里做容错。"""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if "action" not in data:
        return None
    return data


def run(question: str, verbose: bool = True) -> str:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]

    for step in range(1, MAX_STEPS + 1):
        raw = chat(messages, temperature=0, max_tokens=600, tag="agent")

        action = parse_action(raw)
        if action is None:
            # 关键：解析失败不要直接崩，把错误回灌给模型让它自己修
            messages.append({"role": "assistant", "content": raw})
            messages.append({
                "role": "user",
                "content": "上一条不是合法 JSON。请只输出一个 JSON 对象，不要解释。",
            })
            continue

        name = action.get("action")
        args = action.get("action_input") or {}

        if verbose:
            print(f"[step {step}] thought: {action.get('thought', '')[:120]}")
            print(f"           action: {name}({args})")

        if name == "final_answer":
            return str(args.get("answer", ""))

        fn = TOOLS.get(name)
        if fn is None:
            observation = f"没有名为 {name} 的工具，可用工具：{list(TOOLS)}"
        else:
            try:
                observation = fn(**args)
            except TypeError as e:
                observation = f"参数错误：{e}"

        observation = str(observation)[:MAX_OBS_CHARS]

        messages.append({"role": "assistant", "content": raw})
        messages.append({"role": "user", "content": f"Observation: {observation}"})

        # 上下文防爆：超过 12 条就只保留 system + 首问 + 最近 6 条
        if len(messages) > 12:
            messages = messages[:2] + messages[-6:]

    return "达到最大步数仍未得出结论（这就是为什么真实项目要设终止条件和兜底策略）"


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "算一下 23 的 3 次方，再看一眼 README.md 的第一行写了什么"
    print("=" * 60)
    print(run(q))
