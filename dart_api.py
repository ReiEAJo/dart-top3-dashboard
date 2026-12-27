"""Open DART API 데이터 수집 및 캐싱 모듈.

규칙:
- API 키는 코드에 하드코딩하지 않고 st.secrets["DART_API_KEY"] 또는 환경변수(DART_API_KEY)에서 읽는다.
- 모든 재무제표 API 호출은 종목코드(6자리)가 아니라 DART 고유번호(corp_code, 8자리) 기준으로 수행한다.
- 전체 재무제표 조회는 fnlttSinglAcntAll.json API를 사용한다.
- API 응답 status가 "000"이 아니면 상태 코드와 메시지를 그대로 담아 반환하여 화면에서 안내한다.
- 현금흐름표 등 누적 금액만 제공되는 항목을 단일 분기(3개월)로 변환할 때는
  '단일 분기 값 = 이번 분기 누적 - 직전 분기 누적' 규칙을 적용하며, 결측값은 0으로 대체하지 않고 NaN을 유지한다.
"""

from __future__ import annotations

import io
import math
import os
import ssl
import zipfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter

from account_mapping import ACCOUNT_MAP, extract_core_accounts, parse_amount

load_dotenv()

DART_BASE_URL = "https://opendart.fss.or.kr/api"

REPRT_CODE_LABELS: Dict[str, str] = {
    "11011": "사업보고서 (연간)",
    "11013": "1분기보고서 (1Q)",
    "11012": "반기보고서 (2Q)",
    "11014": "3분기보고서 (3Q)",
}

# 단일 분기 현금흐름 산출을 위한 직전 누적 보고서 순서: 1Q -> 2Q(반기) -> 3Q -> 4Q(사업보고서)
PREV_QUARTER_REPRT: Dict[str, Optional[str]] = {
    "11013": None,     # 1분기는 누적 == 단일 분기(3개월)
    "11012": "11013",  # 2분기 단독 = 반기 누적 - 1분기 누적
    "11014": "11012",  # 3분기 단독 = 3분기 누적 - 반기 누적
    "11011": "11014",  # 4분기 단독 = 연간 누적 - 3분기 누적
}

DART_STATUS_MESSAGES: Dict[str, str] = {
    "000": "정상",
    "010": "등록되지 않은 Open DART API 인증키입니다.",
    "011": "사용할 수 없는 인증키입니다.",
    "012": "접근할 수 없는 IP입니다.",
    "013": "조회된 공시 재무 데이터가 없습니다 (미제출 연도/분기 또는 연결·별도 구분 확인).",
    "014": "파일이 존재하지 않습니다.",
    "020": "일일 API 요청 제한을 초과했습니다.",
    "100": "필드의 부적절한 값입니다 (corp_code 8자리 등 파라미터 확인).",
    "800": "Open DART 시스템 점검 중입니다.",
    "900": "정의되지 않은 오류가 발생했습니다.",
}


class LegacyTLSAdapter(HTTPAdapter):
    """OpenSSL 3 환경에서 국내 공공 API 서버와의 TLS 호환성을 보장한다."""

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> Any:
        ctx = ssl.create_default_context()
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
        except ssl.SSLError:
            pass
        kwargs["ssl_context"] = ctx
        return super().init_poolmanager(*args, **kwargs)


def create_dart_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
            )
        }
    )
    session.mount("https://opendart.fss.or.kr", LegacyTLSAdapter())
    return session


def read_dart_api_key() -> str:
    """st.secrets 또는 환경변수에서 DART API 인증키를 읽는다 (대소문자/별칭 키 호환)."""
    candidate_keys = ("DART_API_KEY", "OPENDART_API_KEY", "dart_api_key", "opendart_api_key")
    try:
        for k in candidate_keys:
            if k in st.secrets:
                secret_val = str(st.secrets[k]).strip().strip('"').strip("'")
                if secret_val:
                    return secret_val
    except Exception:
        pass
    for k in candidate_keys:
        env_val = os.getenv(k, "").strip().strip('"').strip("'")
        if env_val:
            return env_val
    return ""


@dataclass
class DartStatementResult:
    corp_code: str
    bsns_year: int
    reprt_code: str
    fs_div: str
    status: str
    message: str
    rows: List[Dict[str, Any]] = field(default_factory=list)
    values: Dict[str, float] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == "000" and len(self.rows) > 0


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_corp_directory(api_key: str) -> pd.DataFrame:
    """Open DART 고유번호(corpCode.xml) 전체 목록에서 상장사 디렉터리를 생성한다.

    반환 컬럼: corp_code (8자리), corp_name, stock_code (6자리), modify_date
    """
    if not api_key:
        return pd.DataFrame(columns=["corp_code", "corp_name", "stock_code", "modify_date"])

    session = create_dart_session()
    resp = session.get(
        f"{DART_BASE_URL}/corpCode.xml",
        params={"crtfc_key": api_key},
        timeout=30,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Open DART 고유번호 조회 HTTP 오류 ({resp.status_code})")

    bio = io.BytesIO(resp.content)
    if not zipfile.is_zipfile(bio):
        try:
            err_root = ET.fromstring(resp.content)
            st_code = err_root.findtext("status") or "ERR"
            st_msg = err_root.findtext("message") or DART_STATUS_MESSAGES.get(st_code, "고유번호 조회 실패")
            raise RuntimeError(f"Open DART 오류 [{st_code}]: {st_msg}")
        except ET.ParseError as exc:
            raise RuntimeError("Open DART 고유번호 ZIP 응답을 해석할 수 없습니다.") from exc

    bio.seek(0)
    with zipfile.ZipFile(bio) as zf:
        xml_bytes = zf.read(zf.namelist()[0])

    root = ET.fromstring(xml_bytes)
    latest_by_stock: Dict[str, Tuple[str, str, str]] = {}
    for item in root.findall("list"):
        stock_code = (item.findtext("stock_code") or "").strip()
        corp_code = (item.findtext("corp_code") or "").strip()
        corp_name = (item.findtext("corp_name") or "").strip()
        mod_date = (item.findtext("modify_date") or "").strip()
        if len(stock_code) == 6 and len(corp_code) == 8:
            prev = latest_by_stock.get(stock_code)
            if prev is None or mod_date >= prev[2]:
                latest_by_stock[stock_code] = (corp_code, corp_name, mod_date)

    records = [
        {
            "corp_code": cc,
            "corp_name": cn,
            "stock_code": sc,
            "modify_date": md,
        }
        for sc, (cc, cn, md) in latest_by_stock.items()
    ]
    df = pd.DataFrame(records)
    if not df.empty:
        df = df.sort_values("corp_name").reset_index(drop=True)
    return df


def resolve_corp_info(
    corp_dir: pd.DataFrame, query: str
) -> Optional[Dict[str, str]]:
    """회사명, 종목코드(6자리), 또는 DART 고유번호(8자리)로 단일 기업 정보를 찾는다."""
    if corp_dir.empty or not query:
        return None
    q = query.strip()
    # 1) 8자리 corp_code 정확 일치
    hit_cc = corp_dir[corp_dir["corp_code"] == q]
    if not hit_cc.empty:
        return hit_cc.iloc[0].to_dict()
    # 2) 6자리 stock_code 정확 일치
    hit_sc = corp_dir[corp_dir["stock_code"] == q.zfill(6)] if q.isdigit() and len(q) <= 6 else pd.DataFrame()
    if not hit_sc.empty:
        return hit_sc.iloc[0].to_dict()
    # 3) "삼성전자 (005930)" 형태에서 괄호 안 종목코드 추출
    if "(" in q and ")" in q:
        inside = q.split("(")[-1].split(")")[0].strip()
        hit_in = corp_dir[(corp_dir["stock_code"] == inside) | (corp_dir["corp_code"] == inside)]
        if not hit_in.empty:
            return hit_in.iloc[0].to_dict()
    # 4) 회사명 정확 일치 -> 부분 일치
    hit_nm = corp_dir[corp_dir["corp_name"].str.lower() == q.lower()]
    if not hit_nm.empty:
        return hit_nm.iloc[0].to_dict()
    hit_part = corp_dir[corp_dir["corp_name"].str.contains(q, case=False, na=False, regex=False)]
    if not hit_part.empty:
        return hit_part.iloc[0].to_dict()
    return None


def _request_single_acnt_all_raw(
    api_key: str,
    corp_code: str,
    bsns_year: int,
    reprt_code: str,
    fs_div: str,
    session: Optional[requests.Session] = None,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """단일 연도·보고서의 fnlttSinglAcntAll.json 원본 응답을 조회한다 (corp_code 8자리 필수)."""
    if not corp_code or len(str(corp_code).strip()) != 8:
        return "100", f"유효하지 않은 DART 고유번호(corp_code={corp_code}, 8자리 필요)", []

    sess = session or create_dart_session()
    try:
        resp = sess.get(
            f"{DART_BASE_URL}/fnlttSinglAcntAll.json",
            params={
                "crtfc_key": api_key,
                "corp_code": str(corp_code).strip(),
                "bsns_year": str(bsns_year),
                "reprt_code": reprt_code,
                "fs_div": fs_div,
            },
            timeout=25,
        )
        if resp.status_code != 200:
            return f"HTTP_{resp.status_code}", f"DART 서버 HTTP 응답 오류 ({resp.status_code})", []
        payload = resp.json()
    except Exception as exc:
        return "NET_ERR", f"DART API 네트워크 요청 실패: {exc}", []

    status = str(payload.get("status") or "900")
    message = str(payload.get("message") or DART_STATUS_MESSAGES.get(status, "알 수 없는 오류"))
    rows = payload.get("list") or []
    return status, message, rows


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_single_statement(
    api_key: str,
    corp_code: str,
    bsns_year: int,
    reprt_code: str = "11011",
    fs_div: str = "CFS",
    use_3m_for_interim: bool = False,
) -> Dict[str, Any]:
    """단일 기업(corp_code 8자리)·연도·보고서의 전체 재무제표를 조회하고 account_mapping을 적용한다."""
    status, message, rows = _request_single_acnt_all_raw(
        api_key=api_key,
        corp_code=corp_code,
        bsns_year=bsns_year,
        reprt_code=reprt_code,
        fs_div=fs_div,
    )
    if status != "000" or not rows:
        empty_vals = {k: math.nan for k in ACCOUNT_MAP}
        return {
            "corp_code": corp_code,
            "bsns_year": int(bsns_year),
            "reprt_code": reprt_code,
            "fs_div": fs_div,
            "status": status,
            "message": message,
            "rows": [],
            "values": empty_vals,
            "warnings": [],
        }

    values, warnings = extract_core_accounts(
        rows,
        reprt_code=reprt_code,
        use_3m_for_interim=use_3m_for_interim,
    )
    return {
        "corp_code": corp_code,
        "bsns_year": int(bsns_year),
        "reprt_code": reprt_code,
        "fs_div": fs_div,
        "status": status,
        "message": message,
        "rows": rows,
        "values": values,
        "warnings": warnings,
    }


def convert_cumulative_to_single_quarter(
    current_cum: float, prev_cum: Optional[float], reprt_code: str
) -> float:
    """누적 금액만 제공되는 항목(현금흐름표 등)을 단일 분기(3개월) 값으로 변환한다.

    - 1분기(11013): 누적 금액 자체가 3개월 단일 분기 금액
    - 반기(11012)/3분기(11014)/4분기(11011 단독분기 변환 시): 이번 분기 누적 - 직전 분기 누적
    - 어느 한쪽이라도 NaN이면 0으로 추정하지 않고 math.nan을 반환한다.
    """
    if current_cum is None or math.isnan(current_cum):
        return math.nan
    if reprt_code == "11013":
        return float(current_cum)
    if prev_cum is None or math.isnan(prev_cum):
        return math.nan
    return float(current_cum) - float(prev_cum)


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_company_5y_diagnosis_data(
    api_key: str,
    corp_code: str,
    years: Tuple[int, ...],
    reprt_code: str = "11011",
    fs_div: str = "CFS",
    quarter_standalone: bool = False,
) -> Dict[str, Any]:
    """대상 회사(corp_code 8자리)의 다년도(기본 5개년) 전체 재무제표·핵심 계정·경고·원본 행을 병렬 수집한다.

    quarter_standalone=True이고 분/반기 보고서(11012, 11014)인 경우:
    - 손익계산서(IS/CIS)는 3개월 금액(thstrm_amount)을 사용한다.
    - 현금흐름표(operating_cf, capex_ppe)는 직전 분기 누적 보고서를 함께 조회하여
      '이번 분기 누적 - 직전 분기 누적'으로 단일 분기 현금흐름을 계산한다.
    - 재무상태표(BS)는 특정 시점 기말 잔액(thstrm_amount)을 그대로 사용한다.
    """
    use_3m = bool(quarter_standalone and reprt_code != "11011")
    prev_reprt = PREV_QUARTER_REPRT.get(reprt_code) if use_3m else None

    def _worker(yr: int) -> Tuple[int, Dict[str, Any], Optional[Dict[str, Any]]]:
        sess = create_dart_session()
        st_cur, msg_cur, rows_cur = _request_single_acnt_all_raw(
            api_key, corp_code, yr, reprt_code, fs_div, session=sess
        )
        cur_vals: Dict[str, float] = {k: math.nan for k in ACCOUNT_MAP}
        cur_warns: List[str] = []
        if st_cur == "000" and rows_cur:
            cur_vals, cur_warns = extract_core_accounts(
                rows_cur, reprt_code=reprt_code, use_3m_for_interim=use_3m
            )

        prev_vals: Optional[Dict[str, float]] = None
        if st_cur == "000" and rows_cur and prev_reprt:
            st_prv, _, rows_prv = _request_single_acnt_all_raw(
                api_key, corp_code, yr, prev_reprt, fs_div, session=sess
            )
            if st_prv == "000" and rows_prv:
                prev_vals, _ = extract_core_accounts(
                    rows_prv, reprt_code=prev_reprt, use_3m_for_interim=False
                )

        if use_3m and st_cur == "000" and rows_cur:
            for cf_key in ("operating_cf", "capex_ppe"):
                p_val = prev_vals.get(cf_key, math.nan) if prev_vals is not None else math.nan
                cur_vals[cf_key] = convert_cumulative_to_single_quarter(
                    cur_vals.get(cf_key, math.nan), p_val, reprt_code
                )

        cur_bundle = {
            "bsns_year": int(yr),
            "status": st_cur,
            "message": msg_cur,
            "rows": rows_cur,
            "values": cur_vals,
            "warnings": cur_warns,
        }
        return yr, cur_bundle, prev_vals

    year_bundles: Dict[int, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(years)))) as ex:
        for yr, bundle, _ in ex.map(_worker, years):
            year_bundles[int(yr)] = bundle

    # 시계열 핵심 계정 DataFrame 구성 (단위: 원, 결측은 NaN 유지)
    core_records: List[Dict[str, Any]] = []
    warnings_by_year: Dict[int, List[str]] = {}
    errors_by_year: Dict[int, str] = {}
    raw_rows_by_year: Dict[int, List[Dict[str, Any]]] = {}

    for yr in sorted(years):
        b = year_bundles[int(yr)]
        raw_rows_by_year[int(yr)] = b["rows"]
        if b["status"] != "000":
            errors_by_year[int(yr)] = f"[{b['status']}] {b['message']}"
            continue
        warnings_by_year[int(yr)] = b["warnings"]
        rec: Dict[str, Any] = {"year": int(yr)}
        rec.update(b["values"])
        core_records.append(rec)

    core_df = pd.DataFrame(core_records)
    if not core_df.empty:
        core_df = core_df.sort_values("year").reset_index(drop=True)

    return {
        "corp_code": corp_code,
        "reprt_code": reprt_code,
        "fs_div": fs_div,
        "quarter_standalone": use_3m,
        "core_df": core_df,
        "warnings_by_year": warnings_by_year,
        "errors_by_year": errors_by_year,
        "raw_rows_by_year": raw_rows_by_year,
    }


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_peers_2y_accounts(
    api_key: str,
    peer_corps: Tuple[Tuple[str, str, str], ...],
    target_year: int,
    reprt_code: str = "11011",
    fs_div: str = "CFS",
) -> pd.DataFrame:
    """동종업체(3~5개사)의 기준 연도 및 직전 연도 핵심 계정을 병렬 조회한다.

    peer_corps: ((corp_code_8자리, corp_name, stock_code), ...)
    CFS가 없는 동종 기업은 OFS로 한 번 대체 조회한다.
    """
    years_pair = (target_year - 1, target_year)

    def _fetch_peer(item: Tuple[str, str, str]) -> List[Dict[str, Any]]:
        cc, cname, scode = item
        sess = create_dart_session()
        out: List[Dict[str, Any]] = []
        used_fs = fs_div
        for yr in years_pair:
            st_code, _, rows = _request_single_acnt_all_raw(
                api_key, cc, yr, reprt_code, used_fs, session=sess
            )
            actual_fs = used_fs
            if (st_code != "000" or not rows) and used_fs == "CFS":
                st_ofs, _, rows_ofs = _request_single_acnt_all_raw(
                    api_key, cc, yr, reprt_code, "OFS", session=sess
                )
                if st_ofs == "000" and rows_ofs:
                    st_code, rows, actual_fs = st_ofs, rows_ofs, "OFS"
            if st_code == "000" and rows:
                vals, _ = extract_core_accounts(rows, reprt_code=reprt_code)
                rec: Dict[str, Any] = {
                    "corp_code": cc,
                    "corp_name": cname,
                    "stock_code": scode,
                    "year": int(yr),
                    "fs_div": actual_fs,
                }
                rec.update(vals)
                out.append(rec)
        return out

    all_rows: List[Dict[str, Any]] = []
    if not peer_corps:
        return pd.DataFrame()

    with ThreadPoolExecutor(max_workers=min(6, len(peer_corps))) as ex:
        for peer_list in ex.map(_fetch_peer, peer_corps):
            all_rows.extend(peer_list)

    return pd.DataFrame(all_rows)


def build_raw_statement_pivot(
    raw_rows_by_year: Dict[int, List[Dict[str, Any]]],
    sj_category: str,
    reprt_code: str = "11011",
    quarter_standalone: bool = False,
    search_keyword: str = "",
) -> pd.DataFrame:
    """7번 섹션 '원본 데이터' 표시를 위해 BS / IS·CIS / CF 원본 계정을 연도별 표(단위: 억원)로 변환한다.

    결측값이나 문자열 대시('-')는 0으로 바꾸지 않고 NaN으로 유지한다.
    """
    if sj_category == "BS":
        target_sjs = ("BS",)
    elif sj_category == "IS":
        target_sjs = ("IS", "CIS")
    else:
        target_sjs = ("CF",)

    available_years = sorted([yr for yr, rows in raw_rows_by_year.items() if rows], reverse=True)
    if not available_years:
        return pd.DataFrame()

    # 최신 연도의 계정 순서(ord)를 기준으로 정렬 유지
    account_order: Dict[str, int] = {}
    pivot_map: Dict[str, Dict[str, Any]] = {}

    for yr in available_years:
        rows = [r for r in raw_rows_by_year.get(yr, []) if r.get("sj_div") in target_sjs]
        # IS와 CIS가 동시에 있을 때 원본 표 중복을 피하기 위해 IS 우선, CIS 전용 항목 보충
        if sj_category == "IS":
            has_is = any(r.get("sj_div") == "IS" for r in rows)
            if has_is:
                rows = [r for r in rows if r.get("sj_div") == "IS"]

        for idx, r in enumerate(rows):
            nm = str(r.get("account_nm") or "").strip()
            aid = str(r.get("account_id") or "").strip()
            if not nm:
                continue
            row_key = f"{nm}||{aid}"
            if row_key not in account_order:
                try:
                    ord_num = int(r.get("ord") or idx)
                except ValueError:
                    ord_num = idx
                account_order[row_key] = ord_num
                pivot_map[row_key] = {
                    "항목": nm,
                    "표준계정ID": aid if aid and aid != "-표준계정코드 미사용-" else "-",
                }

            if reprt_code != "11011" and r.get("sj_div") in ("IS", "CIS") and not quarter_standalone:
                raw_amt = r.get("thstrm_add_amount") or r.get("thstrm_amount")
            else:
                raw_amt = r.get("thstrm_amount")

            amt_won = parse_amount(raw_amt)
            amt_eok = amt_won / 1e8 if not math.isnan(amt_won) else math.nan
            y_col = f"{yr}년"
            # 동일 연도에 같은 키가 이미 있으면 덮어쓰지 않음(임의 합산 금지)
            if y_col not in pivot_map[row_key]:
                pivot_map[row_key][y_col] = amt_eok

    sorted_keys = sorted(pivot_map.keys(), key=lambda k: account_order.get(k, 9999))
    records = [pivot_map[k] for k in sorted_keys]
    df = pd.DataFrame(records)
    if df.empty:
        return df

    year_cols = [f"{yr}년" for yr in available_years]
    for yc in year_cols:
        if yc not in df.columns:
            df[yc] = math.nan

    df = df[["항목", "표준계정ID"] + year_cols]
    if search_keyword and search_keyword.strip():
        kw = search_keyword.strip()
        mask = df["항목"].str.contains(kw, case=False, na=False, regex=False) | df["표준계정ID"].str.contains(
            kw, case=False, na=False, regex=False
        )
        df = df[mask].reset_index(drop=True)
    return df
