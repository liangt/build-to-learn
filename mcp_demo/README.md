# 把工具接到大模型：用一份简单示例看懂 MCP 和 tool call

桌面上有三块积木。你问助手：「红色积木和绿色积木相距多远？」

这件事拆开之后，其实是三步：先查出两块积木各自的位置，再算两点之间的距离，最后用一句话回答。位置和距离都可以写成普通 Python 函数。真正需要设计的，是另外两件事：

1. 这些函数怎样被发现、校验、执行，并把结果交回去。
2. 大模型怎样决定此刻该调用哪一个函数、传入什么参数。

MCP 负责第一件事，tool call 负责第二件事。`mcp_demo/` 里的 `server.py` 和 `client.py` 把这两层接在一起。下面顺着这份示例，把整条链路走一遍。

配套代码依赖 `mcp>=2.4,<3` 和 `openai>=2`。MCP 2.x 的服务端类叫 `MCPServer`；旧教程里常见的 `FastMCP` 对应 1.x。

## MCP 规定的是工具怎么被调用

MCP（Model Context Protocol）约定客户端如何发现外部工具、如何调用它们。这里的客户端可以是 Cursor、Claude Desktop，也可以是自己写的 `client.py`。

一次调用里，三方各自只做自己的事：

- 大模型根据当前对话和工具说明，决定调用哪个工具、传入什么参数。
- MCP client 把这个决定转交给 MCP server，再把执行结果带回给大模型。
- MCP server 登记工具、校验参数、执行工具，并返回结果。

MCP 本身不调用大模型。`list_tools()` 和 `call_tool()` 都不经过任何模型。是否调用工具、调用哪一个，是后面接上 LLM 之后才出现的决策。

这也是 MCP 和 tool call 可以分开使用的原因：

- 大模型可以调用写在当前进程里的普通函数，完全不经过 MCP。
- MCP server 也可以被一段普通程序直接调用，完全不经过大模型。

把二者接起来时，client 先从 MCP 取工具列表，转成大模型认识的 `tools` 格式；大模型返回一次调用后，client 再交给 MCP 执行。示例里的 `client.py` 做的就是这件事。

## 先把工具登记到 server

`server.py` 用一个桌面场景演示工具登记。三块积木的坐标写死在字典里，单位是米：

```python
BLOCKS = {"red": (0.15, -0.08), "green": (0.16, 0.04), "blue": (0.08, -0.15)}
```

两个工具都是普通函数，加上 `@server.tool()`：

```python
from typing import Literal

from mcp.server import MCPServer

server = MCPServer("robot-demo", log_level="WARNING")


@server.tool()
def locate(color: Literal["red", "green", "blue"]) -> dict:
    """查询一块积木在桌面上的位置，单位是米。"""
    x, y = BLOCKS[color]
    return {"x": x, "y": y}


@server.tool()
def distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """计算桌面上两点之间的直线距离，单位是米。"""
    return round(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 4)
```

SDK 从函数本身生成工具定义：

- 名称取自函数名。
- 说明取自文档字符串。
- 参数格式取自类型注解。`list_tools()` 返回的 `input_schema` 就是据此生成的 JSON Schema。

需要改名称或说明时，可以写成 `@server.tool(name=..., description=...)`。同步函数和异步函数都可以注册。

实际连上这份 server 之后，`locate` 的 `input_schema` 是：

```json
{
  "type": "object",
  "properties": {
    "color": {
      "enum": ["red", "green", "blue"],
      "type": "string"
    }
  },
  "required": ["color"]
}
```

`Literal["red", "green", "blue"]` 被收成了枚举，`color` 被标成必填。模型稍后看到的，就是这份约束。

启动时要注意 `if __name__ == "__main__"`。`server.run()` 开始等待客户端请求。直接运行这个文件时会执行它；被别的模块导入时，只注册工具，不启动服务。`client.py` 走 HTTP 时会 `from server import URL`，靠的就是这一点。

## stdio 和 Streamable HTTP

同一个 MCP server 可以用两种方式跑起来：

| | stdio | Streamable HTTP |
| --- | --- | --- |
| 启动方式 | 客户端把 server 作为子进程启动 | server 单独启动，客户端通过网址连接 |
| 通信方式 | 子进程的标准输入和标准输出，不经过网络 | HTTP |
| 适合场景 | 本地工具 | 独立部署、多台机器、多个客户端 |

代码上只差 `run()` 的参数：

```python
# stdio
server.run()

# Streamable HTTP，默认路径是 /mcp
server.run("streamable-http", host="127.0.0.1", port=8000)
```

示例里，`python server.py` 走 stdio，`python server.py http` 走 HTTP，地址是 `http://127.0.0.1:8000/mcp`。

stdio 有一个容易踩的坑：协议本身走标准输出。服务运行期间如果直接 `print(...)`，这些文字会被缓冲，服务结束后才写入协议通道，客户端随后会报 `Failed to parse JSONRPC message from server`。工具函数执行期间，SDK 已经把标准输出转到了 `stderr`，所以工具里的 `print(..., flush=True)` 可以正常打到终端。更稳妥的做法是写 `sys.stderr`，或者用 `logging`。用 `logging` 时还要注意，`MCPServer(..., log_level="WARNING")` 会把全局日志级别设成 `WARNING`，`INFO` 需要自己的 logger 才会输出。HTTP 通信没有这个问题。

## 先不接大模型，直接调用工具

MCP client 可以完全独立工作。下面这段代码发现工具、调用 `locate`，全程没有 LLM：

```python
import asyncio
import sys

from mcp import Client, StdioServerParameters


async def main():
    server = StdioServerParameters(command=sys.executable, args=["server.py"])
    # 走 HTTP 时改成：server = "http://127.0.0.1:8000/mcp"

    async with Client(server) as mcp:
        for tool in (await mcp.list_tools()).tools:
            print(tool.name, tool.description, tool.input_schema)

        result = await mcp.call_tool("locate", {"color": "red"})
        print(result.content)      # 文本结果
        print(result.is_error)     # 工具执行是否出错


asyncio.run(main())
```

几处接口值得记住：

- `Client` 的第一个参数可以是 `StdioServerParameters`，也可以是网址字符串。stdio 模式下，客户端负责把 server 拉起来。
- `async with Client(...)` 进入时完成连接和协议握手，退出时断开。stdio 模式下，退出时还会结束子进程。
- `call_tool(名称, 参数字典)` 返回 `CallToolResult`。

`CallToolResult` 里常用的三项是：

- `content`：结果内容。常见的是若干个 `TextContent`，文本在 `block.text`。
- `structured_content`：结构化结果，对应工具声明的 `output_schema`。
- `is_error`：工具执行出错时为真。参数不合法、工具名不存在时，错误通常也放在这里，连接保持不断。

按这个问题本身的顺序调用：先查出红色、绿色积木的位置，再用这两个位置计算距离。返回形态并不完全一样：

```text
locate(color="red")
  content:            {"x":0.15,"y":-0.08}
  structured_content: None
  is_error:           False

locate(color="green")
  content:            {"x":0.16,"y":0.04}
  structured_content: None
  is_error:           False

distance(0.15, -0.08, 0.16, 0.04)
  content:            0.1204
  structured_content: {"result": 0.1204}
  is_error:           False
```

`distance` 的四个参数来自前两次 `locate` 的结果：红色积木在 `(0.15, -0.08)`，绿色积木在 `(0.16, 0.04)`。`locate` 声明返回 `dict`，结果被序列化进文本。`distance` 声明返回 `float`，SDK 为它生成了 `output_schema`，数值同时出现在文本和 `structured_content.result` 里。写 client 时，最稳妥的做法是读 `content` 里的文本，这也是 `client.py` 的做法。

参数不合法或工具名不存在时，错误放在 `is_error` 里，连接保持不断：

```text
locate(color="yellow")
  is_error: True
  content:  Error executing tool locate: ... Input should be 'red', 'green' or 'blue'

call_tool("missing", {})
  is_error: True
  content:  Unknown tool: missing
```

client 可以把这段说明交回大模型，让它改参数后再试。

## 把 MCP 工具转成 OpenAI 的 tools

接到大模型之后，client 的工作变成一条循环：

1. 从 MCP server 获取工具列表。
2. 把工具列表转成 OpenAI 的 `tools` 格式，和 `messages` 一起发给大模型。
3. 大模型返回 `tool_calls` 时，client 交给 MCP server 执行。
4. 把 assistant 消息和工具结果追加到 `messages`，再次请求大模型。
5. 重复下去，直到大模型不再返回 `tool_calls`。

`mcp` 和 `openai` 这两个 SDK 都没有提供转换函数，需要自己写。MCP 的 `input_schema` 已经是 JSON Schema，可以直接作为 `parameters`：

```python
def to_openai_tool(tool):
    return {"type": "function", "function": {
        "name": tool.name,
        "description": tool.description or "",
        "parameters": tool.input_schema,
    }}
```

更高层的框架可以省掉这一步，例如 `openai-agents`、`langchain-mcp-adapters`。OpenAI Responses API 也能直接连接远程 MCP server，一般的兼容接口不一定支持。自己写转换，好处是每一步都看得见。

转换之后，发给模型的 `tools[].function` 大致是：

```json
{
  "name": "locate",
  "description": "查询一块积木在桌面上的位置，单位是米。",
  "parameters": {
    "type": "object",
    "properties": {
      "color": {"enum": ["red", "green", "blue"], "type": "string"}
    },
    "required": ["color"]
  }
}
```

这是工具定义：告诉模型有哪些函数、各自做什么、参数长什么样。

## 模型返回的是一次具体调用

传入的 `function` 和返回的 `function` 结构都由 OpenAI 接口规定，含义不同。传入的是工具定义，返回的是一次具体调用，选哪个工具、填什么参数由模型决定。

模型若决定查询红色积木，`tool_calls[]` 里会出现：

```json
{
  "id": "call_xxx",
  "type": "function",
  "function": {
    "name": "locate",
    "arguments": "{\"color\": \"red\"}"
  }
}
```

这里有三处容易写错：

- `id` 由服务商生成，用来把这次调用和稍后的工具结果对上。它不会传给 MCP server。MCP 只关心工具名和参数。
- `arguments` 是 JSON 字符串，SDK 不解析，需要自己 `json.loads`。
- 模型给出的工具名和参数不一定符合定义。执行前要校验。这个示例把校验交给 MCP server。

`client.py` 里对应的执行函数是：

```python
async def call_tool(mcp, call):
    name = call.function.name
    try:
        arguments = json.loads(call.function.arguments or "{}")
        result = await mcp.call_tool(name, arguments)
    except Exception as error:
        return f"调用失败：{error}"
    text = "\n".join(block.text for block in result.content if block.type == "text")
    return f"调用失败：{text}" if result.is_error else text
```

无论 MCP 返回成功文本还是错误文本，client 都把它收成一段字符串，准备写回对话。

## 把调用和结果发回大模型

工具执行完，对话还没有结束。模型需要同时看到「自己刚才要求调用什么」和「工具实际返回了什么」，才能决定下一步，或者给出最终回答。

`client.py` 按 OpenAI 的约定追加两条消息：

```python
messages.append({
    "role": "assistant",
    "content": message.content or "",
    "tool_calls": [call.model_dump(include={"id", "type", "function"}) for call in message.tool_calls],
})
messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
```

- assistant 消息必须带回原来的 `tool_calls`。`id`、`type`、`function` 是接口规定的必填字段。`include` 用来去掉服务商额外返回的字段，例如 `index`。
- tool 消息用 `tool_call_id` 对上那一次调用的 `id`。`content` 是工具结果的文字。
- `reasoning_content` 是 DeepSeek、GLM 等兼容接口扩展的字段，有的模型要求把它一起发回。示例里如果响应带了这个字段，就会原样写进 assistant 消息。

对「红色积木和绿色积木相距多远？」这个问题，一轮完整对话通常会展开成：

1. 用户提出问题。
2. 模型要求调用 `locate(color="red")` 和 `locate(color="green")`。
3. MCP server 分别返回两块积木的坐标。
4. 模型拿到坐标后，要求调用 `distance(...)`。
5. MCP server 返回距离。
6. 模型不再请求工具，用一句话回答。

具体会不会并行调用两次 `locate`、会不会拆成多轮，取决于模型。client 只保证：只要还有 `tool_calls`，就继续执行并回传；没有了，就把 `message.content` 当作最终回答。示例还设了 `MAX_TURNS = 8`，避免模型陷入反复调用。

## 客户端看见的是 messages 和 tools

调试 tool call 时，有两层内容经常被混在一起。

第一层是 SDK 已经解析好的 Python 对象。`create()` 返回的就是这一层。想看发给服务商的原始请求、以及服务商返回的原始文本，可以用 `with_raw_response`：

```python
raw = await llm.chat.completions.with_raw_response.create(
    model=model, messages=messages, tools=tools
)
print(raw.http_request.content.decode())   # 发给服务商的请求
print(raw.text)                            # 服务商返回的原始内容
reply = raw.parse()
```

已经解析过的对象也可以转回 JSON：`reply.model_dump_json(indent=2, exclude_unset=True)`。

第二层是模型最终读到的 prompt。客户端只能看到 `messages` 和 `tools`。服务商会用对话模板把它们拼成一整段文本，再交给模型，这段文本通常不会随接口返回。想了解大致格式，可以用同系列开源模型的 `tokenizer.apply_chat_template(messages, tools=tools, tokenize=False)` 渲染，或者用 vLLM、SGLang 自己部署模型查看。

所以排查「模型为什么乱调工具」时，先看自己发出去的 `messages` 和 `tools`，再看返回的 `tool_calls`。模型内部那一段拼接后的文本，多数兼容接口不会给你。

## 整条链路怎么跑

准备一个 OpenAI 兼容接口，把地址、密钥和模型名写进环境变量，或复制 `.env.example` 为 `.env`：

```bash
OPENAI_BASE_URL=
OPENAI_API_KEY=
OPENAI_MODEL=
```

本地 stdio 方式最省事。client 会自己拉起 `server.py`：

```bash
pip install -r requirements.txt
python client.py
```

HTTP 方式需要先单独启动 server：

```bash
python server.py http
python client.py http
```

正常跑通时，终端里会先列出 MCP 工具名，然后打印每一轮的工具调用和结果，最后给出一句话回答。server 进程会同步打印类似 `[MCP 服务 12345] 执行 locate(color='red')` 的日志，用来确认调用确实进了工具函数。

如果只想验证 MCP、暂时不接大模型，可以直接用前面那段最小 client，对 `list_tools()` 和 `call_tool()` 做几次调用。工具发现、参数校验、错误返回，都可以在这一层单独看清楚。

## 收束

这份示例把一件容易搅在一起的事拆成了两层。

MCP 让工具变成可发现、可校验、可远程执行的服务。函数名、文档字符串和类型注解，就是工具对外的契约。client 用 `list_tools()` 拿到契约，用 `call_tool()` 执行。stdio 适合把本地脚本变成工具进程，Streamable HTTP 适合把同一份工具部署出去。

tool call 是大模型的调用约定。模型读到的是 OpenAI 格式的 `tools`，写出的是带 `id` 和 JSON 字符串参数的 `tool_calls`。client 负责翻译：把 MCP 的 `input_schema` 填进 `parameters`，把模型给出的调用交给 MCP，再把 assistant 消息和 `role=tool` 的结果写回 `messages`。

两层接上之后，大模型负责决定下一步，MCP server 负责把这一步做完。示例里的问题只是「两块积木相距多远」；同一套接法，也可以换成查询机器人状态、读取传感器，或调用任何已经登记好的工具。
