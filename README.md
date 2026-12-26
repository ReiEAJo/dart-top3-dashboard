# 📊 국내 주요 산업 Top 10 재무제표 비교 대시보드

좌측 상단 버튼으로 **`📈 시가총액 기준 (Top 10)`** 버전과 **`📊 재무제표 기준 (Top 10)`** 버전을 실시간 전환하며 **금융 · IT · AI · 산업** 분야별 상위 1~10위 기업의 재무제표 분석 지수를 비교할 수 있는 인터랙티브 Streamlit 대시보드입니다.

데스크톱과 **모바일 웹 화면(스마트폰·태블릿 반응형 레이아웃 및 터치 스크롤 최적화)**을 모두 지원합니다.

## 주요 기능
- **듀얼 순위 버전 전환 (`시가총액 기준` vs `재무제표 기준`)**:
  - **시가총액 기준**: 현재 시점 KRX 보통주 시가총액(`주가 × 발행주식수`) 상위 1~10위 동적 추출 (우선주·스팩·리츠 자동 제외)
  - **재무제표 기준**: 비영업 지분가치·지배구조 프리미엄 및 기타포괄손익에 따른 **ROE 분모 착시**, 은행지주 vs 보험사(IFRS17) 간 **업종별 회계·매출 구조 차이**를 보정하여 자본효율성(`ROE`)과 실질 이익 창출력(`당기순이익·영업이익 규모`)·재무건전성 종합점수로 1~10위 재산정 및 시총 순위 대비 변동(`▲/▼`) 표시
- **재무지수 호버 전용 설명 팝업창**: 각 지수(`ROE`, `ROA`, `영업이익률`, `순이익률`, `부채비율`/`자기자본비율`, `PER · PBR`) 위에 마우스 커서를 올렸을 때만 산출 공식과 핵심 해석 팝업창 표시
- **OpenDART 공시 연동 및 자동 Fallback**:
  - 6자리 종목코드 → OpenDART 8자리 `corp_code` 자동 매핑 (`corpCode.xml`)
  - 연결재무제표(`CFS`) 우선 조회 후 별도재무제표(`OFS`) 대체, 금융사 전체 재무제표(`fnlttSinglAcntAll`) 병렬 보완
  - `@st.cache_data(ttl=86400)` 캐싱 및 API 키 미입력 시 샘플 더미 데이터 미리보기 지원

## 로컬 실행 방법

```bash
pip install -r requirements.txt
cp .env.example .env
# .env 파일에 발급받은 OpenDART API 인증키(DART_API_KEY) 입력
streamlit run app.py
```

## 모바일 웹 배포 (Streamlit Community Cloud)
1. [Streamlit Community Cloud](https://share.streamlit.io/)에서 본 GitHub 저장소(`main` 브랜치, `app.py`)를 선택해 배포합니다.
2. **App Settings → Secrets**에 아래 내용을 등록합니다.

```toml
DART_API_KEY = "발급받은_40자리_OpenDART_API_키"
```
