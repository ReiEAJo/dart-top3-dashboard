"""DART 재무 진단 대시보드용 재무비율 · DuPont · 회전일수(CCC) · 동종비교 계산 모듈.

원칙:
- account_mapping.extract_core_accounts가 반환한 19개 핵심 계정 dict/DataFrame을 입력으로 사용한다.
- 결측값(NaN)이나 분모 0이 발생하면 0이나 임의 추정치로 채우지 않고 NaN(np.nan)을 그대로 유지한다.
- 고정된 절대 기준만으로 '안전/위험'을 단정하지 않고, 회사의 과거 추이 및 동종업체 중앙값과 함께 비교한다.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

EOK_DIVISOR = 1e8  # 원 -> 억원 변환 계수

CORE_19_KEYS: tuple[str, ...] = (
    "revenue",
    "cost_of_sales",
    "gross_profit",
    "sga",
    "operating_profit",
    "finance_costs",
    "net_income",
    "net_income_parent",
    "total_assets",
    "current_assets",
    "inventories",
    "receivables",
    "total_liabilities",
    "current_liabilities",
    "payables",
    "total_equity",
    "equity_parent",
    "operating_cf",
    "capex_ppe",
)


def safe_div(num: Any, den: Any, scale: float = 1.0) -> float:
    """안전한 나눗셈. 분자·분모 중 하나라도 NaN이거나 분모가 0이면 math.nan 반환."""
    if num is None or den is None:
        return math.nan
    try:
        n = float(num)
        d = float(den)
    except (TypeError, ValueError):
        return math.nan
    if math.isnan(n) or math.isnan(d) or d == 0.0:
        return math.nan
    return (n / d) * scale


def safe_growth_pct(cur: Any, prev: Any) -> float:
    """전년 대비 성장률(%). 전기 값이 NaN이거나 0 이하(적자 전환·기저 왜곡)일 때 분모 0 방어."""
    if cur is None or prev is None:
        return math.nan
    try:
        c = float(cur)
        p = float(prev)
    except (TypeError, ValueError):
        return math.nan
    if math.isnan(c) or math.isnan(p) or p == 0.0:
        return math.nan
    return ((c - p) / abs(p)) * 100.0


def compute_diagnosis_metrics(core_df: pd.DataFrame, days_in_period: float = 365.0) -> pd.DataFrame:
    """연도별 19개 핵심 계정 DataFrame(원 단위)으로부터 7개 섹션 전체 진단 지표를 계산한다.

    반환 DataFrame에는 억원 단위 금액 컬럼(*_eok)과 비율/회전율/일수 컬럼이 함께 포함된다.
    모든 결측값은 NaN으로 유지된다.
    """
    if core_df is None or core_df.empty:
        return pd.DataFrame()

    df = core_df.sort_values("year").reset_index(drop=True).copy()
    for k in CORE_19_KEYS:
        if k not in df.columns:
            df[k] = np.nan
        df[k] = pd.to_numeric(df[k], errors="coerce")
        df[f"{k}_eok"] = df[k] / EOK_DIVISOR

    n_rows = len(df)

    # 1) 성장성 (%)
    rev_growth = [math.nan] * n_rows
    op_growth = [math.nan] * n_rows
    ni_growth = [math.nan] * n_rows
    for i in range(1, n_rows):
        if int(df.loc[i, "year"]) - int(df.loc[i - 1, "year"]) == 1:
            rev_growth[i] = safe_growth_pct(df.loc[i, "revenue"], df.loc[i - 1, "revenue"])
            op_growth[i] = safe_growth_pct(df.loc[i, "operating_profit"], df.loc[i - 1, "operating_profit"])
            ni_growth[i] = safe_growth_pct(df.loc[i, "net_income"], df.loc[i - 1, "net_income"])

    df["revenue_growth_pct"] = rev_growth
    df["op_profit_growth_pct"] = op_growth
    df["net_income_growth_pct"] = ni_growth

    # 2) 수익성 및 원가·판관비 마진 구조 (%)
    df["gross_margin_pct"] = [
        safe_div(gp, rev, 100.0) for gp, rev in zip(df["gross_profit"], df["revenue"])
    ]
    df["op_margin_pct"] = [
        safe_div(op, rev, 100.0) for op, rev in zip(df["operating_profit"], df["revenue"])
    ]
    df["net_margin_pct"] = [
        safe_div(ni, rev, 100.0) for ni, rev in zip(df["net_income"], df["revenue"])
    ]
    df["cogs_ratio_pct"] = [
        safe_div(cs, rev, 100.0) for cs, rev in zip(df["cost_of_sales"], df["revenue"])
    ]
    df["sga_ratio_pct"] = [
        safe_div(sg, rev, 100.0) for sg, rev in zip(df["sga"], df["revenue"])
    ]

    # 3) 효율성 — DuPont 3단 분해
    # ROE(%) = 순이익률(당기순이익/매출액, %) × 총자산회전율(매출액/자산총계, 회) × 재무레버리지(자산총계/자본총계, 배)
    # 세 요소의 곱이 ROE와 정확히 일치하도록 기말 총자산·자본총계 기준 DuPont 항등식을 사용한다.
    df["asset_turnover"] = [
        safe_div(rev, ast, 1.0) for rev, ast in zip(df["revenue"], df["total_assets"])
    ]
    df["equity_multiplier"] = [
        safe_div(ast, eq, 1.0) if (pd.notna(eq) and float(eq) > 0) else math.nan
        for ast, eq in zip(df["total_assets"], df["total_equity"])
    ]
    df["roe_pct"] = [
        safe_div(ni, eq, 100.0) if (pd.notna(eq) and float(eq) > 0) else math.nan
        for ni, eq in zip(df["net_income"], df["total_equity"])
    ]
    df["roa_pct"] = [
        safe_div(ni, ast, 100.0) for ni, ast in zip(df["net_income"], df["total_assets"])
    ]
    # 지배주주 ROE 보조 지표 (참고용)
    df["roe_parent_pct"] = [
        safe_div(nip, eqp, 100.0) if (pd.notna(eqp) and float(eqp) > 0) else math.nan
        for nip, eqp in zip(df["net_income_parent"], df["equity_parent"])
    ]

    # 4) 안정성 (부채비율 %, 유동비율 %, 이자보상배율 배)
    df["debt_ratio_pct"] = [
        safe_div(liab, eq, 100.0) if (pd.notna(eq) and float(eq) > 0) else math.nan
        for liab, eq in zip(df["total_liabilities"], df["total_equity"])
    ]
    df["current_ratio_pct"] = [
        safe_div(ca, cl, 100.0) for ca, cl in zip(df["current_assets"], df["current_liabilities"])
    ]
    df["interest_coverage"] = [
        safe_div(op, abs(fc), 1.0) if (pd.notna(fc) and abs(float(fc)) > 0) else math.nan
        for op, fc in zip(df["operating_profit"], df["finance_costs"])
    ]

    # 5) 현금흐름의 질 & 현금전환주기 (CCC)
    # 영업현금흐름 / 순이익 (배): 순이익이 양수일 때 현금 전환 배율 산출 (순손실 시 분모 부호 왜곡 방지를 위해 NaN)
    df["ocf_to_ni"] = [
        safe_div(ocf, ni, 1.0) if (pd.notna(ni) and float(ni) > 0) else math.nan
        for ocf, ni in zip(df["operating_cf"], df["net_income"])
    ]
    # FCF = 영업현금흐름 - 설비투자(CAPEX). CAPEX가 음수(-유출) 또는 양수(+취득액)로 표기되어도 일관되게 abs 차감.
    # 단, operating_cf 또는 capex_ppe 중 하나라도 NaN이면 0으로 간주하지 않고 NaN 유지!
    fcf_won = []
    for ocf, capex in zip(df["operating_cf"], df["capex_ppe"]):
        if pd.isna(ocf) or pd.isna(capex):
            fcf_won.append(math.nan)
        else:
            fcf_won.append(float(ocf) - abs(float(capex)))
    df["fcf"] = fcf_won
    df["fcf_eok"] = df["fcf"] / EOK_DIVISOR
    df["capex_abs_eok"] = df["capex_ppe"].abs() / EOK_DIVISOR

    # 회전일수 (일): 재고자산 회전일수(DIO), 매출채권 회전일수(DSO), 매입채무 회전일수(DPO), CCC = DIO + DSO - DPO
    df["dio_days"] = [
        safe_div(inv, cogs, days_in_period) if (pd.notna(cogs) and float(cogs) > 0) else math.nan
        for inv, cogs in zip(df["inventories"], df["cost_of_sales"])
    ]
    df["dso_days"] = [
        safe_div(rec, rev, days_in_period) if (pd.notna(rev) and float(rev) > 0) else math.nan
        for rec, rev in zip(df["receivables"], df["revenue"])
    ]
    df["dpo_days"] = [
        safe_div(pay, cogs, days_in_period) if (pd.notna(cogs) and float(cogs) > 0) else math.nan
        for pay, cogs in zip(df["payables"], df["cost_of_sales"])
    ]
    ccc_list = []
    for dio, dso, dpo in zip(df["dio_days"], df["dso_days"], df["dpo_days"]):
        if pd.isna(dio) or pd.isna(dso) or pd.isna(dpo):
            ccc_list.append(math.nan)
        else:
            ccc_list.append(float(dio) + float(dso) - float(dpo))
    df["ccc_days"] = ccc_list

    return df


def summarize_dupont_driver(metrics_df: pd.DataFrame) -> str:
    """전년 대비 ROE가 왜 움직였는지 DuPont 3요소(순이익률·총자산회전율·재무레버리지) 변화를 바탕으로 설명한다."""
    if metrics_df is None or len(metrics_df) < 2:
        return "비교할 직전 연도 데이터가 부족하여 단일 연도 DuPont 분해 값만 표시합니다."

    cur = metrics_df.iloc[-1]
    prv = metrics_df.iloc[-2]
    cols = ("roe_pct", "net_margin_pct", "asset_turnover", "equity_multiplier")
    if any(pd.isna(cur.get(c)) or pd.isna(prv.get(c)) for c in cols):
        return "일부 계정 결측으로 전년 대비 DuPont 변동 기여도를 산출할 수 없습니다."

    roe_diff = float(cur["roe_pct"]) - float(prv["roe_pct"])
    factors = [
        ("순이익률", float(cur["net_margin_pct"]), float(prv["net_margin_pct"]), "%"),
        ("총자산회전율", float(cur["asset_turnover"]), float(prv["asset_turnover"]), "회"),
        ("재무레버리지", float(cur["equity_multiplier"]), float(prv["equity_multiplier"]), "배"),
    ]
    rel_changes = [
        (name, c_val, p_val, unit, ((c_val - p_val) / abs(p_val)) if p_val != 0 else 0.0)
        for name, c_val, p_val, unit in factors
    ]
    main_driver = max(rel_changes, key=lambda x: abs(x[4]))
    direction = "상승" if roe_diff >= 0 else "하락"
    drv_dir = "개선" if main_driver[4] >= 0 else "둔화/변동"

    return (
        f"{int(prv['year'])}년 대비 {int(cur['year'])}년 ROE는 {roe_diff:+.1f}%p {direction}했습니다. "
        f"세 구성요소 중 **{main_driver[0]}** 변화({main_driver[2]:.2f}{main_driver[3]} → "
        f"{main_driver[1]:.2f}{main_driver[3]}, {drv_dir})가 ROE 변동의 가장 큰 요인으로 작용했습니다."
    )


def compute_peer_comparison_table(
    peers_raw_df: pd.DataFrame, target_year: int
) -> pd.DataFrame:
    """6번 섹션 동종업체 비교용 산점도·히트맵·중앙값 비교 테이블을 산출한다."""
    if peers_raw_df is None or peers_raw_df.empty:
        return pd.DataFrame()

    rows_out: List[Dict[str, Any]] = []
    for cc, grp in peers_raw_df.groupby("corp_code"):
        m_df = compute_diagnosis_metrics(grp)
        cur_rows = m_df[m_df["year"] == target_year]
        if cur_rows.empty:
            continue
        cur = cur_rows.iloc[-1]
        cname = str(grp["corp_name"].iloc[-1])
        scode = str(grp["stock_code"].iloc[-1])
        rows_out.append(
            {
                "corp_code": cc,
                "corp_name": cname,
                "stock_code": scode,
                "revenue_eok": cur.get("revenue_eok", math.nan),
                "revenue_growth_pct": cur.get("revenue_growth_pct", math.nan),
                "op_margin_pct": cur.get("op_margin_pct", math.nan),
                "roe_pct": cur.get("roe_pct", math.nan),
                "asset_turnover": cur.get("asset_turnover", math.nan),
                "debt_ratio_pct": cur.get("debt_ratio_pct", math.nan),
                "current_ratio_pct": cur.get("current_ratio_pct", math.nan),
                "interest_coverage": cur.get("interest_coverage", math.nan),
                "ocf_to_ni": cur.get("ocf_to_ni", math.nan),
                "fcf_eok": cur.get("fcf_eok", math.nan),
            }
        )

    return pd.DataFrame(rows_out)


def build_stability_context_comment(
    metric_label: str,
    unit: str,
    cur_val: float,
    hist_series: pd.Series,
    peer_median: float,
    lower_is_lighter_burden: bool = False,
) -> str:
    """고정 절대 기준으로 '안전/위험'을 단정하지 않고, 자사 과거 중앙값 및 동종 중앙값 대비 위치만 객관적으로 서술한다."""
    if pd.isna(cur_val):
        return f"{metric_label}: 당기 공시 계정이 확인되지 않아 산출 보류(NaN)"

    parts: List[str] = []
    valid_hist = pd.to_numeric(hist_series, errors="coerce").dropna()
    if len(valid_hist) >= 2:
        hist_med = float(valid_hist.median())
        diff_h = float(cur_val) - hist_med
        if abs(diff_h) < 0.05:
            parts.append(f"자사 {len(valid_hist)}년 중앙값({hist_med:,.1f}{unit})과 유사")
        else:
            rel_h = "높음" if diff_h > 0 else "낮음"
            parts.append(f"자사 {len(valid_hist)}년 중앙값({hist_med:,.1f}{unit}) 대비 {diff_h:+,.1f}{unit} ({rel_h})")

    if not pd.isna(peer_median):
        diff_p = float(cur_val) - float(peer_median)
        rel_p = "상회" if diff_p > 0 else "하회"
        if lower_is_lighter_burden:
            tone = "차입 부담 낮음" if diff_p < 0 else "차입 비중 높음"
        else:
            tone = "여력 상회" if diff_p > 0 else "여력 하회"
        parts.append(f"동종 중앙값({peer_median:,.1f}{unit}) 대비 {rel_p}({tone})")

    return " · ".join(parts) if parts else f"현재 {cur_val:,.1f}{unit}"
