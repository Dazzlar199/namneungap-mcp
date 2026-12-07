"""남는값 MCP 서버 (Streamable HTTP, 인증 없음).

실행: python -m namneungap.server   (HOST 기본 0.0.0.0, PORT 기본 8000, 엔드포인트 /mcp)
도구는 모두 결정적이다: 같은 입력이면 같은 출력. 바깥 API·키를 쓰지 않는다.
"""
from __future__ import annotations

import os
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from . import calc
from .fees import FeeError, channel_id, resolve, table

INSTRUCTIONS = """\
남는값: 오픈마켓(스마트스토어·쿠팡·G마켓·옥션) 판매가·마진 계산 도구.
- 숫자는 반드시 도구 결과를 그대로 쓰고, 직접 계산하거나 반올림을 바꾸지 마세요.
- 쿠팡·G마켓·옥션은 카테고리가 필요합니다. 모르면 사용자에게 묻거나 get_fee_rule 로 목록을 보여 주세요.
- 스마트스토어는 Npay 등급(naver_grade, 기본 '일반')과 유입 구분(naver_inflow, 기본 '네이버' 3%)을 씁니다.
- 결과의 basis(수수료 항목·출처 URL·확인일)와 unconfirmed(확인 못 한 점)를 사용자에게 함께 알려 주세요.
- 세무 판단이 아니며, 남는 돈은 부가세·소득세·광고비 반영 전 기여이익입니다.
"""

mcp = FastMCP(
    "namneungap",
    instructions=INSTRUCTIONS,
    host=os.environ.get("HOST", "0.0.0.0"),
    port=int(os.environ.get("PORT", "8000")),
    streamable_http_path=os.environ.get("MCP_PATH", "/mcp"),
    stateless_http=True,
    json_response=True,
)

# 모든 도구는 읽기 전용·결정적이고 바깥에 접속하지 않는다(빌더·MCP 클라이언트의 권한 표시용 힌트).
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

Channels = Annotated[list[str], Field(description="계산할 채널 목록. smartstore(스마트스토어), coupang(쿠팡), gmarket(G마켓), auction(옥션). 한글 이름도 됩니다.")]
Categories = Annotated[dict[str, str] | None, Field(description="채널별 카테고리. 예: {\"coupang\": \"식품\", \"gmarket\": \"가공식품\"}. 하위는 '>'로 잇습니다(예: '식품>면/라면'). 스마트스토어는 필요 없음.")]
Grade = Annotated[str | None, Field(description="스마트스토어 Npay 수수료 등급: 영세·중소1·중소2·중소3·일반. 기본 '일반'(신규 사업자 기본값).")]
Inflow = Annotated[str | None, Field(description="스마트스토어 판매수수료 구분: '네이버'(3%, 기본) 또는 '판매자마케팅'(1%, 판매자가 직접 광고·홍보로 유입한 주문).")]
Rounding = Annotated[int, Field(description="가격 올림 단위(원): 1·10·100·1000. 기본 100.")]


def _cats(categories: dict | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (categories or {}).items():
        out[channel_id(k)] = v
    return out


def _per_channel(channels: list[str], categories, naver_grade, naver_inflow, fn):
    if not channels:
        raise FeeError("channels 에 채널을 하나 이상 넣어 주세요.")
    cats = _cats(categories)
    results, basis = [], []
    seen = set()
    for raw in channels:
        try:
            ch = channel_id(raw)
            if ch in seen:
                continue
            seen.add(ch)
            rc = resolve(ch, cats.get(ch), naver_grade, naver_inflow)
            r = fn(rc)
            r = {"channel": rc.channel, "name": rc.name, "category": rc.category_key, **r}
            if rc.category_note:
                r["category_note"] = rc.category_note
            results.append(r)
            basis.append(rc.basis())
        except FeeError as e:
            results.append({"channel": str(raw), "error": str(e)})
    return results, basis


def _costs(supply_price, supply_shipping, extra_cost) -> tuple[int, dict]:
    sp = calc.check_won("supply_price(공급가)", supply_price, allow_zero=False)
    ss = calc.check_won("supply_shipping(공급처 배송비)", supply_shipping)
    ec = calc.check_won("extra_cost(기타 원가)", extra_cost)
    return sp + ss + ec, {"supply_price": sp, "supply_shipping": ss, "extra_cost": ec, "total_cost": sp + ss + ec}


def _envelope(tool: str, inputs: dict, results: list, basis: list, extra_notes: list | None = None) -> dict:
    return {
        "tool": tool,
        "table_version": table()["table_version"],
        "inputs": inputs,
        "results": results,
        "basis": basis,
        "notes": calc.COMMON_NOTES + (extra_notes or []),
    }


@mcp.tool(annotations=READ_ONLY)
def list_channels() -> dict:
    """지원 채널, 수수료표 판(확인일), 채널별 할인 표시 규칙 요약과 확인 못 한 점을 돌려준다."""
    out = []
    for cid, info in table()["channels"].items():
        rule = info.get("discount_rule") or {}
        out.append({
            "channel": cid,
            "name": info["name"],
            "status": "계산 가능" if info["status"] == "ok" else "수수료표 미확정(계산 안 함)",
            "category_dependent": info.get("category_dependent", False),
            "category_count": len(info.get("categories") or {}),
            "fee_base": {"paid": "고객 결제가(판매자 할인 뒤)", "list": "판매가(판매자 할인 전)"}.get(rule.get("fee_base"), "미확정"),
            "discount_rule": rule.get("summary"),
            "unconfirmed": info.get("todo", []),
        })
    return {"table_version": table()["table_version"], "channels": out}


@mcp.tool(annotations=READ_ONLY)
def get_fee_rule(
    channel: Annotated[str, Field(description="채널 이름(smartstore·coupang·gmarket·auction·11st 또는 한글)")],
    category: Annotated[str | None, Field(description="카테고리. 비우면 그 채널 카테고리 목록을 돌려준다. query 로 거를 수 있음.")] = None,
    query: Annotated[str | None, Field(description="카테고리 목록을 거를 낱말(예: '식품'). category 를 비웠을 때만 씀.")] = None,
    naver_grade: Grade = None,
    naver_inflow: Inflow = None,
) -> dict:
    """채널·카테고리의 수수료율, 부과 기준(결제가/할인 전 판매가), 출처 URL·확인일을 돌려준다. category 를 비우면 카테고리 목록."""
    ch = channel_id(channel)
    info = table()["channels"][ch]
    if info["status"] != "ok":
        return {"channel": ch, "name": info["name"], "status": "수수료표 미확정", "unconfirmed": info.get("todo", []),
                "notes": info.get("notes", []), "reference": info.get("reference")}
    if info.get("category_dependent") and not (category and str(category).strip()):
        cats = info.get("categories") or {}
        keys = sorted(cats)
        if query:
            q = "".join(str(query).split()).lower()
            keys = [k for k in keys if q in "".join(k.split()).lower()]
        return {"channel": ch, "name": info["name"], "table_version": table()["table_version"],
                "categories": [{"category": k, "rate_pct": float(cats[k])} for k in keys],
                "how_to": "category 에 위 이름을 그대로 넣으세요. 하위 단계는 '>'로 잇습니다."}
    rc = resolve(ch, category, naver_grade, naver_inflow)
    b = rc.basis()
    b["total_rate_on_paid_pct"] = float(rc.rate_paid * 100)
    b["total_rate_on_list_pct"] = float(rc.rate_list * 100)
    b["notes"] = rc.notes
    return b


@mcp.tool(annotations=READ_ONLY)
def price_for_margin(
    supply_price: Annotated[int, Field(description="공급가(원, 한 개)")],
    target_margin_pct: Annotated[float, Field(description="목표 마진율(%, 고객 결제가 대비). 예: 15")],
    channels: Channels,
    supply_shipping: Annotated[int, Field(description="공급처 배송비(원). 무료배송으로 팔 때 원가에 넣는다.")] = 0,
    extra_cost: Annotated[int, Field(description="기타 원가(포장비 등, 원)")] = 0,
    discount_pct: Annotated[float, Field(description="할인으로 보이게 할 비율(%). 0이면 할인 표시 없음.")] = 0,
    categories: Categories = None,
    naver_grade: Grade = None,
    naver_inflow: Inflow = None,
    rounding: Rounding = 100,
) -> dict:
    """목표 마진을 지키는 채널별 판매가(할인 전)와 고객 결제가. 할인 표시를 넣으면 채널별 수수료 기준 차이를 반영한다."""
    cost, cost_in = _costs(supply_price, supply_shipping, extra_cost)
    m = calc.check_pct("target_margin_pct", target_margin_pct, 0, 90)
    d = calc.check_pct("discount_pct", discount_pct, 0, 90)
    unit = calc.check_unit(rounding)
    results, basis = _per_channel(channels, categories, naver_grade, naver_inflow,
                                  lambda rc: calc.price_for_margin(rc, cost, m, d, unit))
    inputs = {**cost_in, "target_margin_pct": float(m * 100), "discount_pct": float(d * 100),
              "rounding": unit, "channels": channels, "categories": categories or {},
              "naver_grade": naver_grade or "일반", "naver_inflow": naver_inflow or "네이버"}
    return _envelope("price_for_margin", inputs, results, basis)


@mcp.tool(annotations=READ_ONLY)
def margin_at_price(
    price: Annotated[int, Field(description="지금 고객 결제가(원). 할인 표시가 있으면 할인 뒤 금액.")],
    supply_price: Annotated[int, Field(description="공급가(원)")],
    channels: Channels,
    supply_shipping: Annotated[int, Field(description="공급처 배송비(원)")] = 0,
    extra_cost: Annotated[int, Field(description="기타 원가(원)")] = 0,
    list_price: Annotated[int | None, Field(description="할인 전 판매가(원). 할인 표시가 없으면 비움.")] = None,
    categories: Categories = None,
    naver_grade: Grade = None,
    naver_inflow: Inflow = None,
    rounding: Rounding = 100,
) -> dict:
    """지금 가격의 채널별 수수료·남는 돈·마진율, 적자 경고, 본전 가격, 손익분기 광고비 비율."""
    cost, cost_in = _costs(supply_price, supply_shipping, extra_cost)
    p = calc.check_won("price", price, allow_zero=False)
    lp = p if list_price in (None, 0) else calc.check_won("list_price", list_price, allow_zero=False)
    if lp < p:
        raise FeeError("list_price(할인 전 판매가)는 price(결제가)보다 작을 수 없습니다.")
    unit = calc.check_unit(rounding)
    ratio = Decimal(lp) / Decimal(p)

    def one(rc):
        ev = calc.evaluate(rc, lp, p, cost)
        be = calc.breakeven(rc, p, lp, cost, unit)
        ev["warning"] = "적자" if ev["profit"] < 0 else ("본전" if ev["profit"] == 0 else None)
        ev["breakeven_paid_price"] = calc.min_paid_for_zero_profit(rc, cost, ratio, unit)
        ev["ad_budget"] = {k: be[k] for k in ("max_ad_spend_pct_of_sales", "max_ad_spend_won_per_unit", "breakeven_roas_pct", "message")}
        return ev

    results, basis = _per_channel(channels, categories, naver_grade, naver_inflow, one)
    inputs = {**cost_in, "price": p, "list_price": lp, "rounding": unit, "channels": channels,
              "categories": categories or {}, "naver_grade": naver_grade or "일반", "naver_inflow": naver_inflow or "네이버"}
    return _envelope("margin_at_price", inputs, results, basis)


@mcp.tool(annotations=READ_ONLY)
def discount_impact(
    price: Annotated[int, Field(description="할인 표시 없이 지금 받는 고객 결제가(원)")],
    discount_pct: Annotated[float, Field(description="보이게 할 할인율(%). 예: 20")],
    channels: Channels,
    supply_price: Annotated[int | None, Field(description="공급가(원). 넣으면 마진율도 보여 준다.")] = None,
    supply_shipping: Annotated[int, Field(description="공급처 배송비(원)")] = 0,
    extra_cost: Annotated[int, Field(description="기타 원가(원)")] = 0,
    categories: Categories = None,
    naver_grade: Grade = None,
    naver_inflow: Inflow = None,
    rounding: Rounding = 100,
) -> dict:
    """할인 표시가 채널별 남는 돈에 주는 영향: ① 결제가를 그대로 두고 판매가만 올릴 때 줄어드는 금액 ② 할인 전과 같은 이익을 지키는 결제가·판매가."""
    p0 = calc.check_won("price", price, allow_zero=False)
    d = calc.check_pct("discount_pct", discount_pct, 0.01, 90)
    unit = calc.check_unit(rounding)
    cost, cost_in = (None, {}) if supply_price in (None, 0) else _costs(supply_price, supply_shipping, extra_cost)
    results, basis = _per_channel(channels, categories, naver_grade, naver_inflow,
                                  lambda rc: calc.discount_impact(rc, p0, d, unit, cost))
    inputs = {"price": p0, "discount_pct": float(d * 100), **cost_in, "rounding": unit, "channels": channels,
              "categories": categories or {}, "naver_grade": naver_grade or "일반", "naver_inflow": naver_inflow or "네이버"}
    return _envelope("discount_impact", inputs, results, basis,
                     ["할인 표시 가격(정상가)은 실제 거래 근거가 있어야 합니다. 근거 없는 정상가로 할인율을 만들면 표시광고 문제가 될 수 있습니다."])


@mcp.tool(annotations=READ_ONLY)
def breakeven_ad_rate(
    price: Annotated[int, Field(description="고객 결제가(원)")],
    supply_price: Annotated[int, Field(description="공급가(원)")],
    channels: Channels,
    supply_shipping: Annotated[int, Field(description="공급처 배송비(원)")] = 0,
    extra_cost: Annotated[int, Field(description="기타 원가(원)")] = 0,
    list_price: Annotated[int | None, Field(description="할인 전 판매가(원). 할인 표시가 없으면 비움.")] = None,
    categories: Categories = None,
    naver_grade: Grade = None,
    naver_inflow: Inflow = None,
) -> dict:
    """광고비를 매출의 몇 %까지 써도 본전인지(손익분기 광고비 비율)와 본전 ROAS."""
    cost, cost_in = _costs(supply_price, supply_shipping, extra_cost)
    p = calc.check_won("price", price, allow_zero=False)
    lp = p if list_price in (None, 0) else calc.check_won("list_price", list_price, allow_zero=False)
    if lp < p:
        raise FeeError("list_price(할인 전 판매가)는 price(결제가)보다 작을 수 없습니다.")
    results, basis = _per_channel(channels, categories, naver_grade, naver_inflow,
                                  lambda rc: calc.breakeven(rc, p, lp, cost, 1))
    inputs = {**cost_in, "price": p, "list_price": lp, "channels": channels, "categories": categories or {},
              "naver_grade": naver_grade or "일반", "naver_inflow": naver_inflow or "네이버"}
    return _envelope("breakeven_ad_rate", inputs, results, basis,
                     ["광고비 비율 = 광고비 ÷ 광고로 생긴 매출. 본전 ROAS = 광고 매출 ÷ 광고비 × 100."])


@mcp.custom_route("/health", methods=["GET"])
async def health(_request):  # 배포 환경 상태 확인용(MCP 도구 아님)
    from starlette.responses import JSONResponse

    return JSONResponse({"status": "ok", "table_version": table()["table_version"]})


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
