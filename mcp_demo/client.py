"""MCP + tool call 示例：大模型决定调用哪个工具，MCP 服务负责执行。

流程：
  1. 启动 server.py，向它要工具列表
  2. 把工具列表转成 OpenAI 的 tools 格式，和问题一起发给大模型
  3. 大模型返回 tool_calls 时，交给 MCP 服务执行，再把结果发回大模型
  4. 重复第 3 步，直到大模型直接给出回答

用法: python client.py  (使用标准输入输出连接 MCP 服务)
      python client.py http  (使用 HTTP 连接 MCP 服务，需要先启动 server: python server.py http)
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters
from openai import AsyncOpenAI

HERE = Path(__file__).resolve().parent
QUESTION = "红色积木和绿色积木相距多远？"
MAX_TURNS = 8


def load_config():
    """读入 OpenAI 兼容接口的配置。环境变量优先于同目录下的 .env。"""
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, mark, value = line.partition("=")
            if mark and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("'\""))
    missing = [name for name in ("OPENAI_API_KEY", "OPENAI_MODEL") if not os.environ.get(name)]
    if missing:
        sys.exit(f"缺少 {'、'.join(missing)}，请写在环境变量或 {env} 里")
    llm = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=os.environ.get("OPENAI_BASE_URL") or None)
    return llm, os.environ["OPENAI_MODEL"]


def to_openai_tool(tool):
    """把 MCP 的工具定义转成 OpenAI 的 function 定义。"""
    return {"type": "function", "function": {
        "name": tool.name,
        "description": tool.description or "",
        "parameters": tool.input_schema,
    }}


async def call_tool(mcp, call):
    """把大模型给出的一次调用交给 MCP 服务执行，返回结果文字。"""
    name = call.function.name
    try:
        arguments = json.loads(call.function.arguments or "{}")
        result = await mcp.call_tool(name, arguments)
    except Exception as error:   # 把错误交回大模型，让它改正
        return f"调用失败：{error}"
    text = "\n".join(block.text for block in result.content if block.type == "text")
    return f"调用失败：{text}" if result.is_error else text


async def main(question, server=None):
    """server 默认是本地的 server.py，也可以传一个 MCP 服务的网址。"""
    llm, model = load_config()
    if server is None:
        server = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])

    async with llm, Client(server) as mcp:
        tools = [to_openai_tool(tool) for tool in (await mcp.list_tools()).tools]
        print("MCP 工具：", ", ".join(tool["function"]["name"] for tool in tools))
        print("问题：", question)

        messages = [
            {"role": "system", "content": "你是机器人助手。需要数据时调用工具，最后用一句话回答。"},
            {"role": "user", "content": question},
        ]
        for turn in range(1, MAX_TURNS + 1):
            reply = await llm.chat.completions.create(model=model, messages=messages, tools=tools)

            # raw = await llm.chat.completions.with_raw_response.create(model=model, messages=messages, tools=tools)
            # print(raw.http_request.content.decode()) # 模型返回的原始请求内容
            # print("--------------------------------")
            # print(raw.text) # 模型返回的原始文本
            # reply = raw.parse()

            message = reply.choices[0].message
            if not message.tool_calls:
                print("回答：", message.content)
                return

            assistant = {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [call.model_dump(include={"id", "type", "function"}) for call in message.tool_calls],
            }
            reasoning = getattr(message, "reasoning_content", None)
            if reasoning:   # 有的推理模型要求把思考内容一起发回
                assistant["reasoning_content"] = reasoning
            messages.append(assistant)
            for call in message.tool_calls:
                print(f"第 {turn} 轮调用：{call.function.name} {call.function.arguments}", flush=True)
                result = await call_tool(mcp, call)
                print(f"  结果：{result}")
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})

        print(f"超过 {MAX_TURNS} 轮，没有得到回答")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "http":
        from server import URL

        print("连接 MCP 服务：", URL)
        asyncio.run(main(QUESTION, server=URL))
    else:
        asyncio.run(main(QUESTION))
