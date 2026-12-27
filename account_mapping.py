"""Open DART fnlttSinglAcntAll 핵심 계정 추출 도우미.

사용법:
    rows = response_json["list"]          # API 응답의 list
    values, warnings = extract_core_accounts(rows, reprt_code="11011")

원칙:
- account_id(XBRL 표준계정ID)를 먼저 찾고, 없을 때만 account_nm 별칭으로 찾는다.
- 표준계정ID가 아닌 행은 account_id가 "-표준계정코드 미사용-"으로 올 수 있다.
- 분/반기 (포괄)손익계산서에서 thstrm_amount는 3개월 금액이고,
  누적 금액은 thstrm_add_amount다. 연간(11011)은 thstrm_amount를 쓴다.
- 같은 계정이 여러 행으로 잡히면 임의로 합산하지 않고 경고로 돌려준다.
  (회사·연도별 실제 응답으로 한 번 확인한 뒤 규칙을 확정하는 편이 안전하다.)
"""

from __future__ import annotations

import math
from typing import Any, Iterable

# key: (sj_div 후보, account_id 후보, account_nm 별칭)
ACCOUNT_MAP: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    # 손익계산서 (IS/CIS)
    "revenue": (("IS", "CIS"), ("ifrs-full_Revenue",),
                ("매출액", "영업수익", "수익(매출액)")),
    "cost_of_sales": (("IS", "CIS"), ("ifrs-full_CostOfSales",),
                      ("매출원가", "영업비용")),
    "gross_profit": (("IS", "CIS"), ("ifrs-full_GrossProfit",),
                     ("매출총이익",)),
    "sga": (("IS", "CIS"),
            ("ifrs-full_SellingGeneralAndAdministrativeExpense",),
            ("판매비와관리비", "판매비 및 관리비")),
    "operating_profit": (("IS", "CIS"),
                         ("ifrs-full_ProfitLossFromOperatingActivities",
                          "dart_OperatingIncomeLoss"),
                         ("영업이익", "영업이익(손실)")),
    "finance_costs": (("IS", "CIS"), ("ifrs-full_FinanceCosts",),
                      ("금융비용", "이자비용")),
    "net_income": (("IS", "CIS"), ("ifrs-full_ProfitLoss",),
                   ("당기순이익", "당기순이익(손실)", "연결당기순이익")),
    "net_income_parent": (("IS", "CIS"),
                          ("ifrs-full_ProfitLossAttributableToOwnersOfParent",),
                          ("지배기업 소유주지분", "지배기업의 소유주에게 귀속되는 당기순이익")),
    # 재무상태표 (BS)
    "total_assets": (("BS",), ("ifrs-full_Assets",), ("자산총계",)),
    "current_assets": (("BS",), ("ifrs-full_CurrentAssets",), ("유동자산",)),
    "inventories": (("BS",), ("ifrs-full_Inventories",), ("재고자산",)),
    "receivables": (("BS",),
                    ("ifrs-full_TradeAndOtherCurrentReceivables",
                     "ifrs-full_CurrentTradeReceivables"),
                    ("매출채권 및 기타유동채권", "매출채권")),
    "total_liabilities": (("BS",), ("ifrs-full_Liabilities",), ("부채총계",)),
    "current_liabilities": (("BS",), ("ifrs-full_CurrentLiabilities",),
                            ("유동부채",)),
    "payables": (("BS",),
                 ("ifrs-full_TradeAndOtherCurrentPayables",
                  "ifrs-full_CurrentTradePayables"),
                 ("매입채무 및 기타유동채무", "매입채무")),
    "total_equity": (("BS",), ("ifrs-full_Equity",), ("자본총계",)),
    "equity_parent": (("BS",),
                      ("ifrs-full_EquityAttributableToOwnersOfParent",),
                      ("지배기업 소유주지분",)),
    # 현금흐름표 (CF)
    "operating_cf": (("CF",),
                     ("ifrs-full_CashFlowsFromUsedInOperatingActivities",),
                     ("영업활동현금흐름", "영업활동으로 인한 현금흐름")),
    "capex_ppe": (("CF",),
                  ("ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",),
                  ("유형자산의 취득", "유형자산 취득")),
}


def parse_amount(value: Any) -> float:
    """쉼표 포함 문자열 금액을 float로. 빈 값/대시는 NaN (0으로 채우지 않음)."""
    if value is None:
        return math.nan
    text = str(value).strip().replace(",", "")
    if text in ("", "-", "−"):
        return math.nan
    try:
        return float(text)
    except ValueError:
        return math.nan


def _amount_field(row: dict, reprt_code: str, *, use_3m_for_interim: bool = False) -> str:
    # 분/반기 손익: thstrm_amount=3개월, thstrm_add_amount=누적.
    # 연간 누적 비교(기본값)에서는 thstrm_add_amount를 쓰고,
    # 단일 분기(3개월) 실적 보기(use_3m_for_interim=True)에서는 thstrm_amount를 쓴다.
    if reprt_code != "11011" and row.get("sj_div") in ("IS", "CIS"):
        return "thstrm_amount" if use_3m_for_interim else "thstrm_add_amount"
    return "thstrm_amount"


def _prefer_is_when_duplicated_across_is_cis(
    hits: list[dict], sj_divs: tuple[str, ...]
) -> list[dict]:
    """IS(손익계산서)와 CIS(포괄손익계산서)가 함께 공시될 때 당기순이익(ifrs-full_ProfitLoss) 등
    동일 계정이 양쪽 표에 중복 수록되는 경우 IS 행을 우선 선택한다.
    단, IS 내부에 후보가 2개 이상이면 임의 선택하지 않고 그대로 반환해 경고를 발생시킨다.
    """
    if len(hits) > 1 and "IS" in sj_divs and "CIS" in sj_divs:
        sj_present = {h.get("sj_div") for h in hits}
        if "IS" in sj_present and "CIS" in sj_present:
            is_only = [h for h in hits if h.get("sj_div") == "IS"]
            if len(is_only) == 1:
                return is_only
    return hits


def extract_core_accounts(
    rows: Iterable[dict],
    reprt_code: str = "11011",
    *,
    use_3m_for_interim: bool = False,
) -> tuple[dict[str, float], list[str]]:
    """핵심 계정 값 dict와 경고 목록을 반환한다. 못 찾은 계정은 NaN."""
    rows = list(rows)
    values: dict[str, float] = {}
    warnings: list[str] = []

    for key, (sj_divs, account_ids, aliases) in ACCOUNT_MAP.items():
        scoped = [r for r in rows if r.get("sj_div") in sj_divs]
        hits = [r for r in scoped if r.get("account_id") in account_ids]
        hits = _prefer_is_when_duplicated_across_is_cis(hits, sj_divs)
        if not hits:  # 표준ID가 없을 때만 계정명으로 대체
            hits = [r for r in scoped if str(r.get("account_nm", "")).strip() in aliases]
            hits = _prefer_is_when_duplicated_across_is_cis(hits, sj_divs)
        if not hits:
            values[key] = math.nan
            warnings.append(f"{key}: 계정을 찾지 못함 (account_id/계정명 확인 필요)")
        elif len(hits) > 1:
            values[key] = math.nan
            names = ", ".join(
                f"{h.get('account_nm')}({h.get('account_id')})" for h in hits
            )
            warnings.append(f"{key}: 후보가 {len(hits)}개라 보류함 — {names}")
        else:
            field = _amount_field(
                hits[0], reprt_code, use_3m_for_interim=use_3m_for_interim
            )
            values[key] = parse_amount(hits[0].get(field))
    return values, warnings


if __name__ == "__main__":
    sample = [
        {"sj_div": "IS", "account_id": "ifrs-full_Revenue",
         "account_nm": "영업수익", "thstrm_amount": "1,000", "thstrm_add_amount": "3,000"},
        {"sj_div": "BS", "account_id": "ifrs-full_Assets",
         "account_nm": "자산총계", "thstrm_amount": "5,000"},
        {"sj_div": "CF", "account_id": "-표준계정코드 미사용-",
         "account_nm": "영업활동현금흐름", "thstrm_amount": "300"},
    ]
    annual, _ = extract_core_accounts(sample, reprt_code="11011")
    assert annual["revenue"] == 1000 and annual["total_assets"] == 5000
    assert annual["operating_cf"] == 300  # 계정명 대체 매칭
    interim, _ = extract_core_accounts(sample, reprt_code="11014")
    assert interim["revenue"] == 3000  # 3개월이 아닌 누적 사용
    print("ok:", {k: annual[k] for k in ("revenue", "total_assets", "operating_cf")})
