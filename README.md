# 📊 DART 재무 진단 대시보드 & 산업별 Top 10 비교 대시보드

좌측 상단 버튼으로 두 가지 모드를 전환할 수 있는 Streamlit 금융 분석 애플리케이션입니다.

1. **`📊 재무제표 기준` — DART 재무 진단 대시보드**
   - *"재무제표 나열이 아니라, 네 가지 질문에 답하는 구조"* 설계도에 맞춰 대상 기업(기본: `삼성전자 005930` → DART 고유번호 `00126380`)의 최근 5개년 재무제표를 정밀 진단합니다.
   - **4대 핵심 질문 배너**: ① 잘 벌고 있나?(성장성·수익성) · ② 자본을 효율적으로 쓰나?(ROE·자산회전율) · ③ 버틸 수 있나?(부채·유동성) · ④ 이익이 현금으로 들어오나?(현금흐름의 질)
   - **7개 진단 섹션**:
     1. **요약 카드 (`st.card`)**: 매출 성장률, 영업이익률, ROE, 부채비율, 영업현금흐름/순이익, FCF (`header_extras` 기간 선택 및 카드 높이 자동 정렬)
     2. **성장성·수익성**: 매출·영업이익·순이익 복합 그래프 + 마진 구조 및 매출원가율·판관비율 추이
     3. **효율성**: DuPont 3단 분해(`ROE = 순이익률 × 총자산회전율 × 재무레버리지`) 및 변동 요인 분석
     4. **안정성**: 부채비율·유동비율·이자보상배율 (고정 기준 단정 없이 자사 과거 추이 및 동종 중앙값 비교)
     5. **현금흐름**: 순이익 vs 영업현금흐름, `FCF = 영업현금흐름 - 설비투자(CAPEX)`, 회전일수 및 현금전환주기(`CCC`)
     6. **동종업체 비교**: 동일 업종 3~5개사 멀티 선택, 매출 성장률 vs ROE 버블 산점도(점 크기=매출액), 주요 비율 상대 위치 히트맵
     7. **원본 데이터**: 재무상태표(`BS`)·손익계산서(`IS/CIS`)·현금흐름표(`CF`) 원본 계정 검색 및 출처·단위 명시
2. **`📈 시가총액 기준` — 국내 주요 산업(금융 · IT · AI · 산업) 시가총액 Top 10 비교 대시보드**

---

## 프로젝트 파일 구조

- `app.py` — 메인 엔트리포인트 (좌측 상단 버전 전환 및 시가총액 기준 Top 10 화면)
- `diagnosis_view.py` — `재무제표 기준` 페이지(DART 재무 진단 대시보드 4대 질문 + 7개 섹션 UI)
- `dart_api.py` — Open DART `corpCode.xml` 및 `fnlttSinglAcntAll` 수집(`corp_code` 8자리 기준), 분기 누적 차감 변환, 캐싱
- `account_mapping.py` — XBRL 표준 계정 ID(`account_id`) 우선 19개 핵심 계정 추출 및 중복 후보 경고 처리
- `ratios.py` — 성장성·수익성·DuPont·안정성·현금흐름(FCF/CCC)·동종업체 비교 지표 계산 (결측값 `NaN` 유지)
- `tests/test_financial_diagnosis.py` — 계정 매핑, 분기 3개월/누적 구분, 결측값 `NaN` 보존, 비율 계산 단위 테스트

---

## 필요 패키지 및 설치

Python 3.10 이상 및 **Streamlit 1.69.0 이상**(`st.card` 지원)이 필요합니다.

```bash
pip install -r requirements.txt
```

### 필수 패키지 (`requirements.txt`)
- `streamlit>=1.69.0`
- `pandas>=2.1.0`
- `plotly>=5.22.0`
- `finance-datareader>=0.9.94`
- `requests>=2.31.0`
- `python-dotenv>=1.0.1`
- `beautifulsoup4>=4.12.0`
- `lxml>=5.0.0`
- `pytest>=8.0.0`

---

## API 키 설정 및 실행 방법

API 키는 코드나 Git에 포함하지 않고 환경변수(`.env`) 또는 Streamlit Secrets에서 읽습니다.

### 방법 1 — 로컬 `.env` 설정
```bash
cp .env.example .env
# .env 파일에 DART_API_KEY=발급받은_40자리_OpenDART_키 입력
```

### 방법 2 — `.streamlit/secrets.toml` (또는 Streamlit Community Cloud Secrets)
```toml
DART_API_KEY = "발급받은_40자리_OpenDART_키"
```

### 대시보드 실행
```bash
streamlit run app.py
```

### 단위 테스트 실행
```bash
pytest -v
```
