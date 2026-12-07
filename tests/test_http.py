"""서버를 실제로 띄워(Streamable HTTP) MCP 클라이언트로 도구 목록·시나리오 5개를 호출한다."""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from conftest import check_expect, load_scenarios

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TOOLS = {"list_channels", "get_fee_rule", "price_for_margin", "margin_at_price", "discount_impact", "breakeven_ad_rate"}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server_url():
    port = free_port()
    env = {**os.environ, "HOST": "127.0.0.1", "PORT": str(port)}
    proc = subprocess.Popen([sys.executable, "-m", "namneungap.server"], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}/mcp"
    for _ in range(100):
        try:
            httpx.get(url, timeout=0.5)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        proc.kill()
        raise RuntimeError(proc.stdout.read().decode())
    yield url
    proc.terminate()
    proc.wait(timeout=10)


async def _run(url: str):
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            out = {"tools": {t.name for t in tools.tools}, "results": {}}
            # 빌더가 도구 권한(읽기 전용)을 표시할 수 있게 모든 도구에 읽기 전용 힌트가 있어야 한다
            assert all(t.annotations and t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in tools.tools)
            for sc in load_scenarios():
                runs = []
                for _ in range(2):
                    r = await session.call_tool(sc["tool"], sc["arguments"])
                    assert not r.isError, r.content
                    runs.append(r.structuredContent or json.loads(r.content[0].text))
                out["results"][sc["id"]] = runs
            return out


def test_scenarios_over_http(server_url):
    out = asyncio.run(_run(server_url))
    assert EXPECTED_TOOLS <= out["tools"]
    for sc in load_scenarios():
        first, second = out["results"][sc["id"]]
        assert check_expect(first, sc["expect"]) == [], sc["id"]
        assert json.dumps(first, sort_keys=True, ensure_ascii=False) == json.dumps(second, sort_keys=True, ensure_ascii=False)
