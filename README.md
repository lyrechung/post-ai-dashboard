# Post-AI 7대 섹터 투자동향 대시보드 (PWA)

식량 · 바이오 · 양자 · 차세대 에너지(원전/핵융합) · 우주항공 · 로보틱스(피지컬 AI) · **AI 보안(사이버보안)** 7대 Post-AI 섹터의 글로벌 및 한국 투자동향을 **무료 공개 API 6종**으로 매일 오전 7시(KST) 자동 수집·시각화하는 대시보드입니다.

- **라이브 접속 URL:** https://lyrechung.github.io/post-ai-dashboard/
- **자동 업데이트:** GitHub Actions (`cron: "0 22 * * *"`, 매일 오전 07:00 KST)

## 1. Python 표준 라이브러리 6개 무료 공개 API 파이프라인 (API 키 불필요)

외부 패키지(`pip install`)나 API 키 없이 Python 3 표준 라이브러리만으로 `scripts/fetch_data.py`를 실행해 `data/dashboard_data.json`을 생성합니다.

| # | 데이터 소스 | 수집 항목 |
|---|---|---|
| 1 | **Yahoo Finance** | 글로벌 7대 ETF (`MOO`, `XBI`, `QTUM`, `URA`, `UFO`, `BOTZ`, `CIBR`), 한국 대표주 7종 (`097950.KS`, `207940.KS`, `017670.KS`, `034020.KS`, `012450.KS`, `277810.KQ`, `053800.KQ`), 벤치마크/매크로 5종 (`QQQ`, `NVDA`, `^KS11`, `^TNX`, `KRW=X`) |
| 2 | **ClinicalTrials.gov v2** | 글로벌·한국 바이오/TechBio 활성 임상 현황 & 6대 모달리티(ADC, AI신약, 세포·유전자, RNA, 이중항체, GLP-1) 한국 집중도 지수(LQ) |
| 3 | **arXiv API** | 7대 Post-AI 섹터(`cs.CR` AI 보안·LLM 취약점 포함) 학술 연구 누적 규모, 최근 30일 연구 밀도, 최신 프리프린트 |
| 4 | **NIH RePORTER v2** | 미국 연방 바이오·양자·로보틱스·정밀영양·의료 AI 보안/프라이버시 R&D 보조금 과제 및 상위 지원 기관 |
| 5 | **SEC EDGAR** | 미국 Post-AI 대표 상장사 14곳 (`DE`, `CTVA`, `LLY`, `RXRX`, `IONQ`, `RGTI`, `CEG`, `SMR`, `RKLB`, `ASTS`, `ISRG`, `SYM`, `CRWD`, `PANW`) 최신 `10-K`/`10-Q`/`8-K` 공시 |
| 6 | **글로벌 9대 전문매체 + 한국 RSS** | AgFunderNews, BioPharma Dive, Labiotech.eu, The Quantum Insider, World Nuclear News, SpaceNews, The Robot Report, The Hacker News, Dark Reading + 한국 Google News 7대 섹터 RSS |

## 2. 주요 대시보드 기능

- **오늘의 핵심 브리핑 & 주목 뉴스**: 6개 API 수치를 자동 종합한 일일 요약 브리핑 및 글로벌·한국 선별 뉴스
- **산업별 추천 포트폴리오 (1년·3년·5년 수익률 추이)**: 7대 Post-AI 섹터별 글로벌 ETF·미국주·한국주 조합 모델 포트폴리오, Yahoo Finance 5년 수정종가 기반 1Y/3Y/5Y 수익률·CAGR·MDD 백테스트(vs QQQ·SPY·KOSPI), 자산배분 차트 및 각 산업 카드에서 포트폴리오 상세 바로가기
- **글로벌 + 한국 비교**: 7대 섹터별 1년/3개월/1개월/일간 수익률 비교, 52주 정규화 추이(vs QQQ·NVDA·KOSPI), 한국 집중도 지수(LQ)
- **5개 지역 필터 & USD/KRW 실시간 환율 전환**: 글로벌 · 북미 · 유럽 · 아시아 · 한국 전환 및 Yahoo Finance 실시간 `KRW=X` 환율 기반 전체 금액 즉시 환산
- **최신 뉴스 & 리소스 허브**: 키워드·섹터·지역·매체별 뉴스 검색 및 7대 섹터별 글로벌/한국 핵심 리포트·공식 DB 바로가기
- **스마트폰 PWA (홈 화면에 추가)**: `manifest.json`, `180/192/512` PNG 앱 아이콘, Service Worker (`sw.js`, Network-First JSON 갱신), 모바일 하단 탭 바

## 3. 로컬 실행 방법

```bash
python3 scripts/fetch_data.py
python3 -m http.server 8080
```
