"""MCP server.

用法:
python server.py  # 标准输入输出通信
python server.py http  # 流式 HTTP 通信
"""
import os
from typing import Literal

from mcp.server import MCPServer

HOST, PORT = "127.0.0.1", 8000
URL = f"http://{HOST}:{PORT}/mcp"

server = MCPServer("robot-demo", log_level="WARNING")

BLOCKS = {"red": (0.15, -0.08), "green": (0.16, 0.04), "blue": (0.08, -0.15)}


def log(text):
    print(f"[MCP 服务 {os.getpid()}] {text}", flush=True)


@server.tool()
def locate(color: Literal["red", "green", "blue"]) -> dict:
    """查询一块积木在桌面上的位置，单位是米。"""
    log(f"执行 locate(color={color!r})")
    x, y = BLOCKS[color]
    return {"x": x, "y": y}


@server.tool()
def distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """计算桌面上两点之间的直线距离，单位是米。"""
    log(f"执行 distance({x1}, {y1}, {x2}, {y2})")
    return round(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 4)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "http":
        server.run("streamable-http", host=HOST, port=PORT)
    else:
        server.run()
