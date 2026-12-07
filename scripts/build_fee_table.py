"""공식 안내 페이지 스냅샷(sources/2026-11-27/)에서 수수료표 JSON 을 만든다.

실행: python scripts/build_fee_table.py
결과: namneungap/data/fees.json (서버는 이 파일만 읽는다. 실행 중에는 바깥 주소에 접속하지 않는다.)

- 쿠팡 카테고리 요율: 쿠팡 공식 수수료표(HTML 표)를 그대로 파싱.
- G마켓 카테고리 요율: ESM PLUS 'G마켓 판매서비스 이용료 안내' 팝업이 부르는 공개 JSON 을 그대로 사용.
- 옥션 카테고리 요율: ESM PLUS '옥션 판매서비스 이용료 안내' 팝업이 이미지 한 장이라 사람이 읽어 옮김(AUCTION_ROWS).
- 네이버: 고객센터 FAQ 표의 값을 옮김(NAVER_*).
- 11번가: 공개 페이지에서 카테고리 요율을 확인하지 못해 계산 대상에서 뺌(TODO).
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "sources" / "2026-11-27"
OUT = ROOT / "namneungap" / "data" / "fees.json"
CHECKED = "2026-11-27"

URL = {
    "naver_fee_types": "https://help.sell.smartstore.naver.com/faq/content.help?faqId=3558",
    "naver_npay": "https://help.sell.smartstore.naver.com/faq/content.help?faqId=5004",
    "naver_sales_fee": "https://help.sell.smartstore.naver.com/faq/content.help?faqId=15759",
    "naver_extra_fee": "https://help.sell.smartstore.naver.com/faq/content.help?faqId=15777",
    "coupang_guide": "https://marketplace.coupang.com/guide-blog/guide-news6",
    "coupang_table": "https://cloud.mkt.coupang.com/Fee-Table",
    "gmarket_usecost": "https://www.esmplus.com/CommonPopup/GmarketUsecost",
    "gmarket_terms": "https://policy.gmarket.co.kr/terms-policy/seller-use",
    "auction_usecost": "https://www.esmplus.com/CommonPopup/AuctionUsecost",
    "11st_new_seller": "https://plan.11st.co.kr/plan/mobile/exhibitions/2199566/detail",
}


def src(key: str, note: str) -> dict:
    return {"url": URL[key], "checked": CHECKED, "quote": note}


# ---------------------------------------------------------------- 네이버
NAVER_NPAY_GRADES = {  # 2025-10-01 결제건부터, VAT 포함 (faqId=5004 표)
    "영세": "1.947",
    "중소1": "2.563",
    "중소2": "2.728",
    "중소3": "3.003",
    "일반": "3.630",
}
NAVER_SALES_FEE = {  # 스마트스토어, 정산 시 수수료율 VAT 포함 (faqId=15759 표)
    "네이버": "3",          # 스마트스토어 판매수수료 (표기 2.73%, 정산 3%)
    "판매자마케팅": "1",    # 스마트스토어 판매자마케팅 (표기 0.91%, 정산 1%)
}

# ---------------------------------------------------------------- 옥션 (이미지에서 옮김)
# 'auction_ues_cost.jpg' 의 '대분류 / 중분류 / 수수료' 표. 대분류 '전체' 행 + 식품 관련 중분류만 옮김.
AUCTION_ROWS = [
    ("e쿠폰/모바일상품권", "전체", "4"), ("e쿠폰/모바일상품권", "레저/액티비티", "9"),
    ("PC주변기기", "전체", "9"),
    ("가공식품", "전체", "13"), ("가공식품", "수산가공식품", "12"),
    ("가구/DIY", "전체", "13"), ("가방/잡화", "전체", "13"),
    ("건강/의료용품", "전체", "9"), ("건강식품", "전체", "13"), ("게임", "전체", "9"),
    ("계절가전", "전체", "9"), ("골프", "전체", "13"), ("공구/안전/산업용품", "전체", "13"),
    ("구기/라켓", "전체", "13"), ("꽃/이벤트용품", "전체", "13"), ("남성의류", "전체", "13"),
    ("노트북/데스크탑", "전체", "7"), ("도서/교육/음반", "전체", "15"), ("등산/아웃도어", "전체", "13"),
    ("모니터/프린터", "전체", "7"), ("모바일/태블릿", "전체", "9"), ("문구/사무용품", "전체", "13"),
    ("바디/헤어", "전체", "11"), ("반려동물용품", "전체", "13"), ("백화점/제화상품권", "전체", "1"),
    ("브랜드 남성의류", "전체", "13"), ("브랜드 여성의류", "전체", "13"), ("브랜드 잡화", "전체", "13"),
    ("브랜드 쥬얼리/시계", "전체", "13"), ("브랜드 캐주얼의류", "전체", "13"),
    ("생필품", "전체", "11"), ("생활/미용가전", "전체", "9"), ("생활용품", "전체", "13"),
    ("수입명품", "전체", "13"), ("스포츠의류/운동화", "전체", "13"), ("신발", "전체", "13"),
    ("신선식품", "전체", "12"), ("신선식품", "쌀", "7"), ("신선식품", "잡곡/혼합곡", "7"),
    ("악기/취미", "전체", "13"), ("언더웨어", "전체", "13"), ("여성의류", "전체", "13"),
    ("여행/항공권", "전체", "8"), ("영상가전", "전체", "9"), ("유아동신발/잡화", "전체", "13"),
    ("유아동의류", "전체", "13"), ("음향기기", "전체", "9"), ("자동차용품", "전체", "13"),
    ("자전거/보드/기타레저", "전체", "13"), ("장난감/완구", "전체", "13"), ("저장장치", "전체", "9"),
    ("조명/인테리어", "전체", "13"), ("주방용품", "전체", "13"), ("쥬얼리/시계", "전체", "13"),
    ("출산/육아", "전체", "13"), ("침구/커튼", "전체", "13"), ("카메라", "전체", "9"),
    ("캠핑/낚시", "전체", "13"), ("커피/음료", "전체", "13"), ("화장품/향수", "전체", "13"),
    ("휘트니스/수영", "전체", "13"),
]


def parse_coupang_table(path: Path) -> list[dict]:
    t = path.read_text(encoding="utf-8")
    i = t.find('<span style="font-size:15px;">대분류</span>')
    tbl = t[t.rfind("<table", 0, i): t.find("</table>", i)]
    rows = re.findall(r"(?is)<tr>(.*?)</tr>", tbl)
    carry: dict[int, list] = {}
    grid = []
    for r in rows:
        cells = re.findall(r"(?is)<td([^>]*)>(.*?)</td>", r)
        out, col, ci = [], 0, 0
        while col < 4:
            if col in carry and carry[col][0] > 0:
                out.append(carry[col][1])
                carry[col][0] -= 1
                col += 1
                continue
            if ci >= len(cells):
                break
            attrs, body = cells[ci]
            ci += 1
            txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", body))).strip()
            m = re.search(r'rowspan="(\d+)"', attrs)
            rs = int(m.group(1)) if m else 1
            if rs > 1:
                carry[col] = [rs - 1, txt]
            out.append(txt)
            col += 1
        grid.append(out)
    cats = []
    for g in grid[1:]:
        if len(g) == 4:
            l1, l2, l3, rate = g
        elif len(g) == 3:
            l1, l2, rate = g
            l3 = "-"
        else:
            raise ValueError(f"쿠팡 표 행을 읽지 못함: {g}")
        if not re.fullmatch(r"\d+(\.\d+)?%", rate):
            raise ValueError(f"쿠팡 요율 형식 이상: {g}")
        if l2 == "기본 수수료":
            key = l1
        elif l3 == "-":
            key = f"{l1}>{l2}"
        else:
            key = f"{l1}>{l2}>{l3}"
        cats.append({"key": key, "rate_pct": rate.rstrip("%")})
    return cats


def dedupe(cats: list[dict], channel: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for c in cats:
        k, r = c["key"], c["rate_pct"]
        if k in out and out[k] != r:
            raise ValueError(f"{channel}: 같은 카테고리에 다른 요율 {k} {out[k]} / {r}")
        out[k] = r
    return out


def build() -> dict:
    # 쿠팡
    cp = dedupe(parse_coupang_table(SRC / "coupang_fee_table.html"), "coupang")
    l1s = {k.split(">")[0] for k in cp}
    missing = sorted(l for l in l1s if l not in cp)
    if missing:
        raise ValueError(f"쿠팡 대분류 기본 수수료 없음: {missing}")

    # G마켓
    gm_raw = json.loads((SRC / "gmarket_category_basis.json").read_text(encoding="utf-8"))
    gm_list = []
    for c in gm_raw:
        for m in c["MCategoryFee"]:
            key = c["GdlcNM"] if m["GdmcNM"] == "전체" else f'{c["GdlcNM"]}>{m["GdmcNM"]}'
            gm_list.append({"key": key, "rate_pct": format(m["Rate"], "g")})
    gm = dedupe(gm_list, "gmarket")

    # 옥션
    au = dedupe(
        [{"key": l1 if l2 == "전체" else f"{l1}>{l2}", "rate_pct": r} for l1, l2, r in AUCTION_ROWS],
        "auction",
    )

    esm_rule_quote = "[판매가+주문옵션금액 or 추가구성금액] X 카테고리별 서비스이용료 + 선결제 배송비 X 3.3% (무료배송 or 착불은 해당사항 없음)"
    gm_terms_quote = (
        "제14조 1항: 서비스 이용료는 판매서비스이용료(표준마진율), 서버이용료 및 각종 부가서비스이용료(판매회원 부담 할인쿠폰 등)…를 각각 산정하여 합산. "
        "3항: 특정물품의 판매가격이 할인된 경우(단, 판매회원이 회사와 사전 협의 없이 판매가격을 할인한 경우를 제외함) 할인 전 물품가액을 기준으로 한 서비스이용료 금액에서 그 할인액을 차감 (약관 2026.10.26 적용)"
    )

    return {
        "table_version": CHECKED,
        "currency": "KRW",
        "about": "채널별 판매수수료표. 값마다 공식 안내 페이지 주소와 확인일을 붙임. 로그인해야 보이는 값과 확인 못 한 값은 넣지 않음(todo).",
        "channels": {
            "smartstore": {
                "name": "네이버 스마트스토어",
                "status": "ok",
                "category_dependent": False,
                "discount_rule": {
                    "fee_base": "paid",
                    "summary": "판매자 즉시할인 뒤 고객 결제가에 수수료를 매긴다. 할인 표시는 수수료 기준을 바꾸지 않는다.",
                    "source": src("naver_fee_types", "상품금액의 수수료는 결제가 기준으로 적용됩니다. 예) 판매가 10,000원 / 즉시할인 1,000원인 경우 … 수수료는 9,000원에서 부과됩니다."),
                },
                "fee_lines": [
                    {
                        "id": "npay",
                        "name": "Npay 수수료",
                        "base": "paid",
                        "vat": "포함",
                        "option": "naver_grade",
                        "rates_pct": NAVER_NPAY_GRADES,
                        "default_option": "일반",
                        "source": src("naver_npay", "Npay 수수료(VAT 포함), 2025년 10월 1일 00시 결제건부터: 영세 1.947% · 중소1 2.563% · 중소2 2.728% · 중소3 3.003% · 일반 3.630%. 결제금액(상품주문번호) 기준. 최초 매출 신고 내역이 없는 신규 창업 사업자는 '일반' 등급 적용 뒤 소급 환급."),
                    },
                    {
                        "id": "sales_fee",
                        "name": "판매수수료",
                        "base": "paid",
                        "vat": "포함",
                        "option": "naver_inflow",
                        "rates_pct": NAVER_SALES_FEE,
                        "default_option": "네이버",
                        "source": src("naver_sales_fee", "정산 시 수수료율(vat포함): 스마트스토어 판매수수료 3%(표기 2.73%), 스마트스토어 판매자마케팅 1%(표기 0.91%). 판매자가 직접 광고·홍보로 유입한 고객이 구매하면 판매자 마케팅 수수료 적용. '판매자 마케팅 수수료'와 '판매수수료'는 중복 과금되지 않음(faqId=15777)."),
                    },
                ],
                "fixed_fees": [],
                "notes": [
                    "Npay 수수료는 고객이 낸 배송비(초기배송비)에도 붙고 판매수수료는 붙지 않는다(faqId=3558 표). 이 도구는 고객 배송비 0원(무료배송)만 계산한다.",
                    "쇼핑라이브·원쁠딜 등 버티컬 수수료, 솔루션 사용료(렌탈 등)는 추가 과금될 수 있으나 계산에 넣지 않았다(faqId=15759).",
                ],
                "todo": [],
            },
            "coupang": {
                "name": "쿠팡 마켓플레이스(판매자배송)",
                "status": "ok",
                "category_dependent": True,
                "discount_rule": {
                    "fee_base": "paid",
                    "summary": "고객이 구매하는 최종 가격(할인·즉시할인쿠폰 적용 뒤)에 수수료를 매긴다. 정상가는 비교 표시용.",
                    "source": src("coupang_guide", "고객이 구매하는 최종 가격이 수수료의 기준이 됩니다. … 정가 10,000원, 쿠팡 판매가 9,000원에 즉시할인쿠폰 20%가 적용되어 고객 구매가가 7,200원이면, 판매 수수료는 7,200원을 기준으로 부과됩니다. (2025.08.04 게시)"),
                },
                "fee_lines": [
                    {
                        "id": "sales_fee",
                        "name": "판매수수료(카테고리)",
                        "base": "paid",
                        "vat": "미확인",
                        "option": "category",
                        "source": src("coupang_table", "쿠팡 마켓플레이스 카테고리별 판매 수수료(표 머리 '2019년 11월 25일 기준'), 쿠팡 공식 가이드(2025.08.04)의 '카테고리별 판매 수수료 확인하기' 연결 문서. 가이드 본문: 카테고리에 따라 4~10.9%."),
                    }
                ],
                "categories": cp,
                "fixed_fees": [
                    {
                        "name": "서비스 이용료",
                        "amount_won": 55000,
                        "condition": "배송비를 제외한 월 매출 1백만 원 이상인 달, 월 1회(VAT 포함)",
                        "source": src("coupang_guide", "배송비를 제외한 월 매출이 1백만 원 이상인 경우 월 1회 55,000원 (VAT 포함)의 서비스 이용료가 부과"),
                    }
                ],
                "notes": [
                    "가격 비교 사이트 유입, 신용카드·휴대폰 결제에 추가 수수료를 부과하지 않는다고 안내(가이드).",
                    "월 고정 서비스 이용료는 개당 계산에 넣지 않고 따로 알린다.",
                ],
                "todo": [
                    "카테고리 요율이 VAT 포함인지 별도인지 공식 공개 페이지에서 확인하지 못함(표에 표기 없음). 계산은 표의 숫자 그대로 쓴다. VAT 별도라면 실제 수수료는 1.1배.",
                    "공개 수수료표 머리가 '2019년 11월 25일 기준'. 2026년 현재 요율과 다른지 윙(로그인) 화면 대조 필요.",
                    "고객 선결제 배송비에 붙는 수수료는 공식 공개 페이지에서 확인하지 못함.",
                ],
            },
            "gmarket": {
                "name": "G마켓(ESM PLUS)",
                "status": "ok",
                "category_dependent": True,
                "discount_rule": {
                    "fee_base": "list",
                    "summary": "판매가(판매자 할인 전)+주문옵션금액에 카테고리 서비스이용료를 매긴다. 판매자가 부담하는 할인은 별도로 정산에서 빠진다. 판매가를 올리고 할인을 걸면 결제가가 같아도 수수료가 늘어난다.",
                    "source": src("gmarket_usecost", esm_rule_quote),
                    "extra_sources": [src("gmarket_terms", gm_terms_quote)],
                },
                "fee_lines": [
                    {
                        "id": "service_fee",
                        "name": "판매서비스이용료(카테고리)",
                        "base": "list",
                        "vat": "미확인",
                        "option": "category",
                        "source": src("gmarket_usecost", "G마켓 판매서비스 이용료 안내 > 오픈마켓 및 특가마켓 판매 서비스 안내표(팝업이 부르는 공개 데이터 /CommonPopUp/GetCategoryBasis)"),
                    }
                ],
                "categories": gm,
                "fixed_fees": [
                    {
                        "name": "서버 이용료",
                        "amount_won": 55000,
                        "condition": "판매자 ID 기준 전월 상품판매대금 500만원 이상 시 월 1회",
                        "source": src("gmarket_usecost", "판매자 ID기준 전월 상품판매대금 500만원 이상 시 월 55,000원 부과"),
                    }
                ],
                "notes": [
                    "G마켓·옥션이 부담하는 할인(아이템할인·지원할인 등)은 수수료에서 빠지거나 별도 규칙(지원할인 동의 시 할인액의 20%)이 있어 계산에 넣지 않았다. 이 도구는 판매자가 부담하는 할인만 다룬다.",
                ],
                "todo": [
                    "서비스이용료율이 VAT 포함인지 공식 공개 페이지에서 확인하지 못함.",
                ],
            },
            "auction": {
                "name": "옥션(ESM PLUS)",
                "status": "ok",
                "category_dependent": True,
                "discount_rule": {
                    "fee_base": "list",
                    "summary": "G마켓과 같은 식: 판매가(판매자 할인 전)+주문옵션금액에 카테고리 서비스이용료.",
                    "source": src("auction_usecost", esm_rule_quote + " (안내가 이미지 한 장: auction_ues_cost.jpg)"),
                },
                "fee_lines": [
                    {
                        "id": "service_fee",
                        "name": "판매서비스이용료(카테고리)",
                        "base": "list",
                        "vat": "미확인",
                        "option": "category",
                        "source": src("auction_usecost", "옥션 서비스 이용료 안내 표(이미지). 대분류 '전체' 행과 식품 관련 중분류만 사람이 읽어 옮김."),
                    }
                ],
                "categories": au,
                "fixed_fees": [
                    {
                        "name": "서버 이용료",
                        "amount_won": 55000,
                        "condition": "판매자 ID 기준 전월 상품판매대금 500만원 이상 시 월 1회",
                        "source": src("auction_usecost", "옥션 서버 이용료: 판매자 ID기준 전월 상품판매대금 500만원 이상 시 월 55,000원 부과"),
                    }
                ],
                "notes": ["옥션 표는 이미지라 중분류 대부분을 옮기지 않았다. 없는 중분류는 대분류 요율로 계산하지 말고 대분류를 직접 고르게 한다."],
                "todo": [
                    "중분류 요율 대부분 미입력(이미지 표).",
                    "서비스이용료율이 VAT 포함인지 공식 공개 페이지에서 확인하지 못함.",
                ],
            },
            "11st": {
                "name": "11번가",
                "status": "todo",
                "category_dependent": True,
                "discount_rule": None,
                "fee_lines": [],
                "categories": {},
                "fixed_fees": [],
                "notes": [
                    "공식 공개 페이지에서 확인된 것은 신규셀러 혜택(최초 입점 국내 사업자, 기본 수수료 6% 이상 카테고리, 동의 뒤 1년, 결제수수료 포함 고정 6%)뿐이다.",
                ],
                "reference": src("11st_new_seller", "셀러별 고정 수수료 6% 혜택은 동의 완료 시점부터 적용되며, 결제수수료 포함입니다. 대상 카테고리: 기본 수수료 6% 이상 카테고리"),
                "todo": [
                    "카테고리별 기본 서비스이용료: 셀러오피스(로그인)에서만 보여 공개 페이지로 확인 못 함.",
                    "판매자 즉시할인 전/후 어느 금액에 수수료를 매기는지 공식 공개 문서로 확인 못 함.",
                ],
            },
        },
    }


def main() -> None:
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    ch = data["channels"]
    print(OUT, {k: len(v.get("categories", {}) or {}) for k, v in ch.items()})


if __name__ == "__main__":
    main()
