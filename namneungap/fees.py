"""수수료표(data/fees.json) 읽기와 채널·카테고리 해석.

서버는 이 파일만 읽는다(실행 중 바깥 주소 접속 없음). 표는 scripts/build_fee_table.py 로 만든다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "fees.json"

CHANNEL_ALIASES = {
    "smartstore": "smartstore", "스마트스토어": "smartstore", "네이버": "smartstore", "naver": "smartstore",
    "네이버 스마트스토어": "smartstore",
    "coupang": "coupang", "쿠팡": "coupang",
    "gmarket": "gmarket", "g마켓": "gmarket", "지마켓": "gmarket",
    "auction": "auction", "옥션": "auction",
    "11st": "11st", "11번가": "11st", "십일번가": "11st",
}
# 하위 카테고리가 표에 없을 때 상위(대분류 기본) 요율을 써도 되는 채널.
# 쿠팡 '기본 수수료', G마켓 '전체' 행이 그 대분류의 기본값이라 표 의미상 맞다.
# 옥션은 이미지 표에서 중분류 대부분을 옮기지 않아 상위로 내려가지 않는다.
PARENT_FALLBACK = {"coupang", "gmarket"}


class FeeError(ValueError):
    """사용자가 고칠 수 있는 입력 문제(채널·카테고리·옵션)."""


@lru_cache(maxsize=1)
def table() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def channel_id(name: str) -> str:
    key = str(name).strip().lower()
    if key in CHANNEL_ALIASES:
        return CHANNEL_ALIASES[key]
    raise FeeError(f"모르는 채널 '{name}'. 쓸 수 있는 채널: smartstore(스마트스토어), coupang(쿠팡), gmarket(G마켓), auction(옥션). 11st(11번가)는 수수료표 미확정.")


def _norm(s: str) -> str:
    return "".join(str(s).split()).replace("＞", ">").lower()


@dataclass
class FeeLine:
    id: str
    name: str
    base: str  # "paid"(고객 결제가) | "list"(판매자 할인 전 판매가)
    rate_pct: Decimal
    option: str | None
    option_value: str | None
    vat: str
    source: dict

    @property
    def rate(self) -> Decimal:
        return self.rate_pct / Decimal(100)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "base": self.base,
            "base_label": "고객 결제가(판매자 할인 뒤)" if self.base == "paid" else "판매가(판매자 할인 전)",
            "rate_pct": float(self.rate_pct),
            "option": self.option,
            "option_value": self.option_value,
            "vat": self.vat,
            "source": self.source,
        }


@dataclass
class ResolvedChannel:
    channel: str
    name: str
    lines: list[FeeLine]
    category_input: str | None
    category_key: str | None
    category_note: str | None
    discount_rule: dict
    fixed_fees: list = field(default_factory=list)
    todo: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def rate_paid(self) -> Decimal:
        return sum((l.rate for l in self.lines if l.base == "paid"), Decimal(0))

    @property
    def rate_list(self) -> Decimal:
        return sum((l.rate for l in self.lines if l.base == "list"), Decimal(0))

    def basis(self) -> dict:
        return {
            "channel": self.channel,
            "name": self.name,
            "category": self.category_key,
            "category_note": self.category_note,
            "fee_lines": [l.as_dict() for l in self.lines],
            "discount_rule": self.discount_rule,
            "fixed_fees_not_in_unit_calc": self.fixed_fees,
            "unconfirmed": self.todo,
            "table_version": table()["table_version"],
        }


def find_category(ch: str, category: str | None) -> tuple[str, str, str | None]:
    """(찾은 키, 요율, 설명). 못 찾으면 FeeError."""
    cats: dict = table()["channels"][ch].get("categories") or {}
    name = table()["channels"][ch]["name"]
    if not category or not str(category).strip():
        tops = sorted({k.split(">")[0] for k in cats})
        raise FeeError(f"{name}: 카테고리마다 수수료가 다릅니다. category 를 알려 주세요. 대분류 예: {', '.join(tops)}")
    want = _norm(category)
    by_norm = {_norm(k): k for k in cats}
    if want in by_norm:
        k = by_norm[want]
        return k, cats[k], None
    if ch in PARENT_FALLBACK and ">" in want:
        parts = want.split(">")
        for i in range(len(parts) - 1, 0, -1):
            cand = ">".join(parts[:i])
            if cand in by_norm:
                k = by_norm[cand]
                return k, cats[k], f"'{category}' 는 표에 따로 없어 '{k}' 기본 요율을 썼습니다."
    leaf = want.split(">")[-1]
    hits = sorted(k for k in cats if leaf and leaf in _norm(k))[:15]
    hint = f" 비슷한 카테고리: {', '.join(hits)}" if hits else ""
    raise FeeError(f"{name} 수수료표에 '{category}' 카테고리가 없습니다.{hint} (get_fee_rule 로 전체 목록을 볼 수 있습니다)")


def resolve(channel: str, category: str | None = None, naver_grade: str | None = None,
            naver_inflow: str | None = None) -> ResolvedChannel:
    ch = channel_id(channel)
    info = table()["channels"][ch]
    if info["status"] != "ok":
        raise FeeError(f"{info['name']}: 수수료표 미확정이라 계산하지 않습니다: " + " / ".join(info.get("todo", [])))
    cat_key = cat_rate = cat_note = None
    if info.get("category_dependent"):
        cat_key, cat_rate, cat_note = find_category(ch, category)
    lines = []
    for ln in info["fee_lines"]:
        opt = ln.get("option")
        if opt == "category":
            rate, val = cat_rate, cat_key
        elif opt in ("naver_grade", "naver_inflow"):
            given = naver_grade if opt == "naver_grade" else naver_inflow
            val = (given or ln["default_option"]).strip()
            if val not in ln["rates_pct"]:
                label = "Npay 등급(naver_grade)" if opt == "naver_grade" else "유입 구분(naver_inflow)"
                raise FeeError(f"{label} '{val}' 은(는) 없습니다. 고를 수 있는 값: {', '.join(ln['rates_pct'])}")
            rate = ln["rates_pct"][val]
        else:
            rate, val = ln["rate_pct"], None
        lines.append(FeeLine(ln["id"], ln["name"], ln["base"], Decimal(str(rate)), opt, val, ln.get("vat", ""), ln["source"]))
    return ResolvedChannel(
        channel=ch, name=info["name"], lines=lines, category_input=category, category_key=cat_key,
        category_note=cat_note, discount_rule=info["discount_rule"], fixed_fees=info.get("fixed_fees", []),
        todo=info.get("todo", []), notes=info.get("notes", []),
    )
