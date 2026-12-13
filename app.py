import io
import os
import re
import ssl
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import FinanceDataReader as fdr
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter

# .env 환경변수 로드
load_dotenv()

# 페이지 기본 설정 (initial_sidebar_state="auto": 데스크톱은 펼침, 모바일 화면은 자동 접힘)
st.set_page_config(
    page_title="국내 업종별 Top 3 재무제표 분석 대시보드",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="auto",
)

# ---------------------------------------------------------------------------
# 스타일 정의 (데스크톱 & 모바일 반응형 미니멀 디자인)
# ---------------------------------------------------------------------------
CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.8rem;
        padding-bottom: 3rem;
        max-width: 1280px;
    }
    .app-header {
        border-bottom: 1px solid #E2E8F0;
        padding-bottom: 1.05rem;
        margin-bottom: 1.25rem;
    }
    .app-title {
        font-size: 1.62rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.02em;
        line-height: 1.32;
        margin: 0;
        word-break: keep-all;
    }
    .app-subtitle {
        font-size: 0.91rem;
        color: #64748B;
        margin-top: 0.32rem;
        line-height: 1.48;
        word-break: keep-all;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.42rem;
        margin-top: 0.72rem;
    }
    .status-badge {
        display: inline-flex;
        align-items: center;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 500;
        border: 1px solid #E2E8F0;
        background-color: #F8FAFC;
        color: #334155;
    }
    .status-badge.live {
        background-color: #EFF6FF;
        border-color: #BFDBFE;
        color: #1D4ED8;
    }
    .status-badge.preview {
        background-color: #FFFBEB;
        border-color: #FDE68A;
        color: #B45309;
    }
    .status-badge.mobile-tip {
        display: none;
        background-color: #F1F5F9;
        border-color: #CBD5E1;
        color: #475569;
    }
    .top-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1.12rem 1.18rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        height: 100%;
        overflow: visible;
    }
    .top-card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.4rem;
        margin-bottom: 0.48rem;
    }
    .rank-pill {
        display: inline-block;
        padding: 0.16rem 0.56rem;
        border-radius: 6px;
        font-size: 0.75rem;
        font-weight: 700;
        background: #EFF6FF;
        color: #1E40AF;
        white-space: nowrap;
    }
    .mkt-tag {
        font-size: 0.74rem;
        color: #64748B;
        font-weight: 500;
    }
    .corp-title {
        font-size: 1.15rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0.12rem 0 0.16rem 0;
        line-height: 1.3;
    }
    .corp-code {
        font-size: 0.8rem;
        font-weight: 400;
        color: #64748B;
        margin-left: 0.3rem;
    }
    .marcap-val {
        font-size: 1.3rem;
        font-weight: 700;
        color: #1E3A8A;
        margin: 0.35rem 0 0.2rem 0;
    }
    .meta-line {
        font-size: 0.79rem;
        color: #64748B;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .card-index-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-top: 0.72rem;
        padding-top: 0.62rem;
        border-top: 1px solid #F1F5F9;
        font-size: 0.73rem;
        font-weight: 600;
        color: #64748B;
    }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.42rem;
        margin-top: 0.42rem;
        overflow: visible;
    }
    .kpi-cell {
        position: relative;
        background: #F8FAFC;
        border: 1px solid #EEF2F6;
        border-radius: 8px;
        padding: 0.44rem 0.48rem;
        min-width: 0;
        cursor: help;
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    .kpi-cell:hover {
        border-color: #93C5FD;
        box-shadow: 0 2px 6px rgba(37, 99, 235, 0.08);
        z-index: 60;
    }
    .kpi-cell.highlight {
        background: #EFF6FF;
        border-color: #DBEAFE;
    }
    .kpi-cell.highlight:hover {
        border-color: #60A5FA;
    }
    .kpi-label {
        font-size: 0.69rem;
        color: #64748B;
        font-weight: 500;
        margin-bottom: 0.1rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .kpi-cell.highlight .kpi-label {
        color: #1E40AF;
        font-weight: 600;
    }
    .kpi-val {
        font-size: 0.88rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.01em;
        line-height: 1.25;
        word-break: keep-all;
    }
    .kpi-delta {
        display: inline-block;
        font-size: 0.66rem;
        font-weight: 600;
        margin-left: 0.12rem;
    }
    /* 기업별 상세 재무지수 요약 반응형 그리드 (데스크톱 6열 -> 태블릿 3열 -> 모바일 2열) */
    .detail-metric-grid {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 0.55rem;
        margin: 0.45rem 0 0.85rem 0;
        overflow: visible;
    }
    .detail-metric-card {
        position: relative;
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.65rem 0.78rem;
        min-width: 0;
        cursor: help;
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    .detail-metric-card:hover {
        border-color: #93C5FD;
        box-shadow: 0 2px 8px rgba(37, 99, 235, 0.09);
        z-index: 60;
    }
    .detail-metric-card.primary {
        background: #EFF6FF;
        border-color: #BFDBFE;
    }
    .detail-metric-card.primary:hover {
        border-color: #60A5FA;
    }

    /* Streamlit 래퍼 컨테이너 밖으로도 팝업창이 잘리지 않고 최상단에 뜨도록 보장 */
    div[data-testid="stColumn"],
    div[data-testid="stElementContainer"],
    div[data-testid="stMarkdown"],
    div[data-testid="stMarkdownContainer"] {
        overflow: visible !important;
    }
    div[data-testid="stElementContainer"]:hover,
    div[data-testid="stColumn"]:hover {
        z-index: 999 !important;
    }

    /* 마우스 호버 시에만 뜨는 별도 재무지수 설명 팝업창 */
    .idx-tooltip {
        visibility: hidden;
        opacity: 0;
        pointer-events: none;
        position: absolute;
        bottom: calc(100% + 10px);
        left: 50%;
        transform: translateX(-50%) translateY(4px);
        width: 245px;
        background: #0F172A;
        color: #F8FAFC;
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 0.68rem 0.78rem;
        box-shadow: 0 12px 28px rgba(15, 23, 42, 0.25);
        z-index: 9999;
        transition: opacity 0.14s ease, transform 0.14s ease, visibility 0.14s ease;
        text-align: left;
        white-space: normal;
        word-break: keep-all;
    }
    .idx-tooltip::after {
        content: "";
        position: absolute;
        top: 100%;
        left: 50%;
        transform: translateX(-50%);
        border-width: 6px;
        border-style: solid;
        border-color: #0F172A transparent transparent transparent;
    }
    .kpi-cell:hover .idx-tooltip,
    .detail-metric-card:hover .idx-tooltip {
        visibility: visible;
        opacity: 1;
        transform: translateX(-50%) translateY(0);
    }
    /* 카드 좌·우 끝 셀은 팝업창이 잘리지 않도록 좌/우 정렬 */
    .kpi-grid > .kpi-cell:nth-child(3n+1) .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:first-child .idx-tooltip {
        left: 0;
        transform: translateX(0) translateY(4px);
    }
    .kpi-grid > .kpi-cell:nth-child(3n+1):hover .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:first-child:hover .idx-tooltip {
        transform: translateX(0) translateY(0);
    }
    .kpi-grid > .kpi-cell:nth-child(3n+1) .idx-tooltip::after,
    .detail-metric-grid > .detail-metric-card:first-child .idx-tooltip::after {
        left: 26px;
        transform: none;
    }
    .kpi-grid > .kpi-cell:nth-child(3n) .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:last-child .idx-tooltip {
        left: auto;
        right: 0;
        transform: translateX(0) translateY(4px);
    }
    .kpi-grid > .kpi-cell:nth-child(3n):hover .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:last-child:hover .idx-tooltip {
        transform: translateX(0) translateY(0);
    }
    .kpi-grid > .kpi-cell:nth-child(3n) .idx-tooltip::after,
    .detail-metric-grid > .detail-metric-card:last-child .idx-tooltip::after {
        left: auto;
        right: 26px;
        transform: none;
    }
    .tt-title {
        font-size: 0.78rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: 0.24rem;
    }
    .tt-formula {
        display: inline-block;
        font-size: 0.68rem;
        font-weight: 600;
        color: #93C5FD;
        background: rgba(59, 130, 246, 0.16);
        border: 1px solid rgba(147, 197, 253, 0.25);
        border-radius: 5px;
        padding: 0.1rem 0.4rem;
        margin-bottom: 0.34rem;
    }
    .tt-desc {
        font-size: 0.73rem;
        font-weight: 400;
        color: #E2E8F0;
        line-height: 1.45;
    }
    .dm-label {
        font-size: 0.74rem;
        color: #64748B;
        font-weight: 500;
        margin-bottom: 0.22rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .detail-metric-card.primary .dm-label {
        color: #1E40AF;
        font-weight: 600;
    }
    .dm-val {
        font-size: 1.08rem;
        font-weight: 700;
        color: #0F172A;
        line-height: 1.25;
    }
    .dm-delta {
        font-size: 0.73rem;
        font-weight: 600;
        margin-top: 0.18rem;
    }
    .section-title {
        font-size: 1.06rem;
        font-weight: 700;
        color: #0F172A;
        margin: 1.5rem 0 0.58rem 0;
        letter-spacing: -0.01em;
        line-height: 1.38;
        word-break: keep-all;
    }
    .notice-box {
        background-color: #F8FAFC;
        border-left: 3px solid #2563EB;
        border-top: 1px solid #E2E8F0;
        border-right: 1px solid #E2E8F0;
        border-bottom: 1px solid #E2E8F0;
        padding: 0.8rem 1rem;
        border-radius: 8px;
        font-size: 0.85rem;
        color: #334155;
        margin: 0.35rem 0 0.35rem 0;
        line-height: 1.55;
        word-break: keep-all;
    }
    .summary-box {
        background-color: #FFFFFF;
        border: 1px solid #DBEAFE;
        border-top: 3px solid #1D4ED8;
        border-radius: 10px;
        padding: 0.95rem 1.15rem;
        font-size: 0.85rem;
        color: #1E293B;
        margin: 0.9rem 0 1.1rem 0;
        line-height: 1.62;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        word-break: keep-all;
    }
    .report-header {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 0.4rem;
        padding-bottom: 0.55rem;
        margin-bottom: 0.6rem;
        border-bottom: 1px solid #EFF6FF;
    }
    .summary-tag {
        display: inline-flex;
        align-items: center;
        font-size: 0.78rem;
        font-weight: 700;
        color: #1E40AF;
        background: #EFF6FF;
        border: 1px solid #BFDBFE;
        border-radius: 6px;
        padding: 0.15rem 0.55rem;
    }
    .report-meta {
        font-size: 0.75rem;
        color: #64748B;
        font-weight: 500;
    }
    .report-body {
        display: flex;
        flex-direction: column;
        gap: 0.42rem;
    }
    .report-item {
        font-size: 0.84rem;
        color: #334155;
        line-height: 1.6;
    }
    .report-label {
        font-weight: 700;
        color: #1E3A8A;
        margin-right: 0.35rem;
    }
    /* 탭 터치 영역, 넉넉한 여백 및 탭 간 '|' 구분선 표시 (Streamlit 구버전 button & 신버전 div[role="tab"] 모두 호환) */
    div[data-testid="stTabs"] [role="tablist"] {
        gap: 2.4rem !important;
        overflow-x: auto;
        overflow-y: hidden;
        white-space: nowrap;
        -webkit-overflow-scrolling: touch;
        scrollbar-width: none;
    }
    div[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar {
        display: none;
    }
    div[data-testid="stTabs"] [role="tab"] {
        position: relative !important;
        font-weight: 600 !important;
        font-size: 0.96rem !important;
        min-height: 42px;
        padding-left: 0.35rem !important;
        padding-right: 0.35rem !important;
        overflow: visible !important;
    }
    div[data-testid="stTabs"] [role="tab"]:not(:last-child)::after {
        content: "|";
        position: absolute;
        right: -1.2rem;
        top: 50%;
        transform: translate(50%, -50%);
        color: #CBD5E1;
        font-weight: 400;
        font-size: 0.92rem;
        pointer-events: none;
        z-index: 2;
    }

    /* ---------------- 태블릿 반응형 (<= 960px) ---------------- */
    @media (max-width: 960px) {
        .detail-metric-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr));
        }
    }

    /* ---------------- 모바일 반응형 (<= 768px) ---------------- */
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1rem !important;
            padding-left: 0.8rem !important;
            padding-right: 0.8rem !important;
            padding-bottom: 2.4rem !important;
        }
        .app-header {
            padding-bottom: 0.85rem;
            margin-bottom: 0.95rem;
        }
        .app-title {
            font-size: 1.24rem;
        }
        .app-subtitle {
            font-size: 0.81rem;
            margin-top: 0.28rem;
        }
        .badge-row {
            gap: 0.32rem;
            margin-top: 0.58rem;
        }
        .status-badge {
            font-size: 0.7rem;
            padding: 0.16rem 0.52rem;
        }
        .status-badge.mobile-tip {
            display: inline-flex;
        }
        div[data-testid="stTabs"] [role="tablist"] {
            gap: 1.3rem !important;
        }
        div[data-testid="stTabs"] [role="tab"] {
            flex: 1 1 auto;
            justify-content: center;
            font-size: 0.86rem !important;
            padding-left: 0.25rem !important;
            padding-right: 0.25rem !important;
            min-height: 40px;
        }
        div[data-testid="stTabs"] [role="tab"]:not(:last-child)::after {
            right: -0.65rem;
        }
        .top-card {
            padding: 0.95rem 1rem;
            margin-bottom: 0.35rem;
        }
        .corp-title {
            font-size: 1.06rem;
        }
        .marcap-val {
            font-size: 1.18rem;
            margin: 0.26rem 0 0.16rem 0;
        }
        .meta-line {
            white-space: normal;
            line-height: 1.4;
        }
        .section-title {
            font-size: 0.97rem;
            margin: 1.2rem 0 0.48rem 0;
        }
        .notice-box {
            font-size: 0.8rem;
            padding: 0.7rem 0.85rem;
        }
        .summary-box {
            font-size: 0.8rem;
            padding: 0.8rem 0.9rem;
        }
        .report-item {
            font-size: 0.8rem;
            line-height: 1.55;
        }
        .detail-metric-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 0.45rem;
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n+1) .idx-tooltip {
            left: 0;
            right: auto;
            transform: translateX(0) translateY(4px);
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n+1):hover .idx-tooltip {
            transform: translateX(0) translateY(0);
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n+1) .idx-tooltip::after {
            left: 24px;
            right: auto;
            transform: none;
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n) .idx-tooltip {
            left: auto;
            right: 0;
            transform: translateX(0) translateY(4px);
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n):hover .idx-tooltip {
            transform: translateX(0) translateY(0);
        }
        .detail-metric-grid > .detail-metric-card:nth-child(2n) .idx-tooltip::after {
            left: auto;
            right: 24px;
            transform: none;
        }
        .idx-tooltip {
            width: 220px;
        }
        .detail-metric-card {
            padding: 0.56rem 0.65rem;
        }
        .dm-val {
            font-size: 0.96rem;
        }
    }

    /* ---------------- 소형 모바일 화면 (<= 380px) ---------------- */
    @media (max-width: 380px) {
        .kpi-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
        .app-title {
            font-size: 1.14rem;
        }
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# 차트 공통 컬러 팔레트 (1위, 2위, 3위 기업 고정 색상)
COMPANY_COLORS = ["#1D4ED8", "#0D9488", "#6366F1"]

# 모바일 터치 스크롤 방해 방지 및 반응형 리사이즈용 Plotly 공통 설정
PLOTLY_CHART_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
    "scrollZoom": False,
}


def _get_stretch_kw() -> dict:
    """Streamlit 버전에 따라 width='stretch' 또는 use_container_width=True를 반환합니다."""
    try:
        ver_parts = [int(re.sub(r"\D.*", "", p) or "0") for p in st.__version__.split(".")[:2]]
        if tuple(ver_parts) >= (1, 45):
            return {"width": "stretch"}
    except Exception:
        pass
    return {"use_container_width": True}


STRETCH_KW = _get_stretch_kw()


def get_default_api_key() -> str:
    """로컬 .env 환경변수 또는 Streamlit Cloud Secrets에서 OpenDART API 키를 안전하게 불러옵니다."""
    env_key = os.getenv("DART_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        if "DART_API_KEY" in st.secrets:
            return str(st.secrets["DART_API_KEY"]).strip()
    except Exception:
        pass
    return ""


REPORT_OPTIONS = {
    "사업보고서 (연간)": "11011",
    "3분기보고서": "11014",
    "반기보고서": "11012",
    "1분기보고서": "11013",
}

CATEGORY_META = {
    "금융": {
        "label": "금융",
        "desc": "은행 · 보험 · 금융지주 · 증권",
        "is_financial": True,
    },
    "IT": {
        "label": "IT",
        "desc": "반도체 · 전자부품 · 통신장비 · 소프트웨어",
        "is_financial": False,
    },
    "AI": {
        "label": "AI",
        "desc": "AI 플랫폼 · 클라우드 · AI 소프트웨어 · 지능형 로봇",
        "is_financial": False,
    },
    "산업": {
        "label": "산업",
        "desc": "제조 · 자동차 · 이차전지 · 건설 · 중공업 · 물류",
        "is_financial": False,
    },
}

# 마우스 호버 시 별도 팝업창으로 표시할 재무제표 지수 설명 사전
INDEX_TOOLTIP_INFO: Dict[str, Tuple[str, str, str]] = {
    "ROE": (
        "ROE · 자기자본이익률",
        "당기순이익 ÷ 자기자본 × 100",
        "주주가 투자한 자기자본으로 얼마만큼의 순이익을 창출했는지 나타내는 대표 수익성 지표입니다. 높을수록 자본 효율성이 우수합니다.",
    ),
    "ROA": (
        "ROA · 총자산이익률",
        "당기순이익 ÷ 자산총계 × 100",
        "자기자본과 부채를 합친 기업의 전체 자산을 얼마나 효율적으로 운용해 순이익을 냈는지 보여줍니다.",
    ),
    "영업이익률": (
        "영업이익률",
        "영업이익 ÷ 매출액(영업수익) × 100",
        "매출 대비 본업(영업활동)에서 남긴 이익의 비중으로, 핵심 사업 경쟁력과 원가 관리 능력을 나타냅니다.",
    ),
    "순이익률": (
        "순이익률",
        "당기순이익 ÷ 매출액(영업수익) × 100",
        "이자비용·영업외손익·법인세까지 모두 차감한 뒤 최종적으로 기업에 남는 순이익의 비중입니다.",
    ),
    "부채비율": (
        "부채비율",
        "부채총계 ÷ 자본총계 × 100",
        "자기자본 대비 부채의 비율을 뜻하는 재무안정성 지표입니다. 낮을수록(통상 100~200% 이하) 재무구조가 안정적입니다.",
    ),
    "부채 · 유동비율": (
        "부채비율 · 유동비율",
        "부채÷자본 · 유동자산÷유동부채",
        "부채비율은 낮을수록 장기 재무건전성이 높고, 유동비율은 높을수록(통상 150% 이상) 단기 채무 상환 능력이 우수합니다.",
    ),
    "자기자본비율": (
        "자기자본비율",
        "자본총계 ÷ 자산총계 × 100",
        "총자산 중 상환 의무가 없는 자기자본의 비중으로, 높을수록 재무 건전성과 위기 대응 완충력이 높습니다.",
    ),
    "PER_PBR": (
        "PER · PBR (가치평가 지수)",
        "시가총액÷순이익 · 시가총액÷자본총계",
        "주가가 연간 순이익(PER) 및 순자산(PBR)의 몇 배에 거래되는지 보여주며, 낮을수록 이익·자산 대비 저평가 구간으로 해석합니다.",
    ),
}


def build_tooltip_html(key: str) -> str:
    """재무지수 셀 호버 시 표시할 별도 팝업창 HTML을 생성합니다."""
    info = INDEX_TOOLTIP_INFO.get(key)
    if not info:
        return ""
    title, formula, desc = info
    return (
        f'<div class="idx-tooltip" role="tooltip">'
        f'<div class="tt-title">{title}</div>'
        f'<div class="tt-formula">{formula}</div>'
        f'<div class="tt-desc">{desc}</div>'
        f"</div>"
    )


# ---------------------------------------------------------------------------
# OpenSSL 3 호환 HTTP 세션 (정부/공공 API TLS 호환성 확보)
# ---------------------------------------------------------------------------
class LegacyTLSAdapter(HTTPAdapter):
    """OpenSSL 3 환경에서 일부 국내 기관 서버와의 TLS 핸드셰이크 호환성을 보장합니다."""

    def init_poolmanager(self, *args, **kwargs):
        ctx = ssl.create_default_context()
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        except ssl.SSLError:
            pass
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)


def create_http_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            )
        }
    )
    session.mount("https://opendart.fss.or.kr", LegacyTLSAdapter())
    return session


# ---------------------------------------------------------------------------
# 1. 실시간 KRX 상장종목 시가총액 & 업종 동적 수집 (하드코딩 금지)
# ---------------------------------------------------------------------------
def _is_valid_krx_pair(krx_df: pd.DataFrame, desc_df: pd.DataFrame) -> bool:
    """주말·공휴일 KRX 점검 중 생성된 빈 캐시 CSV를 걸러내기 위한 유효성 검사"""
    if krx_df is None or desc_df is None or len(krx_df) < 500 or "Marcap" not in krx_df.columns:
        return False
    mcap_max = pd.to_numeric(krx_df["Marcap"], errors="coerce").fillna(0).max()
    if mcap_max <= 0:
        return False
    ind_cnt = desc_df["Industry"].notna().sum() if "Industry" in desc_df.columns else 0
    sec_cnt = desc_df["Sector"].notna().sum() if "Sector" in desc_df.columns else 0
    return (ind_cnt >= 100) or (sec_cnt >= 100)


def _fetch_fdr_cache_fallback() -> Tuple[pd.DataFrame, pd.DataFrame, str]:
    """
    주말·야간 KRX 정보데이터시스템(data.krx.co.kr) 점검 시
    FinanceDataReader 공식 KRX 캐시 저장소에서 유효한 최근 영업일 데이터를 조회합니다.
    """
    base_krx = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/krx"
    base_desc = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/desc"

    for delta in range(0, 15):
        dt_obj = datetime.now() - timedelta(days=delta)
        if dt_obj.weekday() >= 5:  # 토·일요일 스킵
            continue
        dt_str = dt_obj.strftime("%Y-%m-%d")
        try:
            krx_df = pd.read_csv(f"{base_krx}/{dt_str}.csv", dtype={"Code": str})
            desc_df = pd.read_csv(f"{base_desc}/{dt_str}.csv", dtype={"Code": str})
            krx_df = krx_df.loc[:, ~krx_df.columns.str.startswith("Unnamed")]
            desc_df = desc_df.loc[:, ~desc_df.columns.str.startswith("Unnamed")]
            if not _is_valid_krx_pair(krx_df, desc_df):
                continue
            return krx_df, desc_df, f"{dt_str} (KRX 최근 영업일 기준)"
        except Exception:
            continue
    raise RuntimeError("KRX 시가총액 및 업종 데이터를 불러올 수 없습니다.")


@st.cache_data(ttl=86400, show_spinner=False)
def load_krx_universe() -> Tuple[pd.DataFrame, str]:
    """
    FinanceDataReader의 StockListing('KRX') 및 StockListing('KRX-DESC')를 병합하여
    보통주 기준(우선주·스팩·리츠 제외) 전체 종목 및 업종 정보를 반환합니다.
    """
    try:
        krx_df = pd.DataFrame(fdr.StockListing("KRX"))
        desc_df = pd.DataFrame(fdr.StockListing("KRX-DESC"))
        if not _is_valid_krx_pair(krx_df, desc_df):
            raise ValueError("Invalid or incomplete KRX listing snapshot")
        ref_label = f"{datetime.now().strftime('%Y-%m-%d')} 실시간 KRX 기준"
    except Exception:
        krx_df, desc_df, ref_label = _fetch_fdr_cache_fallback()

    krx_df["Code"] = krx_df["Code"].astype(str).str.strip().str.zfill(6)
    desc_df["Code"] = desc_df["Code"].astype(str).str.strip().str.zfill(6)

    if "ChangesRatio" not in krx_df.columns and "ChagesRatio" in krx_df.columns:
        krx_df = krx_df.rename(columns={"ChagesRatio": "ChangesRatio"})

    desc_cols = [c for c in ["Code", "Sector", "Industry", "Products"] if c in desc_df.columns]
    merged = pd.merge(
        krx_df,
        desc_df[desc_cols].drop_duplicates(subset=["Code"]),
        on="Code",
        how="left",
    )

    merged["Marcap"] = pd.to_numeric(merged.get("Marcap"), errors="coerce").fillna(0)
    merged["Close"] = pd.to_numeric(merged.get("Close"), errors="coerce").fillna(0)
    merged["ChangesRatio"] = pd.to_numeric(merged.get("ChangesRatio"), errors="coerce").fillna(0.0)

    def _safe_str_series(df_in: pd.DataFrame, col_nm: str) -> pd.Series:
        if col_nm not in df_in.columns:
            return pd.Series("", index=df_in.index, dtype="object")
        return df_in[col_nm].astype("object").fillna("").astype(str).str.strip()

    sector_sample = merged["Sector"].dropna().astype(str).head(50) if "Sector" in merged.columns else pd.Series([], dtype=str)
    sector_is_dept = sector_sample.str.contains("기업부|소속부|SPAC", regex=True).any() or (
        "Industry" in merged.columns and merged["Industry"].notna().sum() > merged["Sector"].notna().sum()
    )
    if sector_is_dept:
        merged["SectorName"] = _safe_str_series(merged, "Industry")
        merged["ProductDesc"] = _safe_str_series(merged, "Products")
        merged["DeptName"] = _safe_str_series(merged, "Sector")
    else:
        merged["SectorName"] = _safe_str_series(merged, "Sector")
        merged["ProductDesc"] = _safe_str_series(merged, "Industry")
        merged["DeptName"] = _safe_str_series(merged, "Dept")

    if "Market" in merged.columns:
        merged = merged[merged["Market"].isin(["KOSPI", "KOSDAQ"])].copy()

    # 우선주 제외 (종목코드 끝자리가 '0'이 아닌 종목 및 우선주 패턴 제외)
    merged = merged[merged["Code"].str.len() == 6]
    merged = merged[merged["Code"].str.endswith("0")]
    merged = merged[~merged["Name"].astype(str).str.contains(r"(?:\d*우[A-C]?|\(전환\))$", regex=True, na=False)]

    # 스팩(SPAC) · 리츠(REITs) · 인프라/선박투융자 · 관리/환기종목 제외
    exclude_name_pattern = r"스팩|SPAC|기업인수목적|리츠|REIT|맥쿼리인프라|투융자|선박투자|부동산투자"
    merged = merged[~merged["Name"].astype(str).str.contains(exclude_name_pattern, case=False, regex=True, na=False)]
    merged = merged[~merged["DeptName"].str.contains(r"SPAC|스팩|관리종목|투자주의환기", case=False, regex=True, na=False)]
    merged = merged[~merged["SectorName"].str.contains(r"스팩|기업인수목적", case=False, regex=True, na=False)]

    merged = merged[merged["Marcap"] > 0].sort_values("Marcap", ascending=False).reset_index(drop=True)
    merged["OverallRank"] = merged.index + 1
    return merged, ref_label


def select_category_top3(
    universe: pd.DataFrame,
    category: str,
    include_semi_in_ai: bool = False,
) -> pd.DataFrame:
    """
    업종(SectorName) 및 주요제품(ProductDesc) 키워드 매핑을 통해
    카테고리별 시가총액 상위 3개 기업을 동적으로 추출합니다.
    """

    def matches(row: pd.Series) -> bool:
        name = str(row.get("Name") or "")
        sec = str(row.get("SectorName") or "")
        prod = str(row.get("ProductDesc") or "")
        combined = f"{sec} {prod}"

        is_pure_fin_sector = bool(re.search(r"은행|보험|증권|저축기관|여신금융|금융 지원", sec))
        is_fin_holding = (
            ("금융" in sec)
            and bool(re.search(r"금융|은행|뱅크|보험|화재|생명|해상|증권|카드|캐피탈|자산운용", f"{name} {prod}"))
            and not bool(re.search(r"시스템통합|제조|건설|화학|에너지", prod))
        )
        is_financial = is_pure_fin_sector or is_fin_holding

        if category == "금융":
            return is_financial

        if is_financial:
            return False

        is_it_sector = bool(
            re.search(
                r"반도체|전자부품|통신 및 방송 장비|컴퓨터|소프트웨어|프로그래밍|"
                r"시스템 통합|자료처리|호스팅|포털|인터넷 정보매개|정보서비스",
                sec,
            )
        )

        if category == "IT":
            return is_it_sector

        if category == "AI":
            is_ai_sw_platform = bool(
                re.search(r"소프트웨어 개발|시스템 통합|자료처리|호스팅|포털|인터넷 정보매개|정보서비스", sec)
            ) and bool(
                re.search(
                    r"AI|인공지능|클라우드|포털|인터넷 서비스|검색|플랫폼|빅데이터|"
                    r"딥러닝|머신러닝|지능형|언어모델|LLM|DX",
                    combined,
                    re.IGNORECASE,
                )
            )
            is_ai_tech_robot = bool(
                re.search(
                    r"AI|인공지능|휴머노이드|협동로봇|로봇 플랫폼|로봇 소프트웨어|NPU|HBM|딥러닝|머신러닝|Lunit",
                    prod,
                    re.IGNORECASE,
                )
            )
            is_ai_semi = include_semi_in_ai and bool(re.search(r"반도체 제조", sec))
            return is_ai_sw_platform or is_ai_tech_robot or is_ai_semi

        if category == "산업":
            if is_it_sector:
                return False
            return bool(
                re.search(
                    r"자동차|선박|항공기|철강|기계|건설|건축|토목|운송|물류|"
                    r"전동기|발전기|전기 변환|이차전지|일차전지|화학|석유|금속|시멘트",
                    sec,
                )
            )

        return False

    if universe.empty:
        empty_df = universe.copy()
        empty_df["CategoryRank"] = pd.Series(dtype=int)
        return empty_df

    mask = [bool(matches(row)) for _, row in universe.iterrows()]
    filtered = universe.loc[mask].copy()
    if filtered.empty:
        filtered["CategoryRank"] = pd.Series(dtype=int)
        return filtered
    filtered = filtered.sort_values("Marcap", ascending=False).head(3).reset_index(drop=True)
    filtered["CategoryRank"] = filtered.index + 1
    return filtered


# ---------------------------------------------------------------------------
# 2. OpenDART API 연동 (corp_code 매핑, CFS->OFS Fallback, 재무지수 산출)
# ---------------------------------------------------------------------------
class OpenDartError(Exception):
    """OpenDART API 호출 및 응답 상태 예외"""


def _parse_krw_to_eok(val: Optional[str]) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if s in ("", "-", "NaN", "nan", "None"):
        return None
    try:
        return float(s) / 1e8
    except ValueError:
        return None


def _parse_float(val: Optional[str]) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if s in ("", "-", "NaN", "nan", "None"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_dart_corp_code_map(api_key: str) -> Dict[str, str]:
    """OpenDART 고유번호(corpCode.xml) ZIP 파일을 내려받아 종목코드 -> 고유번호 매핑을 반환합니다."""
    session = create_http_session()
    url = "https://opendart.fss.or.kr/api/corpCode.xml"
    resp = session.get(url, params={"crtfc_key": api_key}, timeout=25)
    if resp.status_code != 200:
        raise OpenDartError(f"OpenDART 서버 응답 오류 (HTTP {resp.status_code})")

    bio = io.BytesIO(resp.content)
    if not zipfile.is_zipfile(bio):
        try:
            err_root = ET.fromstring(resp.content)
            status = err_root.findtext("status") or ""
            msg = err_root.findtext("message") or "알 수 없는 오류"
            raise OpenDartError(f"OpenDART 인증 오류 [{status}]: {msg}")
        except ET.ParseError as exc:
            raise OpenDartError("OpenDART 고유번호 ZIP 응답을 해석할 수 없습니다.") from exc

    bio.seek(0)
    with zipfile.ZipFile(bio) as zf:
        xml_bytes = zf.read(zf.namelist()[0])

    root = ET.fromstring(xml_bytes)
    code_map: Dict[str, Tuple[str, str]] = {}
    for item in root.findall("list"):
        stock_code = (item.findtext("stock_code") or "").strip()
        corp_code = (item.findtext("corp_code") or "").strip()
        mod_date = (item.findtext("modify_date") or "").strip()
        if len(stock_code) == 6 and corp_code:
            prev = code_map.get(stock_code)
            if prev is None or mod_date >= prev[1]:
                code_map[stock_code] = (corp_code, mod_date)

    return {k: v[0] for k, v in code_map.items()}


def _extract_accounts_from_rows(
    rows: List[dict],
    reprt_code: str,
) -> Dict[str, Optional[float]]:
    """OpenDART 계정 목록(연결 또는 별도)에서 표준 재무 항목(억 원)을 추출합니다."""
    out: Dict[str, Optional[float]] = {
        "revenue": None,
        "prev_revenue": None,
        "op_income": None,
        "prev_op_income": None,
        "net_income": None,
        "total_assets": None,
        "prev_assets": None,
        "total_liabilities": None,
        "total_equity": None,
        "prev_equity": None,
        "current_assets": None,
        "current_liabilities": None,
    }

    is_interim = reprt_code != "11011"

    for r in rows:
        sj = (r.get("sj_div") or "").strip()
        raw_nm = (r.get("account_nm") or "").strip()
        nm = re.sub(r"\s+", "", raw_nm)
        aid = (r.get("account_id") or "").strip()

        if sj in ("IS", "CIS") and is_interim and r.get("thstrm_add_amount"):
            cur_val = _parse_krw_to_eok(r.get("thstrm_add_amount"))
            prv_val = _parse_krw_to_eok(r.get("frmtrm_add_amount") or r.get("frmtrm_amount"))
        else:
            cur_val = _parse_krw_to_eok(r.get("thstrm_amount"))
            prv_val = _parse_krw_to_eok(r.get("frmtrm_amount"))

        if cur_val is None:
            continue

        if sj == "BS":
            if out["total_assets"] is None and (nm in ("자산총계", "자산합계") or aid == "ifrs-full_Assets"):
                out["total_assets"] = cur_val
                out["prev_assets"] = prv_val
            elif out["total_liabilities"] is None and (nm in ("부채총계", "부채합계") or aid == "ifrs-full_Liabilities"):
                out["total_liabilities"] = cur_val
            elif out["total_equity"] is None and (nm in ("자본총계", "자본합계") or aid == "ifrs-full_Equity"):
                out["total_equity"] = cur_val
                out["prev_equity"] = prv_val
            elif out["current_assets"] is None and (nm == "유동자산" or aid == "ifrs-full_CurrentAssets"):
                out["current_assets"] = cur_val
            elif out["current_liabilities"] is None and (nm == "유동부채" or aid == "ifrs-full_CurrentLiabilities"):
                out["current_liabilities"] = cur_val

        elif sj in ("IS", "CIS"):
            if out["revenue"] is None and (
                nm in ("매출액", "수익(매출액)", "영업수익", "매출", "순영업수익", "보험수익", "총영업수익")
                or aid in ("ifrs-full_Revenue", "dart_OperatingRevenue")
            ):
                out["revenue"] = cur_val
                out["prev_revenue"] = prv_val
            elif out["op_income"] is None and (
                nm in ("영업이익", "영업이익(손실)", "영업손익")
                or aid == "dart_OperatingIncomeLoss"
            ):
                out["op_income"] = cur_val
                out["prev_op_income"] = prv_val
            elif out["net_income"] is None and (
                nm in (
                    "당기순이익",
                    "당기순이익(손실)",
                    "연결당기순이익",
                    "연결당기순이익(손실)",
                    "반기순이익",
                    "반기순이익(손실)",
                    "분기순이익",
                    "분기순이익(손실)",
                    "당기순손익",
                )
                or aid == "ifrs-full_ProfitLoss"
            ):
                out["net_income"] = cur_val

    return out


def _fetch_single_acnt_all_fallback(
    session: requests.Session,
    api_key: str,
    corp_code: str,
    year: int,
    reprt_code: str,
) -> Tuple[Dict[str, Optional[float]], Optional[str]]:
    """금융회사 등 주요계정 미제공 기업에 대해 단일회사 전체 재무제표(CFS->OFS)를 조회합니다."""
    url = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"
    for fs_div, fs_label in [("CFS", "연결(CFS)"), ("OFS", "별도(OFS)")]:
        resp = session.get(
            url,
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bsns_year": str(year),
                "reprt_code": reprt_code,
                "fs_div": fs_div,
            },
            timeout=20,
        )
        if resp.status_code != 200:
            continue
        data = resp.json()
        if data.get("status") == "000" and data.get("list"):
            parsed = _extract_accounts_from_rows(data["list"], reprt_code)
            if any(parsed[k] is not None for k in ("total_assets", "op_income", "net_income", "revenue")):
                return parsed, fs_label
    return {}, None


def _fetch_cmpny_indx_batch(
    session: requests.Session,
    api_key: str,
    corp_codes_csv: str,
    year: int,
    reprt_code: str,
) -> Dict[str, Dict[str, float]]:
    """OpenDART '다중회사 주요 재무지표(fnlttCmpnyIndx.json)' API로 수익성·안정성·성장성 지수를 수집합니다."""
    url = "https://opendart.fss.or.kr/api/fnlttCmpnyIndx.json"
    ratios_by_corp: Dict[str, Dict[str, float]] = {}

    for idx_cl in ("M210000", "M220000", "M230000"):
        try:
            resp = session.get(
                url,
                params={
                    "crtfc_key": api_key,
                    "corp_code": corp_codes_csv,
                    "bsns_year": str(year),
                    "reprt_code": reprt_code,
                    "idx_cl_code": idx_cl,
                },
                timeout=18,
            )
            if resp.status_code != 200:
                continue
            payload = resp.json()
            if payload.get("status") != "000":
                continue

            for item in payload.get("list", []):
                cc = item.get("corp_code", "")
                nm = re.sub(r"\s+", "", item.get("idx_nm") or "")
                val = _parse_float(item.get("idx_val"))
                if not cc or val is None:
                    continue
                bucket = ratios_by_corp.setdefault(cc, {})
                if "영업이익률" in nm and "op_margin" not in bucket:
                    bucket["op_margin"] = val
                elif ("ROE" in nm.upper() or "자기자본이익률" in nm or "자기자본순이익률" in nm) and "roe" not in bucket:
                    bucket["roe"] = val
                elif ("ROA" in nm.upper() or "총자산순이익률" in nm or "총자산이익률" in nm) and "roa" not in bucket:
                    bucket["roa"] = val
                elif "순이익률" in nm and "net_margin" not in bucket:
                    bucket["net_margin"] = val
                elif nm == "부채비율" and "debt_ratio" not in bucket:
                    bucket["debt_ratio"] = val
                elif nm == "유동비율" and "current_ratio" not in bucket:
                    bucket["current_ratio"] = val
                elif nm == "자기자본비율" and "equity_ratio" not in bucket:
                    bucket["equity_ratio"] = val
                elif ("매출액증가율" in nm or "영업수익증가율" in nm) and "rev_growth" not in bucket:
                    bucket["rev_growth"] = val
                elif "영업이익증가율" in nm and "op_growth" not in bucket:
                    bucket["op_growth"] = val
        except Exception:
            continue

    return ratios_by_corp


def _enrich_timeseries_and_valuation(
    df: pd.DataFrame,
    marcap_map_eok: Dict[str, float],
) -> pd.DataFrame:
    """시계열 기반 증가율(매출액·영업이익) 보완 및 시가총액 기반 PER·PBR 지수를 보완합니다."""
    if df.empty:
        return df

    df = df.sort_values(["순위", "연도"]).reset_index(drop=True)
    for col in ("ROA(%)", "영업이익증가율(%)", "PER(배)", "PBR(배)"):
        if col not in df.columns:
            df[col] = None

    for code in df["종목코드"].unique():
        mask = df["종목코드"] == code
        sub = df.loc[mask].sort_values("연도")
        idxs = sub.index.tolist()
        revs = sub["매출액(억원)"].tolist()
        ops = sub["영업이익(억원)"].tolist()

        for i in range(1, len(idxs)):
            if pd.isna(df.loc[idxs[i], "매출액증가율(%)"]) and pd.notna(revs[i]) and pd.notna(revs[i - 1]) and revs[i - 1] != 0:
                df.loc[idxs[i], "매출액증가율(%)"] = ((revs[i] - revs[i - 1]) / abs(revs[i - 1])) * 100.0
            if pd.isna(df.loc[idxs[i], "영업이익증가율(%)"]) and pd.notna(ops[i]) and pd.notna(ops[i - 1]) and ops[i - 1] > 0:
                df.loc[idxs[i], "영업이익증가율(%)"] = ((ops[i] - ops[i - 1]) / abs(ops[i - 1])) * 100.0

        mcap_eok = marcap_map_eok.get(code, 0.0)
        if mcap_eok > 0:
            for idx in idxs:
                if pd.isna(df.loc[idx, "PER(배)"]):
                    ni = df.loc[idx, "당기순이익(억원)"]
                    if pd.notna(ni) and float(ni) > 0:
                        df.loc[idx, "PER(배)"] = float(mcap_eok) / float(ni)
                if pd.isna(df.loc[idx, "PBR(배)"]):
                    eq = df.loc[idx, "자본총계(억원)"]
                    if pd.notna(eq) and float(eq) > 0:
                        df.loc[idx, "PBR(배)"] = float(mcap_eok) / float(eq)

    return df


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_opendart_financials(
    api_key: str,
    companies: Tuple[Tuple[str, str, int], ...],
    years: Tuple[int, ...],
    reprt_code: str,
    is_financial_sector: bool,
    marcap_pairs: Tuple[Tuple[str, float], ...] = (),
) -> pd.DataFrame:
    """
    선정된 상위 3개 기업의 최근 3개년 재무 데이터를 OpenDART API로 조회하고
    ROE, ROA, 영업이익률, 순이익률, 부채비율, 유동비율, 자기자본비율, PER, PBR 등 핵심 지수를 산출합니다.
    """
    corp_map = fetch_dart_corp_code_map(api_key)
    session = create_http_session()
    marcap_map_eok = {k: v for k, v in marcap_pairs}

    target_corps = []
    stock_to_corp = {}
    for code, name, rank in companies:
        cc = corp_map.get(code)
        if cc:
            stock_to_corp[code] = cc
            target_corps.append(cc)

    if not target_corps:
        raise OpenDartError("선정된 기업의 OpenDART 고유번호(corp_code) 매핑 결과가 없습니다.")

    corp_codes_csv = ",".join(target_corps)
    records: List[dict] = []

    for year in years:
        multi_resp = session.get(
            "https://opendart.fss.or.kr/api/fnlttMultiAcnt.json",
            params={
                "crtfc_key": api_key,
                "corp_code": corp_codes_csv,
                "bsns_year": str(year),
                "reprt_code": reprt_code,
            },
            timeout=22,
        )
        if multi_resp.status_code != 200:
            raise OpenDartError(f"OpenDART 주요계정 조회 실패 (HTTP {multi_resp.status_code})")

        multi_json = multi_resp.json()
        status = multi_json.get("status")
        if status in ("010", "011", "012", "020"):
            raise OpenDartError(f"OpenDART API 오류 [{status}]: {multi_json.get('message')}")

        multi_list = multi_json.get("list", []) if status == "000" else []
        indx_map = (
            {}
            if is_financial_sector
            else _fetch_cmpny_indx_batch(session, api_key, corp_codes_csv, year, reprt_code)
        )

        for code, name, rank in companies:
            cc = stock_to_corp.get(code, "")
            corp_rows = [r for r in multi_list if r.get("corp_code") == cc]

            cfs_rows = [r for r in corp_rows if r.get("fs_div") == "CFS"]
            ofs_rows = [r for r in corp_rows if r.get("fs_div") == "OFS"]

            fs_basis = None
            acnts: Dict[str, Optional[float]] = {}
            if cfs_rows:
                acnts = _extract_accounts_from_rows(cfs_rows, reprt_code)
                fs_basis = "연결(CFS)"
            elif ofs_rows:
                acnts = _extract_accounts_from_rows(ofs_rows, reprt_code)
                fs_basis = "별도(OFS)"

            has_core = any(acnts.get(k) is not None for k in ("total_assets", "op_income", "net_income", "revenue"))
            if not has_core and cc:
                acnts, fs_basis = _fetch_single_acnt_all_fallback(session, api_key, cc, year, reprt_code)

            if not acnts or not any(
                acnts.get(k) is not None for k in ("total_assets", "op_income", "net_income", "revenue")
            ):
                continue

            rev = acnts.get("revenue")
            prev_rev = acnts.get("prev_revenue")
            op_inc = acnts.get("op_income")
            prev_op = acnts.get("prev_op_income")
            net_inc = acnts.get("net_income")
            assets = acnts.get("total_assets")
            prev_assets = acnts.get("prev_assets")
            liab = acnts.get("total_liabilities")
            equity = acnts.get("total_equity")
            prev_eq = acnts.get("prev_equity")
            cur_assets = acnts.get("current_assets")
            cur_liab = acnts.get("current_liabilities")

            api_ratios = indx_map.get(cc, {})

            op_margin = api_ratios.get("op_margin")
            if op_margin is None and op_inc is not None and rev and rev > 0:
                op_margin = (op_inc / rev) * 100.0

            net_margin = api_ratios.get("net_margin")
            if net_margin is None and net_inc is not None and rev and rev > 0:
                net_margin = (net_inc / rev) * 100.0

            roe = api_ratios.get("roe")
            if roe is None and net_inc is not None and equity and equity > 0:
                avg_eq = (equity + prev_eq) / 2.0 if (prev_eq and prev_eq > 0) else equity
                roe = (net_inc / avg_eq) * 100.0

            roa = api_ratios.get("roa")
            if roa is None and net_inc is not None and assets and assets > 0:
                avg_as = (assets + prev_assets) / 2.0 if (prev_assets and prev_assets > 0) else assets
                roa = (net_inc / avg_as) * 100.0

            debt_ratio = api_ratios.get("debt_ratio")
            if debt_ratio is None and liab is not None and equity and equity > 0:
                debt_ratio = (liab / equity) * 100.0

            current_ratio = api_ratios.get("current_ratio")
            if not is_financial_sector and current_ratio is None:
                if cur_assets is not None and cur_liab and cur_liab > 0:
                    current_ratio = (cur_assets / cur_liab) * 100.0

            equity_ratio = api_ratios.get("equity_ratio")
            if equity_ratio is None and equity is not None and assets and assets > 0:
                equity_ratio = (equity / assets) * 100.0

            rev_growth = api_ratios.get("rev_growth")
            if rev_growth is None and rev is not None and prev_rev and abs(prev_rev) > 0:
                rev_growth = ((rev - prev_rev) / abs(prev_rev)) * 100.0

            op_growth = api_ratios.get("op_growth")
            if op_growth is None and op_inc is not None and prev_op and prev_op > 0:
                op_growth = ((op_inc - prev_op) / abs(prev_op)) * 100.0

            records.append(
                {
                    "연도": int(year),
                    "순위": int(rank),
                    "종목코드": code,
                    "기업명": name,
                    "재무제표기준": fs_basis or "연결(CFS)",
                    "매출액(억원)": rev,
                    "영업이익(억원)": op_inc,
                    "당기순이익(억원)": net_inc,
                    "자산총계(억원)": assets,
                    "부채총계(억원)": liab,
                    "자본총계(억원)": equity,
                    "ROE(%)": roe,
                    "ROA(%)": roa,
                    "영업이익률(%)": op_margin,
                    "순이익률(%)": net_margin,
                    "부채비율(%)": debt_ratio,
                    "유동비율(%)": None if is_financial_sector else current_ratio,
                    "자기자본비율(%)": equity_ratio,
                    "매출액증가율(%)": rev_growth,
                    "영업이익증가율(%)": op_growth,
                    "PER(배)": None,
                    "PBR(배)": None,
                }
            )

    df = pd.DataFrame(records)
    return _enrich_timeseries_and_valuation(df, marcap_map_eok)


# ---------------------------------------------------------------------------
# 3. API 키 미입력 시 샘플 더미 데이터 & 네트워크 제한 시 FDR 스냅샷 보조
# ---------------------------------------------------------------------------
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_fdr_finstate_fallback(
    companies: Tuple[Tuple[str, str, int], ...],
    years: Tuple[int, ...],
    is_financial_sector: bool,
    marcap_pairs: Tuple[Tuple[str, float], ...] = (),
) -> pd.DataFrame:
    """
    방화벽·프록시 등으로 OpenDART 서버 접속이 제한된 환경에서
    FinanceDataReader의 재무 스냅샷(NAVER/FINSTATE)으로 실제 연간 재무제표 지수를 조회합니다.
    """
    marcap_map_eok = {k: v for k, v in marcap_pairs}
    records: List[dict] = []

    for code, name, rank in companies:
        try:
            snap = fdr.SnapDataReader(f"NAVER/FINSTATE/{code}")
            if snap is None or snap.empty:
                continue
            snap = snap.copy()
            snap["Year"] = snap.index.year
            snap = snap.drop_duplicates(subset=["Year"], keep="first").set_index("Year")
        except Exception:
            continue

        for year in years:
            if year not in snap.index:
                continue
            row = snap.loc[year]
            rev = _parse_float(row.get("매출액"))
            op_inc = _parse_float(row.get("영업이익"))
            if op_inc is None:
                op_inc = _parse_float(row.get("영업이익(발표기준)"))
            net_inc = _parse_float(row.get("당기순이익"))
            assets = _parse_float(row.get("자산총계"))
            liab = _parse_float(row.get("부채총계"))
            equity = _parse_float(row.get("자본총계"))

            op_margin = _parse_float(row.get("영업이익률"))
            if op_margin is None and op_inc is not None and rev and rev > 0:
                op_margin = (op_inc / rev) * 100.0

            net_margin = _parse_float(row.get("순이익률"))
            if net_margin is None and net_inc is not None and rev and rev > 0:
                net_margin = (net_inc / rev) * 100.0

            roe = _parse_float(row.get("ROE(%)"))
            roa = _parse_float(row.get("ROA(%)"))
            debt_ratio = _parse_float(row.get("부채비율"))
            per = _parse_float(row.get("PER(배)"))
            pbr = _parse_float(row.get("PBR(배)"))

            prev_rev = _parse_float(snap.loc[year - 1].get("매출액")) if (year - 1) in snap.index else None
            prev_op = _parse_float(snap.loc[year - 1].get("영업이익")) if (year - 1) in snap.index else None
            rev_growth = (
                ((rev - prev_rev) / abs(prev_rev)) * 100.0
                if (rev is not None and prev_rev and abs(prev_rev) > 0)
                else None
            )
            op_growth = (
                ((op_inc - prev_op) / abs(prev_op)) * 100.0
                if (op_inc is not None and prev_op and prev_op > 0)
                else None
            )
            equity_ratio = (equity / assets) * 100.0 if (equity is not None and assets and assets > 0) else None

            if all(v is None for v in (rev, op_inc, net_inc, assets)):
                continue

            records.append(
                {
                    "연도": int(year),
                    "순위": int(rank),
                    "종목코드": code,
                    "기업명": name,
                    "재무제표기준": "연결(CFS)",
                    "매출액(억원)": rev,
                    "영업이익(억원)": op_inc,
                    "당기순이익(억원)": net_inc,
                    "자산총계(억원)": assets,
                    "부채총계(억원)": liab,
                    "자본총계(억원)": equity,
                    "ROE(%)": roe,
                    "ROA(%)": roa,
                    "영업이익률(%)": op_margin,
                    "순이익률(%)": net_margin,
                    "부채비율(%)": debt_ratio,
                    "유동비율(%)": None,
                    "자기자본비율(%)": equity_ratio,
                    "매출액증가율(%)": rev_growth,
                    "영업이익증가율(%)": op_growth,
                    "PER(배)": per,
                    "PBR(배)": pbr,
                }
            )

    df = pd.DataFrame(records)
    return _enrich_timeseries_and_valuation(df, marcap_map_eok)


def generate_sample_dummy_data(
    top3_df: pd.DataFrame,
    years: Tuple[int, ...],
    is_financial_sector: bool,
) -> pd.DataFrame:
    """OpenDART API 키 미입력 시 미리보기용 샘플 더미 데이터를 생성합니다."""
    records: List[dict] = []
    marcap_map_eok: Dict[str, float] = {}

    for _, row in top3_df.iterrows():
        code = str(row["Code"])
        name = str(row["Name"])
        rank = int(row["CategoryRank"])
        marcap_eok = max(float(row["Marcap"]) / 1e8, 5000.0)
        marcap_map_eok[code] = marcap_eok

        rng = np.random.default_rng(int(code) if code.isdigit() else abs(hash(code)) % 100000)

        if is_financial_sector:
            base_assets = marcap_eok * rng.uniform(8.5, 13.5)
            base_eq_ratio = rng.uniform(0.075, 0.125)
            base_roe = rng.uniform(8.2, 11.8)
            for idx, yr in enumerate(years):
                growth_factor = 1.0 + 0.055 * idx + rng.uniform(-0.015, 0.02)
                assets = round(base_assets * growth_factor, 0)
                equity = round(assets * base_eq_ratio, 0)
                liab = assets - equity
                roe = round(base_roe + rng.uniform(-0.9, 1.1), 2)
                net_inc = round(equity * (roe / 100.0), 0)
                roa = round((net_inc / assets) * 100.0, 2)
                op_inc = round(net_inc * rng.uniform(1.25, 1.38), 0)
                rev = round(op_inc / rng.uniform(0.08, 0.14), 0)
                records.append(
                    {
                        "연도": int(yr),
                        "순위": rank,
                        "종목코드": code,
                        "기업명": name,
                        "재무제표기준": "샘플(미리보기)",
                        "매출액(억원)": rev,
                        "영업이익(억원)": op_inc,
                        "당기순이익(억원)": net_inc,
                        "자산총계(억원)": assets,
                        "부채총계(억원)": liab,
                        "자본총계(억원)": equity,
                        "ROE(%)": roe,
                        "ROA(%)": roa,
                        "영업이익률(%)": round((op_inc / rev) * 100.0, 2),
                        "순이익률(%)": round((net_inc / rev) * 100.0, 2),
                        "부채비율(%)": round((liab / equity) * 100.0, 2),
                        "유동비율(%)": None,
                        "자기자본비율(%)": round((equity / assets) * 100.0, 2),
                        "매출액증가율(%)": round(rng.uniform(3.5, 9.8), 2),
                        "영업이익증가율(%)": round(rng.uniform(4.0, 12.5), 2),
                        "PER(배)": round(marcap_eok / net_inc, 2) if net_inc > 0 else None,
                        "PBR(배)": round(marcap_eok / equity, 2) if equity > 0 else None,
                    }
                )
        else:
            base_rev = marcap_eok * rng.uniform(0.35, 0.72)
            base_opm = rng.uniform(7.5, 18.5)
            base_debt = rng.uniform(32.0, 95.0)
            base_curr = rng.uniform(135.0, 245.0)
            prev_r = base_rev * 0.93
            for idx, yr in enumerate(years):
                g_rate = rng.uniform(4.0, 14.5) if idx > 0 else rng.uniform(2.0, 10.0)
                rev = round(prev_r * (1.0 + g_rate / 100.0), 0)
                opm = round(base_opm + rng.uniform(-2.5, 3.0), 2)
                op_inc = round(rev * (opm / 100.0), 0)
                net_inc = round(op_inc * rng.uniform(0.74, 0.88), 0)
                equity = round(marcap_eok * rng.uniform(0.45, 0.75) * (1.0 + 0.05 * idx), 0)
                debt_r = round(base_debt + rng.uniform(-6.0, 6.0), 2)
                liab = round(equity * (debt_r / 100.0), 0)
                assets = equity + liab
                roe = round((net_inc / equity) * 100.0, 2)
                roa = round((net_inc / assets) * 100.0, 2)
                curr_r = round(base_curr + rng.uniform(-12.0, 12.0), 2)
                prev_r = rev
                records.append(
                    {
                        "연도": int(yr),
                        "순위": rank,
                        "종목코드": code,
                        "기업명": name,
                        "재무제표기준": "샘플(미리보기)",
                        "매출액(억원)": rev,
                        "영업이익(억원)": op_inc,
                        "당기순이익(억원)": net_inc,
                        "자산총계(억원)": assets,
                        "부채총계(억원)": liab,
                        "자본총계(억원)": equity,
                        "ROE(%)": roe,
                        "ROA(%)": roa,
                        "영업이익률(%)": opm,
                        "순이익률(%)": round((net_inc / rev) * 100.0, 2),
                        "부채비율(%)": debt_r,
                        "유동비율(%)": curr_r,
                        "자기자본비율(%)": round((equity / assets) * 100.0, 2),
                        "매출액증가율(%)": round(g_rate, 2),
                        "영업이익증가율(%)": round(rng.uniform(3.0, 18.0), 2),
                        "PER(배)": round(marcap_eok / net_inc, 2) if net_inc > 0 else None,
                        "PBR(배)": round(marcap_eok / equity, 2) if equity > 0 else None,
                    }
                )

    df = pd.DataFrame(records)
    return _enrich_timeseries_and_valuation(df, marcap_map_eok)


# ---------------------------------------------------------------------------
# 4. 포맷팅 및 Plotly 시각화 유틸리티 (데스크톱 & 모바일 터치 최적화)
# ---------------------------------------------------------------------------
def _josa(word: str, pair: Tuple[str, str]) -> str:
    """단어 끝 글자의 받침 유무에 맞는 조사('은/는', '이/가', '과/와')만 반환합니다."""
    clean = re.sub(r"\(.*?\)", "", str(word)).strip()
    if not clean:
        return pair[1]
    ch = clean[-1]
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        has_batchim = ((code - 0xAC00) % 28) != 0
    elif ch.upper() in ("L", "M", "N"):
        has_batchim = True
    elif ch in ("0", "1", "3", "6", "7", "8"):
        has_batchim = True
    else:
        has_batchim = False
    return pair[0] if has_batchim else pair[1]


def _with_josa(word: str, pair: Tuple[str, str]) -> str:
    return f"{word}{_josa(word, pair)}"


def _fmt_eok_compact(val: Optional[float]) -> str:
    """억 원 단위 수치를 리포트 문장용 '조' 또는 '억' 단위로 간결하게 표기합니다."""
    if val is None or pd.isna(val):
        return "-"
    v = float(val)
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 10000:
        return f"{sign}{av / 10000:,.1f}조"
    return f"{sign}{av:,.0f}억"


def build_top3_comparison_report_html(
    category: str,
    top3_df: pd.DataFrame,
    fin_df: pd.DataFrame,
    df_bar: pd.DataFrame,
    target_year: int,
    reprt_label: str,
    is_fin: bool,
) -> str:
    """
    선택된 기준 연도 및 3개년 추이 데이터를 바탕으로 Top 3 기업을
    외형·수익성·건전성/밸류에이션 3개 항목의 애널리스트 리포트 형식(약 280~330자)으로 생성합니다.
    """
    if top3_df.empty or df_bar.empty or len(df_bar) < 2:
        return ""

    merged = pd.merge(
        top3_df[["Code", "Name", "Marcap", "CategoryRank"]],
        df_bar,
        left_on="Code",
        right_on="종목코드",
        how="inner",
    ).sort_values("CategoryRank").reset_index(drop=True)

    if len(merged) < 2:
        return ""

    c1 = merged.iloc[0]
    c2 = merged.iloc[1]
    c3 = merged.iloc[2] if len(merged) >= 3 else None
    c1_nm = str(c1["Name"])

    def _mcap_jo(row: pd.Series) -> str:
        return f"{float(row['Marcap']) / 1e12:,.1f}조"

    def _max_row(col: str) -> Optional[pd.Series]:
        valid = merged[merged[col].notna()]
        return valid.loc[valid[col].astype(float).idxmax()] if not valid.empty else None

    def _min_pos_row(col: str) -> Optional[pd.Series]:
        valid = merged[merged[col].notna() & (merged[col].astype(float) > 0)]
        return valid.loc[valid[col].astype(float).idxmin()] if not valid.empty else None

    def _roe_yoy_phrase(code_str: str) -> str:
        sub = fin_df[fin_df["종목코드"] == code_str].sort_values("연도")
        cur_s = sub[sub["연도"] == target_year]
        prv_s = sub[sub["연도"] < target_year]
        if cur_s.empty or prv_s.empty:
            return ""
        cv, pv = cur_s.iloc[-1].get("ROE(%)"), prv_s.iloc[-1].get("ROE(%)")
        if cv is None or pv is None or pd.isna(cv) or pd.isna(pv):
            return ""
        diff = float(cv) - float(pv)
        sgn = "+" if diff > 0 else ""
        return f", 전년비 {sgn}{diff:.2f}%p"

    roe_top = _max_row("ROE(%)")
    opm_top = _max_row("영업이익률(%)")
    pbr_low = _min_pos_row("PBR(배)")

    if is_fin:
        asset_top = _max_row("자산총계(억원)")
        ni_top = _max_row("당기순이익(억원)")
        eq_top = _max_row("자기자본비율(%)")

        # 1) 외형 · 시장 지위
        if asset_top is not None and str(asset_top["Name"]) != c1_nm:
            at_nm = str(asset_top["Name"])
            ni_nm = str(ni_top["Name"]) if ni_top is not None else at_nm
            line1 = (
                f"시가총액은 <b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 선두이나, "
                f"총자산 외형은 <b>{at_nm}</b>({_fmt_eok_compact(asset_top.get('자산총계(억원)'))}){_josa(at_nm, ('이', '가'))} 가장 크고 "
                f"당기순이익 규모도 <b>{ni_nm}</b>({_fmt_eok_compact(ni_top.get('당기순이익(억원)') if ni_top is not None else None)}){_josa(ni_nm, ('이', '가'))} 앞섭니다."
            )
        else:
            c2_nm = str(c2["Name"])
            c3_part = f"·<b>{c3['Name']}</b>({_mcap_jo(c3)})" if c3 is not None else ""
            line1 = (
                f"<b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 시가총액과 자산총계"
                f"({_fmt_eok_compact(c1.get('자산총계(억원)'))}) 모두 1위이며, "
                f"<b>{c2_nm}</b>({_mcap_jo(c2)}){c3_part} 순으로 시장 규모를 형성하고 있습니다."
            )

        # 2) 수익성 · 실적 추이
        if roe_top is not None:
            r_nm = str(roe_top["Name"])
            r_val = float(roe_top["ROE(%)"])
            r_yoy = _roe_yoy_phrase(str(roe_top["Code"]))
            rest = [r for _, r in merged.iterrows() if str(r["Name"]) != r_nm]
            if opm_top is not None and str(opm_top["Name"]) != r_nm:
                o_nm = str(opm_top["Name"])
                o_val = float(opm_top["영업이익률(%)"])
                third = [r for r in rest if str(r["Name"]) != o_nm]
                third_txt = (
                    f", <b>{third[0]['Name']}</b>{_josa(str(third[0]['Name']), ('은', '는'))} "
                    f"ROE {float(third[0].get('ROE(%)') or 0):.2f}%를 기록했습니다."
                    if third
                    else "를 기록 중입니다."
                )
                line2 = (
                    f"자본효율성(ROE)은 <b>{r_nm}</b>({r_val:.2f}%{r_yoy}){_josa(r_nm, ('이', '가'))} 1위이고 "
                    f"영업이익률은 <b>{o_nm}</b>({o_val:.2f}%){_josa(o_nm, ('이', '가'))} 가장 높으며{third_txt}"
                )
            else:
                rest_sorted = sorted(rest, key=lambda x: float(x.get("ROE(%)") if pd.notna(x.get("ROE(%)")) else -999), reverse=True)
                rest_txt = ", ".join(
                    f"<b>{r['Name']}</b>(ROE {float(r.get('ROE(%)') or 0):.2f}%)" for r in rest_sorted
                )
                line2 = (
                    f"수익성은 <b>{r_nm}</b>(ROE {r_val:.2f}%{r_yoy}·영업이익률 "
                    f"{float(roe_top.get('영업이익률(%)') or 0):.2f}%){_josa(r_nm, ('이', '가'))} 가장 우수하며, "
                    f"{rest_txt} 순으로 뒤를 잇습니다."
                )
        else:
            line2 = "3사 모두 안정적인 이자·보험 손익 기반의 수익 구조를 유지하고 있습니다."

        # 3) 건전성 · 밸류에이션
        eq_part = (
            f"자본완충력(자기자본비율)은 <b>{eq_top['Name']}</b>({float(eq_top['자기자본비율(%)']):.2f}%)"
            f"{_josa(str(eq_top['Name']), ('이', '가'))} 가장 견고하며, "
            if eq_top is not None
            else ""
        )
        if pbr_low is not None:
            p_nm = str(pbr_low["Name"])
            per_s = _fmt_mult(pbr_low.get("PER(배)"))
            pbr_s = f"{float(pbr_low['PBR(배)']):.2f}배"
            line3 = (
                f"{eq_part}밸류에이션은 <b>{p_nm}</b>(PBR {pbr_s}·PER {per_s}) 등 전반적으로 "
                f"순자산 대비 저평가 구간에서 거래되고 있습니다."
            )
        else:
            line3 = f"{eq_part}업권 특성에 맞춘 자본 적정성을 안정적으로 유지하고 있습니다."

    else:
        rev_top = _max_row("매출액(억원)")
        op_top = _max_row("영업이익(억원)")
        debt_low = _min_pos_row("부채비율(%)")

        # 1) 외형 · 성장성
        if rev_top is not None and str(rev_top["Name"]) != c1_nm:
            rv_nm = str(rev_top["Name"])
            line1 = (
                f"시가총액은 <b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 1위이나 "
                f"매출·영업이익 외형은 <b>{rv_nm}</b>(매출 {_fmt_eok_compact(rev_top.get('매출액(억원)'))}·"
                f"영업이익 {_fmt_eok_compact(rev_top.get('영업이익(억원)'))}){_josa(rv_nm, ('이', '가'))} 가장 큰 규모를 보입니다."
            )
        else:
            g1 = c1.get("매출액증가율(%)")
            g1_txt = f", 전년비 {'+' if float(g1) > 0 else ''}{float(g1):.1f}%" if pd.notna(g1) else ""
            if op_top is not None and str(op_top["Name"]) != c1_nm:
                op_nm = str(op_top["Name"])
                line1 = (
                    f"<b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 시가총액과 매출액"
                    f"({_fmt_eok_compact(c1.get('매출액(억원)'))}{g1_txt}) 1위이나, "
                    f"영업이익 규모는 <b>{op_nm}</b>({_fmt_eok_compact(op_top.get('영업이익(억원)'))})"
                    f"{_josa(op_nm, ('이', '가'))} 선두를 기록했습니다."
                )
            else:
                c2_nm = str(c2["Name"])
                c3_tail = f"·<b>{c3['Name']}</b>(매출 {_fmt_eok_compact(c3.get('매출액(억원)'))})" if c3 is not None else ""
                line1 = (
                    f"<b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 시가총액과 매출액"
                    f"({_fmt_eok_compact(c1.get('매출액(억원)'))}{g1_txt}) 선두를 차지했으며, "
                    f"<b>{c2_nm}</b>(매출 {_fmt_eok_compact(c2.get('매출액(억원)'))}){c3_tail} 순으로 외형이 이어집니다."
                )

        # 2) 수익성 · 실적 추이
        if roe_top is not None:
            r_nm = str(roe_top["Name"])
            r_val = float(roe_top["ROE(%)"])
            r_yoy = _roe_yoy_phrase(str(roe_top["Code"]))
            rest = [r for _, r in merged.iterrows() if str(r["Name"]) != r_nm]
            if opm_top is not None and str(opm_top["Name"]) != r_nm:
                o_nm = str(opm_top["Name"])
                o_val = float(opm_top["영업이익률(%)"])
                third = [r for r in rest if str(r["Name"]) != o_nm]
                third_txt = (
                    f", <b>{third[0]['Name']}</b>{_josa(str(third[0]['Name']), ('은', '는'))} "
                    f"영업이익률 {float(third[0].get('영업이익률(%)') or 0):.2f}%·ROE {float(third[0].get('ROE(%)') or 0):.2f}%입니다."
                    if third
                    else "입니다."
                )
                line2 = (
                    f"자본수익성(ROE)은 <b>{r_nm}</b>({r_val:.2f}%{r_yoy}){_josa(r_nm, ('이', '가'))} 앞서고 "
                    f"영업이익률은 <b>{o_nm}</b>({o_val:.2f}%){_josa(o_nm, ('이', '가'))} 1위이며{third_txt}"
                )
            else:
                rest_sorted = sorted(rest, key=lambda x: float(x.get("ROE(%)") if pd.notna(x.get("ROE(%)")) else -999), reverse=True)
                rest_txt = ", ".join(
                    f"<b>{r['Name']}</b>(ROE {float(r.get('ROE(%)') or 0):.2f}%·영업이익률 {float(r.get('영업이익률(%)') or 0):.2f}%)"
                    for r in rest_sorted
                )
                line2 = (
                    f"수익성은 <b>{r_nm}</b>(ROE {r_val:.2f}%{r_yoy}·영업이익률 "
                    f"{float(roe_top.get('영업이익률(%)') or 0):.2f}%){_josa(r_nm, ('이', '가'))} 선두이며, "
                    f"{rest_txt} 순으로 나타납니다."
                )
        else:
            line2 = "업황 사이클에 따라 기업별 영업마진과 ROE 차별화가 나타나고 있습니다."

        # 3) 재무안정성 · 밸류에이션
        stab_txt = ""
        if debt_low is not None:
            d_nm = str(debt_low["Name"])
            stab_txt = (
                f"재무안정성(부채비율)은 <b>{d_nm}</b>({float(debt_low['부채비율(%)']):.2f}%)"
                f"{_josa(d_nm, ('이', '가'))} 가장 우량하며, "
            )
        if pbr_low is not None:
            p_nm = str(pbr_low["Name"])
            pbr_s = f"{float(pbr_low['PBR(배)']):.2f}배"
            per_s = _fmt_mult(pbr_low.get("PER(배)"))
            high_pbr = _max_row("PBR(배)")
            growth_prem = (
                f" 반면 <b>{high_pbr['Name']}</b>(PBR {float(high_pbr['PBR(배)']):.2f}배)"
                f"{_josa(str(high_pbr['Name']), ('은', '는'))} 성장 기대감이 반영된 밸류에이션을 받고 있습니다."
                if (high_pbr is not None and str(high_pbr["Name"]) != p_nm)
                else ""
            )
            line3 = f"{stab_txt}밸류에이션 부담은 <b>{p_nm}</b>(PBR {pbr_s}·PER {per_s}){_josa(p_nm, ('이', '가'))} 가장 낮습니다.{growth_prem}"
        else:
            line3 = f"{stab_txt}전반적으로 안정적인 재무구조를 유지하고 있습니다."

    return (
        f'<div class="summary-box">'
        f'<div class="report-header">'
        f'<span class="summary-tag">📋 {category} Top 3 재무 분석 리포트</span>'
        f'<span class="report-meta">{target_year}년 {reprt_label} 기준 종합 진단</span>'
        f"</div>"
        f'<div class="report-body">'
        f'<div class="report-item"><span class="report-label">[외형 · 시장지위]</span>{line1}</div>'
        f'<div class="report-item"><span class="report-label">[수익성 · 실적추이]</span>{line2}</div>'
        f'<div class="report-item"><span class="report-label">[건전성 · 밸류에이션]</span>{line3}</div>'
        f"</div>"
        f"</div>"
    )
def format_marcap_krw(marcap_won: float) -> str:
    eok = marcap_won / 1e8
    if eok >= 10000:
        return f"{eok / 10000:,.2f}조 원"
    return f"{eok:,.0f}억 원"


def _fmt_pct(val: Optional[float]) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{float(val):,.2f}%"


def _fmt_mult(val: Optional[float]) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{float(val):,.1f}배"


def _fmt_eok(val: Optional[float]) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{float(val):,.0f}억"


def apply_clean_plotly_layout(fig: go.Figure, title: str, y_title: str = "", height: int = 345) -> go.Figure:
    """
    모바일 좁은 폭에서도 제목과 범례가 겹치지 않도록 범례를 하단 중앙에 배치하고,
    터치 스크롤 시 차트 내부 줌 트랩을 방지하기 위해 fixedrange=True를 적용합니다.
    """
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=13.5, color="#0F172A", family="sans-serif"), x=0.0),
        height=height,
        margin=dict(l=8, r=10, t=44, b=54),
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
        bargap=0.26,
        bargroupgap=0.12,
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#CBD5E1",
        tickfont=dict(size=11.5, color="#1E293B"),
        fixedrange=True,
        automargin=True,
    )
    fig.update_yaxes(
        title_text=y_title,
        gridcolor="#F1F5F9",
        zeroline=True,
        zerolinecolor="#CBD5E1",
        tickfont=dict(size=11, color="#475569"),
        fixedrange=True,
        automargin=True,
    )
    return fig


def build_grouped_bar_chart(
    df_year: pd.DataFrame,
    metrics: List[Tuple[str, str]],
    title: str,
    unit_suffix: str = "%",
    scale_divisor: float = 1.0,
) -> go.Figure:
    fig = go.Figure()
    x_labels = [label for _, label in metrics]
    all_numeric: List[float] = []

    for idx, (_, row) in enumerate(df_year.sort_values("순위").iterrows()):
        y_vals = []
        text_vals = []
        for col, _ in metrics:
            raw_v = row.get(col)
            if pd.isna(raw_v) or raw_v is None:
                y_vals.append(None)
                text_vals.append("")
            else:
                v = float(raw_v) / scale_divisor
                y_vals.append(v)
                all_numeric.append(v)
                text_vals.append(f"{v:,.1f}{unit_suffix}")

        fig.add_trace(
            go.Bar(
                name=f"{int(row['순위'])}위 {row['기업명']}",
                x=x_labels,
                y=y_vals,
                text=text_vals,
                textposition="outside",
                cliponaxis=False,
                textfont=dict(size=10.5, color="#334155"),
                marker=dict(color=COMPANY_COLORS[idx % len(COMPANY_COLORS)], cornerradius=5),
                hovertemplate=f"<b>{row['기업명']}</b><br>%{{x}}: %{{y:,.2f}}{unit_suffix}<extra></extra>",
            )
        )

    apply_clean_plotly_layout(fig, title=title, y_title=unit_suffix)
    if all_numeric:
        y_min = min(0.0, min(all_numeric) * 1.22)
        y_max = max(0.0, max(all_numeric) * 1.22)
        if y_max > y_min:
            fig.update_yaxes(range=[y_min, y_max])
    return fig


def build_trend_line_chart(
    df_all: pd.DataFrame,
    metric_col: str,
    title: str,
    unit_label: str = "억 원",
    decimals: int = 0,
) -> go.Figure:
    fig = go.Figure()
    fmt_str = f",.{decimals}f"

    ranks = sorted(df_all["순위"].unique())
    for idx, rnk in enumerate(ranks):
        sub = df_all[df_all["순위"] == rnk].sort_values("연도")
        if sub.empty:
            continue
        corp_name = sub["기업명"].iloc[0]
        x_years = [f"{int(y)}년" for y in sub["연도"]]
        y_vals = [None if pd.isna(v) else float(v) for v in sub[metric_col]]

        fig.add_trace(
            go.Scatter(
                name=f"{rnk}위 {corp_name}",
                x=x_years,
                y=y_vals,
                mode="lines+markers",
                line=dict(color=COMPANY_COLORS[idx % len(COMPANY_COLORS)], width=2.6),
                marker=dict(size=8, line=dict(width=1.5, color="#FFFFFF")),
                hovertemplate=f"<b>{corp_name}</b><br>%{{x}}: %{{y:{fmt_str}}}{unit_label}<extra></extra>",
            )
        )

    apply_clean_plotly_layout(fig, title=title, y_title=unit_label)
    return fig


def format_display_table(df: pd.DataFrame, is_financial: bool) -> pd.DataFrame:
    view = df.sort_values(["연도", "순위"], ascending=[False, True]).copy()

    if is_financial:
        ordered_cols = [
            "연도",
            "순위",
            "기업명",
            "종목코드",
            "재무제표기준",
            "ROE(%)",
            "ROA(%)",
            "영업이익률(%)",
            "순이익률(%)",
            "자기자본비율(%)",
            "PER(배)",
            "PBR(배)",
            "영업이익(억원)",
            "당기순이익(억원)",
            "자산총계(억원)",
            "자본총계(억원)",
        ]
    else:
        ordered_cols = [
            "연도",
            "순위",
            "기업명",
            "종목코드",
            "재무제표기준",
            "ROE(%)",
            "ROA(%)",
            "영업이익률(%)",
            "순이익률(%)",
            "부채비율(%)",
            "유동비율(%)",
            "자기자본비율(%)",
            "매출액증가율(%)",
            "PER(배)",
            "PBR(배)",
            "매출액(억원)",
            "영업이익(억원)",
            "당기순이익(억원)",
        ]

    ordered_cols = [c for c in ordered_cols if c in view.columns]
    view = view[ordered_cols].copy()

    for c in ordered_cols:
        if "(억원)" in c:
            view[c] = view[c].apply(lambda x: "-" if pd.isna(x) else f"{float(x):,.0f}")
        elif "(%)" in c:
            view[c] = view[c].apply(lambda x: "-" if pd.isna(x) else f"{float(x):,.2f}%")
        elif "(배)" in c:
            view[c] = view[c].apply(lambda x: "-" if pd.isna(x) else f"{float(x):,.2f}배")

    view["연도"] = view["연도"].apply(lambda y: f"{int(y)}년")
    view["순위"] = view["순위"].apply(lambda r: f"{int(r)}위")
    return view


def render_company_index_detail(
    fin_df: pd.DataFrame,
    selected_code: str,
    is_fin: bool,
) -> None:
    """
    선택한 개별 기업의 최근 3개년 ROE 및 주요 재무제표 지수 성적표를 렌더링합니다.
    데스크톱 6열 / 태블릿 3열 / 모바일 2열로 자동 정렬되는 반응형 그리드를 사용합니다.
    """
    sub = fin_df[fin_df["종목코드"] == selected_code].sort_values("연도").reset_index(drop=True)
    if sub.empty:
        st.info("해당 기업의 재무제표 지수 데이터가 없습니다.")
        return

    latest = sub.iloc[-1]
    prev = sub.iloc[-2] if len(sub) >= 2 else None
    latest_yr = int(latest["연도"])
    corp_nm = latest["기업명"]

    def _delta_html(col: str, unit: str = "%p", inverse: bool = False) -> str:
        if prev is None:
            return '<div class="dm-delta" style="color:#94A3B8;">전년비 -</div>'
        cur_v, prv_v = latest.get(col), prev.get(col)
        if cur_v is None or prv_v is None or pd.isna(cur_v) or pd.isna(prv_v):
            return '<div class="dm-delta" style="color:#94A3B8;">전년비 -</div>'
        diff = float(cur_v) - float(prv_v)
        sign = "+" if diff > 0 else ""
        if diff == 0:
            color = "#64748B"
        elif inverse:
            color = "#DC2626" if diff > 0 else "#059669"
        else:
            color = "#059669" if diff > 0 else "#DC2626"
        return f'<div class="dm-delta" style="color:{color};">전년비 {sign}{diff:,.2f}{unit}</div>'

    st.caption(f"**{corp_nm} ({selected_code})** · {latest_yr}년 기준 핵심 재무지수 요약")

    if is_fin:
        stab_title = "자기자본비율"
        stab_val = _fmt_pct(latest.get("자기자본비율(%)"))
        stab_delta = _delta_html("자기자본비율(%)")
    else:
        if pd.notna(latest.get("유동비율(%)")):
            stab_title = "부채 · 유동비율"
            stab_val = f"{_fmt_pct(latest.get('부채비율(%)'))} · {_fmt_pct(latest.get('유동비율(%)'))}"
            stab_delta = _delta_html("부채비율(%)", inverse=True)
        else:
            stab_title = "부채비율"
            stab_val = _fmt_pct(latest.get("부채비율(%)"))
            stab_delta = _delta_html("부채비율(%)", inverse=True)

    per_pbr_val = f"{_fmt_mult(latest.get('PER(배)'))} / {_fmt_mult(latest.get('PBR(배)'))}"
    pbr_delta = _delta_html("PBR(배)", unit="배")

    st.markdown(
        f"""
        <div class="detail-metric-grid">
            <div class="detail-metric-card primary">
                {build_tooltip_html('ROE')}
                <div class="dm-label">ROE (자기자본이익률)</div>
                <div class="dm-val">{_fmt_pct(latest.get('ROE(%)'))}</div>
                {_delta_html('ROE(%)')}
            </div>
            <div class="detail-metric-card">
                {build_tooltip_html('ROA')}
                <div class="dm-label">ROA (총자산이익률)</div>
                <div class="dm-val">{_fmt_pct(latest.get('ROA(%)'))}</div>
                {_delta_html('ROA(%)')}
            </div>
            <div class="detail-metric-card">
                {build_tooltip_html('영업이익률')}
                <div class="dm-label">영업이익률</div>
                <div class="dm-val">{_fmt_pct(latest.get('영업이익률(%)'))}</div>
                {_delta_html('영업이익률(%)')}
            </div>
            <div class="detail-metric-card">
                {build_tooltip_html('순이익률')}
                <div class="dm-label">순이익률</div>
                <div class="dm-val">{_fmt_pct(latest.get('순이익률(%)'))}</div>
                {_delta_html('순이익률(%)')}
            </div>
            <div class="detail-metric-card">
                {build_tooltip_html(stab_title)}
                <div class="dm-label">{stab_title}</div>
                <div class="dm-val">{stab_val}</div>
                {stab_delta}
            </div>
            <div class="detail-metric-card">
                {build_tooltip_html('PER_PBR')}
                <div class="dm-label">PER / PBR</div>
                <div class="dm-val" style="font-size:0.96rem;">{per_pbr_val}</div>
                {pbr_delta}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if is_fin:
        index_specs = [
            ("수익성", "ROE (자기자본이익률)", "ROE(%)", "pct"),
            ("수익성", "ROA (총자산이익률)", "ROA(%)", "pct"),
            ("수익성", "영업이익률", "영업이익률(%)", "pct"),
            ("수익성", "순이익률", "순이익률(%)", "pct"),
            ("안정성", "자기자본비율", "자기자본비율(%)", "pct"),
            ("성장성", "영업이익 증가율", "영업이익증가율(%)", "pct"),
            ("밸류에이션", "PER (주가수익비율)", "PER(배)", "mult"),
            ("밸류에이션", "PBR (주가순자산비율)", "PBR(배)", "mult"),
            ("실적 규모", "영업이익", "영업이익(억원)", "eok"),
            ("실적 규모", "당기순이익", "당기순이익(억원)", "eok"),
            ("실적 규모", "자산총계", "자산총계(억원)", "eok"),
            ("실적 규모", "자본총계", "자본총계(억원)", "eok"),
        ]
    else:
        index_specs = [
            ("수익성", "ROE (자기자본이익률)", "ROE(%)", "pct"),
            ("수익성", "ROA (총자산이익률)", "ROA(%)", "pct"),
            ("수익성", "영업이익률", "영업이익률(%)", "pct"),
            ("수익성", "순이익률", "순이익률(%)", "pct"),
            ("안정성", "부채비율", "부채비율(%)", "pct"),
            ("안정성", "유동비율", "유동비율(%)", "pct"),
            ("안정성", "자기자본비율", "자기자본비율(%)", "pct"),
            ("성장성", "매출액 증가율", "매출액증가율(%)", "pct"),
            ("성장성", "영업이익 증가율", "영업이익증가율(%)", "pct"),
            ("밸류에이션", "PER (주가수익비율)", "PER(배)", "mult"),
            ("밸류에이션", "PBR (주가순자산비율)", "PBR(배)", "mult"),
            ("실적 규모", "매출액", "매출액(억원)", "eok"),
            ("실적 규모", "영업이익", "영업이익(억원)", "eok"),
            ("실적 규모", "당기순이익", "당기순이익(억원)", "eok"),
        ]

    yr_list = [int(y) for y in sub["연도"].tolist()]
    matrix_rows = []
    for grp, label, col, kind in index_specs:
        row_dict = {"구분": grp, "재무제표 지수": label}
        for _, s_row in sub.iterrows():
            y_key = f"{int(s_row['연도'])}년"
            val = s_row.get(col)
            if kind == "pct":
                row_dict[y_key] = _fmt_pct(val)
            elif kind == "mult":
                row_dict[y_key] = _fmt_mult(val)
            else:
                row_dict[y_key] = _fmt_eok(val)
        if len(yr_list) >= 2:
            c_v, p_v = latest.get(col), prev.get(col) if prev is not None else None
            if c_v is not None and p_v is not None and pd.notna(c_v) and pd.notna(p_v):
                diff = float(c_v) - float(p_v)
                s = "+" if diff > 0 else ""
                if kind == "pct":
                    row_dict["전년 대비"] = f"{s}{diff:,.2f}%p"
                elif kind == "mult":
                    row_dict["전년 대비"] = f"{s}{diff:,.2f}배"
                else:
                    row_dict["전년 대비"] = f"{s}{diff:,.0f}억"
            else:
                row_dict["전년 대비"] = "-"
        matrix_rows.append(row_dict)

    st.dataframe(pd.DataFrame(matrix_rows), hide_index=True, **STRETCH_KW)


# ---------------------------------------------------------------------------
# 5. 카테고리 섹션 및 메인 렌더링
# ---------------------------------------------------------------------------
def render_category_section(
    category: str,
    top3_df: pd.DataFrame,
    api_key: str,
    years: Tuple[int, ...],
    base_year: int,
    reprt_code: str,
    reprt_label: str,
) -> None:
    meta = CATEGORY_META[category]
    is_fin = meta["is_financial"]

    if top3_df.empty:
        st.warning(f"현재 KRX 상장 목록에서 '{category}' 조건에 부합하는 기업을 찾지 못했습니다.")
        return

    companies_key = tuple(
        (str(r["Code"]), str(r["Name"]), int(r["CategoryRank"])) for _, r in top3_df.iterrows()
    )
    marcap_pairs = tuple(
        (str(r["Code"]), float(r["Marcap"]) / 1e8) for _, r in top3_df.iterrows()
    )

    data_source_note = ""
    fin_df = pd.DataFrame()

    if not api_key:
        fin_df = generate_sample_dummy_data(top3_df, years, is_fin)
        data_source_note = "사이드바에 OpenDART API 키가 입력되지 않아 샘플 더미 데이터(미리보기)로 표시 중입니다."
    else:
        with st.spinner(f"{category} Top 3 기업의 재무제표 지수를 불러오는 중..."):
            try:
                fin_df = fetch_opendart_financials(
                    api_key=api_key,
                    companies=companies_key,
                    years=years,
                    reprt_code=reprt_code,
                    is_financial_sector=is_fin,
                    marcap_pairs=marcap_pairs,
                )
                if fin_df.empty:
                    data_source_note = (
                        f"선택한 기준 연도({years[0]}~{years[-1]}년) 및 {reprt_label} 공시가 아직 제출되지 않았거나 "
                        "조회된 데이터가 없습니다. 기준 연도를 1년 이전으로 조정해 보세요."
                    )
            except Exception as exc:
                if reprt_code == "11011":
                    fin_df = fetch_fdr_finstate_fallback(companies_key, years, is_fin, marcap_pairs=marcap_pairs)
                if not fin_df.empty:
                    data_source_note = (
                        f"OpenDART 연결 제한({exc})으로 인해 FinanceDataReader 연간 재무제표 데이터로 대체 표시합니다."
                    )
                else:
                    fin_df = generate_sample_dummy_data(top3_df, years, is_fin)
                    data_source_note = f"OpenDART 호출 오류({exc})가 발생하여 샘플 미리보기 데이터로 대체 표시합니다."

    available_years = sorted(fin_df["연도"].unique()) if not fin_df.empty else []
    target_bar_year = (
        base_year if (base_year in available_years) else (available_years[-1] if available_years else base_year)
    )

    latest_fin_by_code: Dict[str, pd.Series] = {}
    prev_fin_by_code: Dict[str, pd.Series] = {}
    if not fin_df.empty:
        for code in fin_df["종목코드"].unique():
            c_sub = fin_df[fin_df["종목코드"] == code].sort_values("연도")
            c_cur = c_sub[c_sub["연도"] == target_bar_year]
            cur_row = c_cur.iloc[-1] if not c_cur.empty else c_sub.iloc[-1]
            latest_fin_by_code[code] = cur_row
            c_prv = c_sub[c_sub["연도"] < int(cur_row["연도"])]
            if not c_prv.empty:
                prev_fin_by_code[code] = c_prv.iloc[-1]

    # [탭 바로 하단] 금융 분야 선택 시 재무지표 구조 안내문을 최상단에 먼저 표시
    if is_fin:
        st.markdown(
            """
            <div class="notice-box">
                <b>금융 분야 재무지표 안내</b><br>
                은행·보험·금융지주사는 일반 제조·IT 기업과 재무제표 계정 체계가 다릅니다. 유동/비유동 구분을 적용하지 않아
                <b>유동비율</b>이 산출되지 않으며, 예수금 및 보험계약부채 특성상 일반 부채비율 대신
                <b>ROE, ROA, 영업이익률, 순이익률, 자기자본비율, PER·PBR, 영업이익, 당기순이익, 자산총계</b> 위주로 표시합니다.
            </div>
            """,
            unsafe_allow_html=True,
        )

    # [상단] 시가총액 + 기업별 ROE 등 핵심 재무제표 지수 통합 카드
    st.markdown(
        f'<div class="section-title">{meta["label"]} 분야 시가총액 상위 3개사 및 핵심 재무지수 '
        f'<span style="font-weight:400; font-size:0.84rem; color:#64748B;">({meta["desc"]})</span></div>',
        unsafe_allow_html=True,
    )

    card_cols = st.columns(3)
    for idx, (_, row) in enumerate(top3_df.iterrows()):
        code = str(row["Code"])
        chg = float(row.get("ChangesRatio", 0.0))
        chg_color = "#DC2626" if chg > 0 else ("#2563EB" if chg < 0 else "#64748B")
        chg_sign = "+" if chg > 0 else ""
        close_px = int(row.get("Close", 0))
        sec_text = row.get("SectorName") or "업종 미분류"

        f_cur = latest_fin_by_code.get(code)
        f_prv = prev_fin_by_code.get(code)
        f_yr_txt = f"{int(f_cur['연도'])}년 {f_cur['재무제표기준']}" if f_cur is not None else f"{target_bar_year}년"

        roe_txt = _fmt_pct(f_cur.get("ROE(%)")) if f_cur is not None else "-"
        roe_delta_html = ""
        if f_cur is not None and f_prv is not None and pd.notna(f_cur.get("ROE(%)")) and pd.notna(f_prv.get("ROE(%)")):
            d_roe = float(f_cur["ROE(%)"]) - float(f_prv["ROE(%)"])
            d_col = "#059669" if d_roe > 0 else ("#DC2626" if d_roe < 0 else "#64748B")
            d_sgn = "+" if d_roe > 0 else ""
            roe_delta_html = f'<span class="kpi-delta" style="color:{d_col};">({d_sgn}{d_roe:.1f}%p)</span>'

        roa_txt = _fmt_pct(f_cur.get("ROA(%)")) if f_cur is not None else "-"
        opm_txt = _fmt_pct(f_cur.get("영업이익률(%)")) if f_cur is not None else "-"
        npm_txt = _fmt_pct(f_cur.get("순이익률(%)")) if f_cur is not None else "-"

        if is_fin:
            stab_lbl = "자기자본비율"
            stab_txt = _fmt_pct(f_cur.get("자기자본비율(%)")) if f_cur is not None else "-"
        else:
            stab_lbl = "부채비율"
            stab_txt = _fmt_pct(f_cur.get("부채비율(%)")) if f_cur is not None else "-"

        per_v = _fmt_mult(f_cur.get("PER(배)")) if f_cur is not None else "-"
        pbr_v = _fmt_mult(f_cur.get("PBR(배)")) if f_cur is not None else "-"
        val_txt = f"{per_v} · {pbr_v}" if (per_v != "-" or pbr_v != "-") else "-"

        with card_cols[idx]:
            st.markdown(
                f"""
                <div class="top-card">
                    <div class="top-card-header">
                        <span class="rank-pill">{category} {int(row['CategoryRank'])}위 · 전체 {int(row['OverallRank'])}위</span>
                        <span class="mkt-tag">{row.get('Market', 'KRX')}</span>
                    </div>
                    <div class="corp-title">{row['Name']}<span class="corp-code">{code}</span></div>
                    <div class="marcap-val">{format_marcap_krw(float(row['Marcap']))}</div>
                    <div class="meta-line" style="margin-bottom:0.18rem;">
                        현재가 {close_px:,}원
                        <span style="color:{chg_color}; font-weight:600; margin-left:0.28rem;">({chg_sign}{chg:.2f}%)</span>
                    </div>
                    <div class="meta-line" title="{sec_text}">업종: {sec_text}</div>
                    <div class="card-index-header">
                        <span>주요 재무제표 지수</span>
                        <span>{f_yr_txt}</span>
                    </div>
                    <div class="kpi-grid">
                        <div class="kpi-cell highlight">
                            {build_tooltip_html('ROE')}
                            <div class="kpi-label">ROE</div>
                            <div class="kpi-val">{roe_txt}{roe_delta_html}</div>
                        </div>
                        <div class="kpi-cell">
                            {build_tooltip_html('ROA')}
                            <div class="kpi-label">ROA</div>
                            <div class="kpi-val">{roa_txt}</div>
                        </div>
                        <div class="kpi-cell">
                            {build_tooltip_html('영업이익률')}
                            <div class="kpi-label">영업이익률</div>
                            <div class="kpi-val">{opm_txt}</div>
                        </div>
                        <div class="kpi-cell">
                            {build_tooltip_html('순이익률')}
                            <div class="kpi-label">순이익률</div>
                            <div class="kpi-val">{npm_txt}</div>
                        </div>
                        <div class="kpi-cell">
                            {build_tooltip_html(stab_lbl)}
                            <div class="kpi-label">{stab_lbl}</div>
                            <div class="kpi-val">{stab_txt}</div>
                        </div>
                        <div class="kpi-cell">
                            {build_tooltip_html('PER_PBR')}
                            <div class="kpi-label">PER · PBR</div>
                            <div class="kpi-val" style="font-size:0.8rem;">{val_txt}</div>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    if data_source_note:
        st.caption(f"ℹ️ {data_source_note}")

    if fin_df.empty:
        return

    df_bar = fin_df[fin_df["연도"] == target_bar_year].copy()

    # 금융 분야 안내문 바로 아래(및 각 탭 동일 위치)에 리포트 형식 Top 3 종합 비교 브리핑 표시
    report_html = build_top3_comparison_report_html(
        category=category,
        top3_df=top3_df,
        fin_df=fin_df,
        df_bar=df_bar,
        target_year=target_bar_year,
        reprt_label=reprt_label,
        is_fin=is_fin,
    )
    if report_html:
        st.markdown(report_html, unsafe_allow_html=True)

    # 개별 기업별 재무제표 지수 상세 성적표 조회 섹션
    st.markdown(
        '<div class="section-title">🔎 기업별 재무제표 지수 상세 조회</div>',
        unsafe_allow_html=True,
    )
    corp_options = {
        f"{int(r['CategoryRank'])}위 {r['Name']}": str(r["Code"])
        for _, r in top3_df.iterrows()
    }
    option_labels = list(corp_options.keys())

    if hasattr(st, "segmented_control"):
        chosen_label = st.segmented_control(
            "상세 조회할 기업 선택",
            options=option_labels,
            default=option_labels[0],
            key=f"seg_corp_{category}",
            label_visibility="collapsed",
        )
        if not chosen_label:
            chosen_label = option_labels[0]
    else:
        chosen_label = st.radio(
            "상세 조회할 기업 선택",
            options=option_labels,
            horizontal=True,
            key=f"rad_corp_{category}",
            label_visibility="collapsed",
        )

    render_company_index_detail(fin_df, corp_options[chosen_label], is_fin)

    # ① 상위 3개사 핵심 재무지수 비교 그룹 막대 차트
    st.markdown(
        f'<div class="section-title">① 상위 3개사 핵심 재무지수 비교 ({target_bar_year}년 {reprt_label})</div>',
        unsafe_allow_html=True,
    )
    bar_col1, bar_col2 = st.columns(2)

    if is_fin:
        with bar_col1:
            fig_b1 = build_grouped_bar_chart(
                df_bar,
                metrics=[
                    ("ROE(%)", "ROE"),
                    ("ROA(%)", "ROA"),
                    ("영업이익률(%)", "영업이익률"),
                    ("순이익률(%)", "순이익률"),
                    ("자기자본비율(%)", "자기자본비율"),
                ],
                title="수익성 · 자본효율성 지수 비교 (%)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b1, key=f"bar1_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

        with bar_col2:
            fig_b2 = build_grouped_bar_chart(
                df_bar,
                metrics=[
                    ("자산총계(억원)", "자산총계"),
                    ("자본총계(억원)", "자본총계"),
                ],
                title="자산 및 자본 규모 비교 (조 원)",
                unit_suffix="조",
                scale_divisor=10000.0,
            )
            st.plotly_chart(fig_b2, key=f"bar2_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
    else:
        with bar_col1:
            fig_b1 = build_grouped_bar_chart(
                df_bar,
                metrics=[
                    ("ROE(%)", "ROE"),
                    ("ROA(%)", "ROA"),
                    ("영업이익률(%)", "영업이익률"),
                    ("순이익률(%)", "순이익률"),
                    ("매출액증가율(%)", "매출액 증가율"),
                ],
                title="수익성 · 성장성 지수 비교 (%)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b1, key=f"bar1_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

        with bar_col2:
            stability_metrics = [("부채비율(%)", "부채비율")]
            if df_bar["유동비율(%)"].notna().any():
                stability_metrics.append(("유동비율(%)", "유동비율"))
            stability_metrics.append(("자기자본비율(%)", "자기자본비율"))

            fig_b2 = build_grouped_bar_chart(
                df_bar,
                metrics=stability_metrics,
                title="재무안정성 지수 비교 (%)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b2, key=f"bar2_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    # ② 최근 3개년 재무지수(ROE 등) 및 실적 추이 꺾은선 차트
    st.markdown(
        f'<div class="section-title">② 최근 3개년 재무지수 및 실적 추이 ({years[0]}년 ~ {years[-1]}년)</div>',
        unsafe_allow_html=True,
    )

    ratio_choices = {
        "ROE (자기자본이익률, %)": ("ROE(%)", "%"),
        "ROA (총자산이익률, %)": ("ROA(%)", "%"),
        "영업이익률 (%)": ("영업이익률(%)", "%"),
        "순이익률 (%)": ("순이익률(%)", "%"),
        "자기자본비율 (%)": ("자기자본비율(%)", "%"),
        "PER (배)": ("PER(배)", "배"),
        "PBR (배)": ("PBR(배)", "배"),
    }
    if not is_fin:
        ratio_choices["부채비율 (%)"] = ("부채비율(%)", "%")
        if fin_df["유동비율(%)"].notna().any():
            ratio_choices["유동비율 (%)"] = ("유동비율(%)", "%")
        ratio_choices["매출액 증가율 (%)"] = ("매출액증가율(%)", "%")

    sel_col1, sel_col2 = st.columns(2)
    choice_keys = list(ratio_choices.keys())
    with sel_col1:
        idx_left_label = st.selectbox(
            "좌측 지수 추이 선택",
            options=choice_keys,
            index=0,
            key=f"sel_ratio_l_{category}",
        )
        l_col, l_unit = ratio_choices[idx_left_label]
        fig_rl = build_trend_line_chart(fin_df, l_col, f"{idx_left_label} 3개년 추이", l_unit, decimals=2)
        st.plotly_chart(fig_rl, key=f"line_rl_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    with sel_col2:
        idx_right_label = st.selectbox(
            "우측 지수 추이 선택",
            options=choice_keys,
            index=2,
            key=f"sel_ratio_r_{category}",
        )
        r_col, r_unit = ratio_choices[idx_right_label]
        fig_rr = build_trend_line_chart(fin_df, r_col, f"{idx_right_label} 3개년 추이", r_unit, decimals=2)
        st.plotly_chart(fig_rr, key=f"line_rr_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    line_col1, line_col2 = st.columns(2)
    if is_fin:
        with line_col1:
            fig_l1 = build_trend_line_chart(fin_df, "영업이익(억원)", "영업이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l1, key=f"line1_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
        with line_col2:
            fig_l2 = build_trend_line_chart(fin_df, "당기순이익(억원)", "당기순이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l2, key=f"line2_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
    else:
        with line_col1:
            fig_l1 = build_trend_line_chart(fin_df, "매출액(억원)", "매출액 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l1, key=f"line1_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
        with line_col2:
            fig_l2 = build_trend_line_chart(fin_df, "영업이익(억원)", "영업이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l2, key=f"line2_{category}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    # ③ 상세 지표 비교 테이블 및 CSV 다운로드
    tbl_col1, tbl_col2 = st.columns([3, 1])
    with tbl_col1:
        st.markdown('<div class="section-title">③ 전체 재무제표 지수 비교 테이블</div>', unsafe_allow_html=True)
    with tbl_col2:
        csv_bytes = fin_df.sort_values(["연도", "순위"], ascending=[False, True]).to_csv(index=False).encode("utf-8-sig")
        st.write("")
        st.download_button(
            label=f"📥 {category} 재무지수 CSV 다운로드",
            data=csv_bytes,
            file_name=f"dart_top3_{category}_{years[0]}_{years[-1]}.csv",
            mime="text/csv",
            key=f"csv_{category}",
            **STRETCH_KW,
        )

    formatted_tbl = format_display_table(fin_df, is_fin)
    st.dataframe(formatted_tbl, hide_index=True, **STRETCH_KW)


def main() -> None:
    default_api_key = get_default_api_key()
    now_year = datetime.now().year

    with st.sidebar:
        st.markdown("### ⚙️ 조회 설정")
        api_key_input = st.text_input(
            "OpenDART API 인증키",
            value=default_api_key,
            type="password",
            placeholder="40자리 OpenDART API 키 입력",
            help=".env 또는 Streamlit Secrets의 DART_API_KEY를 자동으로 불러오며, 비워두면 샘플 더미 데이터로 미리보기가 동작합니다.",
        ).strip()

        reprt_label = st.selectbox(
            "보고서 종류",
            options=list(REPORT_OPTIONS.keys()),
            index=0,
            help="사업보고서(연간)를 기본으로 조회하며, 분기·반기 보고서 선택도 가능합니다.",
        )
        reprt_code = REPORT_OPTIONS[reprt_label]

        year_candidates = [now_year, now_year - 1, now_year - 2, now_year - 3]
        default_year_idx = 1 if reprt_code == "11011" else 0
        base_year = st.selectbox(
            "기준 연도 (최근 3개년 자동 구성)",
            options=year_candidates,
            index=default_year_idx,
        )
        years = (base_year - 2, base_year - 1, base_year)
        st.caption(f"분석 대상 구간: **{years[0]}년 · {years[1]}년 · {years[2]}년**")

        st.divider()
        st.markdown("### 🔍 분류 옵션")
        include_semi_in_ai = st.checkbox(
            "AI 분야에 반도체 제조업 포함",
            value=False,
            help="해제 시 AI 플랫폼·SW·클라우드·로보틱스 기업 중심으로 AI Top 3를 선정하며, 체크 시 메모리/AI 반도체 제조사를 함께 포함합니다.",
        )

        if st.button("🔄 캐시 초기화 및 새로고침", **STRETCH_KW):
            st.cache_data.clear()
            st.rerun()

        st.divider()
        st.caption(
            "**제공 재무제표 지수**\n"
            "- 수익성: ROE, ROA, 영업이익률, 순이익률\n"
            "- 안정성: 부채비율, 유동비율, 자기자본비율\n"
            "- 성장성: 매출액·영업이익 증가율\n"
            "- 밸류에이션: PER, PBR"
        )

    with st.spinner("KRX 상장종목 시가총액 및 업종 데이터를 불러오는 중..."):
        try:
            universe_df, krx_ref_label = load_krx_universe()
        except Exception as exc:
            st.error(f"KRX 종목 데이터를 불러오지 못했습니다: {exc}")
            return

    mode_badge = (
        '<span class="status-badge live">● OpenDART API 연동 활성</span>'
        if api_key_input
        else '<span class="status-badge preview">● 샘플 미리보기 모드 (API 키 미입력)</span>'
    )
    st.markdown(
        f"""
        <div class="app-header">
            <h1 class="app-title">국내 주요 산업 Top 3 재무제표 비교 대시보드</h1>
            <div class="app-subtitle">
                현재 시가총액 기준 분야별 상위 3개 보통주를 자동 추출하고, ROE·ROA·영업이익률·부채비율·PER·PBR 등 재무제표 분석 지수를 비교합니다.
            </div>
            <div class="badge-row">
                {mode_badge}
                <span class="status-badge">시세 기준: {krx_ref_label}</span>
                <span class="status-badge">보통주 {len(universe_df):,}개 (우선주·스팩·리츠 제외)</span>
                <span class="status-badge">{base_year}년 {reprt_label} 외 3개년</span>
                <span class="status-badge mobile-tip">📱 좌측 상단 [&gt;] 버튼에서 연도·보고서 변경</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    category_keys = ["금융", "IT", "AI", "산업"]
    top3_by_cat = {
        cat: select_category_top3(universe_df, cat, include_semi_in_ai=include_semi_in_ai)
        for cat in category_keys
    }

    tabs = st.tabs([f"{cat} Top 3" for cat in category_keys])
    for tab, cat in zip(tabs, category_keys):
        with tab:
            render_category_section(
                category=cat,
                top3_df=top3_by_cat[cat],
                api_key=api_key_input,
                years=years,
                base_year=base_year,
                reprt_code=reprt_code,
                reprt_label=reprt_label,
            )


if __name__ == "__main__":
    main()
