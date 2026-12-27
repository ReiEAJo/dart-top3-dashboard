"""'재무제표 기준' 페이지 — DART 재무 진단 대시보드 화면 렌더링 모듈.

설계도 구조:
- 상단: 제목('DART 재무 진단 대시보드'), 부제('재무제표 나열이 아니라, 네 가지 질문에 답하는 구조'),
        4대 핵심 질문 진단 카드
- 컨트롤 바: 대상 회사 검색(8자리 corp_code 매핑), 기준 연도(기본 최근 5년), 보고서 유형, 연결(CFS)/별도(OFS) 선택
- 본문 7개 섹션(설계도 순서 그대로):
  1. 요약 카드 (st.card 6개, header_extras 기간 컨트롤, 높이 자동 정렬, 미니 스파크라인)
  2. 성장성·수익성 (매출·영업이익·순이익 막대+선 추이, 마진·원가·판관비 구조)
  3. 효율성 (DuPont 3단 분해 ROE = 순이익률 × 총자산회전율 × 재무레버리지 및 변동 요인)
  4. 안정성 (부채비율·유동비율·이자보상배율 — 자사 과거 추이 및 동종업체 중앙값 비교, 단정 금지)
  5. 현금흐름 (순이익 vs 영업현금흐름, FCF = 영업현금흐름 - CAPEX, 회전일수·현금전환주기 CCC)
  6. 동종업체 비교 (동일 업종 3~5개사 선택, 매출 성장률 vs ROE 버블 산점도, 재무비율 히트맵)
  7. 원본 데이터 (재무상태표·손익계산서·현금흐름표 탭, 계정명 검색, 단위·연결/별도·출처 DART 명시)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dart_api import (
    REPRT_CODE_LABELS,
    build_raw_statement_pivot,
    fetch_company_5y_diagnosis_data,
    fetch_corp_directory,
    fetch_peers_2y_accounts,
    resolve_corp_info,
)
from ratios import (
    build_stability_context_comment,
    compute_diagnosis_metrics,
    compute_peer_comparison_table,
    summarize_dupont_driver,
)

NAVY = "#0B2545"
NAVY_MID = "#1E3A5F"
BLUE = "#2563EB"
TEAL = "#0D9488"
TEAL_LIGHT = "#14B8A6"
SLATE_MUTED = "#64748B"

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
    "scrollZoom": False,
}

DIAGNOSIS_CSS = """
<style>
    .diag-hero {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #0B2545;
        border-radius: 14px;
        padding: 1.25rem 1.4rem 1.15rem 1.4rem;
        margin-bottom: 1.05rem;
        box-shadow: 0 2px 6px rgba(11, 37, 69, 0.04);
    }
    .diag-brand-row {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: flex-start;
        gap: 0.6rem;
    }
    .diag-title {
        font-size: 1.68rem;
        font-weight: 800;
        color: #0B2545;
        letter-spacing: -0.025em;
        margin: 0;
        line-height: 1.25;
    }
    .diag-subtitle {
        font-size: 0.93rem;
        color: #334155;
        margin-top: 0.32rem;
        font-weight: 500;
        display: flex;
        align-items: center;
        gap: 0.5rem;
    }
    .diag-accent-bar {
        display: inline-block;
        width: 28px;
        height: 3px;
        background: linear-gradient(90deg, #0B2545 0%, #0D9488 100%);
        border-radius: 2px;
    }
    .diag-chip-group {
        display: flex;
        flex-wrap: wrap;
        gap: 0.4rem;
        align-items: center;
    }
    .diag-chip {
        font-size: 0.75rem;
        font-weight: 600;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        border: 1px solid #CBD5E1;
        background: #F8FAFC;
        color: #0B2545;
    }
    .diag-chip.teal {
        background: #F0FDFA;
        border-color: #99F6E4;
        color: #0F766E;
    }
    /* 4대 핵심 질문 상단 카드 그리드 */
    .q4-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 0.8rem;
        margin: 0.85rem 0 1.15rem 0;
    }
    .q4-card {
        background: #FFFFFF;
        border: 1px solid #DCE7F2;
        border-left: 4px solid #0D9488;
        border-radius: 12px;
        padding: 0.95rem 1.05rem;
        box-shadow: 0 1px 4px rgba(11, 37, 69, 0.04);
    }
    .q4-top {
        display: flex;
        align-items: center;
        gap: 0.48rem;
        margin-bottom: 0.38rem;
    }
    .q4-num {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 23px;
        height: 23px;
        border-radius: 50%;
        background: #0B2545;
        color: #FFFFFF;
        font-size: 0.76rem;
        font-weight: 700;
        flex-shrink: 0;
    }
    .q4-question {
        font-size: 1.02rem;
        font-weight: 800;
        color: #0B2545;
        letter-spacing: -0.015em;
    }
    .q4-pill {
        display: inline-block;
        font-size: 0.73rem;
        font-weight: 700;
        color: #0F766E;
        background: #CCFBF1;
        padding: 0.12rem 0.52rem;
        border-radius: 6px;
        margin-bottom: 0.38rem;
    }
    .q4-desc {
        font-size: 0.79rem;
        color: #475569;
        line-height: 1.45;
        word-break: keep-all;
    }
    .q4-live {
        font-size: 0.78rem;
        font-weight: 700;
        color: #0B2545;
        margin-top: 0.38rem;
        padding-top: 0.36rem;
        border-top: 1px dashed #E2E8F0;
    }
    /* 섹션 번호 헤더 */
    .sec-hdr {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin: 1.55rem 0 0.7rem 0;
        padding-bottom: 0.45rem;
        border-bottom: 1px solid #E2E8F0;
    }
    .sec-hdr-left {
        display: flex;
        align-items: center;
        gap: 0.55rem;
    }
    .sec-num {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 26px;
        height: 26px;
        border-radius: 7px;
        background: #0B2545;
        color: #FFFFFF;
        font-size: 0.82rem;
        font-weight: 800;
    }
    .sec-title-txt {
        font-size: 1.12rem;
        font-weight: 800;
        color: #0B2545;
        letter-spacing: -0.015em;
    }
    .sec-sub-txt {
        font-size: 0.8rem;
        color: #64748B;
        font-weight: 500;
    }
    /* DuPont 수식 박스 */
    .dupont-wrap {
        display: flex;
        flex-wrap: wrap;
        align-items: stretch;
        justify-content: space-between;
        gap: 0.5rem;
        margin: 0.4rem 0 0.85rem 0;
    }
    .dupont-box {
        flex: 1 1 150px;
        background: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
        padding: 0.75rem 0.85rem;
        text-align: center;
    }
    .dupont-box.roe-main {
        background: #0B2545;
        border-color: #0B2545;
        color: #FFFFFF;
    }
    .dupont-op {
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.2rem;
        font-weight: 800;
        color: #0D9488;
        padding: 0 0.15rem;
    }
    .dp-name {
        font-size: 0.77rem;
        font-weight: 700;
        color: #475569;
    }
    .dupont-box.roe-main .dp-name {
        color: #99F6E4;
    }
    .dp-formula {
        font-size: 0.68rem;
        color: #64748B;
        margin-top: 0.12rem;
    }
    .dupont-box.roe-main .dp-formula {
        color: #CBD5E1;
    }
    .dp-val {
        font-size: 1.24rem;
        font-weight: 800;
        color: #0B2545;
        margin-top: 0.3rem;
    }
    .dupont-box.roe-main .dp-val {
        color: #FFFFFF;
        font-size: 1.35rem;
    }
    /* 안정성 비교 카드 & CCC 박스 */
    .stab-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.75rem 0.95rem;
        margin-bottom: 0.55rem;
    }
    .stab-top {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        margin-bottom: 0.25rem;
    }
    .stab-name {
        font-size: 0.86rem;
        font-weight: 700;
        color: #0B2545;
    }
    .stab-val {
        font-size: 1.12rem;
        font-weight: 800;
        color: #0D9488;
    }
    .stab-ctx {
        font-size: 0.77rem;
        color: #475569;
        line-height: 1.45;
    }
    .ccc-row {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 0.5rem;
        margin-top: 0.5rem;
    }
    .ccc-tile {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 9px;
        padding: 0.55rem 0.65rem;
        text-align: center;
    }
    .ccc-tile.main {
        background: #F0FDFA;
        border-color: #99F6E4;
    }
    .ccc-lbl {
        font-size: 0.71rem;
        color: #64748B;
        font-weight: 600;
    }
    .ccc-num {
        font-size: 1.02rem;
        font-weight: 800;
        color: #0B2545;
        margin-top: 0.18rem;
    }
    @media (max-width: 960px) {
        .q4-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
        .ccc-row {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }
    @media (max-width: 600px) {
        .q4-grid {
            grid-template-columns: 1fr;
        }
        .diag-title {
            font-size: 1.32rem;
        }
        .dupont-op {
            width: 100%;
            padding: 0;
        }
    }
</style>
"""


def fmt_num_eok(val: Any) -> str:
    if val is None or pd.isna(val):
        return "N/A"
    return f"{float(val):,.0f}억원"


def fmt_ratio_1d(val: Any, suffix: str = "%") -> str:
    if val is None or pd.isna(val):
        return "N/A"
    return f"{float(val):,.1f}{suffix}"


def _section_header(num: int, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="sec-hdr">'
        f'<div class="sec-hdr-left"><span class="sec-num">{num}</span>'
        f'<span class="sec-title-txt">{title}</span></div>'
        f'<span class="sec-sub-txt">{subtitle}</span>'
        f"</div>",
        unsafe_allow_html=True,
    )


def _apply_diag_chart_style(
    fig: go.Figure, title: str = "", y_title: str = "", height: int = 330
) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=13, color=NAVY), x=0.0) if title else None,
        height=height,
        margin=dict(l=10, r=12, t=42 if title else 22, b=48),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=11.5, color="#334155"),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=11),
        ),
        hovermode="x unified",
        dragmode=False,
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1", fixedrange=True, automargin=True)
    fig.update_yaxes(
        title_text=y_title,
        gridcolor="#F1F5F9",
        zeroline=True,
        zerolinecolor="#CBD5E1",
        fixedrange=True,
        automargin=True,
    )
    return fig


def _recommend_same_sector_peers(
    universe_df: pd.DataFrame,
    corp_dir: pd.DataFrame,
    target_stock_code: str,
    max_options: int = 15,
    default_count: int = 4,
) -> Tuple[pd.DataFrame, List[str]]:
    """대상 회사와 동일한 KRX 업종(SectorName) 내 상장사 목록을 시가총액 순으로 정렬하여 동종업체 후보와 기본 선택(3~4개)을 반환한다."""
    if corp_dir.empty:
        return pd.DataFrame(), []

    if universe_df is not None and not universe_df.empty:
        merged = pd.merge(
            corp_dir,
            universe_df[["Code", "Marcap", "SectorName", "Market"]],
            left_on="stock_code",
            right_on="Code",
            how="inner",
        )
    else:
        merged = corp_dir.copy()
        merged["Marcap"] = 0.0
        merged["SectorName"] = ""

    if merged.empty:
        return pd.DataFrame(), []

    merged["label"] = merged.apply(
        lambda r: f"{r['corp_name']} ({r['stock_code']})", axis=1
    )

    target_rows = merged[merged["stock_code"] == target_stock_code]
    target_sector = str(target_rows.iloc[0]["SectorName"]) if not target_rows.empty else ""

    peers_pool = merged[merged["stock_code"] != target_stock_code].copy()
    if target_sector:
        same_sec = peers_pool[peers_pool["SectorName"] == target_sector].sort_values(
            "Marcap", ascending=False
        )
    else:
        same_sec = pd.DataFrame()

    # 동일 세부 업종 기업이 부족할 경우(예: 삼성전자의 '통신 및 방송 장비 제조업' 외 반도체 비교 필요 시) 유사 키워드 업종 보충
    if len(same_sec) < 6 and target_sector:
        kw = target_sector.split()[0]
        broader = peers_pool[
            peers_pool["SectorName"].str.contains(kw, na=False, regex=False)
            | (
                peers_pool["SectorName"].str.contains("반도체|전자부품", na=False, regex=True)
                if ("통신 및 방송 장비" in target_sector or "반도체" in target_sector)
                else False
            )
        ].sort_values("Marcap", ascending=False)
        same_sec = pd.concat([same_sec, broader]).drop_duplicates(subset=["corp_code"])

    if same_sec.empty:
        same_sec = peers_pool.sort_values("Marcap", ascending=False)

    top_defaults = same_sec.head(default_count)["label"].tolist()
    # 전체 상장사도 검색·추가 가능하되 동종 업종 상위 기업을 목록 맨 앞에 배치
    other_corps = peers_pool[~peers_pool["corp_code"].isin(same_sec["corp_code"])].sort_values(
        "Marcap", ascending=False
    )
    ordered_peers = pd.concat([same_sec.head(max_options), other_corps.head(150)]).drop_duplicates(
        subset=["corp_code"]
    )
    return ordered_peers.reset_index(drop=True), top_defaults


def _render_summary_st_cards(metrics_5y: pd.DataFrame, corp_code: str) -> None:
    """1. 요약 카드 — Streamlit 1.69 st.card 6개(2행×3열), header_extras 소형 기간 컨트롤, 높이 자동 정렬."""
    _section_header(1, "요약 카드", "한눈에 보는 핵심 지표 (전년 대비 변화 · 미니 추이)")

    cur = metrics_5y.iloc[-1]
    prv = metrics_5y.iloc[-2] if len(metrics_5y) >= 2 else None

    card_specs = [
        {
            "key": "rev_grw",
            "title": "매출 성장률",
            "col": "revenue_growth_pct",
            "fmt": lambda v: f"{v:+,.1f}%" if not pd.isna(v) else "N/A",
            "delta_fmt": lambda c, p: f"{c - p:+,.1f}%p (전년비)",
            "delta_color": "normal",
            "chart_type": "area",
        },
        {
            "key": "opm",
            "title": "영업이익률",
            "col": "op_margin_pct",
            "fmt": lambda v: fmt_ratio_1d(v, "%"),
            "delta_fmt": lambda c, p: f"{c - p:+,.1f}%p",
            "delta_color": "normal",
            "chart_type": "area",
        },
        {
            "key": "roe",
            "title": "ROE",
            "col": "roe_pct",
            "fmt": lambda v: fmt_ratio_1d(v, "%"),
            "delta_fmt": lambda c, p: f"{c - p:+,.1f}%p",
            "delta_color": "normal",
            "chart_type": "area",
        },
        {
            "key": "debt",
            "title": "부채비율",
            "col": "debt_ratio_pct",
            "fmt": lambda v: fmt_ratio_1d(v, "%"),
            "delta_fmt": lambda c, p: f"{c - p:+,.1f}%p",
            "delta_color": "inverse",
            "chart_type": "area",
        },
        {
            "key": "ocf_ni",
            "title": "영업현금흐름 / 순이익",
            "col": "ocf_to_ni",
            "fmt": lambda v: fmt_ratio_1d(v, "배"),
            "delta_fmt": lambda c, p: f"{c - p:+,.1f}배",
            "delta_color": "normal",
            "chart_type": "bar",
        },
        {
            "key": "fcf",
            "title": "FCF",
            "col": "fcf_eok",
            "fmt": fmt_num_eok,
            "delta_fmt": lambda c, p: f"{((c - p) / abs(p)) * 100.0:+,.1f}%" if p != 0 else None,
            "delta_color": "normal",
            "chart_type": "bar",
        },
    ]

    has_native_card = hasattr(st, "card")
    for row_start in (0, 3):
        cols = st.columns(3)
        for idx, spec in enumerate(card_specs[row_start : row_start + 3]):
            with cols[idx]:
                if has_native_card:
                    card = st.card(
                        spec["title"],
                        border=True,
                        height="stretch",
                        key=f"stcard_{corp_code}_{spec['key']}",
                    )
                    with card.header_extras:
                        win_opt = st.segmented_control(
                            "추이 구간",
                            options=["3Y", "5Y"],
                            default="5Y",
                            key=f"hdr_win_{corp_code}_{spec['key']}",
                            label_visibility="collapsed",
                        )
                else:
                    card = st.container(border=True)
                    with card:
                        h_l, h_r = st.columns([1.6, 1.0])
                        h_l.markdown(f"**{spec['title']}**")
                        with h_r:
                            win_opt = st.segmented_control(
                                "추이 구간",
                                options=["3Y", "5Y"],
                                default="5Y",
                                key=f"hdr_win_{corp_code}_{spec['key']}",
                                label_visibility="collapsed",
                            )
                n_win = 3 if win_opt == "3Y" else 5
                sub_series = pd.to_numeric(metrics_5y[spec["col"]], errors="coerce").tail(n_win)
                spark_vals = [float(v) for v in sub_series.dropna().tolist()]

                cur_v = cur.get(spec["col"])
                prv_v = prv.get(spec["col"]) if prv is not None else math.nan
                val_str = spec["fmt"](cur_v)
                delta_str = None
                if prv is not None and pd.notna(cur_v) and pd.notna(prv_v):
                    delta_str = spec["delta_fmt"](float(cur_v), float(prv_v))

                with card:
                    st.metric(
                        label=spec["title"],
                        value=val_str,
                        delta=delta_str,
                        delta_color=spec["delta_color"],
                        label_visibility="collapsed",
                        chart_data=spark_vals if len(spark_vals) >= 2 else None,
                        chart_type=spec["chart_type"],
                    )


def _render_growth_profitability_section(metrics_5y: pd.DataFrame) -> None:
    """2. 성장성·수익성 — 매출액·영업이익·순이익 막대+선 추이 및 마진·원가·판관비 구조."""
    _section_header(2, "성장성 · 수익성", "매출·이익 추이와 마진·원가·판관비 구조")

    col_left, col_right = st.columns([1.35, 1.0])
    x_years = [f"{int(y)}" for y in metrics_5y["year"]]

    with col_left:
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                name="매출액 (억원)",
                x=x_years,
                y=metrics_5y["revenue_eok"],
                marker=dict(color=NAVY, cornerradius=4),
                hovertemplate="매출액: %{y:,.0f}억원<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                name="영업이익 (억원)",
                x=x_years,
                y=metrics_5y["operating_profit_eok"],
                marker=dict(color=TEAL, cornerradius=4),
                hovertemplate="영업이익: %{y:,.0f}억원<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                name="당기순이익 (억원)",
                x=x_years,
                y=metrics_5y["net_income_eok"],
                mode="lines+markers",
                line=dict(color=BLUE, width=2.6, dash="dash"),
                marker=dict(size=8, color=BLUE, line=dict(width=1.5, color="#FFFFFF")),
                hovertemplate="당기순이익: %{y:,.0f}억원<extra></extra>",
            )
        )
        _apply_diag_chart_style(fig, "매출액 · 영업이익 · 당기순이익 추이 (단위: 억원)", "억원", height=350)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key="diag_gp_combo")

    with col_right:
        cur = metrics_5y.iloc[-1]
        cogs_r = cur.get("cogs_ratio_pct")
        sga_r = cur.get("sga_ratio_pct")
        opm_r = cur.get("op_margin_pct")

        # 최신 연도 원가·판관비·영업이익 비중이 모두 양수로 존재하면 설계도와 동일한 도넛 차트 + 마진 추이 탭 구성
        tab_struct, tab_trend = st.tabs(["당기 마진·비용 구조", "5년 마진·원가율 추이"])
        with tab_struct:
            if pd.notna(cogs_r) and pd.notna(sga_r) and pd.notna(opm_r) and float(opm_r) >= 0:
                fig_d = go.Figure(
                    go.Pie(
                        labels=["매출원가율", "판관비율", "영업이익률"],
                        values=[float(cogs_r), float(sga_r), float(opm_r)],
                        hole=0.62,
                        marker=dict(colors=["#CBD5E1", "#38BDF8", TEAL]),
                        textinfo="label+percent",
                        hovertemplate="%{label}: %{value:.1f}%<extra></extra>",
                    )
                )
                fig_d.update_layout(
                    height=300,
                    margin=dict(l=8, r=8, t=24, b=24),
                    showlegend=False,
                    annotations=[
                        dict(
                            text=f"영업이익률<br><b>{float(opm_r):.1f}%</b>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=14, color=NAVY),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_d, width="stretch", config=PLOTLY_CONFIG, key="diag_margin_donut")
            else:
                st.info(
                    "해당 기업은 공시 손익계산서상 매출원가·판관비를 구분 표기하지 않는 업종이거나 영업손실 구간이므로 "
                    "'5년 마진·원가율 추이' 탭에서 확인 가능한 비율만 표시합니다."
                )
                m_fig_fallback = go.Figure()
                for col_nm, lbl, clr in [
                    ("gross_margin_pct", "매출총이익률", NAVY),
                    ("op_margin_pct", "영업이익률", TEAL),
                    ("net_margin_pct", "순이익률", BLUE),
                ]:
                    if metrics_5y[col_nm].notna().any():
                        m_fig_fallback.add_trace(
                            go.Scatter(name=lbl, x=x_years, y=metrics_5y[col_nm], mode="lines+markers", line=dict(color=clr))
                        )
                _apply_diag_chart_style(m_fig_fallback, "연도별 이익률 추이 (%)", "%", height=250)
                st.plotly_chart(m_fig_fallback, width="stretch", config=PLOTLY_CONFIG, key="diag_margin_fb")

        with tab_trend:
            fig_m = go.Figure()
            series_defs = [
                ("gross_margin_pct", "매출총이익률", NAVY, "solid"),
                ("op_margin_pct", "영업이익률", TEAL, "solid"),
                ("net_margin_pct", "순이익률", BLUE, "solid"),
                ("cogs_ratio_pct", "매출원가율", "#64748B", "dot"),
                ("sga_ratio_pct", "판관비율", "#D97706", "dot"),
            ]
            for col_nm, lbl, clr, dsh in series_defs:
                if metrics_5y[col_nm].notna().any():
                    fig_m.add_trace(
                        go.Scatter(
                            name=lbl,
                            x=x_years,
                            y=metrics_5y[col_nm],
                            mode="lines+markers",
                            line=dict(color=clr, width=2.2, dash=dsh),
                            hovertemplate=f"{lbl}: %{{y:.1f}}%<extra></extra>",
                        )
                    )
            _apply_diag_chart_style(fig_m, "마진율 · 매출원가율 · 판관비율 변화 (%)", "%", height=300)
            st.plotly_chart(fig_m, width="stretch", config=PLOTLY_CONFIG, key="diag_margin_lines")


def _render_efficiency_dupont_section(metrics_5y: pd.DataFrame) -> None:
    """3. 효율성 — DuPont 3단 분해 (ROE = 순이익률 × 총자산회전율 × 재무레버리지)."""
    _section_header(3, "효율성 (DuPont ROE 분해)", "왜 ROE가 움직였나? — 순이익률 × 총자산회전율 × 재무레버리지")

    cur = metrics_5y.iloc[-1]
    roe_s = fmt_ratio_1d(cur.get("roe_pct"), "%")
    npm_s = fmt_ratio_1d(cur.get("net_margin_pct"), "%")
    ato_v = cur.get("asset_turnover")
    ato_s = f"{float(ato_v):.2f}회" if pd.notna(ato_v) else "N/A"
    lev_v = cur.get("equity_multiplier")
    lev_s = f"{float(lev_v):.2f}배" if pd.notna(lev_v) else "N/A"

    st.markdown(
        f'<div class="dupont-wrap">'
        f'<div class="dupont-box roe-main"><div class="dp-name">ROE (자기자본이익률)</div>'
        f'<div class="dp-formula">당기순이익 ÷ 자본총계</div><div class="dp-val">{roe_s}</div></div>'
        f'<div class="dupont-op">=</div>'
        f'<div class="dupont-box"><div class="dp-name">순이익률</div>'
        f'<div class="dp-formula">당기순이익 ÷ 매출액</div><div class="dp-val">{npm_s}</div></div>'
        f'<div class="dupont-op">×</div>'
        f'<div class="dupont-box"><div class="dp-name">총자산회전율</div>'
        f'<div class="dp-formula">매출액 ÷ 자산총계</div><div class="dp-val">{ato_s}</div></div>'
        f'<div class="dupont-op">×</div>'
        f'<div class="dupont-box"><div class="dp-name">재무레버리지</div>'
        f'<div class="dp-formula">자산총계 ÷ 자본총계</div><div class="dp-val">{lev_s}</div></div>'
        f"</div>",
        unsafe_allow_html=True,
    )

    st.caption(f"💡 **ROE 변동 요인 진단**: {summarize_dupont_driver(metrics_5y)}")

    x_years = [f"{int(y)}" for y in metrics_5y["year"]]
    c1, c2 = st.columns(2)
    with c1:
        fig1 = go.Figure()
        fig1.add_trace(
            go.Scatter(
                name="ROE (%)",
                x=x_years,
                y=metrics_5y["roe_pct"],
                mode="lines+markers",
                line=dict(color=NAVY, width=2.8),
                hovertemplate="ROE: %{y:.1f}%<extra></extra>",
            )
        )
        fig1.add_trace(
            go.Scatter(
                name="순이익률 (%)",
                x=x_years,
                y=metrics_5y["net_margin_pct"],
                mode="lines+markers",
                line=dict(color=TEAL, width=2.4),
                hovertemplate="순이익률: %{y:.1f}%<extra></extra>",
            )
        )
        _apply_diag_chart_style(fig1, "ROE 및 순이익률 추이 (%)", "%", height=300)
        st.plotly_chart(fig1, width="stretch", config=PLOTLY_CONFIG, key="diag_dupont_left")

    with c2:
        fig2 = go.Figure()
        fig2.add_trace(
            go.Bar(
                name="총자산회전율 (회)",
                x=x_years,
                y=metrics_5y["asset_turnover"],
                marker=dict(color=TEAL_LIGHT, cornerradius=4),
                hovertemplate="총자산회전율: %{y:.2f}회<extra></extra>",
            )
        )
        fig2.add_trace(
            go.Scatter(
                name="재무레버리지 (배)",
                x=x_years,
                y=metrics_5y["equity_multiplier"],
                mode="lines+markers",
                line=dict(color=NAVY_MID, width=2.5),
                hovertemplate="재무레버리지: %{y:.2f}배<extra></extra>",
            )
        )
        _apply_diag_chart_style(fig2, "총자산회전율(회) · 재무레버리지(배) 추이", "배 / 회", height=300)
        st.plotly_chart(fig2, width="stretch", config=PLOTLY_CONFIG, key="diag_dupont_right")


def _render_stability_section(
    metrics_5y: pd.DataFrame, peer_table: pd.DataFrame
) -> None:
    """4. 안정성 — 부채비율·유동비율·이자보상배율을 자사 과거 추이 및 동종 중앙값과 객관 비교."""
    _section_header(4, "안정성", "고정 기준 단정 대신 자사 과거 추이 및 동종업체 중앙값과 비교")

    cur = metrics_5y.iloc[-1]
    peer_med_debt = float(peer_table["debt_ratio_pct"].dropna().median()) if (not peer_table.empty and peer_table["debt_ratio_pct"].notna().any()) else math.nan
    peer_med_curr = float(peer_table["current_ratio_pct"].dropna().median()) if (not peer_table.empty and peer_table["current_ratio_pct"].notna().any()) else math.nan
    peer_med_icr = float(peer_table["interest_coverage"].dropna().median()) if (not peer_table.empty and peer_table["interest_coverage"].notna().any()) else math.nan

    left_c, right_c = st.columns([1.05, 1.25])
    with left_c:
        stab_items = [
            (
                "부채비율 (부채총계 ÷ 자본총계)",
                cur.get("debt_ratio_pct"),
                "%",
                metrics_5y["debt_ratio_pct"],
                peer_med_debt,
                True,
            ),
            (
                "유동비율 (유동자산 ÷ 유동부채)",
                cur.get("current_ratio_pct"),
                "%",
                metrics_5y["current_ratio_pct"],
                peer_med_curr,
                False,
            ),
            (
                "이자보상배율 (영업이익 ÷ 금융비용)",
                cur.get("interest_coverage"),
                "배",
                metrics_5y["interest_coverage"],
                peer_med_icr,
                False,
            ),
        ]
        for lbl, cval, unit, h_ser, p_med, lower_better in stab_items:
            v_txt = fmt_ratio_1d(cval, unit)
            ctx_txt = build_stability_context_comment(
                lbl, unit, cval, h_ser, p_med, lower_is_lighter_burden=lower_better
            )
            st.markdown(
                f'<div class="stab-card">'
                f'<div class="stab-top"><span class="stab-name">{lbl}</span>'
                f'<span class="stab-val">{v_txt}</span></div>'
                f'<div class="stab-ctx">{ctx_txt}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )

    with right_c:
        x_years = [f"{int(y)}" for y in metrics_5y["year"]]
        fig_s = go.Figure()
        fig_s.add_trace(
            go.Scatter(
                name="자사 부채비율 (%)",
                x=x_years,
                y=metrics_5y["debt_ratio_pct"],
                mode="lines+markers",
                line=dict(color=NAVY, width=2.6),
                hovertemplate="부채비율: %{y:.1f}%<extra></extra>",
            )
        )
        fig_s.add_trace(
            go.Scatter(
                name="자사 유동비율 (%)",
                x=x_years,
                y=metrics_5y["current_ratio_pct"],
                mode="lines+markers",
                line=dict(color=TEAL, width=2.6),
                hovertemplate="유동비율: %{y:.1f}%<extra></extra>",
            )
        )
        if not math.isnan(peer_med_debt):
            fig_s.add_hline(
                y=peer_med_debt,
                line_dash="dot",
                line_color=NAVY,
                annotation_text=f"동종 부채비율 중앙값 {peer_med_debt:.1f}%",
                annotation_position="top left",
            )
        if not math.isnan(peer_med_curr):
            fig_s.add_hline(
                y=peer_med_curr,
                line_dash="dot",
                line_color=TEAL,
                annotation_text=f"동종 유동비율 중앙값 {peer_med_curr:.1f}%",
                annotation_position="bottom right",
            )
        _apply_diag_chart_style(fig_s, "자사 5개년 부채·유동비율 추이 및 동종 중앙값 비교 (%)", "%", height=315)
        st.plotly_chart(fig_s, width="stretch", config=PLOTLY_CONFIG, key="diag_stab_trend")


def _render_cashflow_ccc_section(metrics_5y: pd.DataFrame) -> None:
    """5. 현금흐름 — 순이익 vs 영업현금흐름, FCF = 영업현금흐름 - CAPEX, 회전일수·CCC."""
    _section_header(5, "현금흐름", "이익의 현금 전환 질(영업CF · FCF)과 현금전환주기(CCC)")

    x_years = [f"{int(y)}" for y in metrics_5y["year"]]
    col_l, col_r = st.columns([1.15, 1.0])

    with col_l:
        fig_cf = go.Figure()
        fig_cf.add_trace(
            go.Bar(
                name="당기순이익 (억원)",
                x=x_years,
                y=metrics_5y["net_income_eok"],
                marker=dict(color=NAVY, cornerradius=4),
                hovertemplate="당기순이익: %{y:,.0f}억원<extra></extra>",
            )
        )
        fig_cf.add_trace(
            go.Bar(
                name="영업활동현금흐름 (억원)",
                x=x_years,
                y=metrics_5y["operating_cf_eok"],
                marker=dict(color=TEAL, cornerradius=4),
                hovertemplate="영업현금흐름: %{y:,.0f}억원<extra></extra>",
            )
        )
        fig_cf.add_trace(
            go.Scatter(
                name="FCF (영업CF - CAPEX, 억원)",
                x=x_years,
                y=metrics_5y["fcf_eok"],
                mode="lines+markers",
                line=dict(color=BLUE, width=2.5),
                hovertemplate="FCF: %{y:,.0f}억원<extra></extra>",
            )
        )
        _apply_diag_chart_style(fig_cf, "당기순이익 vs 영업현금흐름 및 FCF 추이 (단위: 억원)", "억원", height=345)
        st.plotly_chart(fig_cf, width="stretch", config=PLOTLY_CONFIG, key="diag_cf_bar")

    with col_r:
        cur = metrics_5y.iloc[-1]
        ccc_s = fmt_ratio_1d(cur.get("ccc_days"), "일")
        dio_s = fmt_ratio_1d(cur.get("dio_days"), "일")
        dso_s = fmt_ratio_1d(cur.get("dso_days"), "일")
        dpo_v = cur.get("dpo_days")
        dpo_s = f"-{float(dpo_v):,.1f}일" if pd.notna(dpo_v) else "N/A"

        st.markdown(
            f'<div style="font-size:0.88rem; font-weight:700; color:#0B2545;">'
            f'당기 운전자본 회전일수 및 현금전환주기 (CCC = 재고 + 매출채권 - 매입채무)</div>'
            f'<div class="ccc-row">'
            f'<div class="ccc-tile main"><div class="ccc-lbl">CCC (현금전환주기)</div><div class="ccc-num">{ccc_s}</div></div>'
            f'<div class="ccc-tile"><div class="ccc-lbl">재고자산 회전(DIO)</div><div class="ccc-num">{dio_s}</div></div>'
            f'<div class="ccc-tile"><div class="ccc-lbl">매출채권 회전(DSO)</div><div class="ccc-num">{dso_s}</div></div>'
            f'<div class="ccc-tile"><div class="ccc-lbl">매입채무 회전(-DPO)</div><div class="ccc-num">{dpo_s}</div></div>'
            f"</div>",
            unsafe_allow_html=True,
        )

        if metrics_5y[["dio_days", "dso_days", "dpo_days"]].notna().any().any():
            fig_ccc = go.Figure()
            for c_nm, lbl, clr in [
                ("ccc_days", "현금전환주기(CCC)", NAVY),
                ("dio_days", "재고자산(DIO)", TEAL),
                ("dso_days", "매출채권(DSO)", BLUE),
                ("dpo_days", "매입채무(DPO)", "#94A3B8"),
            ]:
                if metrics_5y[c_nm].notna().any():
                    fig_ccc.add_trace(
                        go.Scatter(
                            name=lbl,
                            x=x_years,
                            y=metrics_5y[c_nm],
                            mode="lines+markers",
                            line=dict(color=clr, width=2.4 if c_nm == "ccc_days" else 1.8),
                            hovertemplate=f"{lbl}: %{{y:.1f}}일<extra></extra>",
                        )
                    )
            _apply_diag_chart_style(fig_ccc, "회전일수 및 CCC 5개년 추이 (일)", "일", height=245)
            st.plotly_chart(fig_ccc, width="stretch", config=PLOTLY_CONFIG, key="diag_ccc_trend")
        else:
            st.caption("ℹ️ 재고자산·매출원가 계정 구분이 없는 서비스/금융 업종은 회전일수(CCC)가 N/A로 유지됩니다.")


def _render_peer_comparison_section(
    api_key: str,
    target_info: Dict[str, str],
    metrics_5y: pd.DataFrame,
    universe_df: pd.DataFrame,
    corp_dir: pd.DataFrame,
    target_year: int,
    reprt_code: str,
    fs_div: str,
) -> pd.DataFrame:
    """6. 동종업체 비교 — 동일 업종 3~5개사 선택, 매출 성장률 vs ROE 산점도(크기=매출액), 주요 비율 히트맵."""
    _section_header(6, "동종업체 비교", "같은 업종 3~5개 기업과의 상대적 위치 (산점도 · 재무비율 히트맵)")

    ordered_peers_df, default_labels = _recommend_same_sector_peers(
        universe_df, corp_dir, target_info["stock_code"], max_options=25, default_count=4
    )
    peer_label_to_tuple = {
        r["label"]: (str(r["corp_code"]), str(r["corp_name"]), str(r["stock_code"]))
        for _, r in ordered_peers_df.iterrows()
    }

    selected_labels = st.multiselect(
        "비교할 동종업종 회사 선택 (3~5개 권장)",
        options=list(peer_label_to_tuple.keys()),
        default=default_labels[:4],
        max_selections=5,
        key=f"diag_peers_{target_info['corp_code']}",
    )

    selected_tuples = tuple(peer_label_to_tuple[lbl] for lbl in selected_labels if lbl in peer_label_to_tuple)
    peers_raw = fetch_peers_2y_accounts(
        api_key=api_key,
        peer_corps=selected_tuples,
        target_year=target_year,
        reprt_code=reprt_code,
        fs_div=fs_div,
    )
    peer_only_tbl = compute_peer_comparison_table(peers_raw, target_year)

    # 자사 당기 행 결합
    cur = metrics_5y[metrics_5y["year"] == target_year]
    cur_row = cur.iloc[-1] if not cur.empty else metrics_5y.iloc[-1]
    self_entry = pd.DataFrame(
        [
            {
                "corp_code": target_info["corp_code"],
                "corp_name": f"★ {target_info['corp_name']} (자사)",
                "stock_code": target_info["stock_code"],
                "revenue_eok": cur_row.get("revenue_eok", math.nan),
                "revenue_growth_pct": cur_row.get("revenue_growth_pct", math.nan),
                "op_margin_pct": cur_row.get("op_margin_pct", math.nan),
                "roe_pct": cur_row.get("roe_pct", math.nan),
                "asset_turnover": cur_row.get("asset_turnover", math.nan),
                "debt_ratio_pct": cur_row.get("debt_ratio_pct", math.nan),
                "current_ratio_pct": cur_row.get("current_ratio_pct", math.nan),
                "interest_coverage": cur_row.get("interest_coverage", math.nan),
                "ocf_to_ni": cur_row.get("ocf_to_ni", math.nan),
                "fcf_eok": cur_row.get("fcf_eok", math.nan),
            }
        ]
    )
    combined = pd.concat([self_entry, peer_only_tbl], ignore_index=True)

    c_scat, c_heat = st.columns([1.05, 1.15])
    with c_scat:
        scat_df = combined.dropna(subset=["revenue_growth_pct", "roe_pct"]).copy()
        fig_sc = go.Figure()
        if not scat_df.empty:
            rev_vals = pd.to_numeric(scat_df["revenue_eok"], errors="coerce").fillna(1000.0).clip(lower=100.0)
            max_rev = float(rev_vals.max()) if float(rev_vals.max()) > 0 else 1.0
            sizes = 16.0 + 34.0 * np.sqrt(rev_vals / max_rev)

            for idx_r, (_, r) in enumerate(scat_df.iterrows()):
                is_self = r["corp_code"] == target_info["corp_code"]
                fig_sc.add_trace(
                    go.Scatter(
                        name=str(r["corp_name"]),
                        x=[float(r["revenue_growth_pct"])],
                        y=[float(r["roe_pct"])],
                        mode="markers+text",
                        text=[str(r["corp_name"]).replace("★ ", "").replace(" (자사)", "")],
                        textposition="top center",
                        marker=dict(
                            size=float(sizes.iloc[idx_r]),
                            color=TEAL if is_self else NAVY_MID,
                            opacity=0.92 if is_self else 0.65,
                            line=dict(width=2.5 if is_self else 1.0, color=NAVY if is_self else "#FFFFFF"),
                        ),
                        hovertemplate=(
                            f"<b>{r['corp_name']}</b><br>"
                            f"매출 성장률: %{{x:.1f}}%<br>ROE: %{{y:.1f}}%<br>"
                            f"매출액: {fmt_num_eok(r['revenue_eok'])}<extra></extra>"
                        ),
                    )
                )
            med_x = float(scat_df["revenue_growth_pct"].median())
            med_y = float(scat_df["roe_pct"].median())
            fig_sc.add_vline(x=med_x, line_dash="dot", line_color="#94A3B8")
            fig_sc.add_hline(
                y=med_y,
                line_dash="dot",
                line_color="#94A3B8",
                annotation_text=f"동종 중앙값 (성장 {med_x:.1f}% · ROE {med_y:.1f}%)",
                annotation_position="bottom right",
            )
        _apply_diag_chart_style(fig_sc, "매출 성장률(%) vs ROE(%) — 점 크기: 매출액", "ROE (%)", height=360)
        fig_sc.update_xaxes(title_text="매출 성장률 (%)")
        fig_sc.update_layout(showlegend=False)
        st.plotly_chart(fig_sc, width="stretch", config=PLOTLY_CONFIG, key="diag_peer_scatter")

    with c_heat:
        # 히트맵 행: 자사 + 동종업체 + 동종 중앙값
        hm_cols = [
            ("revenue_growth_pct", "성장(매출성장률)", "%", True),
            ("op_margin_pct", "수익(영업이익률)", "%", True),
            ("roe_pct", "효율(ROE)", "%", True),
            ("debt_ratio_pct", "안정(부채비율)", "%", False),
            ("ocf_to_ni", "현금(영업CF/순이익)", "배", True),
        ]
        hm_df = combined.copy()
        if not peer_only_tbl.empty:
            med_row: Dict[str, Any] = {"corp_name": "동종 중앙값"}
            for c_key, _, _, _ in hm_cols:
                med_row[c_key] = peer_only_tbl[c_key].dropna().median() if peer_only_tbl[c_key].notna().any() else math.nan
            hm_df = pd.concat([hm_df, pd.DataFrame([med_row])], ignore_index=True)

        y_names = hm_df["corp_name"].tolist()[::-1]
        hm_rev = hm_df.iloc[::-1].reset_index(drop=True)
        x_titles = [lbl for _, lbl, _, _ in hm_cols]

        z_norm: List[List[Optional[float]]] = []
        text_mat: List[List[str]] = []
        for c_idx, (c_key, _, unit, higher_is_higher_score) in enumerate(hm_cols):
            col_s = pd.to_numeric(hm_rev[c_key], errors="coerce")
            valid = col_s.dropna()
            c_min = float(valid.min()) if not valid.empty else 0.0
            c_max = float(valid.max()) if not valid.empty else 1.0
            span = (c_max - c_min) if c_max > c_min else 1.0

            col_norm_vals: List[Optional[float]] = []
            col_txts: List[str] = []
            for v in col_s:
                if pd.isna(v):
                    col_norm_vals.append(None)
                    col_txts.append("N/A")
                else:
                    fv = float(v)
                    norm = (fv - c_min) / span
                    if not higher_is_higher_score:
                        norm = 1.0 - norm
                    col_norm_vals.append(norm)
                    col_txts.append(f"{fv:,.1f}{unit}")
            z_norm.append(col_norm_vals)
            text_mat.append(col_txts)

        # 전치: rows=기업, cols=지표
        z_rows = [list(r) for r in zip(*z_norm)]
        t_rows = [list(r) for r in zip(*text_mat)]

        fig_hm = go.Figure(
            data=go.Heatmap(
                z=z_rows,
                x=x_titles,
                y=y_names,
                text=t_rows,
                texttemplate="%{text}",
                textfont=dict(size=11.5),
                colorscale=[
                    [0.0, "#EFF6FF"],
                    [0.5, "#5EEAD4"],
                    [1.0, "#0B2545"],
                ],
                showscale=True,
                colorbar=dict(
                    title="상대 위치",
                    tickvals=[0.05, 0.95],
                    ticktext=["낮음", "높음"],
                    thickness=12,
                    len=0.8,
                ),
                hovertemplate="<b>%{y}</b><br>%{x}: %{text}<extra></extra>",
            )
        )
        _apply_diag_chart_style(fig_hm, "주요 재무비율 상대 위치 히트맵 (부채비율은 낮을수록 진함)", "", height=360)
        st.plotly_chart(fig_hm, width="stretch", config=PLOTLY_CONFIG, key="diag_peer_heatmap")

    return combined


def _render_raw_data_section(
    raw_rows_by_year: Dict[int, List[Dict[str, Any]]],
    corp_info: Dict[str, str],
    reprt_code: str,
    fs_div: str,
    quarter_standalone: bool,
) -> None:
    """7. 원본 데이터 — 재무상태표·손익계산서·현금흐름표 표, 계정명 검색, 단위·연결/별도·출처 DART 명시."""
    _section_header(7, "원본 데이터", "DART 공시 원문 계정 조회 및 검색")

    s_col1, s_col2 = st.columns([2.2, 1.0])
    with s_col1:
        kw = st.text_input(
            "계정명 또는 XBRL 표준계정ID 검색",
            value="",
            placeholder="예: 매출액, 자산총계, 영업활동, ifrs-full_Revenue",
            key=f"raw_search_{corp_info['corp_code']}",
            label_visibility="collapsed",
        )
    with s_col2:
        fs_txt = "연결재무제표 (CFS)" if fs_div == "CFS" else "별도재무제표 (OFS)"
        st.caption(f"현재 표시 기준: **{fs_txt}** · **{REPRT_CODE_LABELS.get(reprt_code, reprt_code)}**")

    tab_bs, tab_is, tab_cf = st.tabs(["재무상태표 (BS)", "손익계산서 (IS·CIS)", "현금흐름표 (CF)"])
    for tab_obj, sj_cat, sj_kor in [
        (tab_bs, "BS", "재무상태표"),
        (tab_is, "IS", "손익계산서"),
        (tab_cf, "CF", "현금흐름표"),
    ]:
        with tab_obj:
            piv = build_raw_statement_pivot(
                raw_rows_by_year=raw_rows_by_year,
                sj_category=sj_cat,
                reprt_code=reprt_code,
                quarter_standalone=quarter_standalone,
                search_keyword=kw,
            )
            if piv.empty:
                st.info(f"조건에 일치하는 {sj_kor} 원본 계정이 없습니다.")
            else:
                disp = piv.copy()
                yr_cols = [c for c in disp.columns if c.endswith("년")]
                for yc in yr_cols:
                    disp[yc] = disp[yc].apply(
                        lambda v: "-" if pd.isna(v) else f"{float(v):,.0f}"
                    )
                st.dataframe(disp, hide_index=True, width="stretch")

            st.caption(
                f"📋 **단위**: 억원 (결측값은 0으로 대체하지 않고 `-` 표기) · "
                f"**구분**: {fs_txt} · **고유번호(corp_code)**: `{corp_info['corp_code']}` · "
                f"**출처**: 금융감독원 전자공시시스템 (Open DART `fnlttSinglAcntAll`)"
            )


def render_dart_diagnosis_page(
    api_key: str,
    universe_df: pd.DataFrame,
    default_base_year: int,
) -> None:
    """'재무제표 기준' 버튼 선택 시 실행되는 DART 재무 진단 대시보드 메인 렌더러."""
    st.markdown(DIAGNOSIS_CSS, unsafe_allow_html=True)

    # 1) 상단 브랜드 배너 (설계도 상단 타이틀 & 부제 그대로)
    st.markdown(
        """
        <div class="diag-hero">
            <div class="diag-brand-row">
                <div>
                    <h1 class="diag-title">DART 재무 진단 대시보드</h1>
                    <div class="diag-subtitle">
                        <span class="diag-accent-bar"></span>
                        <span>재무제표 나열이 아니라, 네 가지 질문에 답하는 구조</span>
                    </div>
                </div>
                <div class="diag-chip-group">
                    <span class="diag-chip teal">● 성장 · 효율</span>
                    <span class="diag-chip">● 안정 · 현금</span>
                    <span class="diag-chip">금융감독원 전자공시 Open DART</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not api_key:
        st.warning(
            "현재 배포 서버(Streamlit Cloud)의 **Secrets**에 `DART_API_KEY`가 아직 등록되지 않았습니다. "
            "(보안 규칙상 로컬 `.env` 파일은 GitHub에 업로드되지 않습니다.)"
        )
        inline_key = st.text_input(
            "📱 모바일/웹 임시 인증키 바로 입력 (또는 Streamlit Cloud → Settings → Secrets에 등록)",
            value="",
            type="password",
            placeholder="40자리 Open DART API 인증키 붙여넣기",
            key="diag_inline_mobile_api_key",
        ).strip()
        if inline_key:
            api_key = inline_key
        else:
            st.caption(
                "영구 적용 방법: **share.streamlit.io → 해당 앱 우측 `⋮` → Settings → Secrets**에 "
                "`DART_API_KEY = \"발급받은_40자리_키\"` 를 저장하면 모바일 접속 시마다 자동 연결됩니다."
            )
            return

    with st.spinner("Open DART 상장기업 고유번호(corp_code) 디렉터리를 확인하는 중..."):
        try:
            corp_dir = fetch_corp_directory(api_key)
        except Exception as exc:
            st.error(f"Open DART 고유번호 목록 조회에 실패했습니다: {exc}")
            return

    if corp_dir.empty:
        st.error("조회된 DART 상장사 고유번호 목록이 없습니다.")
        return

    # 2) 컨트롤 바: 대상 회사 검색(기본: 삼성전자 005930), 기준 연도(최근 5년), 보고서, 연결/별도 선택
    corp_dir = corp_dir.copy()
    corp_dir["display_label"] = corp_dir.apply(
        lambda r: f"{r['corp_name']} ({r['stock_code']})", axis=1
    )
    all_labels = corp_dir["display_label"].tolist()
    default_idx = next(
        (i for i, r in corp_dir.iterrows() if r["stock_code"] == "005930"),
        0,
    )

    ctl_c1, ctl_c2, ctl_c3, ctl_c4 = st.columns([2.1, 1.0, 1.15, 1.05])
    with ctl_c1:
        selected_corp_label = st.selectbox(
            "대상 회사 (회사명 또는 종목코드 검색)",
            options=all_labels,
            index=int(default_idx),
            key="diag_target_company_select",
        )
    with ctl_c2:
        now_yr = pd.Timestamp.now().year
        yr_opts = [now_yr - i for i in range(0, 6)]
        def_yr = default_base_year if default_base_year in yr_opts else yr_opts[1]
        end_year = st.selectbox(
            "기준 회계연도 (최근 5년)",
            options=yr_opts,
            index=yr_opts.index(def_yr),
            key="diag_end_year",
        )
    with ctl_c3:
        reprt_code = st.selectbox(
            "보고서 유형",
            options=list(REPRT_CODE_LABELS.keys()),
            format_func=lambda k: REPRT_CODE_LABELS[k],
            index=0,
            key="diag_reprt_code",
        )
    with ctl_c4:
        fs_div = st.selectbox(
            "재무제표 기준",
            options=["CFS", "OFS"],
            format_func=lambda x: "연결재무제표 (CFS)" if x == "CFS" else "별도재무제표 (OFS)",
            index=0,
            key="diag_fs_div",
        )

    quarter_standalone = False
    if reprt_code != "11011":
        q_mode = st.radio(
            "분·반기 손익 및 현금흐름 집계 기준",
            options=["누적 기준 (연초~당분기 누적)", "단일 분기 (최근 3개월 실적 · 현금흐름 누적차감 변환)"],
            index=0,
            horizontal=True,
            key="diag_interim_mode",
        )
        quarter_standalone = "단일 분기" in q_mode

    target_info = resolve_corp_info(corp_dir, selected_corp_label)
    if not target_info:
        st.error("선택한 회사의 8자리 DART 고유번호(corp_code)를 찾을 수 없습니다.")
        return

    # 최근 5년의 첫 해 매출 성장률(%)까지 산출하기 위해 직전 기저 연도 포함 총 6개년을 조회한 뒤 최근 5년을 표시
    fetch_years = tuple(range(int(end_year) - 5, int(end_year) + 1))
    display_years_set = set(range(int(end_year) - 4, int(end_year) + 1))

    with st.spinner(
        f"{target_info['corp_name']} (고유번호 {target_info['corp_code']}) 최근 5개년 DART 재무제표를 분석하는 중..."
    ):
        bundle = fetch_company_5y_diagnosis_data(
            api_key=api_key,
            corp_code=target_info["corp_code"],
            years=fetch_years,
            reprt_code=reprt_code,
            fs_div=fs_div,
            quarter_standalone=quarter_standalone,
        )

    # API 응답 오류(status != "000") 안내 (기저 연도 제외, 실제 5년 표시 구간 오류만 표시)
    disp_errors = {
        yr: msg for yr, msg in bundle["errors_by_year"].items() if yr in display_years_set
    }
    if disp_errors and bundle["core_df"].empty:
        err_lines = " / ".join(f"{yr}년: {msg}" for yr, msg in sorted(disp_errors.items()))
        st.error(
            f"선택한 조건의 DART 공시 재무제표를 불러오지 못했습니다 — {err_lines}\n\n"
            "연결재무제표(CFS) 미작성 기업인 경우 **별도재무제표(OFS)**로 변경하거나 기준 회계연도를 조정해 주세요."
        )
        return
    elif disp_errors:
        err_lines = " · ".join(f"{yr}년 {msg}" for yr, msg in sorted(disp_errors.items()))
        st.caption(f"ℹ️ 일부 연도 미공시 안내: {err_lines}")

    all_metrics = compute_diagnosis_metrics(bundle["core_df"])
    metrics_5y = all_metrics[all_metrics["year"].isin(display_years_set)].reset_index(drop=True)
    if metrics_5y.empty:
        st.warning("표시 가능한 최근 5개년 재무 데이터가 없습니다. 기준 회계연도를 1년 이전으로 선택해 보세요.")
        return

    actual_latest_year = int(metrics_5y["year"].iloc[-1])
    cur = metrics_5y.iloc[-1]

    # 3) 상단 4대 핵심 질문 진단 카드 (설계도 상단 1~4번 배너 카드)
    q1_live = f"매출 성장률 {fmt_ratio_1d(cur.get('revenue_growth_pct'), '%')} · 영업이익률 {fmt_ratio_1d(cur.get('op_margin_pct'), '%')}"
    ato_v = cur.get("asset_turnover")
    ato_txt = f"{float(ato_v):.2f}회" if pd.notna(ato_v) else "N/A"
    q2_live = f"ROE {fmt_ratio_1d(cur.get('roe_pct'), '%')} · 총자산회전율 {ato_txt}"
    q3_live = f"부채비율 {fmt_ratio_1d(cur.get('debt_ratio_pct'), '%')} · 유동비율 {fmt_ratio_1d(cur.get('current_ratio_pct'), '%')}"
    q4_live = f"영업CF/순이익 {fmt_ratio_1d(cur.get('ocf_to_ni'), '배')} · FCF {fmt_num_eok(cur.get('fcf_eok'))}"

    st.markdown(
        f'<div class="q4-grid">'
        f'<div class="q4-card">'
        f'<div class="q4-top"><span class="q4-num">1</span><span class="q4-question">잘 벌고 있나?</span></div>'
        f'<div class="q4-pill">성장성 · 수익성</div>'
        f'<div class="q4-desc">매출 외형이 성장하면서 본업에서 남는 이익률이 유지·개선되고 있는가?</div>'
        f'<div class="q4-live">{actual_latest_year}년: {q1_live}</div>'
        f"</div>"
        f'<div class="q4-card">'
        f'<div class="q4-top"><span class="q4-num">2</span><span class="q4-question">자본을 효율적으로 쓰나?</span></div>'
        f'<div class="q4-pill">ROE · 자산회전율</div>'
        f'<div class="q4-desc">주주 자본과 보유 자산을 굴려 얼마나 효율적으로 순이익을 만들어내는가?</div>'
        f'<div class="q4-live">{actual_latest_year}년: {q2_live}</div>'
        f"</div>"
        f'<div class="q4-card">'
        f'<div class="q4-top"><span class="q4-num">3</span><span class="q4-question">버틸 수 있나?</span></div>'
        f'<div class="q4-pill">부채 · 유동성</div>'
        f'<div class="q4-desc">과거 추이 및 동종 업계와 비교할 때 부채 부담과 단기 유동성 체력은 어떠한가?</div>'
        f'<div class="q4-live">{actual_latest_year}년: {q3_live}</div>'
        f"</div>"
        f'<div class="q4-card">'
        f'<div class="q4-top"><span class="q4-num">4</span><span class="q4-question">이익이 현금으로 들어오나?</span></div>'
        f'<div class="q4-pill">현금흐름의 질</div>'
        f'<div class="q4-desc">장부상 순이익이 실제 영업현금흐름과 잉여현금흐름(FCF)으로 유입되었는가?</div>'
        f'<div class="q4-live">{actual_latest_year}년: {q4_live}</div>'
        f"</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # account_mapping 경고(warnings) 접기 영역 표시 (임의 합산·0 대체 없이 투명 공개)
    disp_warnings = {
        yr: w_list
        for yr, w_list in bundle["warnings_by_year"].items()
        if yr in display_years_set and w_list
    }
    if disp_warnings:
        total_w = sum(len(v) for v in disp_warnings.values())
        with st.expander(
            f"⚠️ 계정 매핑 확인 필요 항목 ({len(disp_warnings)}개 연도 · 총 {total_w}건 — 임의 합산/0 대체 없이 NaN 처리됨)",
            expanded=False,
        ):
            st.caption(
                "`account_mapping.py`가 표준 계정 ID(`account_id`) 우선 탐색 후 미확인되거나 후보가 여러 개인 계정을 보류한 내역입니다."
            )
            for yr in sorted(disp_warnings.keys(), reverse=True):
                st.markdown(f"**{yr}년** — " + " / ".join(f"`{w}`" for w in disp_warnings[yr]))

    # ---------------- [섹션 1 ~ 3 렌더링] ----------------
    _render_summary_st_cards(metrics_5y, target_info["corp_code"])
    _render_growth_profitability_section(metrics_5y)
    _render_efficiency_dupont_section(metrics_5y)

    # 섹션 4(안정성)의 동종 중앙값 비교와 섹션 6(동종업체 비교)을 일관되게 연결하기 위해
    # 섹션 6의 기본/현재 선택 동종업체 데이터를 먼저 준비하거나 섹션 순서(4 -> 5 -> 6 -> 7)를 그대로 유지
    ordered_peers_df, default_peer_labels = _recommend_same_sector_peers(
        universe_df, corp_dir, target_info["stock_code"], max_options=25, default_count=4
    )
    peer_label_map = {
        r["label"]: (str(r["corp_code"]), str(r["corp_name"]), str(r["stock_code"]))
        for _, r in ordered_peers_df.iterrows()
    }
    active_peer_labels = st.session_state.get(
        f"diag_peers_{target_info['corp_code']}", default_peer_labels[:4]
    )
    active_peer_tuples = tuple(
        peer_label_map[lbl] for lbl in active_peer_labels if lbl in peer_label_map
    )
    peers_raw_for_med = fetch_peers_2y_accounts(
        api_key=api_key,
        peer_corps=active_peer_tuples,
        target_year=actual_latest_year,
        reprt_code=reprt_code,
        fs_div=fs_div,
    )
    peer_med_tbl = compute_peer_comparison_table(peers_raw_for_med, actual_latest_year)

    # ---------------- [섹션 4 ~ 7 설계도 이미지 순서 그대로 렌더링] ----------------
    _render_stability_section(metrics_5y, peer_med_tbl)
    _render_cashflow_ccc_section(metrics_5y)
    _render_peer_comparison_section(
        api_key=api_key,
        target_info=target_info,
        metrics_5y=metrics_5y,
        universe_df=universe_df,
        corp_dir=corp_dir,
        target_year=actual_latest_year,
        reprt_code=reprt_code,
        fs_div=fs_div,
    )
    raw_5y = {yr: rows for yr, rows in bundle["raw_rows_by_year"].items() if yr in display_years_set}
    _render_raw_data_section(
        raw_rows_by_year=raw_5y,
        corp_info=target_info,
        reprt_code=reprt_code,
        fs_div=fs_div,
        quarter_standalone=quarter_standalone,
    )
