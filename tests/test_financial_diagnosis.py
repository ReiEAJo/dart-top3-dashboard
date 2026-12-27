"""계정 매핑(account_mapping.py), 분기 변환(dart_api.py), 재무비율 계산(ratios.py) 단위 테스트.

필수 검증 항목:
1. 표준 계정 ID(account_id) 우선 매칭 및 미사용 시 계정명(account_nm) 별칭 매칭
2. 동일 재무제표 내 중복 후보 계정이 여러 개일 때 임의 합산하지 않고 NaN + 경고(warnings) 반환
   (단, IS와 CIS 두 표에 동일 계정이 동시 수록된 경우 IS 우선 채택)
3. 분기 보고서에서 최근 3개월 금액(thstrm_amount)과 누적 금액(thstrm_add_amount) 구분 및
   현금흐름표 단일 분기 변환('이번 분기 누적 - 직전 분기 누적')
4. 결측값('', '-', None, 미존재 계정)이 0이 아니라 NaN으로 유지되고 비율 계산에서도 0으로 왜곡되지 않음
5. DuPont 3단 분해 항등식(순이익률 × 총자산회전율 × 재무레버리지 == ROE), FCF, CCC 계산 검증
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

from account_mapping import extract_core_accounts, parse_amount
from dart_api import build_raw_statement_pivot, convert_cumulative_to_single_quarter
from ratios import compute_diagnosis_metrics


def test_standard_id_priority_and_name_fallback() -> None:
    """표준 account_id가 있으면 이름이 달라도 ID로 먼저 찾고, '-표준계정코드 미사용-'일 때만 계정명 별칭으로 찾는다."""
    rows = [
        # 이름은 별칭 목록에 없는 '제품및상품매출'이지만 표준 ID가 ifrs-full_Revenue이므로 매칭되어야 함
        {
            "sj_div": "IS",
            "account_id": "ifrs-full_Revenue",
            "account_nm": "제품및상품매출",
            "thstrm_amount": "120,000,000,000",
        },
        # 같은 별칭 '매출액'을 가진 비표준 행이 함께 있어도 표준 ID 행이 우선 선택되어야 함
        {
            "sj_div": "IS",
            "account_id": "-표준계정코드 미사용-",
            "account_nm": "매출액",
            "thstrm_amount": "999,999",
        },
        # 표준 ID가 미사용일 때는 별칭('영업활동현금흐름')으로 정상 매칭되어야 함
        {
            "sj_div": "CF",
            "account_id": "-표준계정코드 미사용-",
            "account_nm": "영업활동현금흐름",
            "thstrm_amount": "25,000,000,000",
        },
    ]
    values, warnings = extract_core_accounts(rows, reprt_code="11011")

    assert values["revenue"] == 120_000_000_000.0
    assert values["operating_cf"] == 25_000_000_000.0
    assert not any(w.startswith("revenue:") for w in warnings)
    assert not any(w.startswith("operating_cf:") for w in warnings)


def test_duplicate_candidates_warn_without_arbitrary_sum() -> None:
    """같은 재무제표 안에 동일 계정 후보가 여러 개 잡히면 임의로 합산하지 않고 NaN과 경고를 반환한다."""
    rows = [
        {
            "sj_div": "BS",
            "account_id": "-표준계정코드 미사용-",
            "account_nm": "매출채권",
            "thstrm_amount": "1,000",
        },
        {
            "sj_div": "BS",
            "account_id": "-표준계정코드 미사용-",
            "account_nm": "매출채권 및 기타유동채권",
            "thstrm_amount": "2,500",
        },
    ]
    values, warnings = extract_core_accounts(rows, reprt_code="11011")

    assert math.isnan(values["receivables"])
    dup_warnings = [w for w in warnings if w.startswith("receivables: 후보가 2개라 보류함")]
    assert len(dup_warnings) == 1


def test_is_and_cis_same_profit_loss_prefers_is_cleanly() -> None:
    """삼성전자·현대차 등 IS와 CIS를 동시에 공시해 당기순이익이 두 표에 각각 1줄씩 들어온 경우 IS를 채택한다."""
    rows = [
        {
            "sj_div": "IS",
            "account_id": "ifrs-full_ProfitLoss",
            "account_nm": "당기순이익",
            "thstrm_amount": "34,451,351,000,000",
        },
        {
            "sj_div": "CIS",
            "account_id": "ifrs-full_ProfitLoss",
            "account_nm": "당기순이익",
            "thstrm_amount": "34,451,351,000,000",
        },
    ]
    values, warnings = extract_core_accounts(rows, reprt_code="11011")
    assert values["net_income"] == 34_451_351_000_000.0
    assert not any(w.startswith("net_income:") for w in warnings)


def test_quarterly_3month_vs_cumulative_distinction() -> None:
    """분·반기 보고서에서 누적(thstrm_add_amount)과 3개월(thstrm_amount)을 구분하고, 현금흐름은 직전 누적을 차감한다."""
    q3_rows = [
        {
            "sj_div": "IS",
            "account_id": "ifrs-full_Revenue",
            "account_nm": "매출액",
            "thstrm_amount": "79,000",       # 3분기 3개월 매출
            "thstrm_add_amount": "225,000",  # 1~3분기 누적 매출
        },
        {
            "sj_div": "BS",
            "account_id": "ifrs-full_Assets",
            "account_nm": "자산총계",
            "thstrm_amount": "500,000",      # 재무상태표는 시점 잔액
        },
    ]

    # 1) 기본 누적 모드
    cum_vals, _ = extract_core_accounts(q3_rows, reprt_code="11014", use_3m_for_interim=False)
    assert cum_vals["revenue"] == 225_000.0
    assert cum_vals["total_assets"] == 500_000.0

    # 2) 단일 분기(3개월) 모드
    q_vals, _ = extract_core_accounts(q3_rows, reprt_code="11014", use_3m_for_interim=True)
    assert q_vals["revenue"] == 79_000.0
    assert q_vals["total_assets"] == 500_000.0  # BS는 항상 특정 시점 값

    # 3) 연간(11011) 보고서는 항상 thstrm_amount 사용
    ann_vals, _ = extract_core_accounts(q3_rows, reprt_code="11011", use_3m_for_interim=True)
    assert ann_vals["revenue"] == 79_000.0

    # 4) 현금흐름표 단일 분기 변환: 이번 분기 누적 - 직전 분기 누적
    assert convert_cumulative_to_single_quarter(150.0, None, "11013") == 150.0  # 1Q는 누적 == 3개월
    assert convert_cumulative_to_single_quarter(380.0, 150.0, "11012") == 230.0  # 2Q = 반기(380) - 1Q(150)
    assert convert_cumulative_to_single_quarter(610.0, 380.0, "11014") == 230.0  # 3Q = 3Q누적(610) - 반기(380)
    assert math.isnan(convert_cumulative_to_single_quarter(610.0, math.nan, "11014"))  # 직전 분기 결측 시 NaN 유지


def test_missing_values_stay_nan_not_zero() -> None:
    """빈 문자열, 대시('-'), None 및 누락 계정은 0으로 바뀌지 않고 NaN으로 남아야 한다."""
    assert math.isnan(parse_amount(""))
    assert math.isnan(parse_amount("-"))
    assert math.isnan(parse_amount("−"))
    assert math.isnan(parse_amount(None))

    rows = [
        {
            "sj_div": "IS",
            "account_id": "ifrs-full_Revenue",
            "account_nm": "매출액",
            "thstrm_amount": "100,000,000,000",
        },
        {
            "sj_div": "IS",
            "account_id": "ifrs-full_GrossProfit",
            "account_nm": "매출총이익",
            "thstrm_amount": "-",
        },
        {
            "sj_div": "CF",
            "account_id": "ifrs-full_CashFlowsFromUsedInOperatingActivities",
            "account_nm": "영업활동현금흐름",
            "thstrm_amount": "20,000,000,000",
        },
        # capex_ppe 누락 -> FCF가 20,000,000,000으로 잘못 계산되지 않고 NaN이어야 함!
    ]
    vals, _ = extract_core_accounts(rows, reprt_code="11011")
    assert math.isnan(vals["gross_profit"])
    assert math.isnan(vals["capex_ppe"])
    assert math.isnan(vals["inventories"])

    core_df = pd.DataFrame([{"year": 2025, **vals}])
    metrics = compute_diagnosis_metrics(core_df)
    row = metrics.iloc[0]

    assert math.isnan(row["gross_margin_pct"])
    assert math.isnan(row["fcf"])
    assert math.isnan(row["fcf_eok"])
    assert math.isnan(row["ccc_days"])

    # 원본 데이터 피벗에서도 '-'는 0이 아니라 NaN이어야 함
    piv = build_raw_statement_pivot({2025: rows}, sj_category="IS")
    gp_row = piv[piv["항목"] == "매출총이익"].iloc[0]
    assert math.isnan(gp_row["2025년"])


def test_dupont_identity_fcf_and_ccc_calculation() -> None:
    """DuPont 3요소의 곱이 ROE와 일치하고, FCF 및 CCC가 정확히 계산되는지 검증한다."""
    core_df = pd.DataFrame(
        [
            {
                "year": 2024,
                "revenue": 1_000_000_000_000.0,
                "cost_of_sales": 600_000_000_000.0,
                "gross_profit": 400_000_000_000.0,
                "sga": 250_000_000_000.0,
                "operating_profit": 150_000_000_000.0,
                "finance_costs": 30_000_000_000.0,
                "net_income": 100_000_000_000.0,
                "net_income_parent": 95_000_000_000.0,
                "total_assets": 2_000_000_000_000.0,
                "current_assets": 800_000_000_000.0,
                "inventories": 60_000_000_000.0,
                "receivables": 100_000_000_000.0,
                "total_liabilities": 1_200_000_000_000.0,
                "current_liabilities": 400_000_000_000.0,
                "payables": 90_000_000_000.0,
                "total_equity": 800_000_000_000.0,
                "equity_parent": 760_000_000_000.0,
                "operating_cf": 140_000_000_000.0,
                "capex_ppe": 50_000_000_000.0,
            }
        ]
    )
    m = compute_diagnosis_metrics(core_df).iloc[0]

    # DuPont: 순이익률(10%) * 자산회전율(0.5회) * 재무레버리지(2.5배) == ROE(12.5%)
    dupont_roe = m["net_margin_pct"] * m["asset_turnover"] * m["equity_multiplier"]
    assert pytest.approx(m["roe_pct"], rel=1e-9) == 12.5
    assert pytest.approx(dupont_roe, rel=1e-9) == m["roe_pct"]

    # 안정성 및 현금흐름
    assert pytest.approx(m["debt_ratio_pct"]) == 150.0
    assert pytest.approx(m["current_ratio_pct"]) == 200.0
    assert pytest.approx(m["interest_coverage"]) == 5.0
    assert pytest.approx(m["ocf_to_ni"]) == 1.4
    assert pytest.approx(m["fcf_eok"]) == 900.0  # (1400억 - 500억)

    # 회전일수 & CCC: DIO = (60/600)*365 = 36.5일, DSO = (100/1000)*365 = 36.5일, DPO = (90/600)*365 = 54.75일
    assert pytest.approx(m["dio_days"]) == 36.5
    assert pytest.approx(m["dso_days"]) == 36.5
    assert pytest.approx(m["dpo_days"]) == 54.75
    assert pytest.approx(m["ccc_days"]) == 36.5 + 36.5 - 54.75
