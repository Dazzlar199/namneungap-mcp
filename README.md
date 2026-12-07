# 남는값 — 오픈마켓 판매가·마진 계산 MCP 서버

원가와 목표 마진만 넣으면 채널별(스마트스토어·쿠팡·G마켓·옥션) 수수료와 **할인 표시 방식에 따른 수수료 기준 차이**를 반영해 "얼마에 올려야 얼마가 남는지"를 계산한다. 결과마다 쓴 수수료 항목과 공식 안내 페이지 주소·확인일을 붙인다.

- 2026 비 마이 에이전트 공모전 출품용(팀 수달빌더). 수수료표 판: **2026-11-27**.
- Streamable HTTP MCP 서버, 인증 없음, 외부 API·키 없음. 계산은 결정적(같은 입력 → 같은 출력, 시각·난수 없음).
- 세무 판단이 아니다. 남는 돈은 부가세·소득세·광고비 반영 전 기여이익.

## 왜 필요한가

채널마다 수수료를 매기는 **기준 금액**이 다르다.

| 채널 | 수수료 기준 | 판매가를 올리고 할인을 걸어 결제가를 그대로 두면 |
|---|---|---|
| 스마트스토어 | 판매자 즉시할인 뒤 결제가 | 남는 돈 그대로 |
| 쿠팡 | 고객 최종 구매가 | 남는 돈 그대로 |
| G마켓·옥션 | 판매가(판매자 할인 전)+옵션금액 | **수수료가 늘어 남는 돈이 준다** |

예(시나리오 S3): 19,900원짜리 가공식품을 판매가 24,900원·20% 할인으로 보이게 하면 G마켓에서 개당 650원이 덜 남는다. 같은 이익을 지키려면 결제가 20,700원·판매가 25,900원.

## 실행

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m namneungap.server            # http://0.0.0.0:8000/mcp  (HOST·PORT·MCP_PATH 환경변수)
curl http://127.0.0.1:8000/health                # {"status":"ok","table_version":"2026-11-27"}
```

도커(Be My Agent 빌더는 이 Dockerfile 로 Git 소스 빌드한다. 포트 8000):

```bash
docker build -t namneungap .
docker run --rm -p 8000:8000 namneungap
```

MCP 클라이언트 연결: 주소 `http://<host>:8000/mcp`, 전송 Streamable HTTP, 인증 없음. 서버는 stateless + JSON 응답 모드.

## 테스트

```bash
.venv/bin/python -m pytest -q                                  # 33개: 시나리오 5개 기대값·재실행 동일·출처, 규칙·경계, 실제 HTTP 호출
.venv/bin/python scripts/smoke_http.py http://127.0.0.1:8000/mcp   # 떠 있는 서버에 JSON-RPC 를 직접 보내 시나리오 5개 × 2회
npx -y @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http --method tools/list
```

시나리오와 기대값은 `scenarios/scenarios.json` 한 곳에 있고 pytest·스모크 스크립트가 같이 쓴다.

| ID | 질문 | 도구 | 기대값(요약) |
|---|---|---|---|
| S1 | 공급가 12,000+배송비 3,000, 마진 15% 판매가 | price_for_margin | 스마트스토어 19,200 / 쿠팡(식품) 20,200 / G마켓(가공식품) 20,900 |
| S2 | 같은 조건 + 20% 할인 표시 | price_for_margin | 판매가·결제가: 24,000·19,200 / 25,300·20,200 / 27,400·21,900 |
| S3 | 19,900원, 결제가 그대로 20% 할인 표시 | discount_impact | 덜 남는 돈 0 / 0 / 650원, G마켓 같은 이익 20,700·25,900 |
| S4 | 16,900원에 파는 중 | margin_at_price | 남는 돈 780 / 109 / −297(적자), 본전 결제가 16,100 / 16,800 / 17,300 |
| S5 | 19,900원 광고비 상한 | breakeven_ad_rate | 매출의 17.99% / 14.02% / 11.62% |

스마트스토어는 Npay '일반' 등급 3.63% + 판매수수료(네이버 유입) 3% 기준.

## 도구

| 도구 | 입력(주요) | 출력(주요) |
|---|---|---|
| `list_channels` | 없음 | 채널, 계산 가능 여부, 수수료 기준(결제가/할인 전 판매가), 확인 못 한 점 |
| `get_fee_rule` | `channel`, `category?`, `query?`, `naver_grade?`, `naver_inflow?` | 수수료 줄(요율·기준·VAT·출처 URL·확인일). category 를 비우면 카테고리 목록 |
| `price_for_margin` | `supply_price`, `target_margin_pct`, `channels`, `supply_shipping`, `extra_cost`, `discount_pct`, `categories`, `rounding` | 채널별 판매가(할인 전)·결제가·수수료·남는 돈·마진율 |
| `margin_at_price` | `price`, `supply_price`, `channels`, `list_price?`, … | 채널별 남는 돈·마진율, 적자 경고, 본전 결제가, 광고비 상한 |
| `discount_impact` | `price`(할인 없을 때 결제가), `discount_pct`, `channels`, `supply_price?`, … | ① 결제가 고정 시 줄어드는 금액 ② 같은 이익을 지키는 결제가·판매가, 한 줄 판정 |
| `breakeven_ad_rate` | `price`, `supply_price`, `channels`, `list_price?`, … | 광고비 상한(매출 대비 %·개당 원), 본전 ROAS |

공통: 금액은 정수 원, 비율은 퍼센트 숫자(15 → 15%). `categories` 는 `{"coupang": "식품", "gmarket": "가공식품"}` 처럼 채널별로, 하위는 `>` 로 잇는다(`식품>면/라면`). 쿠팡·G마켓은 표에 없는 하위 카테고리면 대분류 기본 요율을 쓰고 `category_note` 로 알린다. 채널 하나가 틀려도(카테고리 없음, 11번가 등) 그 채널만 `error` 로 돌려주고 나머지는 계산한다.

모든 계산 결과는 `{tool, table_version, inputs, results[], basis[], notes[]}` 모양이다. `basis` 에 채널별 수수료 줄·출처·할인 규칙·월 고정 이용료·확인 못 한 점이 들어간다.

출력 예(`discount_impact`, G마켓 가공식품, 19,900원, 20%) 일부:

```json
{
 "channel": "gmarket", "category": "가공식품",
 "take_home_loss_if_keep_paid_won": 650,
 "keep_paid_price":  {"list_price": 24900, "paid_price": 19900, "total_fee": 3237, "settlement": 16663, "change_in_take_home_won": -650},
 "keep_same_profit": {"list_price": 25900, "paid_price": 20700, "total_fee": 3367, "settlement": 17333, "customer_price_increase_won": 800},
 "verdict": "G마켓(ESM PLUS): 할인 전 판매가에 수수료를 매겨, 결제가를 그대로 두고 20% 할인으로 보이게 하면 개당 650원이 덜 남습니다. 같은 이익을 지키려면 결제가 20,700원 · 판매가 25,900원으로 두세요."
}
```

## 계산 규칙

- 원가 C = 공급가 + 공급처 배송비 + 기타 원가. 고객 배송비는 0원(무료배송)으로만 계산.
- 남는 돈 = 결제가 P − 수수료 − C, 마진율 = 남는 돈 ÷ P.
- 수수료 = 결제가 기준 요율 Fp × P + 할인 전 판매가 기준 요율 Fl × S, 줄마다 원 단위 반올림.
- 목표 마진: P = C ÷ (1 − m − Fp − Fl ÷ (1 − d)), S = P ÷ (1 − d). P 는 rounding 단위로 올리고, 반올림 뒤 목표에 못 미치면 한 단위씩 올린다(결과는 목표를 지키는 가장 낮은 가격).
- 같은 이익 유지: P = P0 · (1 − Fp − Fl) · (1 − d) ÷ ((1 − Fp) · (1 − d) − Fl).
- 할인 표시 판매가는 결제가 ÷ (1 − d) 를 rounding 단위로 올림. 그래서 실제 할인율(`discount_pct_shown`)은 d 와 같거나 조금 크다.

## 수수료 출처 (확인일 2026-11-27)

| 채널 | 값 | 공식 출처 |
|---|---|---|
| 스마트스토어 | 수수료 기준: 결제가(즉시할인 뒤) | https://help.sell.smartstore.naver.com/faq/content.help?faqId=3558 |
| 스마트스토어 | Npay 수수료(VAT 포함, 2025-10-01 결제부터): 영세 1.947 · 중소1 2.563 · 중소2 2.728 · 중소3 3.003 · 일반 3.630% | https://help.sell.smartstore.naver.com/faq/content.help?faqId=5004 |
| 스마트스토어 | 판매수수료(정산 VAT 포함): 3%, 판매자마케팅 1% | https://help.sell.smartstore.naver.com/faq/content.help?faqId=15759 , faqId=15777 |
| 쿠팡 | 수수료 기준: 고객 최종 구매가, 월 매출 100만 원 이상 시 서비스 이용료 55,000원 | https://marketplace.coupang.com/guide-blog/guide-news6 |
| 쿠팡 | 카테고리별 판매수수료 125행(4~10.9%) | https://cloud.mkt.coupang.com/Fee-Table |
| G마켓 | 서비스이용료 = [판매가+주문옵션금액] × 카테고리 요율, 서버 이용료 | https://www.esmplus.com/CommonPopup/GmarketUsecost |
| G마켓 | 카테고리 요율 181행(팝업이 부르는 공개 데이터) | https://www.esmplus.com/CommonPopUp/GetCategoryBasis |
| G마켓 | 판매회원 약관 제14·27조(판매회원 부담 할인쿠폰은 부가서비스이용료, 2026-10-26 적용) | https://policy.gmarket.co.kr/terms-policy/seller-use |
| 옥션 | 같은 식, 카테고리 요율 61행(이미지 표에서 옮김) | https://www.esmplus.com/CommonPopup/AuctionUsecost |
| 11번가 | 신규셀러 고정 6%(결제수수료 포함)만 확인, 계산 대상 아님 | https://plan.11st.co.kr/plan/mobile/exhibitions/2199566/detail |

수수료표 JSON(`namneungap/data/fees.json`)은 `scripts/build_fee_table.py` 가 위 공식 페이지의 스냅샷(`sources/2026-11-27/`)에서 다시 만든다. 스냅샷은 남의 페이지 사본이라 공개 저장소에 넣지 않고 팀 작업본에만 두며, 그 재생성 테스트는 스냅샷이 있을 때만 돈다(없으면 건너뜀). 서버는 실행 중 바깥 주소에 접속하지 않는다.

### 확인 못 한 것 (TODO, 계산에 넣지 않음)

- 쿠팡: 카테고리 요율의 VAT 포함 여부(표에 표기 없음, 별도라면 실제 1.1배), 공개 표 머리가 '2019년 11월 25일 기준', 선결제 배송비 수수료.
- G마켓·옥션: 요율의 VAT 포함 여부. 옥션은 이미지 표라 중분류 대부분 미입력. G마켓·옥션 부담 할인(지원할인 등) 규칙은 다루지 않음.
- 11번가: 카테고리 기본 서비스이용료(셀러오피스 로그인 화면에만 있음), 판매자 할인 전/후 어느 금액에 매기는지 공식 공개 문서.
- 스마트스토어: 버티컬(쇼핑라이브 등)·솔루션 사용료, 고객 배송비에 붙는 Npay 수수료(도구가 무료배송만 계산).

## 기존 자료와 이번에 새로 만든 부분 (공모전 규정 기재용)

| 구분 | 내용 |
|---|---|
| 기존 자료(공모전 전, 팀 내부 운영 문서) | 채널마다 수수료 기준 금액이 다르다는 관찰과 할인 표시 때 같은 마진을 지키는 공식(목표 마진식, 같은 이익 유지식, 결제가 고정 시 손실식)을 정리한 운영 메모. 코드·데이터는 가져오지 않았고 공식만 참고했다. 가게 이름·매출·주문 수치는 쓰지 않았다. |
| 이번에 새로 만든 것(2026-11-27~) | 이 저장소 전부: 공식 안내 페이지를 다시 읽어 만든 수수료표와 빌드 스크립트, 계산 모듈(결정적 반올림·최저가 탐색·본전 가격·광고비 상한), MCP 서버 6개 도구, 시나리오 5개와 테스트, Dockerfile. 다른 공모전에 낸 작품의 코드는 쓰지 않았다. |
| 외부 코드·데이터 | MCP Python SDK `mcp`(MIT). 수수료 값은 각 채널 공식 공개 페이지(위 표), 스냅샷은 대조용으로 팀 작업본에만 보관하고 공개 저장소·배포 이미지에는 넣지 않는다(.gitignore, .dockerignore). |
| AI 도구 | 코드·문서 작성에 Claude Code 를 썼다. 서버 자체는 모델을 부르지 않는다. |

## 구조

```
namneungap/            서버 패키지
  server.py            MCP 도구 6개, /health
  calc.py              계산(결정적)
  fees.py              수수료표 읽기·채널/카테고리 해석
  data/fees.json       수수료표(판 2026-11-27)
scenarios/scenarios.json  기획서 테스트 시나리오 5개와 기대값
scripts/build_fee_table.py  스냅샷 → fees.json
scripts/smoke_http.py     떠 있는 엔드포인트에 JSON-RPC 로 시나리오 실행
sources/2026-11-27/       공식 페이지 스냅샷(대조용, 공개 저장소에는 없음)
tests/                    pytest
Dockerfile
```
