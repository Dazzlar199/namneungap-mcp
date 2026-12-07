"""떠 있는 엔드포인트에 MCP JSON-RPC 를 직접 보내 시나리오 5개를 두 번씩 실행하고 기대값과 대조한다.

실행: python scripts/smoke_http.py [엔드포인트]   (기본 http://127.0.0.1:8000/mcp)
빌더에 배포한 뒤 그 주소로도 그대로 돌린다. 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/mcp"
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def rpc(method: str, params: dict | None = None, rid: int | None = 1, session: str | None = None):
    body = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        body["params"] = params
    if rid is not None:
        body["id"] = rid
    h = dict(HEADERS)
    if session:
        h["Mcp-Session-Id"] = session
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        sid = resp.headers.get("Mcp-Session-Id")
        raw = resp.read().decode()
    if not raw.strip():
        return None, sid
    if raw.lstrip().startswith("event:") or raw.lstrip().startswith("data:"):
        raw = "\n".join(l[5:].strip() for l in raw.splitlines() if l.startswith("data:"))
    return json.loads(raw), sid


def dig(obj, dotted):
    for p in dotted.split("."):
        obj = obj[p]
    return obj


def main() -> int:
    init, sid = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "smoke", "version": "0"}})
    print("server:", init["result"]["serverInfo"], "protocol:", init["result"]["protocolVersion"])
    rpc("notifications/initialized", rid=None, session=sid)
    tools, _ = rpc("tools/list", {}, 2, sid)
    print("tools:", [t["name"] for t in tools["result"]["tools"]])
    scen = json.loads((ROOT / "scenarios" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    fails = 0
    for i, sc in enumerate(scen):
        outs = []
        for k in range(2):
            res, _ = rpc("tools/call", {"name": sc["tool"], "arguments": sc["arguments"]}, 10 + i * 2 + k, sid)
            r = res["result"]
            assert not r.get("isError"), r
            outs.append(r.get("structuredContent") or json.loads(r["content"][0]["text"]))
        same = json.dumps(outs[0], sort_keys=True) == json.dumps(outs[1], sort_keys=True)
        by = {x["channel"]: x for x in outs[0]["results"]}
        errs = [f"{ch}.{f}: 기대 {v!r} 실제 {dig(by[ch], f)!r}" for ch, fs in sc["expect"].items()
                for f, v in fs.items() if dig(by[ch], f) != v]
        ok = same and not errs
        fails += not ok
        rows = []
        for ch in sc["expect"]:
            x = by[ch]
            if sc["tool"] == "discount_impact":
                rows.append(f"{ch}: 덜 남음 {x['take_home_loss_if_keep_paid_won']}원, 같은 이익 결제가 {x['keep_same_profit']['paid_price']}·판매가 {x['keep_same_profit']['list_price']}")
            elif sc["tool"] == "breakeven_ad_rate":
                rows.append(f"{ch}: 광고비 상한 {x['max_ad_spend_pct_of_sales']}%, 본전 ROAS {x['breakeven_roas_pct']}%")
            else:
                rows.append(f"{ch}: 판매가 {x['list_price']} 결제가 {x['paid_price']} 수수료 {x['total_fee']} 남는 돈 {x['profit']} ({x['margin_pct']}%){' ' + x['warning'] if x.get('warning') else ''}")
        print(f"[{'PASS' if ok else 'FAIL'}] {sc['id']} {sc['title']} (재실행 동일: {same})")
        for r in rows:
            print("   ", r)
        for e in errs:
            print("    !", e)
    print(f"{len(scen) - fails}/{len(scen)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
