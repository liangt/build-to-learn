# MCP

本文档配合同目录下的 `server.py` 和 `client.py`，依赖见 `requirements.txt`（`mcp>=2.4,<3`，`openai>=2`）。MCP 2.x 把服务端类改名为 `MCPServer`，旧教程里的 `FastMCP` 对应的是 1.x 版本。

* MCP 是什么

    MCP（Model Context Protocol）规定了客户端如何发现和调用外部工具。这里说的客户端包括 Cursor、Claude Desktop，以及 `client.py` 这样自己写的程序。

    * 大模型只负责决定调用哪个工具、传入什么参数。
    * MCP client 把这个决定转交给 MCP server 执行，再把结果带回给大模型。
    * MCP server 负责登记工具、校验参数、执行工具并返回结果。

* 架构：server-client

    * server 端定义工具

        ```python
        from typing import Literal

        from mcp.server import MCPServer

        server = MCPServer("robot-demo", log_level="WARNING")


        @server.tool()
        def locate(color: Literal["red", "green", "blue"]) -> dict:
            """查询一块积木在桌面上的位置，单位是米。"""
            print(f"[MCP 服务] 执行 locate(color={color!r})", flush=True)
            return {"x": 0.15, "y": -0.08}


        if __name__ == "__main__":
            server.run()
        ```

        * 工具的名称取自函数名，说明取自文档字符串，参数格式取自类型注解。`list_tools()` 返回的 `input_schema` 就是据此生成的 JSON Schema。
        * `@server.tool()` 也可以写成 `@server.tool(name=..., description=...)`，用来覆盖默认值。
        * 可以同时注册异步函数。
        * `if __name__ == "__main__"` 不能省。`server.run()` 开始等待客户端的请求。直接运行这个文件时会执行它；被别的模块导入时，只注册工具，不启动服务。
        * 用 stdio 通信时，日志不要直接 `print(...)`。服务运行期间的普通输出会被缓冲，服务结束后才写入协议通道，客户端随后会报 `Failed to parse JSONRPC message from server`。`print(..., flush=True)` 在工具函数里可以正常输出，因为这段时间标准输出已经被 SDK 转到了 `stderr`。更稳妥的做法是直接写 `sys.stderr`，或者用 `logging`。用 `logging` 时要注意，`MCPServer(..., log_level="WARNING")` 已经把全局日志级别设成了 `WARNING`，`INFO` 需要自己的 logger 才会输出。HTTP 通信没有这个问题。

    * 两种通信方式

        | | stdio | Streamable HTTP |
        | --- | --- | --- |
        | 启动方式 | 客户端把 server 作为子进程启动 | server 单独启动，客户端通过网址连接 |
        | 通信方式 | 子进程的标准输入和标准输出，不经过网络 | HTTP |
        | 适合场景 | 本地工具 | 独立部署、多台机器、多个客户端 |

        同一个 MCP server 可以选其中一种方式运行：

        ```python
        # stdio
        server.run()

        # Streamable HTTP，默认路径是 /mcp
        server.run("streamable-http", host="127.0.0.1", port=8000)
        ```

        `server.py` 根据命令行参数选择方式：`python server.py` 走 stdio，`python server.py http` 走 HTTP。

    * client 端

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

        * `Client` 的第一个参数可以是 `StdioServerParameters`，也可以是网址字符串。
        * `async with Client(...)` 进入时完成连接和协议握手，退出时断开。stdio 模式下，退出时还会结束子进程。
        * `call_tool(名称, 参数字典)` 返回 `CallToolResult`：
            * `content`：结果内容，常见的是若干个 `TextContent`，文本在 `block.text`
            * `structured_content`：结构化结果，对应工具声明的 `output_schema`
            * `is_error`：工具执行出错时为真。参数不合法、工具名不存在时，错误通常也放在这里，而不是让连接断开
        * MCP 规定的是工具如何被发现和调用，本身不调用大模型。是否调用工具、调用哪个，由后面的大模型决定。

* 和 tool call 的关系

    * MCP 是工具的提供方，tool call 是大模型的调用约定。二者可以分开使用：大模型可以调用写在当前进程里的普通函数，MCP server 也可以被不经过大模型的程序直接调用。
    * 把二者接起来时，client 从 MCP 取工具列表，转成大模型的 `tools` 格式；大模型返回调用后，client 再交给 MCP 执行。转换和回传见下面的 tool call 部分。

* tool call
    * 流程
        1. client 从 MCP server 获取工具列表
        2. 把工具列表转成 OpenAI 的 `tools` 格式，和 `messages` 一起发给大模型
        3. 大模型返回 `tool_calls` 时，client 交给 MCP server 执行
        4. 把 assistant 消息和工具结果追加到 `messages`，再次请求大模型
        5. 重复下去，直到大模型不再返回 `tool_calls`

    * 把 MCP 工具转成 OpenAI 的格式

        `mcp` 和 `openai` 这两个 SDK 都没有提供转换函数，需要自己写。MCP 的 `input_schema` 是 JSON Schema，可以直接作为 `parameters`。

        ```python
        def to_openai_tool(tool):
            return {"type": "function", "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            }}
        ```

        更高层的框架可以省掉这一步，例如 `openai-agents`、`langchain-mcp-adapters`。OpenAI Responses API 也能直接连接远程 MCP server，但一般的兼容接口不一定支持。

    * 查看请求和原始返回

        `create()` 返回的是 SDK 解析后的 Python 对象。用 `with_raw_response` 可以查看原始内容。

        ```python
        raw = await llm.chat.completions.with_raw_response.create(model=model, messages=messages, tools=tools)
        print(raw.http_request.content.decode())   # 发给服务商的请求
        print(raw.text)                            # 服务商返回的原始内容
        reply = raw.parse()
        ```

        已经解析过的对象也可以转回 JSON：`reply.model_dump_json(indent=2, exclude_unset=True)`。

    * 模型最终收到的 prompt

        客户端只能看到 `messages` 和 `tools`。服务商会用对话模板把它们拼成一整段文本，再交给模型，这段文本通常不会返回。
        想了解大致格式，可以用同系列开源模型的 `tokenizer.apply_chat_template(messages, tools=tools, tokenize=False)` 渲染，或者用 vLLM、SGLang 自己部署模型查看。

    * 传入的 `function` 和返回的 `function`

        两者的结构都由 OpenAI 接口规定。传入的是工具定义，返回的是一次具体调用，其中选哪个工具、填什么参数由模型决定。

        传入的 `tools[].function`：

        ```json
        {"name": "locate", "description": "查询积木位置", "parameters": {"type": "object", "properties": {"color": {"type": "string"}}, "required": ["color"]}}
        ```

        返回的 `tool_calls[]`：

        ```json
        {"id": "call_xxx", "type": "function", "function": {"name": "locate", "arguments": "{\"color\": \"red\"}"}}
        ```

        * `id` 由服务商生成（通常是接口层），用来对应调用和结果。它不会传给 MCP server。
        * `arguments` 是 JSON 字符串，SDK 不解析，需要 `json.loads`。
        * 模型给出的工具名和参数不一定符合定义，执行前要校验。这个示例由 MCP server 校验。

    * 把调用和结果发回大模型

        ```python
        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [call.model_dump(include={"id", "type", "function"}) for call in message.tool_calls],
        })
        messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
        ```

        * `id`、`type`、`function` 是 OpenAI 接口规定的必填字段。`include` 用来去掉服务商额外返回的字段，例如 `index`。
        * `reasoning_content` 是 DeepSeek、GLM 等兼容接口扩展的字段，有的模型要求把它一起发回。
