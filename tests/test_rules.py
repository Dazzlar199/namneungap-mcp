"""수수료표·입력 검증·경계 사례."""
import json
from decimal import Decimal

import pytest

from namneungap import calc, server
from namneungap.fees import DATA, FeeError, resolve, table


def test_every_value_has_source_and_date():
    t = table()
    assert t["table_version"] == "2026-11-27"
    for cid, ch in t["channels"].items():
        if ch["status"] != "ok":
            assert ch["todo"], cid
            continue
        assert ch["discount_rule"]["source"]["url"].startswith("https://")
        for ln in ch["fee_lines"]:
            assert ln["source"]["url"].startswith("https://"), (cid, ln["id"])
            assert ln["source"]["checked"] == "2026-11-27"
        for f in ch.get("fixed_fees", []):
            assert f["source"]["url"].startswith("https://")


def test_known_official_values():
    t = table()["channels"]
    npay = t["smartstore"]["fee_lines"][0]["rates_pct"]
    assert npay == {"영세": "1.947", "중소1": "2.563", "중소2": "2.728", "중소3": "3.003", "일반": "3.630"}
    assert t["smartstore"]["fee_lines"][1]["rates_pct"] == {"네이버": "3", "판매자마케팅": "1"}
    assert t["coupang"]["categories"]["식품"] == "10.6"
    assert t["coupang"]["categories"]["식품>면/라면"] == "10.9"
    assert t["coupang"]["categories"]["패션>쥬얼리>순금/골드바/돌반지"] == "4"
    assert t["gmarket"]["categories"]["가공식품"] == "13"
    assert t["gmarket"]["categories"]["신선식품>쌀"] == "7"
    assert t["auction"]["categories"]["가공식품>수산가공식품"] == "12"
    assert t["coupang"]["discount_rule"]["fee_base"] == "paid"
    assert t["smartstore"]["discount_rule"]["fee_base"] == "paid"
    assert t["gmarket"]["discount_rule"]["fee_base"] == "list"
    assert t["auction"]["discount_rule"]["fee_base"] == "list"


@pytest.mark.skipif(not (DATA.parents[2] / "sources").is_dir(),
                    reason="공식 페이지 스냅샷(sources/)은 공개 저장소에 넣지 않는다. 스냅샷이 있는 작업본에서만 돈다.")
def test_fee_table_is_rebuilt_identically(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("build", DATA.parents[2] / "scripts" / "build_fee_table.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rebuilt = json.dumps(mod.build(), ensure_ascii=False, indent=1) + "\n"
    assert rebuilt == DATA.read_text(encoding="utf-8")


def test_11st_is_not_calculated():
    r = server.price_for_margin(supply_price=10000, target_margin_pct=10, channels=["11번가", "쿠팡"],
                                categories={"쿠팡": "식품"})
    errs = [x for x in r["results"] if "error" in x]
    assert len(errs) == 1 and "미확정" in errs[0]["error"]
    assert r["results"][1]["channel"] == "coupang"


def test_missing_category_asks_for_it():
    r = server.price_for_margin(supply_price=10000, target_margin_pct=10, channels=["coupang"])
    assert "category" in r["results"][0]["error"]


def test_unknown_category_suggests():
    with pytest.raises(FeeError) as e:
        resolve("gmarket", "라면")
    assert "없습니다" in str(e.value) and "get_fee_rule" in str(e.value)


def test_parent_fallback_for_coupang_and_not_for_auction():
    rc = resolve("coupang", "식품>과자")
    assert rc.category_key == "식품" and rc.category_note
    with pytest.raises(FeeError):
        resolve("auction", "가공식품>과자")


def test_naver_options():
    rc = resolve("smartstore", naver_grade="영세", naver_inflow="판매자마케팅")
    assert rc.rate_paid == Decimal("0.02947")
    with pytest.raises(FeeError):
        resolve("smartstore", naver_grade="대형")


def test_discount_on_paid_base_channel_never_changes_profit():
    for ch, cat in (("smartstore", None), ("coupang", "뷰티")):
        rc = resolve(ch, cat)
        for d in ("0.1", "0.25", "0.4"):
            r = calc.discount_impact(rc, 33300, Decimal(d), 100, 20000)
            assert r["take_home_loss_if_keep_paid_won"] == 0


def test_list_base_loss_matches_formula():
    # 줄어드는 금액 ≈ F × P0 × d ÷ (1 − d) (docs 공식 ③). 판매가 100원 올림·원 반올림 차이만 허용.
    rc = resolve("gmarket", "가공식품")
    p0, d = 30000, Decimal("0.25")
    r = calc.discount_impact(rc, p0, d, 1, None)
    expected = Decimal("0.13") * p0 * d / (1 - d)
    assert abs(r["take_home_loss_if_keep_paid_won"] - expected) <= 1


def test_price_for_margin_meets_target_on_many_inputs():
    for ch, cat in (("smartstore", None), ("coupang", "식품"), ("gmarket", "가공식품"), ("auction", "생활용품")):
        rc = resolve(ch, cat)
        for cost in (1000, 4999, 15000, 87650):
            for m in ("0.05", "0.15", "0.3"):
                for d in ("0", "0.1", "0.2"):
                    ev = calc.price_for_margin(rc, cost, Decimal(m), Decimal(d), 100)
                    assert ev["profit"] >= Decimal(m) * ev["paid_price"]
                    assert ev["paid_price"] % 100 == 0 and ev["list_price"] % 100 == 0
                    # 한 단계 낮은 결제가는 목표 미달이어야 한다(가장 낮은 가격)
                    lower = ev["paid_price"] - 100
                    lp = lower if d == "0" else calc.ceil_to(Decimal(lower) / (1 - Decimal(d)), 100)
                    ev2 = calc.evaluate(rc, lp, lower, cost)
                    assert ev2["profit"] < Decimal(m) * lower


def test_impossible_margin():
    r = server.price_for_margin(supply_price=10000, target_margin_pct=80, discount_pct=50, channels=["gmarket"],
                                categories={"gmarket": "가공식품"})
    assert "만들 수 없습니다" in r["results"][0]["error"]


@pytest.mark.parametrize("kwargs", [
    {"supply_price": 0, "target_margin_pct": 10},
    {"supply_price": 1000.5, "target_margin_pct": 10},
    {"supply_price": 1000, "target_margin_pct": 95},
    {"supply_price": 1000, "target_margin_pct": 10, "rounding": 50},
])
def test_bad_inputs_raise(kwargs):
    with pytest.raises(FeeError):
        server.price_for_margin(channels=["smartstore"], **kwargs)


def test_list_channels_and_rule_lookup():
    lc = server.list_channels()
    ids = [c["channel"] for c in lc["channels"]]
    assert ids == ["smartstore", "coupang", "gmarket", "auction", "11st"]
    cats = server.get_fee_rule("쿠팡", query="식품")
    assert {"category": "식품", "rate_pct": 10.6} in cats["categories"]
    rule = server.get_fee_rule("gmarket", "가공식품")
    assert rule["total_rate_on_list_pct"] == 13.0 and rule["total_rate_on_paid_pct"] == 0.0
