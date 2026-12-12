# 📊 국내 주요 산업 Top 3 재무제표 비교 대시보드

현재 시점 KRX 시가총액 기준으로 **금융 · IT · AI · 산업** 분야별 상위 3개 보통주를 동적으로 자동 추출(하드코딩 없음)하고, 금융감독원 **OpenDART API**를 연동해 **ROE · ROA · 영업이익률 · 순이익률 · 부채비율 · 유동비율 · 자기자본비율 · PER · PBR** 등 최근 3개년 재무제표 지수를 비교하는 인터랙티브 Streamlit 대시보드입니다.

데스크톱과 **모바일 웹 화면(스마트폰·태블릿 반응형 레이아웃 및 터치 스크롤 최적화)**을 모두 지원합니다.

## 주요 기능
- **실시간 분야별 시가총액 Top 3 자동 추출**: `FinanceDataReader`(`KRX`, `KRX-DESC`) 기반 보통주 필터링(우선주·스팩·리츠 제외) 및 업종/주요제품 키워드 매핑
- **OpenDART 공시 연동 및 자동 Fallback**:
  - 6자리 종목코드 → OpenDART 8자리 `corp_code` 자동 매핑 (`corpCode.xml`)
  - 연결재무제표(`CFS`) 우선 조회 후 데이터 부재 시 별도재무제표(`OFS`) 자동 대체
  - 금융업(은행·보험·금융지주) 특화 지표 구성 및 단일회사 전체 재무제표(`fnlttSinglAcntAll`) 자동 보완
  - `@st.cache_data(ttl=86400)` 캐싱 및 API 키 미입력 시 샘플 더미 데이터 미리보기 지원
- **데스크톱 & 모바일 반응형 UI**:
  - 모바일 접속 시 사이드바 자동 접힘(`initial_sidebar_state="auto"`), 2열 반응형 재무지수 카드, 터치 스크롤 줌 트랩 방지(`fixedrange=True`), 하단 중앙 범례 배치

## 로컬 실행 방법

```bash
pip install -r requirements.txt
cp .env.example .env
# .env 파일에 발급받은 OpenDART API 인증키(DART_API_KEY) 입력
streamlit run app.py
```

## 모바일 웹 배포 (Streamlit Community Cloud)
1. [Streamlit Community Cloud](https://share.streamlit.io/)에서 본 GitHub 저장소의 `app.py`를 선택하여 배포합니다.
2. **App Settings → Secrets**에 아래 내용을 등록하면 모바일 브라우저에서도 어디서나 실시간 공시 데이터를 조회할 수 있습니다.

```toml
DART_API_KEY = "발급받은_40자리_OpenDART_API_키"
```
