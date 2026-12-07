"""남는값 계산(결정적). 같은 입력이면 언제나 같은 출력.

- 금액은 정수 원. 수수료 한 줄마다 원 단위 반올림(ROUND_HALF_UP). 채널의 실제 끝자리 처리와 ±1원 다를 수 있다.
- 가격은 rounding 단위(기본 100원)로 올림.
- 마진율 = 남는 돈 ÷ 고객 결제가. 남는 돈 = 고객 결제가 − 수수료 − 원가(공급가+공급처 배송비+기타).
  부가세·소득세·광고비·반품비 반영 전 '기여이익'이다.
- 고객 배송비는 0원(무료배송, 배송비를 원가에 넣음)으로만 계산한다.

공식(할인 표시율 d, 결제가 기준 요율 Fp, 판매가(할인 전) 기준 요율 Fl, 원가 C, 목표 마진 m):
  판매가 S = P ÷ (1 − d)
  남는 돈 = P − Fp·P − Fl·S − C
  목표 마진 결제가 P = C ÷ (1 − m − Fp − Fl ÷ (1 − d))
  할인 없을 때 결제가 P0 와 남는 돈을 같게: P = P0·(1 − Fp − Fl)·(1 − d) ÷ ((1 − Fp)·(1 − d) − Fl)
"""
from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal

from .fees import FeeError, ResolvedChannel

D0 = Decimal(0)
D1 = Decimal(1)
D100 = Decimal(100)
MAX_STEPS = 10000

COMMON_NOTES = [
    "남는 돈 = 고객 결제가 − 채널 수수료 − 원가. 부가세·소득세·광고비·반품비·포장비(따로 넣지 않았다면) 반영 전 기여이익입니다.",
    "고객 배송비 0원(무료배송, 공급처 배송비를 원가에 포함)으로 계산했습니다.",
    "수수료는 줄마다 원 단위 반올림했습니다. 실제 정산과 1원 안팎 차이가 날 수 있습니다.",
    "월 고정 이용료(쿠팡 서비스 이용료, G마켓·옥션 서버 이용료)는 개당 계산에 넣지 않았습니다(근거의 fixed_fees_not_in_unit_calc).",
]


def ceil_to(x: Decimal, unit: int) -> int:
    u = Decimal(unit)
    return int((x / u).to_integral_value(rounding=ROUND_CEILING)) * unit


def won(x: Decimal) -> int:
    return int(x.quantize(D1, rounding=ROUND_HALF_UP))


def pct(x: Decimal, rounding=ROUND_HALF_UP) -> float:
    return float((x * D100).quantize(Decimal("0.01"), rounding=rounding))


def frac(p) -> Decimal:
    """퍼센트 숫자(15, 15.5) → 비율 Decimal."""
    return Decimal(str(p)) / D100


def check_unit(rounding: int) -> int:
    r = int(rounding)
    if r not in (1, 10, 100, 1000):
        raise FeeError("rounding 은 1, 10, 100, 1000 중 하나여야 합니다.")
    return r


def check_pct(name: str, v, lo: float, hi: float) -> Decimal:
    try:
        d = Decimal(str(v))
    except Exception as e:  # noqa: BLE001
        raise FeeError(f"{name} 은(는) 숫자여야 합니다.") from e
    if not (Decimal(str(lo)) <= d < Decimal(str(hi))):
        raise FeeError(f"{name} 은(는) {lo} 이상 {hi} 미만 퍼센트 숫자로 넣어 주세요(예: 15 → 15%).")
    return d / D100


def check_won(name: str, v, allow_zero=True) -> int:
    try:
        d = Decimal(str(v))
    except Exception as e:  # noqa: BLE001
        raise FeeError(f"{name} 은(는) 원 단위 숫자여야 합니다.") from e
    if d != d.to_integral_value() or d < 0 or (d == 0 and not allow_zero):
        raise FeeError(f"{name} 은(는) {'0 이상' if allow_zero else '1 이상'}의 정수(원)여야 합니다.")
    return int(d)


def evaluate(rc: ResolvedChannel, list_price: int, paid: int, cost: int | None) -> dict:
    lines = []
    total = 0
    for ln in rc.lines:
        base_amt = paid if ln.base == "paid" else list_price
        fee = won(Decimal(base_amt) * ln.rate)
        total += fee
        lines.append({"name": ln.name, "base": ln.base, "base_amount": base_amt,
                      "rate_pct": float(ln.rate_pct), "fee_won": fee})
    out = {
        "list_price": list_price,
        "paid_price": paid,
        "seller_discount_won": list_price - paid,
        "discount_pct_shown": pct(Decimal(list_price - paid) / Decimal(list_price), ROUND_DOWN) if list_price else 0.0,
        "fee_lines": lines,
        "total_fee": total,
        "fee_pct_of_paid": pct(Decimal(total) / Decimal(paid)) if paid else None,
        "settlement": paid - total,
    }
    if cost is not None:
        profit = paid - total - cost
        out["cost"] = cost
        out["profit"] = profit
        out["margin_pct"] = pct(Decimal(profit) / Decimal(paid)) if paid else None
    return out


def _list_from_paid(paid: int, d: Decimal, unit: int) -> int:
    if d == 0:
        return paid
    return ceil_to(Decimal(paid) / (D1 - d), unit)


def price_for_margin(rc: ResolvedChannel, cost: int, m: Decimal, d: Decimal, unit: int) -> dict:
    fp, fl = rc.rate_paid, rc.rate_list
    denom = D1 - m - fp - fl / (D1 - d)
    if denom <= 0:
        raise FeeError(f"{rc.name}: 수수료와 할인율을 빼면 목표 마진을 만들 수 없습니다(분모 {denom:.4f} ≤ 0). 목표 마진이나 할인율을 낮추세요.")
    exact = Decimal(cost) / denom
    paid = ceil_to(exact, unit)
    for _ in range(MAX_STEPS):
        lp = _list_from_paid(paid, d, unit)
        ev = evaluate(rc, lp, paid, cost)
        if Decimal(ev["profit"]) >= m * Decimal(paid):
            break
        paid += unit
    else:  # pragma: no cover
        raise FeeError("가격을 찾지 못했습니다.")
    ev["exact_paid_before_rounding"] = float(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    ev["meets_target"] = True
    return ev


def discount_impact(rc: ResolvedChannel, p0: int, d: Decimal, unit: int, cost: int | None) -> dict:
    fp, fl = rc.rate_paid, rc.rate_list
    before = evaluate(rc, p0, p0, cost)
    # 1) 결제가는 그대로 두고 판매가만 올려 할인 표시
    lp_keep = _list_from_paid(p0, d, unit)
    keep = evaluate(rc, lp_keep, p0, cost)
    keep["change_in_take_home_won"] = keep["settlement"] - before["settlement"]
    # 2) 할인 없을 때와 남는 돈을 같게(결제가를 조금 올림)
    den = (D1 - fp) * (D1 - d) - fl
    if den <= 0:
        same = {"error": "이 할인율에서는 같은 이익을 지킬 수 없습니다."}
    else:
        exact = Decimal(p0) * (D1 - fp - fl) * (D1 - d) / den
        paid = p0 if fl == 0 else max(p0, ceil_to(exact, unit))
        for _ in range(MAX_STEPS):
            lp = _list_from_paid(paid, d, unit)
            same = evaluate(rc, lp, paid, cost)
            if same["settlement"] >= before["settlement"]:
                break
            paid += unit
        same["exact_paid_before_rounding"] = float(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        same["customer_price_increase_won"] = paid - p0
        same["customer_price_increase_pct"] = pct(Decimal(paid - p0) / Decimal(p0))
        same["change_in_take_home_won"] = same["settlement"] - before["settlement"]
    loss = -keep["change_in_take_home_won"]
    if loss > 0:
        verdict = (f"{rc.name}: 할인 전 판매가에 수수료를 매겨, 결제가를 그대로 두고 {pct(d):g}% 할인으로 보이게 하면 "
                   f"개당 {loss:,}원이 덜 남습니다. 같은 이익을 지키려면 결제가 {same.get('paid_price', 0):,}원 · 판매가 {same.get('list_price', 0):,}원으로 두세요.")
    else:
        verdict = f"{rc.name}: 고객 결제가에 수수료를 매겨, 할인 표시만으로는 남는 돈이 바뀌지 않습니다(판매가 {lp_keep:,}원, 결제가 {p0:,}원)."
    return {"no_discount": before, "keep_paid_price": keep, "keep_same_profit": same,
            "take_home_loss_if_keep_paid_won": loss, "verdict": verdict}


def breakeven(rc: ResolvedChannel, paid: int, list_price: int, cost: int, unit: int) -> dict:
    ev = evaluate(rc, list_price, paid, cost)
    profit = ev["profit"]
    out = {"paid_price": paid, "list_price": list_price, "profit": profit, "margin_pct": ev["margin_pct"]}
    if profit <= 0:
        out["max_ad_spend_pct_of_sales"] = 0.0
        out["max_ad_spend_won_per_unit"] = 0
        out["breakeven_roas_pct"] = None
        out["message"] = "광고비를 쓰기 전부터 남는 돈이 0원 이하입니다."
    else:
        out["max_ad_spend_pct_of_sales"] = pct(Decimal(profit) / Decimal(paid), ROUND_DOWN)
        out["max_ad_spend_won_per_unit"] = profit
        out["breakeven_roas_pct"] = pct(Decimal(paid) / Decimal(profit), ROUND_UP)
        out["message"] = (f"광고비가 매출의 {out['max_ad_spend_pct_of_sales']:g}%(개당 {profit:,}원)를 넘으면 적자입니다. "
                          f"광고 수익률(ROAS)이 {out['breakeven_roas_pct']:g}% 이상이어야 본전입니다.")
    return out


def min_paid_for_zero_profit(rc: ResolvedChannel, cost: int, list_ratio: Decimal, unit: int) -> int:
    """판매가/결제가 비율(list_ratio ≥ 1)을 유지할 때 남는 돈이 0원 이상이 되는 가장 낮은 결제가."""
    fp, fl = rc.rate_paid, rc.rate_list
    den = D1 - fp - fl * list_ratio
    if den <= 0:
        raise FeeError(f"{rc.name}: 이 할인 구조로는 본전 가격이 없습니다.")
    paid = ceil_to(Decimal(cost) / den, unit)
    for _ in range(MAX_STEPS):
        lp = paid if list_ratio == 1 else ceil_to(Decimal(paid) * list_ratio, unit)
        if evaluate(rc, lp, paid, cost)["profit"] >= 0:
            return paid
        paid += unit
    raise FeeError("본전 가격을 찾지 못했습니다.")  # pragma: no cover
