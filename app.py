import io
import os
import re
import ssl
import zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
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

from diagnosis_view import render_dart_diagnosis_page

# .env 환경변수 로드
load_dotenv()

# 페이지 기본 설정 (initial_sidebar_state="auto": 데스크톱은 펼침, 모바일 화면은 자동 접힘)
st.set_page_config(
    page_title="DART 재무 진단 대시보드",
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
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1320px;
    }
    .version-bar-label {
        font-size: 0.76rem;
        font-weight: 700;
        color: #475569;
        margin-bottom: 0.25rem;
        letter-spacing: -0.01em;
    }
    .app-header {
        border-bottom: 1px solid #E2E8F0;
        padding-bottom: 1.0rem;
        margin-top: 0.35rem;
        margin-bottom: 1.15rem;
    }
    .app-title {
        font-size: 1.6rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.02em;
        line-height: 1.32;
        margin: 0;
        word-break: keep-all;
    }
    .app-subtitle {
        font-size: 0.9rem;
        color: #64748B;
        margin-top: 0.3rem;
        line-height: 1.48;
        word-break: keep-all;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.42rem;
        margin-top: 0.68rem;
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
    .status-badge.finmode {
        background-color: #ECFDF5;
        border-color: #A7F3D0;
        color: #047857;
        font-weight: 600;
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
        padding: 1.05rem 1.12rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        margin-bottom: 0.85rem;
        overflow: visible;
    }
    .top-card.fin-ranked {
        border-top: 3px solid #0D9488;
    }
    .top-card-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.35rem;
        margin-bottom: 0.45rem;
        flex-wrap: wrap;
    }
    .rank-pill {
        display: inline-block;
        padding: 0.16rem 0.54rem;
        border-radius: 6px;
        font-size: 0.74rem;
        font-weight: 700;
        background: #EFF6FF;
        color: #1E40AF;
        white-space: nowrap;
    }
    .rank-pill.fin {
        background: #ECFDF5;
        color: #065F46;
    }
    .rank-shift {
        display: inline-block;
        padding: 0.13rem 0.46rem;
        border-radius: 5px;
        font-size: 0.71rem;
        font-weight: 600;
        white-space: nowrap;
    }
    .rank-shift.up {
        background: #ECFDF5;
        color: #059669;
    }
    .rank-shift.down {
        background: #FFFBEB;
        color: #B45309;
    }
    .rank-shift.same {
        background: #F1F5F9;
        color: #64748B;
    }
    .mkt-tag {
        font-size: 0.73rem;
        color: #64748B;
        font-weight: 500;
    }
    .corp-title {
        font-size: 1.11rem;
        font-weight: 700;
        color: #0F172A;
        margin: 0.1rem 0 0.14rem 0;
        line-height: 1.3;
    }
    .corp-code {
        font-size: 0.78rem;
        font-weight: 400;
        color: #64748B;
        margin-left: 0.28rem;
    }
    .marcap-val {
        font-size: 1.24rem;
        font-weight: 700;
        color: #1E3A8A;
        margin: 0.3rem 0 0.18rem 0;
    }
    .finscore-val {
        font-size: 1.22rem;
        font-weight: 700;
        color: #0F766E;
        margin: 0.3rem 0 0.16rem 0;
    }
    .trait-tag {
        display: inline-block;
        font-size: 0.71rem;
        font-weight: 600;
        color: #334155;
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 5px;
        padding: 0.1rem 0.45rem;
        margin-bottom: 0.25rem;
    }
    .meta-line {
        font-size: 0.78rem;
        color: #64748B;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .card-index-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-top: 0.65rem;
        padding-top: 0.56rem;
        border-top: 1px solid #F1F5F9;
        font-size: 0.72rem;
        font-weight: 600;
        color: #64748B;
    }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.38rem;
        margin-top: 0.38rem;
        overflow: visible;
    }
    .kpi-grid.compact-4col {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .kpi-cell {
        position: relative;
        background: #F8FAFC;
        border: 1px solid #EEF2F6;
        border-radius: 8px;
        padding: 0.4rem 0.45rem;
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
        font-size: 0.68rem;
        color: #64748B;
        font-weight: 500;
        margin-bottom: 0.08rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .kpi-cell.highlight .kpi-label {
        color: #1E40AF;
        font-weight: 600;
    }
    .kpi-val {
        font-size: 0.85rem;
        font-weight: 700;
        color: #0F172A;
        letter-spacing: -0.01em;
        line-height: 1.25;
        word-break: keep-all;
    }
    .kpi-delta {
        display: inline-block;
        font-size: 0.64rem;
        font-weight: 600;
        margin-left: 0.1rem;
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
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n+1) .idx-tooltip,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n+1) .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:first-child .idx-tooltip {
        left: 0;
        transform: translateX(0) translateY(4px);
    }
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n+1):hover .idx-tooltip,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n+1):hover .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:first-child:hover .idx-tooltip {
        transform: translateX(0) translateY(0);
    }
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n+1) .idx-tooltip::after,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n+1) .idx-tooltip::after,
    .detail-metric-grid > .detail-metric-card:first-child .idx-tooltip::after {
        left: 24px;
        transform: none;
    }
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n) .idx-tooltip,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n) .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:last-child .idx-tooltip {
        left: auto;
        right: 0;
        transform: translateX(0) translateY(4px);
    }
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n):hover .idx-tooltip,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n):hover .idx-tooltip,
    .detail-metric-grid > .detail-metric-card:last-child:hover .idx-tooltip {
        transform: translateX(0) translateY(0);
    }
    .kpi-grid:not(.compact-4col) > .kpi-cell:nth-child(3n) .idx-tooltip::after,
    .kpi-grid.compact-4col > .kpi-cell:nth-child(2n) .idx-tooltip::after,
    .detail-metric-grid > .detail-metric-card:last-child .idx-tooltip::after {
        left: auto;
        right: 24px;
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
        margin: 1.35rem 0 0.58rem 0;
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
        padding: 0.85rem 1.05rem;
        border-radius: 8px;
        font-size: 0.84rem;
        color: #334155;
        margin: 0.35rem 0 0.45rem 0;
        line-height: 1.58;
        word-break: keep-all;
    }
    .notice-box.fin-basis {
        background-color: #F0FDF4;
        border-left: 3px solid #0D9488;
        border-top-color: #CCFBF1;
        border-right-color: #CCFBF1;
        border-bottom-color: #CCFBF1;
    }
    .notice-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.5rem 1rem;
        margin-top: 0.5rem;
    }
    .notice-point {
        font-size: 0.81rem;
        color: #334155;
        line-height: 1.5;
    }
    .summary-box {
        background-color: #FFFFFF;
        border: 1px solid #DBEAFE;
        border-top: 3px solid #1D4ED8;
        border-radius: 10px;
        padding: 0.95rem 1.15rem;
        font-size: 0.85rem;
        color: #1E293B;
        margin: 0.45rem 0 1.1rem 0;
        line-height: 1.62;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        word-break: keep-all;
    }
    .summary-box.fin-basis {
        border-color: #CCFBF1;
        border-top-color: #0D9488;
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
    .summary-tag.fin-basis {
        color: #065F46;
        background: #ECFDF5;
        border-color: #A7F3D0;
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
    /* 탭 터치 영역, 넉넉한 여백 및 탭 간 '|' 구분선 표시 */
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
        .notice-grid {
            grid-template-columns: 1fr;
        }
    }

    /* ---------------- 모바일 반응형 (<= 768px) ---------------- */
    @media (max-width: 768px) {
        .block-container {
            padding-top: 0.9rem !important;
            padding-left: 0.8rem !important;
            padding-right: 0.8rem !important;
            padding-bottom: 2.4rem !important;
        }
        .app-header {
            padding-bottom: 0.85rem;
            margin-bottom: 0.95rem;
        }
        .app-title {
            font-size: 1.22rem;
        }
        .app-subtitle {
            font-size: 0.81rem;
            margin-top: 0.26rem;
        }
        .badge-row {
            gap: 0.32rem;
            margin-top: 0.55rem;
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
            font-size: 0.84rem !important;
            padding-left: 0.25rem !important;
            padding-right: 0.25rem !important;
            min-height: 40px;
        }
        div[data-testid="stTabs"] [role="tab"]:not(:last-child)::after {
            right: -0.65rem;
        }
        .top-card {
            padding: 0.95rem 1rem;
            margin-bottom: 0.55rem;
        }
        .kpi-grid.compact-4col {
            grid-template-columns: repeat(3, minmax(0, 1fr));
        }
        .corp-title {
            font-size: 1.05rem;
        }
        .marcap-val, .finscore-val {
            font-size: 1.16rem;
            margin: 0.24rem 0 0.15rem 0;
        }
        .meta-line {
            white-space: normal;
            line-height: 1.4;
        }
        .section-title {
            font-size: 0.97rem;
            margin: 1.15rem 0 0.48rem 0;
        }
        .notice-box {
            font-size: 0.8rem;
            padding: 0.72rem 0.85rem;
        }
        .notice-grid {
            grid-template-columns: 1fr;
            gap: 0.38rem;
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
        .kpi-grid, .kpi-grid.compact-4col {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
        .app-title {
            font-size: 1.12rem;
        }
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Top 10 시계열 차트용 10색 팔레트
COMPANY_COLORS = [
    "#1D4ED8",
    "#0D9488",
    "#6366F1",
    "#D97706",
    "#DC2626",
    "#059669",
    "#7C3AED",
    "#2563EB",
    "#DB2777",
    "#475569",
]

PLOTLY_CHART_CONFIG = {
    "displayModeBar": False,
    "responsive": True,
    "scrollZoom": False,
}

MODE_MARCAP = "📈 시가총액 기준"
MODE_FINANCIAL = "📊 재무제표 기준"
TOP_N_DISPLAY = 10
CANDIDATE_POOL_SIZE = 22


def _get_stretch_kw() -> dict:
    try:
        ver_parts = [int(re.sub(r"\D.*", "", p) or "0") for p in st.__version__.split(".")[:2]]
        if tuple(ver_parts) >= (1, 45):
            return {"width": "stretch"}
    except Exception:
        pass
    return {"use_container_width": True}


STRETCH_KW = _get_stretch_kw()


def get_default_api_key() -> str:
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
        "자본을 굴려 얼마만큼의 순이익을 창출했는지 보여주는 대표 자본효율 지표입니다. (단, 기타포괄손익 등으로 자기자본 분모가 커진 기업은 상대적으로 낮게 보일 수 있습니다.)",
    ),
    "ROA": (
        "ROA · 총자산이익률",
        "당기순이익 ÷ 자산총계 × 100",
        "자기자본과 부채를 합친 기업의 전체 자산을 얼마나 효율적으로 운용해 순이익을 냈는지 보여줍니다.",
    ),
    "영업이익률": (
        "영업이익률",
        "영업이익 ÷ 매출액(영업수익) × 100",
        "매출 대비 본업(영업활동)에서 남긴 이익 비중입니다. (금융권은 은행·보험 IFRS17 등 업권별 영업수익 인식 기준에 차이가 있습니다.)",
    ),
    "순이익률": (
        "순이익률",
        "당기순이익 ÷ 매출액(영업수익) × 100",
        "이자·영업외손익·법인세까지 모두 반영한 최종 순이익 비율입니다.",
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
        "주가가 순이익(PER) 및 순자산(PBR)의 몇 배에 거래되는지 보여주며, 미래 주주환원 기대치와 보유 지분가치 프리미엄 등이 반영됩니다.",
    ),
}


def build_tooltip_html(key: str) -> str:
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
# OpenSSL 3 호환 HTTP 세션
# ---------------------------------------------------------------------------
class LegacyTLSAdapter(HTTPAdapter):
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
    if krx_df is None or desc_df is None or len(krx_df) < 500 or "Marcap" not in krx_df.columns:
        return False
    mcap_max = pd.to_numeric(krx_df["Marcap"], errors="coerce").fillna(0).max()
    if mcap_max <= 0:
        return False
    ind_cnt = desc_df["Industry"].notna().sum() if "Industry" in desc_df.columns else 0
    sec_cnt = desc_df["Sector"].notna().sum() if "Sector" in desc_df.columns else 0
    return (ind_cnt >= 100) or (sec_cnt >= 100)


def _fetch_fdr_cache_fallback() -> Tuple[pd.DataFrame, pd.DataFrame, str]:
    base_krx = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/krx"
    base_desc = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/refs/heads/master/data/listing/desc"

    for delta in range(0, 15):
        dt_obj = datetime.now() - timedelta(days=delta)
        if dt_obj.weekday() >= 5:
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

    # 스팩(SPAC) · 리츠(REITs, 단 '메리츠'는 제외하지 않도록 부정형 후방탐색 적용) · 관리/환기종목 제외
    exclude_name_pattern = r"스팩|SPAC|기업인수목적|(?<!메)리츠|REIT|맥쿼리인프라|투융자|선박투자|부동산투자"
    merged = merged[~merged["Name"].astype(str).str.contains(exclude_name_pattern, case=False, regex=True, na=False)]
    merged = merged[~merged["DeptName"].str.contains(r"SPAC|스팩|관리종목|투자주의환기", case=False, regex=True, na=False)]
    merged = merged[~merged["SectorName"].str.contains(r"스팩|기업인수목적", case=False, regex=True, na=False)]

    merged = merged[merged["Marcap"] > 0].sort_values("Marcap", ascending=False).reset_index(drop=True)
    merged["OverallRank"] = merged.index + 1
    return merged, ref_label


def select_category_candidates(
    universe: pd.DataFrame,
    category: str,
    include_semi_in_ai: bool = False,
    limit: int = CANDIDATE_POOL_SIZE,
) -> pd.DataFrame:
    """
    업종(SectorName) 및 주요제품(ProductDesc) 키워드 매핑을 통해
    카테고리별 대표 상장 기업 후보군(기본 상위 22개사)을 동적으로 추출하고 시가총액 순위를 부여합니다.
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
        ) or bool(re.search(r"반도체", f"{name} {prod}"))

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
            is_ai_semi = include_semi_in_ai and (
                bool(re.search(r"반도체 제조", sec)) or bool(re.search(r"반도체", f"{name} {prod}"))
            )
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
        empty_df["MarcapRank"] = pd.Series(dtype=int)
        empty_df["CategoryRank"] = pd.Series(dtype=int)
        return empty_df

    mask = [bool(matches(row)) for _, row in universe.iterrows()]
    filtered = universe.loc[mask].copy()
    if filtered.empty:
        filtered["MarcapRank"] = pd.Series(dtype=int)
        filtered["CategoryRank"] = pd.Series(dtype=int)
        return filtered

    filtered = filtered.sort_values("Marcap", ascending=False).head(limit).reset_index(drop=True)
    filtered["MarcapRank"] = filtered.index + 1
    filtered["CategoryRank"] = filtered["MarcapRank"]
    return filtered


# ---------------------------------------------------------------------------
# 2. OpenDART API 연동 (corp_code 매핑, CFS->OFS Fallback, 병렬 보완 조회)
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
    url = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"
    for fs_div, fs_label in [("CFS", "연결(CFS)"), ("OFS", "별도(OFS)")]:
        try:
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
        except Exception:
            continue
    return {}, None


def _fetch_cmpny_indx_batch(
    session: requests.Session,
    api_key: str,
    corp_codes_csv: str,
    year: int,
    reprt_code: str,
) -> Dict[str, Dict[str, float]]:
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
            timeout=25,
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

        # 주요계정 미제공 기업(금융권 등) 식별 후 병렬 보완 조회
        parsed_by_code: Dict[str, Tuple[Dict[str, Optional[float]], Optional[str]]] = {}
        missing_targets: List[Tuple[str, str]] = []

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
            if has_core:
                parsed_by_code[code] = (acnts, fs_basis)
            elif cc:
                missing_targets.append((code, cc))

        if missing_targets:
            def _fallback_worker(pair: Tuple[str, str]):
                sc, ccode = pair
                local_sess = create_http_session()
                return sc, _fetch_single_acnt_all_fallback(local_sess, api_key, ccode, year, reprt_code)

            with ThreadPoolExecutor(max_workers=8) as pool_ex:
                for sc, res_pair in pool_ex.map(_fallback_worker, missing_targets):
                    parsed_by_code[sc] = res_pair

        for code, name, rank in companies:
            cc = stock_to_corp.get(code, "")
            acnts, fs_basis = parsed_by_code.get(code, ({}, None))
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
# 3. API 키 미입력 시 샘플 더미 데이터 & 네트워크 제한 시 병렬 FDR 스냅샷 보조
# ---------------------------------------------------------------------------
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_fdr_finstate_fallback(
    companies: Tuple[Tuple[str, str, int], ...],
    years: Tuple[int, ...],
    is_financial_sector: bool,
    marcap_pairs: Tuple[Tuple[str, float], ...] = (),
) -> pd.DataFrame:
    """병렬 스레드 풀을 이용해 다수 후보 기업의 연간 재무제표 지수를 빠르게 조회합니다."""
    marcap_map_eok = {k: v for k, v in marcap_pairs}

    def _fetch_one_company(item: Tuple[str, str, int]) -> List[dict]:
        code, name, rank = item
        local_recs: List[dict] = []
        try:
            snap = fdr.SnapDataReader(f"NAVER/FINSTATE/{code}")
            if snap is None or snap.empty:
                return local_recs
            snap = snap.copy()
            snap["Year"] = snap.index.year
            snap = snap.drop_duplicates(subset=["Year"], keep="first").set_index("Year")
        except Exception:
            return local_recs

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

            local_recs.append(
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
        return local_recs

    records: List[dict] = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        for comp_recs in executor.map(_fetch_one_company, companies):
            records.extend(comp_recs)

    df = pd.DataFrame(records)
    return _enrich_timeseries_and_valuation(df, marcap_map_eok)


def generate_sample_dummy_data(
    pool_df: pd.DataFrame,
    years: Tuple[int, ...],
    is_financial_sector: bool,
) -> pd.DataFrame:
    records: List[dict] = []
    marcap_map_eok: Dict[str, float] = {}

    for _, row in pool_df.iterrows():
        code = str(row["Code"])
        name = str(row["Name"])
        rank = int(row["MarcapRank"])
        marcap_eok = max(float(row["Marcap"]) / 1e8, 3000.0)
        marcap_map_eok[code] = marcap_eok

        rng = np.random.default_rng(int(code) if code.isdigit() else abs(hash(code)) % 100000)

        if is_financial_sector:
            base_assets = marcap_eok * rng.uniform(7.5, 14.0)
            base_eq_ratio = rng.uniform(0.07, 0.16)
            base_roe = rng.uniform(6.5, 16.5)
            for idx, yr in enumerate(years):
                growth_factor = 1.0 + 0.055 * idx + rng.uniform(-0.015, 0.02)
                assets = round(base_assets * growth_factor, 0)
                equity = round(assets * base_eq_ratio, 0)
                liab = assets - equity
                roe = round(base_roe + rng.uniform(-0.9, 1.1), 2)
                net_inc = round(equity * (roe / 100.0), 0)
                roa = round((net_inc / assets) * 100.0, 2)
                op_inc = round(net_inc * rng.uniform(1.25, 1.38), 0)
                rev = round(op_inc / rng.uniform(0.08, 0.15), 0)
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
            base_rev = marcap_eok * rng.uniform(0.35, 0.85)
            base_opm = rng.uniform(5.5, 22.5)
            base_debt = rng.uniform(28.0, 115.0)
            base_curr = rng.uniform(130.0, 250.0)
            prev_r = base_rev * 0.93
            for idx, yr in enumerate(years):
                g_rate = rng.uniform(3.0, 16.5) if idx > 0 else rng.uniform(2.0, 10.0)
                rev = round(prev_r * (1.0 + g_rate / 100.0), 0)
                opm = round(base_opm + rng.uniform(-2.5, 3.0), 2)
                op_inc = round(rev * (opm / 100.0), 0)
                net_inc = round(op_inc * rng.uniform(0.74, 0.88), 0)
                equity = round(marcap_eok * rng.uniform(0.42, 0.78) * (1.0 + 0.05 * idx), 0)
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
# 4. 시가총액 기준 vs 재무제표 기준 순위 산정 및 특성 진단 엔진
# ---------------------------------------------------------------------------
def _pct_score(series: pd.Series, ascending: bool = True) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    if s.notna().sum() <= 1:
        return pd.Series(50.0, index=series.index)
    ranked = s.rank(pct=True, ascending=ascending, na_option="bottom")
    return (ranked * 100.0).fillna(15.0)


def compute_financial_scores_and_rank(
    pool_df: pd.DataFrame,
    fin_df: pd.DataFrame,
    target_year: int,
    is_fin: bool,
    ranking_mode: str,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    후보 기업군에 대해 재무제표 종합점수(100점 만점)와 재무 순위(FinRank), 기업별 재무 특성 태그를 산출하고,
    선택된 모드(시가총액 기준 / 재무제표 기준)에 따른 상위 10개 기업과 필터링된 재무 시계열을 반환합니다.

    [금융 섹터 재무제표 기준 설계 원칙]
    - 은행지주(예수금 부채 포함)와 보험사(IFRS17 영업수익·책임준비금 구조) 간 회계 기준 차이로 인한
      단순 순이익률·ROA 직접 비교 왜곡을 배제합니다.
    - 기타포괄손익(보유 지분 평가이익 등) 누적에 따른 'ROE 분모(자기자본) 착시' 및 소규모 자본 레버리지 착시를
      동시에 보정하기 위해 자본효율성(ROE 40%)과 실질 이익 체력(당기순이익 35% + 영업이익 15%) 및 자본규모(10%)를 결합합니다.
    """
    if pool_df.empty:
        return pool_df, fin_df, pool_df

    work_pool = pool_df.copy()
    if fin_df.empty:
        work_pool["FinScore"] = 0.0
        work_pool["FinRank"] = work_pool["MarcapRank"]
        work_pool["FinTrait"] = "재무 데이터 미조회"
        top10 = work_pool.head(TOP_N_DISPLAY).copy()
        top10["CategoryRank"] = top10.index + 1
        return top10, fin_df, work_pool

    yr_df = fin_df[fin_df["연도"] == target_year].copy()
    if yr_df.empty:
        latest_yr = int(fin_df["연도"].max())
        yr_df = fin_df[fin_df["연도"] == latest_yr].copy()

    yr_df = yr_df.drop_duplicates(subset=["종목코드"], keep="last")
    scored = pd.merge(work_pool, yr_df, left_on="Code", right_on="종목코드", how="left")

    if is_fin:
        s_roe = _pct_score(scored["ROE(%)"], True)
        s_ni = _pct_score(scored["당기순이익(억원)"], True)
        s_op = _pct_score(scored["영업이익(억원)"], True)
        s_eq = _pct_score(scored["자본총계(억원)"], True)
        raw_score = 0.40 * s_roe + 0.35 * s_ni + 0.15 * s_op + 0.10 * s_eq
    else:
        s_roe = _pct_score(scored["ROE(%)"], True)
        s_opm = _pct_score(scored["영업이익률(%)"], True)
        s_op = _pct_score(scored["영업이익(억원)"], True)
        s_ni = _pct_score(scored["당기순이익(억원)"], True)
        s_debt = _pct_score(scored["부채비율(%)"], False)
        s_grw = _pct_score(scored["매출액증가율(%)"], True)
        raw_score = 0.25 * s_roe + 0.20 * s_opm + 0.25 * s_op + 0.15 * s_ni + 0.10 * s_debt + 0.05 * s_grw
        # 영업적자 기업은 재무제표 우량 순위에서 패널티 부여
        loss_mask = pd.to_numeric(scored["영업이익(억원)"], errors="coerce").fillna(0) < 0
        raw_score = raw_score - loss_mask.astype(float) * 18.0

    # 재무 데이터가 아예 없는 종목은 하단 배치
    no_data_mask = scored["ROE(%)"].isna() & scored["당기순이익(억원)"].isna() & scored["영업이익(억원)"].isna()
    raw_score = np.where(no_data_mask, 0.0, np.clip(raw_score, 5.0, 99.9))
    scored["FinScore"] = pd.Series(raw_score, index=scored.index).round(1)

    # 재무제표 기준 순위 부여 (동점 시 당기순이익 -> ROE 순)
    scored = scored.sort_values(
        by=["FinScore", "당기순이익(억원)", "ROE(%)"],
        ascending=[False, False, False],
        na_position="last",
    ).reset_index(drop=True)
    scored["FinRank"] = scored.index + 1

    # 기업별 재무 특성 한줄 진단 태그 생성 (시총 vs 재무 괴리 해석 지원)
    med_roe = pd.to_numeric(scored["ROE(%)"], errors="coerce").median()
    med_eq = pd.to_numeric(scored["자본총계(억원)"], errors="coerce").median()

    def _diagnose_trait(r: pd.Series) -> str:
        roe_v = r.get("ROE(%)")
        m_rnk = int(r["MarcapRank"])
        f_rnk = int(r["FinRank"])
        eq_v = r.get("자본총계(억원)")
        opm_v = r.get("영업이익률(%)")
        if is_fin:
            if pd.notna(roe_v) and pd.notna(eq_v) and m_rnk <= 3 and f_rnk - m_rnk >= 3 and float(eq_v) > med_eq and float(roe_v) < med_roe:
                return "보유자본·지분가치 우위 (자본분모 영향)"
            if pd.notna(roe_v) and float(roe_v) >= 14.0:
                return "고효율 자본운용(고ROE) 강점"
            if pd.notna(r.get("당기순이익(억원)")) and float(r["당기순이익(억원)"]) >= 35000:
                return "실질 순이익 체력·ROE 균형 우위"
            return "안정적 수익·자본 건전성 유지"
        else:
            if pd.notna(r.get("영업이익(억원)")) and float(r["영업이익(억원)"]) < 0:
                return "미래 성장가치 선반영 (현재 수익성 조정)"
            if m_rnk <= 3 and f_rnk - m_rnk >= 4:
                return "시장 성장기대치·자산가치 프리미엄"
            if pd.notna(roe_v) and float(roe_v) >= 18.0:
                return "고ROE·고마진 수익효율 최상위"
            if pd.notna(opm_v) and float(opm_v) >= 15.0:
                return "본업 영업마진·현금창출력 우위"
            return "외형 실적·재무안정성 균형"

    scored["FinTrait"] = scored.apply(_diagnose_trait, axis=1)

    pool_cols = [
        c
        for c in list(work_pool.columns) + ["FinScore", "FinRank", "FinTrait"]
        if c in scored.columns
    ]
    enriched_pool = scored[pool_cols].copy()

    if ranking_mode == MODE_FINANCIAL:
        selected = enriched_pool.sort_values("FinRank", ascending=True).head(TOP_N_DISPLAY).reset_index(drop=True)
    else:
        selected = enriched_pool.sort_values("MarcapRank", ascending=True).head(TOP_N_DISPLAY).reset_index(drop=True)

    selected["CategoryRank"] = selected.index + 1

    # 선택된 Top 10 기업의 시계열 데이터만 필터링하고 현재 모드 순위·재무점수를 매핑
    rank_map = {str(r["Code"]): int(r["CategoryRank"]) for _, r in selected.iterrows()}
    mrank_map = {str(r["Code"]): int(r["MarcapRank"]) for _, r in selected.iterrows()}
    frank_map = {str(r["Code"]): int(r["FinRank"]) for _, r in selected.iterrows()}
    fscore_map = {str(r["Code"]): float(r["FinScore"]) for _, r in selected.iterrows()}

    sel_fin = fin_df[fin_df["종목코드"].isin(rank_map.keys())].copy()
    if not sel_fin.empty:
        sel_fin["순위"] = sel_fin["종목코드"].map(rank_map)
        sel_fin["시총순위"] = sel_fin["종목코드"].map(mrank_map)
        sel_fin["재무순위"] = sel_fin["종목코드"].map(frank_map)
        sel_fin["재무점수"] = sel_fin["종목코드"].map(fscore_map)
        sel_fin = sel_fin.sort_values(["순위", "연도"]).reset_index(drop=True)

    return selected, sel_fin, enriched_pool


# ---------------------------------------------------------------------------
# 5. 포맷팅, 리포트 생성 및 Plotly 시각화 유틸리티
# ---------------------------------------------------------------------------
def _josa(word: str, pair: Tuple[str, str]) -> str:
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
    if val is None or pd.isna(val):
        return "-"
    v = float(val)
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 10000:
        return f"{sign}{av / 10000:,.1f}조"
    return f"{sign}{av:,.0f}억"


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


def build_top10_comparison_report_html(
    category: str,
    top10_df: pd.DataFrame,
    enriched_pool: pd.DataFrame,
    raw_fin_df: pd.DataFrame,
    df_bar: pd.DataFrame,
    target_year: int,
    reprt_label: str,
    is_fin: bool,
    ranking_mode: str,
) -> str:
    """선택된 순위 기준(시가총액 vs 재무제표)에 맞춰 Top 10 종합 비교 리포트(약 320~400자)를 생성합니다."""
    if top10_df.empty or df_bar.empty or len(df_bar) < 2:
        return ""

    merged = pd.merge(
        top10_df[["Code", "Name", "Marcap", "CategoryRank", "MarcapRank", "FinRank", "FinScore"]],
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
    is_fin_mode = ranking_mode == MODE_FINANCIAL

    def _mcap_jo(row: pd.Series) -> str:
        return f"{float(row['Marcap']) / 1e12:,.1f}조"

    def _max_row(col: str) -> Optional[pd.Series]:
        valid = merged[merged[col].notna()]
        return valid.loc[valid[col].astype(float).idxmax()] if not valid.empty else None

    def _min_pos_row(col: str) -> Optional[pd.Series]:
        valid = merged[merged[col].notna() & (merged[col].astype(float) > 0)]
        return valid.loc[valid[col].astype(float).idxmin()] if not valid.empty else None

    roe_top = _max_row("ROE(%)")
    ni_top = _max_row("당기순이익(억원)")
    pbr_low = _min_pos_row("PBR(배)")

    # 시총 1위 기업은 재무 Top 10 밖(예: 재무 15위)으로 밀려났더라도 전체 후보군(enriched_pool)에서 찾아 괴리 원인을 해설
    pool_yr = raw_fin_df[raw_fin_df["연도"] == target_year].drop_duplicates("종목코드", keep="last")
    pool_merged = pd.merge(enriched_pool, pool_yr, left_on="Code", right_on="종목코드", how="left")
    mcap_no1_rows = pool_merged[pool_merged["MarcapRank"] == 1]
    mcap_no1 = mcap_no1_rows.iloc[0] if not mcap_no1_rows.empty else None

    if is_fin_mode:
        # 재무제표 기준 모드 리포트: 재무 순위 상위권 vs 시가총액 순위 간 괴리 원인(ROE 분모 착시·지분가치·회계 차이) 분석
        c2_nm = str(c2["Name"])
        c3_txt = f", 3위 <b>{c3['Name']}</b>(종합 {float(c3['FinScore']):.1f}점)" if c3 is not None else ""
        line1 = (
            f"재무제표 종합 평가에서는 1위 <b>{c1_nm}</b>(종합 {float(c1['FinScore']):.1f}점·시총 {int(c1['MarcapRank'])}위), "
            f"2위 <b>{c2_nm}</b>(종합 {float(c2['FinScore']):.1f}점·시총 {int(c2['MarcapRank'])}위){c3_txt} 순으로 "
            f"자본 운용 효율과 실질 이익 창출력이 우수한 기업들이 상위권을 형성했습니다."
        )

        if is_fin:
            ni_txt = (
                f"실질 당기순이익 규모는 <b>{ni_top['Name']}</b>({_fmt_eok_compact(ni_top.get('당기순이익(억원)'))})"
                f"{_josa(str(ni_top['Name']), ('이', '가'))} 가장 크고, "
                if ni_top is not None
                else ""
            )
            roe_txt = (
                f"자본효율성(ROE)은 <b>{roe_top['Name']}</b>({float(roe_top['ROE(%)']):.2f}%)"
                f"{_josa(str(roe_top['Name']), ('이', '가'))} 선두를 기록했습니다. "
                if roe_top is not None
                else ""
            )
            line2 = (
                f"{ni_txt}{roe_txt}은행지주와 보험사(IFRS17) 간 매출 인식 구조 차이에 따른 단순 순이익률 왜곡을 배제하고 "
                f"실질 순이익과 ROE를 결합해 본업 수익력을 평가했습니다."
            )

            if mcap_no1 is not None and int(mcap_no1["FinRank"]) > 2:
                m1_nm = str(mcap_no1["Name"])
                f_rk = int(mcap_no1["FinRank"])
                rk_note = f"재무 기준 {f_rk}위(Top 10 외)" if f_rk > TOP_N_DISPLAY else f"재무 기준 {f_rk}위"
                line3 = (
                    f"반면 시총 1위 <b>{m1_nm}</b>({_mcap_jo(mcap_no1)}){_josa(m1_nm, ('은', '는'))} {rk_note}"
                    f"(ROE {float(mcap_no1.get('ROE(%)') or 0):.2f}%·자본 {_fmt_eok_compact(mcap_no1.get('자본총계(억원)'))})로 나타나는데, "
                    f"이는 보유 지분 평가이익(기타포괄손익) 누적에 따른 <b>ROE 분모(자기자본) 확대 착시</b>와 "
                    f"비영업 보유자산·지배구조 가치가 시가총액에 선반영된 구조적 차이 때문입니다."
                )
            else:
                line3 = (
                    "시가총액 순위가 미래 주주환원 기대감과 보유 지분 가치를 반영한다면, "
                    "본 재무 순위는 투입 자본 대비 실질 이익 창출 효율을 직관적으로 보여줍니다."
                )
        else:
            op_top = _max_row("영업이익(억원)")
            opm_top = _max_row("영업이익률(%)")
            r_nm = str(roe_top["Name"]) if roe_top is not None else c1_nm
            o_nm = str(opm_top["Name"]) if opm_top is not None else c1_nm
            op_abs_nm = str(op_top["Name"]) if op_top is not None else c1_nm
            if r_nm == o_nm:
                profit_lead = (
                    f"본업 수익성에서는 <b>{r_nm}</b>(ROE {float(roe_top['ROE(%)']) if roe_top is not None else 0:.2f}%·"
                    f"영업이익률 {float(opm_top['영업이익률(%)']) if opm_top is not None else 0:.2f}%){_josa(r_nm, ('이', '가'))} 두 지표 모두 선두이며, "
                )
            else:
                profit_lead = (
                    f"본업 수익성에서는 <b>{r_nm}</b>(ROE {float(roe_top['ROE(%)']) if roe_top is not None else 0:.2f}%){_josa(r_nm, ('과', '와'))} "
                    f"<b>{o_nm}</b>(영업이익률 {float(opm_top['영업이익률(%)']) if opm_top is not None else 0:.2f}%){_josa(o_nm, ('이', '가'))} 돋보이며, "
                )
            line2 = (
                f"{profit_lead}영업이익 절대 체력은 <b>{op_abs_nm}</b>"
                f"({_fmt_eok_compact(op_top.get('영업이익(억원)') if op_top is not None else None)}){_josa(op_abs_nm, ('이', '가'))} 10개사 중 가장 큽니다."
            )
            if mcap_no1 is not None and int(mcap_no1["FinRank"]) > 2:
                m1_nm = str(mcap_no1["Name"])
                f_rk = int(mcap_no1["FinRank"])
                rk_note = f"재무 기준 {f_rk}위(Top 10 외)" if f_rk > TOP_N_DISPLAY else f"재무 기준 {f_rk}위"
                line3 = (
                    f"시총 1위 <b>{m1_nm}</b>({_mcap_jo(mcap_no1)}){_josa(m1_nm, ('이', '가'))} {rk_note}에 위치한 것은 "
                    f"주가가 향후 업황 턴어라운드 및 신사업 성장 기대치(밸류에이션 프리미엄)를 선반영하는 반면, "
                    f"재무 순위는 현재 공시된 수익성·부채안정성 실적을 엄격히 반영하기 때문입니다."
                )
            else:
                p_txt = (
                    f"밸류에이션 부담은 <b>{pbr_low['Name']}</b>(PBR {float(pbr_low['PBR(배)']):.2f}배)이 가장 낮아 "
                    f"실적 대비 저평가 매력이 부각됩니다."
                    if pbr_low is not None
                    else "상위권 기업들은 수익성과 재무건전성을 겸비하고 있습니다."
                )
                line3 = f"시총 상위 기업이 실질 재무 체력에서도 선두권을 유지하고 있으며, {p_txt}"

        box_cls = "summary-box fin-basis"
        tag_cls = "summary-tag fin-basis"
        tag_title = f"📋 {category} Top 10 재무제표 기준 분석 리포트"
        lbl_tuple = ("[재무순위 · 핵심우위]", "[수익효율 · 회계특성]", "[시총괴리 · 원인해석]")
    else:
        # 시가총액 기준 모드 리포트 (Top 10 확장)
        if is_fin:
            asset_top = _max_row("자산총계(억원)")
            eq_top = _max_row("자기자본비율(%)")
            if asset_top is not None and str(asset_top["Name"]) != c1_nm:
                at_nm = str(asset_top["Name"])
                ni_nm = str(ni_top["Name"]) if ni_top is not None else at_nm
                line1 = (
                    f"시가총액 기준 Top 10에서는 <b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 1위이나, "
                    f"총자산 외형은 <b>{at_nm}</b>({_fmt_eok_compact(asset_top.get('자산총계(억원)'))}){_josa(at_nm, ('이', '가'))} 최대이며 "
                    f"당기순이익 규모 역시 <b>{ni_nm}</b>({_fmt_eok_compact(ni_top.get('당기순이익(억원)') if ni_top is not None else None)}){_josa(ni_nm, ('이', '가'))} 선두입니다."
                )
            else:
                line1 = (
                    f"<b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 시가총액과 자산 외형 모두 1위를 기록 중이며, "
                    f"2위 <b>{c2['Name']}</b>({_mcap_jo(c2)}) 등 상위 10대 금융사가 업권별 대표 지위를 차지하고 있습니다."
                )

            r_nm = str(roe_top["Name"]) if roe_top is not None else c1_nm
            r_val = float(roe_top["ROE(%)"]) if roe_top is not None else 0.0
            line2 = (
                f"Top 10 내 자본효율성(ROE)은 <b>{r_nm}</b>({r_val:.2f}% · 재무순위 {int(roe_top['FinRank']) if roe_top is not None else 1}위)"
                f"{_josa(r_nm, ('이', '가'))} 가장 뛰어나며, 시총 1위 <b>{c1_nm}</b>(ROE {float(c1.get('ROE(%)') or 0):.2f}%)은 "
                f"보유 지분가치·자본 확충 효과가 시가총액 프리미엄으로 반영되어 있습니다."
            )
            eq_txt = (
                f"자기자본비율은 <b>{eq_top['Name']}</b>({float(eq_top['자기자본비율(%)']):.2f}%){_josa(str(eq_top['Name']), ('이', '가'))} 가장 높고, "
                if eq_top is not None
                else ""
            )
            p_txt = (
                f"<b>{pbr_low['Name']}</b>(PBR {float(pbr_low['PBR(배)']):.2f}배) 등 다수 금융주가 순자산 대비 저평가 영역에 위치합니다."
                if pbr_low is not None
                else "주주환원 정책에 따른 밸류에이션 재평가가 진행 중입니다."
            )
            line3 = f"{eq_txt}{p_txt}"
        else:
            rev_top = _max_row("매출액(억원)")
            op_top = _max_row("영업이익(억원)")
            debt_low = _min_pos_row("부채비율(%)")

            if rev_top is not None and str(rev_top["Name"]) != c1_nm:
                rv_nm = str(rev_top["Name"])
                line1 = (
                    f"시가총액 1위는 <b>{c1_nm}</b>({_mcap_jo(c1)})이나, Top 10 내 매출·이익 외형은 "
                    f"<b>{rv_nm}</b>(매출 {_fmt_eok_compact(rev_top.get('매출액(억원)'))}·"
                    f"영업이익 {_fmt_eok_compact(rev_top.get('영업이익(억원)'))}){_josa(rv_nm, ('이', '가'))} 가장 큰 규모를 보입니다."
                )
            else:
                op_nm = str(op_top["Name"]) if op_top is not None else c1_nm
                line1 = (
                    f"<b>{c1_nm}</b>({_mcap_jo(c1)}){_josa(c1_nm, ('이', '가'))} 시총·매출({_fmt_eok_compact(c1.get('매출액(억원)'))}) 1위이며, "
                    f"영업이익 최상위는 <b>{op_nm}</b>({_fmt_eok_compact(op_top.get('영업이익(억원)') if op_top is not None else None)})이 차지했습니다."
                )

            r_nm = str(roe_top["Name"]) if roe_top is not None else c1_nm
            r_val = float(roe_top["ROE(%)"]) if roe_top is not None else 0.0
            line2 = (
                f"Top 10 중 수익성(ROE) 최상위는 <b>{r_nm}</b>({r_val:.2f}% · 재무순위 {int(roe_top['FinRank']) if roe_top is not None else 1}위)이며, "
                f"좌측 상단 <b>[재무제표 기준]</b> 전환 시 성장 기대치 대신 실질 수익·안정성 순위로 재배열해 비교할 수 있습니다."
            )
            d_txt = (
                f"재무안정성(부채비율)은 <b>{debt_low['Name']}</b>({float(debt_low['부채비율(%)']):.2f}%){_josa(str(debt_low['Name']), ('이', '가'))} 가장 우량하며, "
                if debt_low is not None
                else ""
            )
            p_txt = (
                f"PBR 기준 저평가 매력은 <b>{pbr_low['Name']}</b>({float(pbr_low['PBR(배)']):.2f}배)이 돋보입니다."
                if pbr_low is not None
                else "기업별 성장성에 따라 밸류에이션 차별화가 뚜렷합니다."
            )
            line3 = f"{d_txt}{p_txt}"

        box_cls = "summary-box"
        tag_cls = "summary-tag"
        tag_title = f"📋 {category} Top 10 시가총액 기준 분석 리포트"
        lbl_tuple = ("[외형 · 시장지위]", "[수익성 · 재무비교]", "[건전성 · 밸류에이션]")

    return (
        f'<div class="{box_cls}">'
        f'<div class="report-header">'
        f'<span class="{tag_cls}">{tag_title}</span>'
        f'<span class="report-meta">{target_year}년 {reprt_label} 기준 종합 진단</span>'
        f"</div>"
        f'<div class="report-body">'
        f'<div class="report-item"><span class="report-label">{lbl_tuple[0]}</span>{line1}</div>'
        f'<div class="report-item"><span class="report-label">{lbl_tuple[1]}</span>{line2}</div>'
        f'<div class="report-item"><span class="report-label">{lbl_tuple[2]}</span>{line3}</div>'
        f"</div>"
        f"</div>"
    )


def apply_clean_plotly_layout(fig: go.Figure, title: str, y_title: str = "", height: int = 365) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=13.5, color="#0F172A", family="sans-serif"), x=0.0),
        height=height,
        margin=dict(l=8, r=10, t=44, b=68),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=11.5, color="#334155"),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.2,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=10.8),
        ),
        hovermode="x unified",
        dragmode=False,
        bargap=0.24,
        bargroupgap=0.12,
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#CBD5E1",
        tickfont=dict(size=10.8, color="#1E293B"),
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


def build_top10_company_bar_chart(
    df_year: pd.DataFrame,
    metrics: List[Tuple[str, str, str]],
    title: str,
    unit_suffix: str = "%",
    scale_divisor: float = 1.0,
) -> go.Figure:
    """
    Top 10 기업(1위~10위)을 X축에 순서대로 배치하고 2~3개 핵심 지표를 그룹 막대로 비교하여
    10개 기업에서도 막대가 겹치거나 복잡해지지 않도록 명확하게 시각화합니다.
    """
    fig = go.Figure()
    sub = df_year.sort_values("순위").copy()
    x_corps = [f"{int(r['순위'])}위 {r['기업명']}" for _, r in sub.iterrows()]
    all_numeric: List[float] = []

    for col, label, bar_color in metrics:
        y_vals = []
        text_vals = []
        for _, row in sub.iterrows():
            raw_v = row.get(col)
            if pd.isna(raw_v) or raw_v is None:
                y_vals.append(None)
                text_vals.append("")
            else:
                v = float(raw_v) / scale_divisor
                y_vals.append(v)
                all_numeric.append(v)
                text_vals.append(f"{v:,.1f}")

        fig.add_trace(
            go.Bar(
                name=label,
                x=x_corps,
                y=y_vals,
                text=text_vals,
                textposition="outside",
                cliponaxis=False,
                textfont=dict(size=9.8, color="#334155"),
                marker=dict(color=bar_color, cornerradius=4),
                hovertemplate=f"<b>%{{x}}</b><br>{label}: %{{y:,.2f}}{unit_suffix}<extra></extra>",
            )
        )

    apply_clean_plotly_layout(fig, title=title, y_title=unit_suffix, height=375)
    fig.update_xaxes(tickangle=-22)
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
                name=f"{int(rnk)}위 {corp_name}",
                x=x_years,
                y=y_vals,
                mode="lines+markers",
                line=dict(color=COMPANY_COLORS[idx % len(COMPANY_COLORS)], width=2.4),
                marker=dict(size=7, line=dict(width=1.3, color="#FFFFFF")),
                hovertemplate=f"<b>{int(rnk)}위 {corp_name}</b><br>%{{x}}: %{{y:{fmt_str}}}{unit_label}<extra></extra>",
            )
        )

    apply_clean_plotly_layout(fig, title=title, y_title=unit_label, height=375)
    return fig


def format_display_table(df: pd.DataFrame, is_financial: bool) -> pd.DataFrame:
    view = df.sort_values(["연도", "순위"], ascending=[False, True]).copy()

    if is_financial:
        ordered_cols = [
            "연도",
            "순위",
            "시총순위",
            "재무순위",
            "재무점수",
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
            "시총순위",
            "재무순위",
            "재무점수",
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

    if "재무점수" in view.columns:
        view["재무점수"] = view["재무점수"].apply(lambda x: "-" if pd.isna(x) else f"{float(x):.1f}점")
    for rcol in ("순위", "시총순위", "재무순위"):
        if rcol in view.columns:
            view[rcol] = view[rcol].apply(lambda r: "-" if pd.isna(r) else f"{int(r)}위")
    view["연도"] = view["연도"].apply(lambda y: f"{int(y)}년")
    return view


def render_company_index_detail(
    fin_df: pd.DataFrame,
    selected_code: str,
    is_fin: bool,
) -> None:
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

    m_rnk = int(latest["시총순위"]) if pd.notna(latest.get("시총순위")) else "-"
    f_rnk = int(latest["재무순위"]) if pd.notna(latest.get("재무순위")) else "-"
    f_scr = f"{float(latest['재무점수']):.1f}점" if pd.notna(latest.get("재무점수")) else "-"
    st.caption(
        f"**{corp_nm} ({selected_code})** · {latest_yr}년 기준 요약 "
        f"(시총 순위 **{m_rnk}위** / 재무제표 순위 **{f_rnk}위** · 종합 **{f_scr}**)"
    )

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
# 6. 카테고리 섹션 및 메인 렌더링 (Top 10 · 시가총액 vs 재무제표 듀얼 버전)
# ---------------------------------------------------------------------------
def _render_single_company_card(
    category: str,
    row: pd.Series,
    f_cur: Optional[pd.Series],
    f_prv: Optional[pd.Series],
    target_bar_year: int,
    is_fin: bool,
    is_fin_mode: bool,
    compact_grid: bool = False,
) -> None:
    code = str(row["Code"])
    cat_rank = int(row["CategoryRank"])
    m_rank = int(row["MarcapRank"])
    f_rank = int(row["FinRank"])
    f_score = float(row.get("FinScore", 0.0))
    trait_txt = str(row.get("FinTrait") or "")

    chg = float(row.get("ChangesRatio", 0.0))
    chg_color = "#DC2626" if chg > 0 else ("#2563EB" if chg < 0 else "#64748B")
    chg_sign = "+" if chg > 0 else ""
    close_px = int(row.get("Close", 0))
    sec_text = row.get("SectorName") or "업종 미분류"
    f_yr_txt = f"{int(f_cur['연도'])}년 {f_cur['재무제표기준']}" if f_cur is not None else f"{target_bar_year}년"

    if is_fin_mode:
        card_cls = "top-card fin-ranked"
        pill_html = f'<span class="rank-pill fin">{category} 재무 {cat_rank}위</span>'
        diff = m_rank - f_rank
        if diff > 0:
            shift_html = f'<span class="rank-shift up">시총 {m_rank}위 ▲{diff}</span>'
        elif diff < 0:
            shift_html = f'<span class="rank-shift down">시총 {m_rank}위 ▼{abs(diff)}</span>'
        else:
            shift_html = f'<span class="rank-shift same">시총 {m_rank}위 동일</span>'
        headline_html = (
            f'<div class="finscore-val">재무 종합 {f_score:.1f}점</div>'
            f'<div class="trait-tag">{trait_txt}</div>'
            f'<div class="meta-line" style="margin-bottom:0.15rem;">'
            f"시총 {format_marcap_krw(float(row['Marcap']))} · {close_px:,}원"
            f'<span style="color:{chg_color}; font-weight:600; margin-left:0.25rem;">({chg_sign}{chg:.2f}%)</span>'
            f"</div>"
        )
    else:
        card_cls = "top-card"
        pill_html = f'<span class="rank-pill">{category} 시총 {cat_rank}위 · 전체 {int(row["OverallRank"])}위</span>'
        shift_html = f'<span class="mkt-tag">재무 {f_rank}위({f_score:.0f}점) · {row.get("Market", "KRX")}</span>'
        headline_html = (
            f'<div class="marcap-val">{format_marcap_krw(float(row["Marcap"]))}</div>'
            f'<div class="meta-line" style="margin-bottom:0.16rem;">'
            f"현재가 {close_px:,}원"
            f'<span style="color:{chg_color}; font-weight:600; margin-left:0.28rem;">({chg_sign}{chg:.2f}%)</span>'
            f"</div>"
        )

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
    grid_cls = "kpi-grid compact-4col" if compact_grid else "kpi-grid"

    st.markdown(
        f"""
        <div class="{card_cls}">
            <div class="top-card-header">
                {pill_html}
                {shift_html}
            </div>
            <div class="corp-title">{row['Name']}<span class="corp-code">{code}</span></div>
            {headline_html}
            <div class="meta-line" title="{sec_text}">업종: {sec_text}</div>
            <div class="card-index-header">
                <span>주요 재무제표 지수</span>
                <span>{f_yr_txt}</span>
            </div>
            <div class="{grid_cls}">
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
                    <div class="kpi-val" style="font-size:0.79rem;">{val_txt}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_category_section(
    category: str,
    pool_df: pd.DataFrame,
    api_key: str,
    years: Tuple[int, ...],
    base_year: int,
    reprt_code: str,
    reprt_label: str,
    ranking_mode: str,
) -> None:
    meta = CATEGORY_META[category]
    is_fin = meta["is_financial"]
    is_fin_mode = ranking_mode == MODE_FINANCIAL

    if pool_df.empty:
        st.warning(f"현재 KRX 상장 목록에서 '{category}' 조건에 부합하는 기업을 찾지 못했습니다.")
        return

    # 1) 탭 바로 하단 안내 박스 (버전 및 금융/비금융 업종 회계 특성 해설)
    if is_fin and is_fin_mode:
        st.markdown(
            """
            <div class="notice-box fin-basis">
                <b>📊 금융 섹터 [재무제표 기준] 순위 산정 원칙 및 시가총액 순위와의 차이 해설</b><br>
                기존 시장 순위가 수익성(ROE·순이익률)이 아닌 <b>시가총액(주가 × 발행주식수)</b> 기준인 것과 달리, 본 모드는 <b>자본 운용 효율성(ROE 40%)과 실질 이익 체력(당기순이익 35%·영업이익 15%·자본체력 10%)</b>으로 1~10위를 재산정합니다.
                <div class="notice-grid">
                    <div class="notice-point">① <b>지분 가치·지배구조 프리미엄 분리</b>: 보유 계열사 지분 가치(예: 삼성생명의 삼성전자 지분 약 8.5%)나 지배구조 위상 대신 본업의 자본 대비 이익 창출력에 집중합니다.</div>
                    <div class="notice-point">② <b>ROE 분모(자기자본) 착시 보정</b>: 보유 주식 평가이익(기타포괄손익) 누적으로 분모(자기자본)가 커져 ROE가 낮게 나오는 착시를 보완하고자 실질 순이익 규모를 병행 반영합니다.</div>
                    <div class="notice-point">③ <b>은행지주 vs 보험사(IFRS17) 회계 차이</b>: 업권마다 영업수익(매출) 인식과 예수금·책임준비금 부채 구조가 완전히 다르므로 단순 순이익률·ROA 직접 비교 왜곡을 배제했습니다.</div>
                    <div class="notice-point">④ <b>미래 기대치 vs 현재 재무 성과</b>: 배당·자사주 소각·자산 활용 기대감이 반영된 시가총액 순위와 현재 펀더멘털 순위 간의 괴리(<code>시총 N위 ▲/▼</code>)를 카드별로 직관적으로 비교합니다.</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    elif is_fin and not is_fin_mode:
        st.markdown(
            """
            <div class="notice-box">
                <b>금융 분야 재무지표 안내 (현재: 시가총액 기준 Top 10)</b><br>
                은행·보험·금융지주사는 유동/비유동 구분을 적용하지 않아 <b>유동비율</b>이 산출되지 않으며, 예수금·보험계약부채 특성상 일반 부채비율 대신
                <b>ROE, ROA, 영업이익률, 순이익률, 자기자본비율, PER·PBR</b> 위주로 표시합니다.
                <i>(좌측 상단 <b>[📊 재무제표 기준]</b> 버튼 클릭 시 보유 지분가치·ROE 분모 착시 등을 보정한 실질 수익효율 순위로 전환됩니다.)</i>
            </div>
            """,
            unsafe_allow_html=True,
        )
    elif not is_fin and is_fin_mode:
        st.markdown(
            f"""
            <div class="notice-box fin-basis">
                <b>📊 {category} 분야 [재무제표 기준] 순위 산정 안내</b><br>
                미래 성장 기대치와 밸류에이션 멀티플이 선반영된 시가총액 순위 대신, 공시 재무제표 기반의
                <b>자본수익성(ROE 25%) · 본업 마진(영업이익률 20%) · 실질 이익 체력(영업이익 25%·순이익 15%) · 재무안정성 및 성장성(15%)</b>을
                종합 평가(영업적자 기업 감점 반영)하여 재무 우량 1위~10위 기업을 선정했습니다.
            </div>
            """,
            unsafe_allow_html=True,
        )

    # 2) 후보 기업군 재무 데이터 조회 (캐시 적용)
    companies_key = tuple(
        (str(r["Code"]), str(r["Name"]), int(r["MarcapRank"])) for _, r in pool_df.iterrows()
    )
    marcap_pairs = tuple(
        (str(r["Code"]), float(r["Marcap"]) / 1e8) for _, r in pool_df.iterrows()
    )

    data_source_note = ""
    raw_fin_df = pd.DataFrame()

    if not api_key:
        raw_fin_df = generate_sample_dummy_data(pool_df, years, is_fin)
        data_source_note = "사이드바에 OpenDART API 키가 입력되지 않아 샘플 더미 데이터(미리보기)로 표시 중입니다."
    else:
        with st.spinner(f"{category} 분야 상위 후보 기업의 재무제표 지수를 분석하는 중..."):
            try:
                raw_fin_df = fetch_opendart_financials(
                    api_key=api_key,
                    companies=companies_key,
                    years=years,
                    reprt_code=reprt_code,
                    is_financial_sector=is_fin,
                    marcap_pairs=marcap_pairs,
                )
                if raw_fin_df.empty:
                    data_source_note = (
                        f"선택한 기준 연도({years[0]}~{years[-1]}년) 및 {reprt_label} 공시가 아직 제출되지 않았거나 "
                        "조회된 데이터가 없습니다. 기준 연도를 1년 이전으로 조정해 보세요."
                    )
            except Exception as exc:
                if reprt_code == "11011":
                    raw_fin_df = fetch_fdr_finstate_fallback(companies_key, years, is_fin, marcap_pairs=marcap_pairs)
                if not raw_fin_df.empty:
                    data_source_note = (
                        f"OpenDART 연결 제한({exc})으로 인해 FinanceDataReader 연간 재무제표 데이터로 대체 표시합니다."
                    )
                else:
                    raw_fin_df = generate_sample_dummy_data(pool_df, years, is_fin)
                    data_source_note = f"OpenDART 호출 오류({exc})가 발생하여 샘플 미리보기 데이터로 대체 표시합니다."

    available_years = sorted(raw_fin_df["연도"].unique()) if not raw_fin_df.empty else []
    target_bar_year = (
        base_year if (base_year in available_years) else (available_years[-1] if available_years else base_year)
    )

    # 3) 선택된 버전(시가총액 기준 vs 재무제표 기준)으로 Top 10 선정
    top10_df, fin_df, enriched_pool = compute_financial_scores_and_rank(
        pool_df=pool_df,
        fin_df=raw_fin_df,
        target_year=target_bar_year,
        is_fin=is_fin,
        ranking_mode=ranking_mode,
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

    mode_title_txt = "재무제표 종합점수" if is_fin_mode else "시가총액"
    st.markdown(
        f'<div class="section-title">{meta["label"]} 분야 {mode_title_txt} 기준 상위 10개사 (1위 ~ 10위) '
        f'<span style="font-weight:400; font-size:0.84rem; color:#64748B;">({meta["desc"]})</span></div>',
        unsafe_allow_html=True,
    )

    # 10개 기업 카드를 빈칸 없이 깔끔하게 3 + 3 + 4 그리드로 배치 (모바일에서는 자동으로 1~10위 세로 정렬)
    row_slices = [(0, 3, 3, False), (3, 6, 3, False), (6, 10, 4, True)]
    for s_idx, e_idx, n_cols, is_compact in row_slices:
        chunk = top10_df.iloc[s_idx:e_idx]
        if chunk.empty:
            continue
        cols = st.columns(n_cols)
        for col_i, (_, row) in enumerate(chunk.iterrows()):
            code = str(row["Code"])
            with cols[col_i]:
                _render_single_company_card(
                    category=category,
                    row=row,
                    f_cur=latest_fin_by_code.get(code),
                    f_prv=prev_fin_by_code.get(code),
                    target_bar_year=target_bar_year,
                    is_fin=is_fin,
                    is_fin_mode=is_fin_mode,
                    compact_grid=is_compact,
                )

    if data_source_note:
        st.caption(f"ℹ️ {data_source_note}")

    if fin_df.empty:
        return

    df_bar = fin_df[fin_df["연도"] == target_bar_year].copy()

    # 4) 3단 애널리스트 비교 분석 리포트
    report_html = build_top10_comparison_report_html(
        category=category,
        top10_df=top10_df,
        enriched_pool=enriched_pool,
        raw_fin_df=raw_fin_df,
        df_bar=df_bar,
        target_year=target_bar_year,
        reprt_label=reprt_label,
        is_fin=is_fin,
        ranking_mode=ranking_mode,
    )
    if report_html:
        st.markdown(report_html, unsafe_allow_html=True)

    # 5) 개별 기업 재무제표 지수 상세 조회 (1위~10위 선택)
    st.markdown(
        '<div class="section-title">🔎 기업별 재무제표 지수 상세 조회 (1위 ~ 10위)</div>',
        unsafe_allow_html=True,
    )
    corp_options = {
        f"{int(r['CategoryRank'])}위 {r['Name']}": str(r["Code"])
        for _, r in top10_df.iterrows()
    }
    option_labels = list(corp_options.keys())

    if hasattr(st, "pills"):
        chosen_label = st.pills(
            "상세 조회할 기업 선택",
            options=option_labels,
            default=option_labels[0],
            key=f"pills_corp_{category}_{ranking_mode}",
            label_visibility="collapsed",
        )
        if not chosen_label:
            chosen_label = option_labels[0]
    else:
        chosen_label = st.selectbox(
            "상세 조회할 기업 선택",
            options=option_labels,
            index=0,
            key=f"sel_corp_{category}_{ranking_mode}",
            label_visibility="collapsed",
        )

    render_company_index_detail(fin_df, corp_options[chosen_label], is_fin)

    # 6) ① 상위 10개사 핵심 재무지수 비교 그룹 막대 차트 (X축: 1위~10위 기업)
    st.markdown(
        f'<div class="section-title">① 상위 10개사 핵심 재무지수 비교 ({target_bar_year}년 {reprt_label})</div>',
        unsafe_allow_html=True,
    )
    bar_col1, bar_col2 = st.columns(2)

    if is_fin:
        with bar_col1:
            fig_b1 = build_top10_company_bar_chart(
                df_bar,
                metrics=[
                    ("ROE(%)", "ROE (%)", "#1D4ED8"),
                    ("영업이익률(%)", "영업이익률 (%)", "#0D9488"),
                ],
                title="1~10위 수익성 지수 비교 (ROE · 영업이익률, %)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b1, key=f"bar1_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

        with bar_col2:
            if is_fin_mode:
                fig_b2 = build_top10_company_bar_chart(
                    df_bar,
                    metrics=[
                        ("당기순이익(억원)", "당기순이익 (조 원)", "#0D9488"),
                        ("영업이익(억원)", "영업이익 (조 원)", "#6366F1"),
                    ],
                    title="1~10위 실질 이익 창출 규모 (조 원)",
                    unit_suffix="조",
                    scale_divisor=10000.0,
                )
            else:
                fig_b2 = build_top10_company_bar_chart(
                    df_bar,
                    metrics=[
                        ("자산총계(억원)", "자산총계 (조 원)", "#1D4ED8"),
                        ("자본총계(억원)", "자본총계 (조 원)", "#0D9488"),
                    ],
                    title="1~10위 자산 및 자본 규모 비교 (조 원)",
                    unit_suffix="조",
                    scale_divisor=10000.0,
                )
            st.plotly_chart(fig_b2, key=f"bar2_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
    else:
        with bar_col1:
            fig_b1 = build_top10_company_bar_chart(
                df_bar,
                metrics=[
                    ("ROE(%)", "ROE (%)", "#1D4ED8"),
                    ("영업이익률(%)", "영업이익률 (%)", "#0D9488"),
                ],
                title="1~10위 수익성 지수 비교 (ROE · 영업이익률, %)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b1, key=f"bar1_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

        with bar_col2:
            fig_b2 = build_top10_company_bar_chart(
                df_bar,
                metrics=[
                    ("부채비율(%)", "부채비율 (%)", "#6366F1"),
                    ("자기자본비율(%)", "자기자본비율 (%)", "#0D9488"),
                ],
                title="1~10위 재무안정성 지수 비교 (부채비율 · 자기자본비율, %)",
                unit_suffix="%",
            )
            st.plotly_chart(fig_b2, key=f"bar2_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    # 7) ② 최근 3개년 재무지수 및 실적 추이 꺾은선 차트
    hdr_c1, hdr_c2 = st.columns([2, 1])
    with hdr_c1:
        st.markdown(
            f'<div class="section-title">② 최근 3개년 재무지수 및 실적 추이 ({years[0]}년 ~ {years[-1]}년)</div>',
            unsafe_allow_html=True,
        )
    with hdr_c2:
        range_filter = st.selectbox(
            "추이 차트 표시 범위",
            options=["전체 10개사 (1~10위)", "상위 5개사 (1~5위)", "차상위 5개사 (6~10위)"],
            index=0,
            key=f"trend_rng_{category}_{ranking_mode}",
        )

    if "1~5위" in range_filter:
        trend_df = fin_df[fin_df["순위"] <= 5].copy()
    elif "6~10위" in range_filter:
        trend_df = fin_df[fin_df["순위"] >= 6].copy()
    else:
        trend_df = fin_df.copy()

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
            key=f"sel_ratio_l_{category}_{ranking_mode}",
        )
        l_col, l_unit = ratio_choices[idx_left_label]
        fig_rl = build_trend_line_chart(trend_df, l_col, f"{idx_left_label} 3개년 추이", l_unit, decimals=2)
        st.plotly_chart(fig_rl, key=f"line_rl_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    with sel_col2:
        idx_right_label = st.selectbox(
            "우측 지수 추이 선택",
            options=choice_keys,
            index=2,
            key=f"sel_ratio_r_{category}_{ranking_mode}",
        )
        r_col, r_unit = ratio_choices[idx_right_label]
        fig_rr = build_trend_line_chart(trend_df, r_col, f"{idx_right_label} 3개년 추이", r_unit, decimals=2)
        st.plotly_chart(fig_rr, key=f"line_rr_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    line_col1, line_col2 = st.columns(2)
    if is_fin:
        with line_col1:
            fig_l1 = build_trend_line_chart(trend_df, "영업이익(억원)", "영업이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l1, key=f"line1_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
        with line_col2:
            fig_l2 = build_trend_line_chart(trend_df, "당기순이익(억원)", "당기순이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l2, key=f"line2_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
    else:
        with line_col1:
            fig_l1 = build_trend_line_chart(trend_df, "매출액(억원)", "매출액 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l1, key=f"line1_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)
        with line_col2:
            fig_l2 = build_trend_line_chart(trend_df, "영업이익(억원)", "영업이익 추이 (억 원)", "억 원", decimals=0)
            st.plotly_chart(fig_l2, key=f"line2_{category}_{ranking_mode}", config=PLOTLY_CHART_CONFIG, **STRETCH_KW)

    # 8) ③ 전체 재무제표 지수 비교 테이블 및 CSV 다운로드
    tbl_col1, tbl_col2, tbl_col3 = st.columns([2.2, 1.2, 1.1])
    with tbl_col1:
        st.markdown('<div class="section-title">③ Top 10 재무제표 지수 비교 테이블</div>', unsafe_allow_html=True)
    with tbl_col2:
        tbl_scope = st.selectbox(
            "테이블 표시 연도",
            options=[f"{target_bar_year}년 Top 10 한눈에 보기", f"최근 3개년 전체 ({years[0]}~{years[-1]}년)"],
            index=0,
            key=f"tbl_scope_{category}_{ranking_mode}",
            label_visibility="collapsed",
        )
    with tbl_col3:
        csv_bytes = fin_df.sort_values(["연도", "순위"], ascending=[False, True]).to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label=f"📥 {category} Top 10 CSV",
            data=csv_bytes,
            file_name=f"dart_top10_{category}_{'fin' if is_fin_mode else 'marcap'}_{years[0]}_{years[-1]}.csv",
            mime="text/csv",
            key=f"csv_{category}_{ranking_mode}",
            **STRETCH_KW,
        )

    table_source = df_bar if "한눈에 보기" in tbl_scope else fin_df
    formatted_tbl = format_display_table(table_source, is_fin)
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
            help="해제 시 AI 플랫폼·SW·클라우드·로보틱스 기업 중심으로 AI Top 10을 선정하며, 체크 시 메모리/AI 반도체 제조사를 함께 포함합니다.",
        )

        if st.button("🔄 캐시 초기화 및 새로고침", **STRETCH_KW):
            st.cache_data.clear()
            st.rerun()

        st.divider()
        st.caption(
            "**두 가지 대시보드 버전 안내**\n"
            "- **시가총액 기준**: 분야별 시장 가치(주가×발행주식수) 상위 1~10위 비교\n"
            "- **재무제표 기준**: DART 재무 진단 대시보드 (4대 핵심 질문 · 7개 섹션 · 최근 5년 정밀 진단)"
        )

    # ---------------- [좌측 상단] 버전 전환 버튼 (시가총액 기준 vs 재무제표 기준) ----------------
    ver_col_left, ver_col_right = st.columns([2.1, 2.9])
    with ver_col_left:
        st.markdown('<div class="version-bar-label">대시보드 순위 기준 버전 선택</div>', unsafe_allow_html=True)
        mode_options = [MODE_MARCAP, MODE_FINANCIAL]
        if hasattr(st, "segmented_control"):
            ranking_mode = st.segmented_control(
                "대시보드 버전 선택",
                options=mode_options,
                default=MODE_MARCAP,
                key="top_left_ranking_mode",
                label_visibility="collapsed",
            )
            if not ranking_mode:
                ranking_mode = MODE_MARCAP
        else:
            ranking_mode = st.radio(
                "대시보드 버전 선택",
                options=mode_options,
                horizontal=True,
                key="top_left_ranking_mode_rad",
                label_visibility="collapsed",
            )

    with st.spinner("KRX 상장종목 시가총액 및 업종 데이터를 불러오는 중..."):
        try:
            universe_df, krx_ref_label = load_krx_universe()
        except Exception as exc:
            st.error(f"KRX 종목 데이터를 불러오지 못했습니다: {exc}")
            return

    is_fin_mode = ranking_mode == MODE_FINANCIAL
    if is_fin_mode:
        render_dart_diagnosis_page(
            api_key=api_key_input,
            universe_df=universe_df,
            default_base_year=base_year,
        )
        return

    api_badge = (
        '<span class="status-badge live">● OpenDART API 연동 활성</span>'
        if api_key_input
        else '<span class="status-badge preview">● 샘플 미리보기 모드 (API 키 미입력)</span>'
    )
    ver_badge = (
        '<span class="status-badge finmode">📊 현재 버전: 재무제표 펀더멘털 기준 Top 10</span>'
        if is_fin_mode
        else '<span class="status-badge live">📈 현재 버전: 시가총액 기준 Top 10</span>'
    )
    subtitle_txt = (
        "보유 지분가치·주가 기대치 대신 공시 재무제표의 자본효율성(ROE)·실질 이익 창출력·재무건전성 종합점수 순으로 각 분야 1위~10위를 분석합니다."
        if is_fin_mode
        else "현재 시가총액(주가 × 발행주식수) 기준 분야별 상위 1위~10위 보통주를 자동 추출하고, ROE·영업이익률·부채비율·PER·PBR 등 재무제표 지수를 비교합니다."
    )

    st.markdown(
        f"""
        <div class="app-header">
            <h1 class="app-title">국내 주요 산업 Top 10 재무제표 비교 대시보드</h1>
            <div class="app-subtitle">{subtitle_txt}</div>
            <div class="badge-row">
                {ver_badge}
                {api_badge}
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
    pool_by_cat = {
        cat: select_category_candidates(universe_df, cat, include_semi_in_ai=include_semi_in_ai, limit=CANDIDATE_POOL_SIZE)
        for cat in category_keys
    }

    tabs = st.tabs([f"{cat} Top 10" for cat in category_keys])
    for tab, cat in zip(tabs, category_keys):
        with tab:
            render_category_section(
                category=cat,
                pool_df=pool_by_cat[cat],
                api_key=api_key_input,
                years=years,
                base_year=base_year,
                reprt_code=reprt_code,
                reprt_label=reprt_label,
                ranking_mode=ranking_mode,
            )


if __name__ == "__main__":
    main()
