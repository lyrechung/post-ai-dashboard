#!/usr/bin/env python3
"""
Post-AI 6대 핵심 섹터 투자동향 대시보드 데이터 수집 파이프라인
Python 3 표준 라이브러리 전용 (외부 패키지 및 API 키 불필요)

수집 소스 (6개 무료 공개 API):
1. Yahoo Finance Chart API (글로벌 6대 ETF + 한국 대표주 6종 + 벤치마크/매크로 5종)
2. ClinicalTrials.gov v2 API (글로벌·한국 바이오/TechBio 활성 임상 & 모달리티별 한국 LQ)
3. arXiv API (6대 섹터 학술 연구 모멘텀 및 최신 논문)
4. NIH RePORTER v2 API (미국 연방 바이오·양자·로보틱스·식품영양 R&D 보조금)
5. SEC EDGAR Submissions API (미국 Post-AI 대표 상장사 12곳 최신 10-K/10-Q/8-K 공시)
6. 글로벌 전문매체 7종 RSS + 한국 Google News RSS
"""

from __future__ import annotations

import concurrent.futures
import email.utils
import gzip
import html
import json
import math
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants & Configuration
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_FILE = DATA_DIR / "dashboard_data.json"

KST = timezone(timedelta(hours=9))
SSL_CTX = ssl.create_default_context()

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
SEC_HEADERS = {
    "User-Agent": "PostAIDashboardResearch contact@postaidashboard.org",
    "Accept": "application/json",
    "Accept-Encoding": "gzip",
}

SECTORS_META: list[dict[str, Any]] = [
    {
        "id": "food",
        "name_ko": "식량·푸드테크",
        "short_ko": "식량",
        "name_en": "Food & AgriTech",
        "color": "#15803d",
        "global_etf": "MOO",
        "kr_stock": "097950.KS",
        "summary_ko": "정밀농업·자율농기계·대체단백질·AI 육종을 중심으로 기후변화와 식량안보 대응 투자가 재편되고 있습니다.",
        "structural_lq_kr": 0.94,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 295.0,
                "cagr_pct": 11.8,
                "annual_vc_usd_b": 16.4,
                "highlight_ko": "글로벌 애그테크는 AI 기반 정밀살포·생물농약·스마트 온실 중심으로 수익성 단계 진입",
                "leaders": ["Deere & Co", "Corteva", "Bayer CropScience", "Syngenta"],
            },
            "na": {
                "market_size_usd_b": 118.0,
                "cagr_pct": 12.4,
                "annual_vc_usd_b": 7.8,
                "highlight_ko": "미국 중서부 대규모 농장 중심 자율트랙터(See & Spray)·유전자편집 종자 상용화 선도",
                "leaders": ["Deere & Co", "Corteva", "Indigo Ag", "Benson Hill"],
            },
            "eu": {
                "market_size_usd_b": 74.0,
                "cagr_pct": 11.2,
                "annual_vc_usd_b": 4.2,
                "highlight_ko": "EU Farm to Fork 정책 기반 저탄소 비료·발효 대체단백질·네덜란드 스마트팜 생태계 강점",
                "leaders": ["Bayer", "BASF Agro", "DSM-Firmenich", "Priva"],
            },
            "asia": {
                "market_size_usd_b": 82.0,
                "cagr_pct": 13.1,
                "annual_vc_usd_b": 3.5,
                "highlight_ko": "식량자급률 제고와 고령화 대응을 위한 수직농장·드론 방제·K-푸드 바이오 소재 급성장",
                "leaders": ["Kubota", "CJ제일제당", "XAG", "Pinduoduo Agri"],
            },
            "kr": {
                "market_size_usd_b": 11.2,
                "cagr_pct": 12.9,
                "annual_vc_usd_b": 0.65,
                "highlight_ko": "CJ제일제당 화이트바이오·아미노산 글로벌 1위 및 그린바이오·스마트팜 수출 확대",
                "leaders": ["CJ제일제당", "대동", "농심", "그린랩스"],
            },
        },
        "reports": [
            {
                "title": "AgFunder Global AgriFoodTech Investment Report",
                "org": "AgFunder",
                "url": "https://agfunder.com/research/",
                "region": "global",
                "tag": "글로벌 VC 리포트",
            },
            {
                "title": "FAO State of Food and Agriculture (SOFA)",
                "org": "UN FAO",
                "url": "https://www.fao.org/publications/home/fao-flagship-publications/the-state-of-food-and-agriculture/en",
                "region": "global",
                "tag": "국제기구 보고서",
            },
            {
                "title": "AgFunderNews — AgriFoodTech 데일리 인텔리전스",
                "org": "AgFunderNews",
                "url": "https://agfundernews.com/",
                "region": "global",
                "tag": "전문 매체",
            },
            {
                "title": "한국농촌경제연구원(KREI) 농업·푸드테크 동향",
                "org": "KREI",
                "url": "https://www.krei.re.kr/",
                "region": "kr",
                "tag": "한국 연구기관",
            },
        ],
    },
    {
        "id": "bio",
        "name_ko": "바이오·TechBio",
        "short_ko": "바이오",
        "name_en": "Bio & TechBio",
        "color": "#0284c7",
        "global_etf": "XBI",
        "kr_stock": "207940.KS",
        "summary_ko": "AI 신약설계, ADC(항체약물접합체), GLP-1 대사질환, 세포·유전자치료제 등 차세대 모달리티로 자본이 집중되고 있습니다.",
        "structural_lq_kr": 1.38,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 1580.0,
                "cagr_pct": 10.6,
                "annual_vc_usd_b": 48.5,
                "highlight_ko": "생성형 AI 단백질 설계와 ADC·이중항체 대형 라이선스 딜이 바이오 반등을 견인",
                "leaders": ["Eli Lilly", "Novo Nordisk", "Recursion", "Regeneron"],
            },
            "na": {
                "market_size_usd_b": 720.0,
                "cagr_pct": 10.9,
                "annual_vc_usd_b": 29.8,
                "highlight_ko": "보스턴·샌프란시스코 클러스터와 NIH 연간 $47B 연구예산 기반 AI 신약 파이프라인 독주",
                "leaders": ["Eli Lilly", "Vertex", "Recursion", "Isomorphic Labs"],
            },
            "eu": {
                "market_size_usd_b": 410.0,
                "cagr_pct": 9.4,
                "annual_vc_usd_b": 9.6,
                "highlight_ko": "스위스·덴마크·영국 중심 대사질환(GLP-1)·방사성의약품·정밀종양학 글로벌 허브",
                "leaders": ["Novo Nordisk", "AstraZeneca", "Roche", "BioNTech"],
            },
            "asia": {
                "market_size_usd_b": 385.0,
                "cagr_pct": 12.5,
                "annual_vc_usd_b": 8.2,
                "highlight_ko": "한국 CDMO·ADC 링커 기술과 일본·중국의 혁신 항체 파이프라인이 글로벌 빅파마와 협력 확대",
                "leaders": ["삼성바이오로직스", "Daiichi Sankyo", "WuXi", "알테오젠"],
            },
            "kr": {
                "market_size_usd_b": 34.5,
                "cagr_pct": 14.2,
                "annual_vc_usd_b": 2.1,
                "highlight_ko": "글로벌 최대 바이오의약품 CDMO 캐파, ADC·SC제형 플랫폼 기술수출 및 서울 글로벌 임상 1위권",
                "leaders": ["삼성바이오로직스", "셀트리온", "알테오젠", "리가켐바이오"],
            },
        },
        "reports": [
            {
                "title": "ClinicalTrials.gov — 글로벌 임상시험 공식 데이터베이스",
                "org": "NIH / NLM",
                "url": "https://clinicaltrials.gov/",
                "region": "global",
                "tag": "공식 DB",
            },
            {
                "title": "NIH RePORTER — 미국 연방 바이오 R&D 보조금 검색",
                "org": "NIH",
                "url": "https://reporter.nih.gov/",
                "region": "global",
                "tag": "정부 R&D DB",
            },
            {
                "title": "Nature Biotechnology — 글로벌 바이오산업 동향",
                "org": "Nature Portfolio",
                "url": "https://www.nature.com/nbt/",
                "region": "global",
                "tag": "학술·산업 저널",
            },
            {
                "title": "국가임상시험지원재단(KoNECT) 글로벌 임상 동향",
                "org": "KoNECT",
                "url": "https://www.konect.or.kr/",
                "region": "kr",
                "tag": "한국 리포트",
            },
        ],
    },
    {
        "id": "quantum",
        "name_ko": "양자기술",
        "short_ko": "양자",
        "name_en": "Quantum Computing",
        "color": "#0f766e",
        "global_etf": "QTUM",
        "kr_stock": "017670.KS",
        "summary_ko": "오류정정 논리큐비트 돌파구와 양자내성암호(PQC) 표준화 의무화가 정부·국방·금융권 투자를 가속하고 있습니다.",
        "structural_lq_kr": 0.78,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 14.8,
                "cagr_pct": 31.5,
                "annual_vc_usd_b": 2.4,
                "highlight_ko": "물리큐비트 경쟁에서 결함허용(Fault-Tolerant) 논리큐비트·PQC 전환 상용화 국면으로 이동",
                "leaders": ["IBM Quantum", "Google Quantum AI", "IonQ", "Quantinuum"],
            },
            "na": {
                "market_size_usd_b": 6.9,
                "cagr_pct": 33.0,
                "annual_vc_usd_b": 1.45,
                "highlight_ko": "NIST PQC 표준 확정 및 미국 DARPA·DOE 대형 프로그램으로 초전도·이온트랩·중성원자 선도",
                "leaders": ["IonQ", "Quantinuum", "Rigetti", "QuEra"],
            },
            "eu": {
                "market_size_usd_b": 4.2,
                "cagr_pct": 29.8,
                "annual_vc_usd_b": 0.62,
                "highlight_ko": "EU Quantum Flagship과 네덜란드·핀란드·프랑스 중심 양자 하드웨어 및 광자 큐비트 강세",
                "leaders": ["IQM", "Pasqal", "QuantWare", "Alice & Bob"],
            },
            "asia": {
                "market_size_usd_b": 3.4,
                "cagr_pct": 32.4,
                "annual_vc_usd_b": 0.31,
                "highlight_ko": "중국·일본·한국의 대규모 국가전략 프로젝트와 통신망 양자암호통신(QKD/PQC) 실증 확대",
                "leaders": ["SK텔레콤(IDQ)", "Fujitsu", "Origin Quantum", "NTT"],
            },
            "kr": {
                "market_size_usd_b": 0.55,
                "cagr_pct": 34.0,
                "annual_vc_usd_b": 0.11,
                "highlight_ko": "양자기술산업법 시행·양자 플래그십 3조원 로드맵 및 SKT·KT 양자암호·PQC 상용 레퍼런스 보유",
                "leaders": ["SK텔레콤", "KT", "LG유플러스", "SDT"],
            },
        },
        "reports": [
            {
                "title": "McKinsey Quantum Technology Monitor",
                "org": "McKinsey & Company",
                "url": "https://www.mckinsey.com/capabilities/mckinsey-digital/our-insights/quantum-technology-monitor",
                "region": "global",
                "tag": "컨설팅 리포트",
            },
            {
                "title": "NIST Post-Quantum Cryptography Standardization",
                "org": "NIST",
                "url": "https://csrc.nist.gov/projects/post-quantum-cryptography",
                "region": "global",
                "tag": "글로벌 표준",
            },
            {
                "title": "The Quantum Insider — 글로벌 양자 투자 데이터베이스",
                "org": "The Quantum Insider",
                "url": "https://thequantuminsider.com/",
                "region": "global",
                "tag": "전문 매체",
            },
            {
                "title": "KISTEP / 과기정통부 양자과학기술 전략 및 동향",
                "org": "KISTEP",
                "url": "https://www.kistep.re.kr/",
                "region": "kr",
                "tag": "한국 정책·R&D",
            },
        ],
    },
    {
        "id": "energy",
        "name_ko": "차세대 에너지(원전·핵융합)",
        "short_ko": "에너지",
        "name_en": "Next-Gen Energy",
        "color": "#d97706",
        "global_etf": "URA",
        "kr_stock": "034020.KS",
        "summary_ko": "AI 데이터센터 전력 폭증에 대응해 대형원전·SMR(소형모듈원전)·상업용 핵융합 및 우라늄 연료주기에 자본이 몰리고 있습니다.",
        "structural_lq_kr": 1.62,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 420.0,
                "cagr_pct": 15.4,
                "annual_vc_usd_b": 11.2,
                "highlight_ko": "빅테크 하이퍼스케일러의 24/7 무탄소 기저전원 PPA 체결이 SMR·원전·핵융합 밸류체인 리레이팅 촉발",
                "leaders": ["Constellation Energy", "Cameco", "NuScale", "Commonwealth Fusion"],
            },
            "na": {
                "market_size_usd_b": 175.0,
                "cagr_pct": 16.8,
                "annual_vc_usd_b": 7.1,
                "highlight_ko": "미국 ADVANCE Act 및 MS·Google·Amazon의 원전·SMR·핵융합 직접 전력구매 계약 확산",
                "leaders": ["Constellation Energy", "Vistra", "Oklo", "Helion Energy"],
            },
            "eu": {
                "market_size_usd_b": 112.0,
                "cagr_pct": 12.1,
                "annual_vc_usd_b": 2.3,
                "highlight_ko": "프랑스·영국·동유럽 신규 원전 및 유럽 SMR 산업연합, ITER·민간 핵융합 투자 가속",
                "leaders": ["EDF", "Rolls-Royce SMR", "Framatome", "Marvel Fusion"],
            },
            "asia": {
                "market_size_usd_b": 124.0,
                "cagr_pct": 17.2,
                "annual_vc_usd_b": 1.6,
                "highlight_ko": "한국 팀코리아 원전·SMR 기자재 수출 및 일본 원전 재가동·중국 신규 원전 건설 집중",
                "leaders": ["두산에너빌리티", "한수원", "CGN", "Mitsubishi Heavy"],
            },
            "kr": {
                "market_size_usd_b": 26.8,
                "cagr_pct": 18.5,
                "annual_vc_usd_b": 0.58,
                "highlight_ko": "대형원전 On-Time/On-Budget 시공역량과 두산에너빌리티 글로벌 SMR 주기기 파운드리 독보적 지위",
                "leaders": ["두산에너빌리티", "한국전력", "한전기술", "현대건설"],
            },
        },
        "reports": [
            {
                "title": "IEA Nuclear Power & Secure Energy Transitions",
                "org": "IEA",
                "url": "https://www.iea.org/energy-system/electricity/nuclear-power",
                "region": "global",
                "tag": "국제에너지기구",
            },
            {
                "title": "Fusion Industry Association — Global Fusion Industry Report",
                "org": "FIA",
                "url": "https://www.fusionindustryassociation.org/fusion-industry-reports/",
                "region": "global",
                "tag": "핵융합 연례보고서",
            },
            {
                "title": "World Nuclear News — 글로벌 원전·SMR 뉴스",
                "org": "World Nuclear Association",
                "url": "https://www.world-nuclear-news.org/",
                "region": "global",
                "tag": "전문 매체",
            },
            {
                "title": "한국핵융합에너지연구원(KFE) & KSTAR 연구동향",
                "org": "KFE",
                "url": "https://www.kfe.re.kr/",
                "region": "kr",
                "tag": "한국 연구기관",
            },
        ],
    },
    {
        "id": "aerospace",
        "name_ko": "우주항공",
        "short_ko": "우주항공",
        "name_en": "Aerospace & Space",
        "color": "#1d4ed8",
        "global_etf": "UFO",
        "kr_stock": "012450.KS",
        "summary_ko": "재사용 발사체 비용 혁신, 저궤도(LEO) 위성통신·Direct-to-Cell, 국방우주·지구관측 AI가 신우주 경제를 견인하고 있습니다.",
        "structural_lq_kr": 1.15,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 615.0,
                "cagr_pct": 10.2,
                "annual_vc_usd_b": 9.8,
                "highlight_ko": "민간 발사체·LEO 위성군집·우주방산이 결합하며 정부 주도에서 상업적 반복매출 모델로 전환",
                "leaders": ["SpaceX", "Rocket Lab", "AST SpaceMobile", "Lockheed Martin"],
            },
            "na": {
                "market_size_usd_b": 310.0,
                "cagr_pct": 11.4,
                "annual_vc_usd_b": 6.4,
                "highlight_ko": "SpaceX·Rocket Lab의 발사 독주와 SDA 국방위성·Direct-to-Cell 위성통신 상용화",
                "leaders": ["SpaceX", "Rocket Lab", "AST SpaceMobile", "Planet Labs"],
            },
            "eu": {
                "market_size_usd_b": 132.0,
                "cagr_pct": 8.9,
                "annual_vc_usd_b": 1.8,
                "highlight_ko": "ESA IRIS² 독자 위성통신망, Ariane 6 및 유럽 소형발사체·SAR 위성 스타트업 육성",
                "leaders": ["Airbus Defence & Space", "Arianespace", "ICEYE", "Isar Aerospace"],
            },
            "asia": {
                "market_size_usd_b": 148.0,
                "cagr_pct": 12.1,
                "annual_vc_usd_b": 1.5,
                "highlight_ko": "한국 우주항공청(KASA) 출범·방산우주 수출과 일본·인도의 달탐사·상업발사체 경쟁 본격화",
                "leaders": ["한화에어로스페이스", "KAI", "ispace", "Skyroot"],
            },
            "kr": {
                "market_size_usd_b": 14.2,
                "cagr_pct": 15.8,
                "annual_vc_usd_b": 0.42,
                "highlight_ko": "우주항공청(KASA) 체제 본격화, 한화에어로스페이스 차세대 발사체·KAI 초소형 SAR 위성체계 확대",
                "leaders": ["한화에어로스페이스", "KAI", "한화시스템", "쎄트렉아이"],
            },
        },
        "reports": [
            {
                "title": "Space Foundation — The Space Report",
                "org": "Space Foundation",
                "url": "https://www.thespacereport.org/",
                "region": "global",
                "tag": "우주경제 연례보고서",
            },
            {
                "title": "BryceTech — Start-Up Space Investment Report",
                "org": "BryceTech",
                "url": "https://brycetech.com/reports",
                "region": "global",
                "tag": "우주 VC 리포트",
            },
            {
                "title": "SpaceNews — 글로벌 우주산업·발사체 전문매체",
                "org": "SpaceNews",
                "url": "https://spacenews.com/",
                "region": "global",
                "tag": "전문 매체",
            },
            {
                "title": "우주항공청(KASA) 정책·뉴스포털",
                "org": "KASA",
                "url": "https://www.kasa.go.kr/",
                "region": "kr",
                "tag": "한국 정부기관",
            },
        ],
    },
    {
        "id": "robotics",
        "name_ko": "로보틱스(피지컬 AI)",
        "short_ko": "로보틱스",
        "name_en": "Robotics & Physical AI",
        "color": "#c2410c",
        "global_etf": "BOTZ",
        "kr_stock": "277810.KQ",
        "summary_ko": "VLA(Vision-Language-Action) 파운데이션 모델이 결합된 휴머노이드, 자율물류, 수술로봇이 피지컬 AI 상용화를 열고 있습니다.",
        "structural_lq_kr": 1.85,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 215.0,
                "cagr_pct": 21.6,
                "annual_vc_usd_b": 14.9,
                "highlight_ko": "디지털 LLM에서 물리 세계로 확장하는 휴머노이드·자율조작(Dexterous Manipulation) 투자 급증",
                "leaders": ["Intuitive Surgical", "NVIDIA(Isaac)", "Symbotic", "Figure AI"],
            },
            "na": {
                "market_size_usd_b": 78.0,
                "cagr_pct": 23.4,
                "annual_vc_usd_b": 8.9,
                "highlight_ko": "수술로봇·물류자동화 대형 상장사 및 휴머노이드 AI 스타트업(Figure·Apptronik·Tesla Optimus) 주도",
                "leaders": ["Intuitive Surgical", "Symbotic", "Tesla Optimus", "Boston Dynamics"],
            },
            "eu": {
                "market_size_usd_b": 48.0,
                "cagr_pct": 17.5,
                "annual_vc_usd_b": 2.4,
                "highlight_ko": "산업용 로봇·협동로봇·정밀 감속기 및 유럽 제조공정 자동화 소프트웨어 강점",
                "leaders": ["ABB Robotics", "Universal Robots", "Agile Robots", "NEURA Robotics"],
            },
            "asia": {
                "market_size_usd_b": 84.0,
                "cagr_pct": 22.8,
                "annual_vc_usd_b": 3.4,
                "highlight_ko": "한국·일본·중국이 전 세계 산업용 로봇 설치의 70%+ 점유, 액추에이터·휴머노이드 양산 경쟁",
                "leaders": ["FANUC", "Yaskawa", "레인보우로보틱스", "Unitree"],
            },
            "kr": {
                "market_size_usd_b": 12.6,
                "cagr_pct": 24.5,
                "annual_vc_usd_b": 0.92,
                "highlight_ko": "제조업 로봇 밀도 세계 1위(1,012대/만명), 삼성·현대차그룹의 휴머노이드·피지컬 AI 수직계열화",
                "leaders": ["레인보우로보틱스", "두산로보틱스", "현대차(보스턴다이내믹스)", "에스피지"],
            },
        },
        "reports": [
            {
                "title": "IFR World Robotics Report (글로벌 로봇 밀도·설치 통계)",
                "org": "International Federation of Robotics",
                "url": "https://ifr.org/worldrobotics/",
                "region": "global",
                "tag": "글로벌 통계",
            },
            {
                "title": "The Robot Report — 피지컬 AI·휴머노이드·물류로봇 매체",
                "org": "The Robot Report",
                "url": "https://www.therobotreport.com/",
                "region": "global",
                "tag": "전문 매체",
            },
            {
                "title": "arXiv cs.RO — 로보틱스·Embodied AI 최신 논문",
                "org": "Cornell arXiv",
                "url": "https://arxiv.org/list/cs.RO/recent",
                "region": "global",
                "tag": "학술 프리프린트",
            },
            {
                "title": "한국로봇산업진흥원(KIRIA) 로봇산업 실태조사",
                "org": "KIRIA",
                "url": "https://www.kiria.org/",
                "region": "kr",
                "tag": "한국 공식통계",
            },
        ],
    },
    {
        "id": "ai_security",
        "name_ko": "AI 보안·사이버보안",
        "short_ko": "AI 보안",
        "name_en": "AI Security & Cyber",
        "color": "#be123c",
        "global_etf": "CIBR",
        "kr_stock": "053800.KQ",
        "summary_ko": "생성형 AI·에이전트 확산으로 프롬프트 인젝션·모델 탈취·자동화 공격이 급증하며 AI 네이티브 SOC·제로트러스트·양자내성보안 투자가 필수 인프라로 부상하고 있습니다.",
        "structural_lq_kr": 1.12,
        "regional_metrics": {
            "global": {
                "market_size_usd_b": 258.0,
                "cagr_pct": 14.6,
                "annual_vc_usd_b": 15.8,
                "highlight_ko": "AI 에이전트 ID 관리·LLM 가드레일·자율형 SOC(XSIAM/Charlotte AI)·클라우드 통합 플랫폼(CNAPP) 중심 M&A 및 지출 급증",
                "leaders": ["CrowdStrike", "Palo Alto Networks", "Wiz", "Zscaler"],
            },
            "na": {
                "market_size_usd_b": 122.0,
                "cagr_pct": 15.2,
                "annual_vc_usd_b": 10.2,
                "highlight_ko": "미국 연방 제로트러스트 의무화·SEC 4일 침해공시 규정 및 대형 플랫폼 보안사(PANW·CRWD·MSFT) 중심 플랫폼 통합 가속",
                "leaders": ["CrowdStrike", "Palo Alto Networks", "Cloudflare", "SentinelOne"],
            },
            "eu": {
                "market_size_usd_b": 64.0,
                "cagr_pct": 13.8,
                "annual_vc_usd_b": 2.9,
                "highlight_ko": "EU NIS2 지침·DORA 금융복원력법·EU AI Act 시행으로 규제 준수형 AI 보안·소버린 클라우드 보안 수요 폭증",
                "leaders": ["Darktrace", "Sophos", "Thales Cyber", "WithSecure"],
            },
            "asia": {
                "market_size_usd_b": 58.0,
                "cagr_pct": 15.9,
                "annual_vc_usd_b": 2.1,
                "highlight_ko": "한국·일본·싱가포르 중심 국가망보안체계(N2SF)·금융/제조 OT 보안 및 AI 기반 위협탐지 전환 확대",
                "leaders": ["안랩", "Trend Micro", "SK쉴더스", "Sangfor"],
            },
            "kr": {
                "market_size_usd_b": 6.4,
                "cagr_pct": 16.4,
                "annual_vc_usd_b": 0.38,
                "highlight_ko": "국가망보안체계(N2SF)·제로트러스트 가이드라인 2.0 도입과 안랩·지니언스·샌즈랩의 AI 기반 XDR·위협인텔리전스 고도화",
                "leaders": ["안랩", "SK쉴더스", "지니언스", "샌즈랩"],
            },
        },
        "reports": [
            {
                "title": "CrowdStrike Global Threat Report",
                "org": "CrowdStrike",
                "url": "https://www.crowdstrike.com/en-us/global-threat-report/",
                "region": "global",
                "tag": "글로벌 위협 리포트",
            },
            {
                "title": "OWASP Top 10 for LLM & GenAI Applications",
                "org": "OWASP Foundation",
                "url": "https://genai.owasp.org/",
                "region": "global",
                "tag": "AI 보안 표준",
            },
            {
                "title": "NIST AI Risk Management Framework (AI RMF)",
                "org": "NIST",
                "url": "https://www.nist.gov/itl/ai-risk-management-framework",
                "region": "global",
                "tag": "미국 정부 프레임워크",
            },
            {
                "title": "한국인터넷진흥원(KISA) 사이버 위협 동향 & 정보보호 통계",
                "org": "KISA",
                "url": "https://www.kisa.or.kr/",
                "region": "kr",
                "tag": "한국 공식기관",
            },
        ],
    },
]

YAHOO_TICKERS: dict[str, dict[str, Any]] = {
    # 글로벌 7대 ETF
    "MOO": {"group": "global_etf", "sector": "food", "name_ko": "VanEck Agribusiness ETF", "currency": "USD"},
    "XBI": {"group": "global_etf", "sector": "bio", "name_ko": "SPDR S&P Biotech ETF", "currency": "USD"},
    "QTUM": {"group": "global_etf", "sector": "quantum", "name_ko": "Defiance Quantum ETF", "currency": "USD"},
    "URA": {"group": "global_etf", "sector": "energy", "name_ko": "Global X Uranium ETF", "currency": "USD"},
    "UFO": {"group": "global_etf", "sector": "aerospace", "name_ko": "Procure Space ETF", "currency": "USD"},
    "BOTZ": {"group": "global_etf", "sector": "robotics", "name_ko": "Global X Robotics & AI ETF", "currency": "USD"},
    "CIBR": {"group": "global_etf", "sector": "ai_security", "name_ko": "First Trust NASDAQ Cybersecurity ETF", "currency": "USD"},
    # 한국 대표주 7종
    "097950.KS": {"group": "kr_stock", "sector": "food", "name_ko": "CJ제일제당", "currency": "KRW"},
    "207940.KS": {"group": "kr_stock", "sector": "bio", "name_ko": "삼성바이오로직스", "currency": "KRW"},
    "017670.KS": {"group": "kr_stock", "sector": "quantum", "name_ko": "SK텔레콤", "currency": "KRW"},
    "034020.KS": {"group": "kr_stock", "sector": "energy", "name_ko": "두산에너빌리티", "currency": "KRW"},
    "012450.KS": {"group": "kr_stock", "sector": "aerospace", "name_ko": "한화에어로스페이스", "currency": "KRW"},
    "277810.KQ": {"group": "kr_stock", "sector": "robotics", "name_ko": "레인보우로보틱스", "currency": "KRW"},
    "053800.KQ": {"group": "kr_stock", "sector": "ai_security", "name_ko": "안랩", "currency": "KRW"},
    # 벤치마크 & 매크로
    "QQQ": {"group": "benchmark", "sector": "macro", "name_ko": "Invesco QQQ (Nasdaq-100)", "currency": "USD"},
    "NVDA": {"group": "benchmark", "sector": "macro", "name_ko": "NVIDIA (AI 벤치마크)", "currency": "USD"},
    "^KS11": {"group": "benchmark", "sector": "macro", "name_ko": "KOSPI 종합지수", "currency": "KRW"},
    "^TNX": {"group": "benchmark", "sector": "macro", "name_ko": "미국 10년물 국채금리(%)", "currency": "PCT"},
    "KRW=X": {"group": "benchmark", "sector": "macro", "name_ko": "USD/KRW 환율", "currency": "KRW"},
}

SEC_COMPANIES: list[dict[str, str]] = [
    {"ticker": "DE", "cik": "0000315189", "sector": "food", "name": "Deere & Co", "name_ko": "디어앤컴퍼니"},
    {"ticker": "CTVA", "cik": "0001755672", "sector": "food", "name": "Corteva", "name_ko": "코르테바"},
    {"ticker": "LLY", "cik": "0000059478", "sector": "bio", "name": "Eli Lilly", "name_ko": "일라이릴리"},
    {"ticker": "RXRX", "cik": "0001601830", "sector": "bio", "name": "Recursion Pharma", "name_ko": "리커전파마"},
    {"ticker": "IONQ", "cik": "0001824920", "sector": "quantum", "name": "IonQ", "name_ko": "아이온큐"},
    {"ticker": "RGTI", "cik": "0001838359", "sector": "quantum", "name": "Rigetti Computing", "name_ko": "리게티컴퓨팅"},
    {"ticker": "CEG", "cik": "0001868275", "sector": "energy", "name": "Constellation Energy", "name_ko": "컨스텔레이션에너지"},
    {"ticker": "SMR", "cik": "0001822966", "sector": "energy", "name": "NuScale Power", "name_ko": "뉴스케일파워"},
    {"ticker": "RKLB", "cik": "0001819994", "sector": "aerospace", "name": "Rocket Lab", "name_ko": "로켓랩"},
    {"ticker": "ASTS", "cik": "0001780312", "sector": "aerospace", "name": "AST SpaceMobile", "name_ko": "AST스페이스모바일"},
    {"ticker": "ISRG", "cik": "0001035267", "sector": "robotics", "name": "Intuitive Surgical", "name_ko": "인튜이티브서지컬"},
    {"ticker": "SYM", "cik": "0001837240", "sector": "robotics", "name": "Symbotic", "name_ko": "심보틱"},
    {"ticker": "CRWD", "cik": "0001535527", "sector": "ai_security", "name": "CrowdStrike", "name_ko": "크라우드스트라이크"},
    {"ticker": "PANW", "cik": "0001327567", "sector": "ai_security", "name": "Palo Alto Networks", "name_ko": "팔로알토네트웍스"},
]

CLINICAL_MODALITIES: list[dict[str, str]] = [
    {"id": "adc", "name_ko": "ADC (항체약물접합체)", "name_en": "ADC", "query": '"antibody-drug conjugate" OR "antibody drug conjugate"'},
    {"id": "ai_drug", "name_ko": "AI·ML 임상/신약", "name_en": "AI / ML Clinical", "query": '"artificial intelligence" OR "machine learning"'},
    {"id": "cell_gene", "name_ko": "세포·유전자치료제", "name_en": "Cell & Gene", "query": '"CAR-T" OR "gene therapy" OR "cell therapy"'},
    {"id": "rna", "name_ko": "RNA 치료제(mRNA/siRNA)", "name_en": "RNA Therapeutics", "query": '"mRNA" OR "siRNA" OR "antisense oligonucleotide"'},
    {"id": "bispecific", "name_ko": "이중항체 (Bispecific)", "name_en": "Bispecific Ab", "query": '"bispecific antibody"'},
    {"id": "glp1", "name_ko": "GLP-1·대사질환", "name_en": "GLP-1 / Obesity", "query": '"GLP-1" OR "semaglutide" OR "tirzepatide"'},
]

ARXIV_QUERIES: dict[str, dict[str, str]] = {
    "food": {
        "label_ko": "식량·정밀농업·푸드테크",
        "query": '(all:"precision agriculture" OR all:"vertical farming" OR all:"crop yield" OR all:"cultivated meat" OR all:"agritech")',
    },
    "bio": {
        "label_ko": "AI 신약·생성형 바이오",
        "query": '(cat:q-bio.BM AND (all:"protein" OR all:"drug discovery" OR all:"molecular" OR all:"antibody"))',
    },
    "quantum": {
        "label_ko": "양자컴퓨팅·오류정정",
        "query": '(cat:quant-ph AND (all:"quantum computing" OR all:"fault-tolerant" OR all:"quantum error correction"))',
    },
    "energy": {
        "label_ko": "핵융합·차세대 원전(SMR)",
        "query": '(all:"nuclear fusion" OR all:"tokamak" OR all:"small modular reactor" OR all:"stellarator")',
    },
    "aerospace": {
        "label_ko": "우주항공·위성·발사체",
        "query": '(all:"satellite constellation" OR all:"reusable launch" OR all:"orbital mechanics" OR all:"spacecraft autonomy")',
    },
    "robotics": {
        "label_ko": "휴머노이드·피지컬 AI",
        "query": '(cat:cs.RO AND (all:"humanoid" OR all:"embodied" OR all:"vision-language-action" OR all:"dexterous manipulation"))',
    },
    "ai_security": {
        "label_ko": "AI 보안·LLM 취약점·사이버방어",
        "query": '(cat:cs.CR AND (all:"LLM" OR all:"AI security" OR all:"prompt injection" OR all:"adversarial" OR all:"cybersecurity"))',
    },
}

NIH_CATEGORIES: list[dict[str, Any]] = [
    {
        "id": "bio_techbio",
        "sector_id": "bio",
        "name_ko": "AI 신약·TechBio",
        "search_text": '"drug discovery" "artificial intelligence" "antibody-drug conjugate" "gene editing" "CRISPR"',
    },
    {
        "id": "quantum_bio",
        "sector_id": "quantum",
        "name_ko": "양자 센싱·바이오양자",
        "search_text": '"quantum computing" "quantum sensing" "quantum sensor" "quantum magnetometer"',
    },
    {
        "id": "robotics_physical_ai",
        "sector_id": "robotics",
        "name_ko": "의료·재활 로보틱스",
        "search_text": '"robotics" "robotic" "surgical robot" "exoskeleton" "autonomous robot"',
    },
    {
        "id": "food_precision_nutrition",
        "sector_id": "food",
        "name_ko": "정밀영양·식품바이오",
        "search_text": '"precision nutrition" "food security" "microbiome nutrition" "sustainable food"',
    },
    {
        "id": "healthcare_ai_security",
        "sector_id": "ai_security",
        "name_ko": "의료 AI 보안·프라이버시",
        "search_text": '"cybersecurity" "data privacy" "federated learning" "medical device security" "adversarial"',
    },
]

GLOBAL_RSS_FEEDS: list[dict[str, str]] = [
    {
        "source": "AgFunderNews",
        "sector": "food",
        "region": "global",
        "url": "https://agfundernews.com/feed/",
        "fallback_url": "https://news.google.com/rss/search?q=site:agfundernews.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "BioPharma Dive",
        "sector": "bio",
        "region": "na",
        "url": "https://www.biopharmadive.com/feeds/news/",
        "fallback_url": "https://news.google.com/rss/search?q=site:biopharmadive.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "Labiotech.eu",
        "sector": "bio",
        "region": "eu",
        "url": "https://www.labiotech.eu/feed/",
        "fallback_url": "https://news.google.com/rss/search?q=site:labiotech.eu&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "The Quantum Insider",
        "sector": "quantum",
        "region": "global",
        "url": "https://thequantuminsider.com/feed/",
        "fallback_url": "https://news.google.com/rss/search?q=site:thequantuminsider.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "World Nuclear News",
        "sector": "energy",
        "region": "eu",
        "url": "https://www.world-nuclear-news.org/rss",
        "fallback_url": "https://news.google.com/rss/search?q=site:world-nuclear-news.org&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "SpaceNews",
        "sector": "aerospace",
        "region": "na",
        "url": "https://spacenews.com/feed/",
        "fallback_url": "https://news.google.com/rss/search?q=site:spacenews.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "The Robot Report",
        "sector": "robotics",
        "region": "na",
        "url": "https://www.therobotreport.com/feed/",
        "fallback_url": "https://news.google.com/rss/search?q=site:therobotreport.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "The Hacker News",
        "sector": "ai_security",
        "region": "global",
        "url": "https://feeds.feedburner.com/TheHackersNews",
        "fallback_url": "https://news.google.com/rss/search?q=site:thehackernews.com&hl=en-US&gl=US&ceid=US:en",
    },
    {
        "source": "Dark Reading",
        "sector": "ai_security",
        "region": "na",
        "url": "https://www.darkreading.com/rss.xml",
        "fallback_url": "https://news.google.com/rss/search?q=site:darkreading.com&hl=en-US&gl=US&ceid=US:en",
    },
]

KOREAN_GOOGLE_NEWS_FEEDS: list[dict[str, str]] = [
    {"sector": "food", "query": "푸드테크 OR 스마트팜 OR 배양육 OR 애그테크 투자"},
    {"sector": "bio", "query": "바이오 ADC OR AI신약 OR 삼성바이오로직스 OR 기술수출"},
    {"sector": "quantum", "query": "양자컴퓨터 OR 양자암호 OR 양자기술 투자"},
    {"sector": "energy", "query": "SMR 소형모듈원전 OR 핵융합 OR 두산에너빌리티 원전"},
    {"sector": "aerospace", "query": "우주항공청 OR 한화에어로스페이스 OR 저궤도 위성 발사체"},
    {"sector": "robotics", "query": "휴머노이드 로봇 OR 피지컬 AI OR 레인보우로보틱스"},
    {"sector": "ai_security", "query": "AI 보안 OR 사이버보안 OR 제로트러스트 OR 안랩 OR 국가망보안체계"},
]


# ---------------------------------------------------------------------------
# HTTP & Parsing Helpers
# ---------------------------------------------------------------------------
def http_get(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 18,
    retries: int = 2,
) -> bytes:
    hdrs = {"User-Agent": BROWSER_UA, "Accept-Encoding": "gzip"}
    if headers:
        hdrs.update(headers)
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"GET failed for {url}: {last_err}")


def http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 20,
    retries: int = 2,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    hdrs = {
        "User-Agent": "PostAIDashboard/1.0",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
    }
    if headers:
        hdrs.update(headers)
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"POST failed for {url}: {last_err}")


def strip_html(text: str, max_len: int = 220) -> str:
    if not text:
        return ""
    cleaned = html.unescape(text)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1].rstrip() + "…"
    return cleaned


def parse_pub_date(date_str: str | None) -> datetime:
    if not date_str:
        return datetime.now(timezone.utc)
    s = date_str.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def safe_round(val: float | None, ndigits: int = 2) -> float | None:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    return round(val, ndigits)


# ---------------------------------------------------------------------------
# 1. Yahoo Finance Collector
# ---------------------------------------------------------------------------
def fetch_yahoo_ticker(symbol: str, meta_info: dict[str, Any]) -> dict[str, Any]:
    encoded = urllib.parse.quote(symbol, safe="")
    urls = [
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range=1y&interval=1d",
        f"https://query2.finance.yahoo.com/v8/finance/chart/{encoded}?range=1y&interval=1d",
    ]
    data: dict[str, Any] | None = None
    last_err = None
    for url in urls:
        try:
            raw = http_get(url, headers={"Accept": "application/json"}, timeout=15, retries=1)
            data = json.loads(raw.decode("utf-8"))
            break
        except Exception as exc:
            last_err = exc
    if not data or not data.get("chart", {}).get("result"):
        raise RuntimeError(f"Yahoo Finance missing result for {symbol}: {last_err}")

    result = data["chart"]["result"][0]
    meta = result.get("meta", {})
    timestamps = result.get("timestamp") or []
    quotes = (result.get("indicators", {}).get("quote") or [{}])[0]
    closes_raw = quotes.get("close") or []

    # Pair valid (date_str, close)
    points: list[tuple[str, float]] = []
    for ts, c in zip(timestamps, closes_raw):
        if c is None:
            continue
        dt_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        points.append((dt_str, float(c)))

    if not points:
        raise RuntimeError(f"Yahoo Finance empty series for {symbol}")

    last_price = float(meta.get("regularMarketPrice") or points[-1][1])
    prev_close = float(points[-2][1]) if len(points) >= 2 else float(meta.get("chartPreviousClose") or last_price)
    if meta.get("regularMarketPrice") and meta.get("previousClose"):
        # chartPreviousClose on 1y range is 1Y ago, so use second-to-last daily close for 1D change
        pass

    def pct_from_offset(days_back: int) -> float | None:
        if len(points) < 2:
            return None
        target_dt = datetime.strptime(points[-1][0], "%Y-%m-%d") - timedelta(days=days_back)
        base_val = points[0][1]
        for dt_s, val in points:
            if datetime.strptime(dt_s, "%Y-%m-%d") >= target_dt:
                base_val = val
                break
        if base_val == 0:
            return None
        return safe_round((last_price / base_val - 1.0) * 100.0, 2)

    change_1d = safe_round((last_price / prev_close - 1.0) * 100.0, 2) if prev_close else 0.0
    change_1m = pct_from_offset(30)
    change_3m = pct_from_offset(90)
    change_1y = safe_round((last_price / points[0][1] - 1.0) * 100.0, 2) if points[0][1] else None

    # YTD return
    cur_year = points[-1][0][:4]
    ytd_base = None
    for dt_s, val in points:
        if dt_s.startswith(cur_year):
            ytd_base = val
            break
    change_ytd = safe_round((last_price / ytd_base - 1.0) * 100.0, 2) if ytd_base else change_1y

    # Downsample to ~56 evenly spaced points (plus first & last) for crisp charting
    step = max(1, len(points) // 55)
    sampled = points[::step]
    if sampled[-1][0] != points[-1][0]:
        sampled.append(points[-1])

    base0 = sampled[0][1] if sampled[0][1] else 1.0
    series_dates = [p[0] for p in sampled]
    series_closes = [safe_round(p[1], 2) for p in sampled]
    series_norm = [safe_round((p[1] / base0) * 100.0, 2) for p in sampled]

    # Weekly ISO map for cross-market aligned charting
    weekly_map: dict[str, float] = {}
    for dt_s, val in points:
        dt_obj = datetime.strptime(dt_s, "%Y-%m-%d")
        iso = dt_obj.isocalendar()
        wk_key = f"{iso.year}-W{iso.week:02d}"
        weekly_map[wk_key] = val

    high_52w = safe_round(max(p[1] for p in points), 2)
    low_52w = safe_round(min(p[1] for p in points), 2)

    return {
        "symbol": symbol,
        "group": meta_info["group"],
        "sector": meta_info["sector"],
        "name_ko": meta_info["name_ko"],
        "short_name": meta.get("shortName") or meta_info["name_ko"],
        "currency": meta.get("currency") or meta_info["currency"],
        "exchange": meta.get("exchangeName") or "",
        "price": safe_round(last_price, 2),
        "prev_close": safe_round(prev_close, 2),
        "change_1d_pct": change_1d,
        "change_1m_pct": change_1m,
        "change_3m_pct": change_3m,
        "change_ytd_pct": change_ytd,
        "change_1y_pct": change_1y,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "as_of": points[-1][0],
        "series": {
            "dates": series_dates,
            "closes": series_closes,
            "norm": series_norm,
        },
        "_weekly": weekly_map,
    }


def collect_yahoo_finance() -> tuple[dict[str, Any], dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        fut_map = {
            ex.submit(fetch_yahoo_ticker, sym, info): sym
            for sym, info in YAHOO_TICKERS.items()
        }
        for fut in concurrent.futures.as_completed(fut_map):
            sym = fut_map[fut]
            try:
                results[sym] = fut.result()
            except Exception as exc:
                errors.append(f"{sym}: {exc}")

    global_etfs = {s: d for s, d in results.items() if d["group"] == "global_etf"}
    kr_stocks = {s: d for s, d in results.items() if d["group"] == "kr_stock"}
    benchmarks = {s: d for s, d in results.items() if d["group"] == "benchmark"}

    # Build common weekly axis (last 52 weeks across benchmarks/ETFs)
    all_weeks = sorted({wk for d in results.values() for wk in d.get("_weekly", {}).keys()})
    common_weeks = all_weeks[-52:] if len(all_weeks) > 52 else all_weeks

    def normalize_weekly(d: dict[str, Any]) -> list[float | None]:
        wk_map = d.get("_weekly", {})
        vals: list[float | None] = []
        last_seen: float | None = None
        for wk in common_weeks:
            if wk in wk_map:
                last_seen = wk_map[wk]
            vals.append(last_seen)
        # find first non-null
        first_valid = next((v for v in vals if v is not None and v > 0), None)
        if not first_valid:
            return [None] * len(common_weeks)
        return [safe_round((v / first_valid - 1.0) * 100.0, 2) if v is not None else None for v in vals]

    aligned_returns: dict[str, list[float | None]] = {}
    for sym, d in results.items():
        if sym != "^TNX" and sym != "KRW=X":
            aligned_returns[sym] = normalize_weekly(d)

    # Strip private _weekly field
    for d in results.values():
        d.pop("_weekly", None)

    # Build sector comparison array
    sector_comparison: list[dict[str, Any]] = []
    for sec in SECTORS_META:
        etf = global_etfs.get(sec["global_etf"])
        kr = kr_stocks.get(sec["kr_stock"])
        etf_1y = etf["change_1y_pct"] if etf else None
        kr_1y = kr["change_1y_pct"] if kr else None
        spread = safe_round((kr_1y - etf_1y), 2) if (kr_1y is not None and etf_1y is not None) else None
        sector_comparison.append({
            "sector_id": sec["id"],
            "sector_name": sec["name_ko"],
            "sector_short": sec["short_ko"],
            "color": sec["color"],
            "etf_symbol": sec["global_etf"],
            "etf_name": etf["name_ko"] if etf else sec["global_etf"],
            "etf_price_usd": etf["price"] if etf else None,
            "etf_1d_pct": etf["change_1d_pct"] if etf else None,
            "etf_1m_pct": etf["change_1m_pct"] if etf else None,
            "etf_3m_pct": etf["change_3m_pct"] if etf else None,
            "etf_ytd_pct": etf["change_ytd_pct"] if etf else None,
            "etf_1y_pct": etf_1y,
            "kr_symbol": sec["kr_stock"],
            "kr_name": kr["name_ko"] if kr else sec["kr_stock"],
            "kr_price_krw": kr["price"] if kr else None,
            "kr_1d_pct": kr["change_1d_pct"] if kr else None,
            "kr_1m_pct": kr["change_1m_pct"] if kr else None,
            "kr_3m_pct": kr["change_3m_pct"] if kr else None,
            "kr_ytd_pct": kr["change_ytd_pct"] if kr else None,
            "kr_1y_pct": kr_1y,
            "spread_kr_vs_global_1y_pp": spread,
        })

    fx_entry = benchmarks.get("KRW=X")
    fx_data = {
        "usd_krw": fx_entry["price"] if fx_entry and fx_entry["price"] else 1420.0,
        "change_1d_pct": fx_entry["change_1d_pct"] if fx_entry else 0.0,
        "as_of": fx_entry["as_of"] if fx_entry else datetime.now(KST).strftime("%Y-%m-%d"),
    }

    payload = {
        "global_etfs": global_etfs,
        "kr_stocks": kr_stocks,
        "benchmarks": benchmarks,
        "sector_comparison": sector_comparison,
        "aligned_weekly": {
            "weeks": common_weeks,
            "returns_pct": aligned_returns,
        },
        "fx": fx_data,
    }
    status = {
        "ok": len(results) >= 12,
        "count": len(results),
        "total": len(YAHOO_TICKERS),
        "detail": f"{len(results)}/{len(YAHOO_TICKERS)} 종목 수집 완료" + (f" (오류 {len(errors)}건)" if errors else ""),
    }
    return payload, status


# ---------------------------------------------------------------------------
# 2. ClinicalTrials.gov v2 Collector
# ---------------------------------------------------------------------------
ACTIVE_STATUSES = "RECRUITING,ACTIVE_NOT_RECRUITING,NOT_YET_RECRUITING,ENROLLING_BY_INVITATION"


def ct_count(term: str | None = None, locn: str | None = None) -> int:
    params = {
        "filter.overallStatus": ACTIVE_STATUSES,
        "countTotal": "true",
        "pageSize": "1",
    }
    if term:
        params["query.term"] = term
    if locn:
        params["query.locn"] = locn
    url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params)
    raw = http_get(url, headers={"Accept": "application/json"}, timeout=18)
    data = json.loads(raw.decode("utf-8"))
    return int(data.get("totalCount") or 0)


def ct_recent_studies(locn: str | None = None, page_size: int = 6) -> list[dict[str, Any]]:
    params = {
        "filter.overallStatus": "RECRUITING",
        "query.term": '"antibody-drug conjugate" OR "CAR-T" OR "gene therapy" OR "artificial intelligence" OR "GLP-1"',
        "sort": "LastUpdatePostDate:desc",
        "pageSize": str(page_size),
    }
    if locn:
        params["query.locn"] = locn
    url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params)
    raw = http_get(url, headers={"Accept": "application/json"}, timeout=18)
    data = json.loads(raw.decode("utf-8"))
    out = []
    for st in data.get("studies") or []:
        ps = st.get("protocolSection") or {}
        idm = ps.get("identificationModule") or {}
        stm = ps.get("statusModule") or {}
        spm = ps.get("sponsorCollaboratorsModule") or {}
        dsm = ps.get("designModule") or {}
        condm = ps.get("conditionsModule") or {}
        nct = idm.get("nctId", "")
        phases = dsm.get("phases") or []
        out.append({
            "nct_id": nct,
            "title": idm.get("briefTitle") or idm.get("officialTitle") or "",
            "sponsor": (spm.get("leadSponsor") or {}).get("name") or "",
            "status": stm.get("overallStatus") or "",
            "phase": ", ".join(phases) if phases else "N/A",
            "conditions": (condm.get("conditions") or [])[:3],
            "updated": (stm.get("lastUpdatePostDateStruct") or {}).get("date") or "",
            "is_korea": bool(locn),
            "url": f"https://clinicaltrials.gov/study/{nct}",
        })
    return out


def collect_clinical_trials() -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        tasks: dict[str, tuple[str | None, str | None]] = {
            "global_all": (None, None),
            "kr_all": (None, "South Korea"),
        }
        for mod in CLINICAL_MODALITIES:
            tasks[f"g_{mod['id']}"] = (mod["query"], None)
            tasks[f"k_{mod['id']}"] = (mod["query"], "South Korea")

        counts: dict[str, int] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            fut_map = {
                ex.submit(ct_count, term, locn): key
                for key, (term, locn) in tasks.items()
            }
            for fut in concurrent.futures.as_completed(fut_map):
                key = fut_map[fut]
                counts[key] = fut.result()

        g_total = max(1, counts.get("global_all", 1))
        k_total = counts.get("kr_all", 0)
        kr_base_share = k_total / g_total

        modalities_out = []
        for mod in CLINICAL_MODALITIES:
            gc = counts.get(f"g_{mod['id']}", 0)
            kc = counts.get(f"k_{mod['id']}", 0)
            g_ratio = gc / g_total if g_total else 0.0
            k_ratio = kc / max(1, k_total)
            lq = safe_round(k_ratio / g_ratio, 2) if g_ratio > 0 else 0.0
            kr_share_pct = safe_round((kc / gc) * 100.0, 2) if gc > 0 else 0.0
            modalities_out.append({
                "id": mod["id"],
                "name_ko": mod["name_ko"],
                "name_en": mod["name_en"],
                "global_count": gc,
                "kr_count": kc,
                "kr_share_pct": kr_share_pct,
                "lq": lq,
            })

        modalities_out.sort(key=lambda x: x["lq"] or 0, reverse=True)

        recent_kr = ct_recent_studies(locn="South Korea", page_size=5)
        recent_global = ct_recent_studies(locn=None, page_size=5)
        seen_nct = set()
        recent_studies = []
        for st in recent_kr + recent_global:
            if st["nct_id"] and st["nct_id"] not in seen_nct:
                seen_nct.add(st["nct_id"])
                recent_studies.append(st)

        payload = {
            "global_active_total": g_total,
            "kr_active_total": k_total,
            "kr_baseline_share_pct": safe_round(kr_base_share * 100.0, 2),
            "modalities": modalities_out,
            "recent_studies": recent_studies[:8],
        }
        status = {
            "ok": True,
            "count": len(modalities_out),
            "detail": f"글로벌 활성 임상 {g_total:,}건 · 한국 {k_total:,}건 ({safe_round(kr_base_share * 100, 2)}%)",
        }
        return payload, status
    except Exception as exc:
        return (
            {
                "global_active_total": 0,
                "kr_active_total": 0,
                "kr_baseline_share_pct": 0.0,
                "modalities": [],
                "recent_studies": [],
            },
            {"ok": False, "count": 0, "detail": f"수집 오류: {exc}"},
        )


# ---------------------------------------------------------------------------
# 3. arXiv API Collector
# ---------------------------------------------------------------------------
ARXIV_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}


def fetch_arxiv_sector(sector_id: str, cfg: dict[str, str]) -> dict[str, Any]:
    params = urllib.parse.urlencode({
        "search_query": cfg["query"],
        "start": "0",
        "max_results": "12",
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    url = f"https://export.arxiv.org/api/query?{params}"
    raw = http_get(url, headers={"User-Agent": "PostAIDashboard/1.0"}, timeout=22)
    root = ET.fromstring(raw)

    total_el = root.find("opensearch:totalResults", ARXIV_NS)
    total_results = int(total_el.text) if (total_el is not None and total_el.text) else 0

    now_utc = datetime.now(timezone.utc)
    recent_30d = 0
    recent_7d = 0
    papers = []

    for entry in root.findall("atom:entry", ARXIV_NS):
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ARXIV_NS) or "")).strip()
        summary = strip_html(entry.findtext("atom:summary", "", ARXIV_NS) or "", max_len=200)
        published_str = entry.findtext("atom:published", "", ARXIV_NS) or ""
        link = entry.findtext("atom:id", "", ARXIV_NS) or ""
        authors = [
            (a.findtext("atom:name", "", ARXIV_NS) or "").strip()
            for a in entry.findall("atom:author", ARXIV_NS)
        ]
        pub_dt = parse_pub_date(published_str)
        age_days = (now_utc - pub_dt).days
        if age_days <= 30:
            recent_30d += 1
        if age_days <= 7:
            recent_7d += 1
        papers.append({
            "title": title,
            "authors": authors[:3],
            "published": pub_dt.strftime("%Y-%m-%d"),
            "url": link.replace("http://", "https://"),
            "summary": summary,
            "sector_id": sector_id,
        })

    # Calculate freshness momentum (percentage of top-12 submitted within 14/30 days + log volume)
    recent_ratio = round((recent_30d / max(1, len(papers))) * 100.0, 1)
    return {
        "sector_id": sector_id,
        "label_ko": cfg["label_ko"],
        "total_results": total_results,
        "recent_7d_in_top12": recent_7d,
        "recent_30d_in_top12": recent_30d,
        "freshness_pct": recent_ratio,
        "latest_date": papers[0]["published"] if papers else "",
        "papers": papers[:5],
    }


def collect_arxiv() -> tuple[dict[str, Any], dict[str, Any]]:
    sectors_out: dict[str, Any] = {}
    ok_count = 0
    total_papers_all = 0
    # Polite sequential / mild spacing for arXiv API stability
    for sec_id, cfg in ARXIV_QUERIES.items():
        try:
            res = fetch_arxiv_sector(sec_id, cfg)
            sectors_out[sec_id] = res
            ok_count += 1
            total_papers_all += res["total_results"]
        except Exception as exc:
            sectors_out[sec_id] = {
                "sector_id": sec_id,
                "label_ko": cfg["label_ko"],
                "total_results": 0,
                "recent_7d_in_top12": 0,
                "recent_30d_in_top12": 0,
                "freshness_pct": 0.0,
                "latest_date": "",
                "papers": [],
                "error": str(exc),
            }
        time.sleep(0.4)

    payload = {
        "total_cumulative_papers": total_papers_all,
        "sectors": sectors_out,
    }
    status = {
        "ok": ok_count >= 5,
        "count": ok_count,
        "detail": f"7대 섹터 중 {ok_count}개 수집 (누적 {total_papers_all:,}편)",
    }
    return payload, status


# ---------------------------------------------------------------------------
# 4. NIH RePORTER v2 Collector
# ---------------------------------------------------------------------------
def fetch_nih_category(cat: dict[str, Any], fiscal_years: list[int]) -> dict[str, Any]:
    body = {
        "criteria": {
            "fiscal_years": fiscal_years,
            "advanced_text_search": {
                "operator": "or",
                "search_field": "projecttitle,terms",
                "search_text": cat["search_text"],
            },
        },
        "include_fields": [
            "ApplId",
            "ProjectTitle",
            "Organization",
            "AwardAmount",
            "FiscalYear",
            "PrincipalInvestigators",
            "ProjectStartDate",
            "ProjectEndDate",
        ],
        "offset": 0,
        "limit": 25,
        "sort_field": "award_amount",
        "sort_order": "desc",
    }
    data = http_post_json("https://api.reporter.nih.gov/v2/projects/search", body, timeout=22)
    meta = data.get("meta") or {}
    total_projects = int(meta.get("total") or 0)
    results = data.get("results") or []

    sample_sum = 0.0
    projects = []
    for r in results:
        amt = float(r.get("award_amount") or 0)
        sample_sum += amt
        org = (r.get("organization") or {}).get("org_name") or ""
        org_state = (r.get("organization") or {}).get("org_state") or ""
        pis = r.get("principal_investigators") or []
        pi_name = pis[0].get("full_name") if pis else ""
        appl_id = r.get("appl_id")
        projects.append({
            "appl_id": appl_id,
            "title": (r.get("project_title") or "").strip(),
            "organization": org,
            "state": org_state,
            "pi": pi_name,
            "award_amount_usd": round(amt),
            "fiscal_year": r.get("fiscal_year"),
            "url": f"https://reporter.nih.gov/project-details/{appl_id}" if appl_id else "https://reporter.nih.gov/",
        })

    return {
        "id": cat["id"],
        "sector_id": cat["sector_id"],
        "name_ko": cat["name_ko"],
        "total_projects": total_projects,
        "top25_funding_usd": round(sample_sum),
        "avg_top_award_usd": round(sample_sum / len(projects)) if projects else 0,
        "projects": projects[:6],
    }


def collect_nih_reporter() -> tuple[dict[str, Any], dict[str, Any]]:
    cur_year = datetime.now(timezone.utc).year
    fiscal_years = [cur_year - 1, cur_year]
    categories_out = []
    ok_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        fut_map = {
            ex.submit(fetch_nih_category, cat, fiscal_years): cat
            for cat in NIH_CATEGORIES
        }
        for fut in concurrent.futures.as_completed(fut_map):
            cat = fut_map[fut]
            try:
                categories_out.append(fut.result())
                ok_count += 1
            except Exception as exc:
                categories_out.append({
                    "id": cat["id"],
                    "sector_id": cat["sector_id"],
                    "name_ko": cat["name_ko"],
                    "total_projects": 0,
                    "top25_funding_usd": 0,
                    "avg_top_award_usd": 0,
                    "projects": [],
                    "error": str(exc),
                })

    # Keep configured order
    order_map = {c["id"]: i for i, c in enumerate(NIH_CATEGORIES)}
    categories_out.sort(key=lambda x: order_map.get(x["id"], 99))

    total_projects = sum(c["total_projects"] for c in categories_out)
    total_top_usd = sum(c["top25_funding_usd"] for c in categories_out)

    payload = {
        "fiscal_years": fiscal_years,
        "total_projects": total_projects,
        "total_top_awards_usd": total_top_usd,
        "categories": categories_out,
    }
    status = {
        "ok": ok_count >= 3,
        "count": ok_count,
        "detail": f"FY{fiscal_years[0]}-{fiscal_years[1]} 과제 {total_projects:,}건 (상위 과제 합계 ${total_top_usd/1e6:,.1f}M)",
    }
    return payload, status


# ---------------------------------------------------------------------------
# 5. SEC EDGAR Collector (12 US Post-AI Leaders)
# ---------------------------------------------------------------------------
def fetch_sec_company(comp: dict[str, str]) -> dict[str, Any]:
    cik_padded = comp["cik"].zfill(10)
    cik_num = str(int(cik_padded))
    url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
    raw = http_get(url, headers=SEC_HEADERS, timeout=18)
    data = json.loads(raw.decode("utf-8"))

    recent = (data.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    filing_dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    accessions = recent.get("accessionNumber") or []
    primary_docs = recent.get("primaryDocument") or []
    descriptions = recent.get("primaryDocDescription") or []

    target_forms = {"10-K", "10-Q", "8-K"}
    filings = []
    seen_major = {"10-K": 0, "10-Q": 0, "8-K": 0}

    for i, form in enumerate(forms):
        if form not in target_forms:
            continue
        if seen_major[form] >= (1 if form == "10-K" else 2):
            continue
        acc = accessions[i] if i < len(accessions) else ""
        acc_clean = acc.replace("-", "")
        doc = primary_docs[i] if i < len(primary_docs) else ""
        f_date = filing_dates[i] if i < len(filing_dates) else ""
        r_date = report_dates[i] if i < len(report_dates) else ""
        desc = descriptions[i] if i < len(descriptions) else form
        filing_url = (
            f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_clean}/{doc}"
            if acc_clean and doc
            else f"https://www.sec.gov/edgar/browse/?CIK={cik_padded}"
        )
        filings.append({
            "ticker": comp["ticker"],
            "company": comp["name"],
            "company_ko": comp["name_ko"],
            "sector_id": comp["sector"],
            "form": form,
            "filing_date": f_date,
            "report_date": r_date,
            "description": desc or form,
            "url": filing_url,
        })
        seen_major[form] += 1
        if len(filings) >= 4:
            break

    return {
        "ticker": comp["ticker"],
        "cik": cik_padded,
        "sector_id": comp["sector"],
        "name": data.get("name") or comp["name"],
        "name_ko": comp["name_ko"],
        "sic_description": data.get("sicDescription") or "",
        "edgar_url": f"https://www.sec.gov/edgar/browse/?CIK={cik_padded}",
        "latest_filing_date": filings[0]["filing_date"] if filings else "",
        "latest_form": filings[0]["form"] if filings else "",
        "filings": filings,
    }


def collect_sec_edgar() -> tuple[dict[str, Any], dict[str, Any]]:
    companies_out = []
    recent_filings = []
    ok_count = 0
    for comp in SEC_COMPANIES:
        try:
            res = fetch_sec_company(comp)
            companies_out.append(res)
            recent_filings.extend(res["filings"])
            ok_count += 1
        except Exception as exc:
            companies_out.append({
                "ticker": comp["ticker"],
                "cik": comp["cik"],
                "sector_id": comp["sector"],
                "name": comp["name"],
                "name_ko": comp["name_ko"],
                "sic_description": "",
                "edgar_url": f"https://www.sec.gov/edgar/browse/?CIK={comp['cik']}",
                "latest_filing_date": "",
                "latest_form": "",
                "filings": [],
                "error": str(exc),
            })
        time.sleep(0.14)  # Stay politely under SEC 10 req/s guideline

    recent_filings.sort(key=lambda x: x["filing_date"], reverse=True)
    payload = {
        "companies": companies_out,
        "recent_filings": recent_filings[:42],
    }
    status = {
        "ok": ok_count >= 10,
        "count": ok_count,
        "detail": f"미국 대표 상장사 {ok_count}/{len(SEC_COMPANIES)}곳 최신 공시 {len(recent_filings)}건",
    }
    return payload, status


# ---------------------------------------------------------------------------
# 6. Global Trade Media RSS + Korean Google News RSS Collector
# ---------------------------------------------------------------------------
def parse_rss_bytes(raw: bytes, source: str, sector: str, region: str, is_korean: bool, limit: int = 8) -> list[dict[str, Any]]:
    items_out: list[dict[str, Any]] = []
    root = ET.fromstring(raw)

    # Support RSS 2.0 (<item>) and Atom (<entry>)
    rss_items = root.findall(".//item")
    if rss_items:
        for item in rss_items[:limit]:
            title = strip_html(item.findtext("title") or "", max_len=180)
            link = (item.findtext("link") or "").strip()
            pub_raw = item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
            desc = strip_html(item.findtext("description") or "", max_len=210)
            src_el = item.find("source")
            actual_source = source
            if is_korean and src_el is not None and src_el.text:
                actual_source = f"{src_el.text.strip()}"
                # Clean trailing " - 언론사" from Google News title
                suffix = f" - {actual_source}"
                if title.endswith(suffix):
                    title = title[: -len(suffix)].strip()
            elif not is_korean and "news.google.com" in link and " - " in title:
                # Google News fallback for blocked direct RSS: keep source clean
                parts = title.rsplit(" - ", 1)
                if len(parts) == 2 and len(parts[1]) < 40:
                    title = parts[0].strip()

            if not title or not link:
                continue
            dt_utc = parse_pub_date(pub_raw)
            dt_kst = dt_utc.astimezone(KST)
            items_out.append({
                "title": title,
                "url": link,
                "source": actual_source,
                "feed_group": source,
                "sector_id": sector,
                "region": region,
                "is_korean": is_korean,
                "published_utc": dt_utc.isoformat(),
                "published_kst": dt_kst.strftime("%Y-%m-%d %H:%M"),
                "date_kst": dt_kst.strftime("%Y-%m-%d"),
                "summary": desc if desc and desc != title else "",
            })
    else:
        atom_ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", atom_ns)[:limit]:
            title = strip_html(entry.findtext("a:title", "", atom_ns) or "", max_len=180)
            link_el = entry.find("a:link", atom_ns)
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            pub_raw = entry.findtext("a:published", "", atom_ns) or entry.findtext("a:updated", "", atom_ns) or ""
            desc = strip_html(entry.findtext("a:summary", "", atom_ns) or "", max_len=210)
            if not title or not link:
                continue
            dt_utc = parse_pub_date(pub_raw)
            dt_kst = dt_utc.astimezone(KST)
            items_out.append({
                "title": title,
                "url": link,
                "source": source,
                "feed_group": source,
                "sector_id": sector,
                "region": region,
                "is_korean": is_korean,
                "published_utc": dt_utc.isoformat(),
                "published_kst": dt_kst.strftime("%Y-%m-%d %H:%M"),
                "date_kst": dt_kst.strftime("%Y-%m-%d"),
                "summary": desc,
            })
    return items_out


def fetch_global_rss(feed: dict[str, str]) -> tuple[str, list[dict[str, Any]]]:
    rss_headers = {
        "User-Agent": BROWSER_UA,
        "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        raw = http_get(feed["url"], headers=rss_headers, timeout=14, retries=1)
        items = parse_rss_bytes(raw, feed["source"], feed["sector"], feed["region"], is_korean=False, limit=7)
        if items:
            return feed["source"], items
    except Exception:
        pass
    # Clean fallback to Google News RSS scoped to the exact publication domain
    try:
        raw = http_get(feed["fallback_url"], headers=rss_headers, timeout=14, retries=1)
        items = parse_rss_bytes(raw, feed["source"], feed["sector"], feed["region"], is_korean=False, limit=7)
        return feed["source"], items
    except Exception:
        return feed["source"], []


def fetch_korean_rss(cfg: dict[str, str]) -> tuple[str, list[dict[str, Any]]]:
    q = urllib.parse.quote(cfg["query"])
    url = f"https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"
    try:
        raw = http_get(url, headers={"Accept": "application/rss+xml, text/xml"}, timeout=15, retries=1)
        items = parse_rss_bytes(raw, "한국 뉴스(Google News)", cfg["sector"], "kr", is_korean=True, limit=6)
        return f"KR:{cfg['sector']}", items
    except Exception:
        return f"KR:{cfg['sector']}", []


def collect_rss_news() -> tuple[dict[str, Any], dict[str, Any]]:
    all_items: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fetch_global_rss, f) for f in GLOBAL_RSS_FEEDS]
        futs += [ex.submit(fetch_korean_rss, k) for k in KOREAN_GOOGLE_NEWS_FEEDS]
        for fut in concurrent.futures.as_completed(futs):
            src_key, items = fut.result()
            source_counts[src_key] = len(items)
            all_items.extend(items)

    # Deduplicate by normalized title
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    all_items.sort(key=lambda x: x["published_utc"], reverse=True)
    for it in all_items:
        norm_title = re.sub(r"\W+", "", it["title"].lower())[:60]
        if norm_title in seen:
            continue
        seen.add(norm_title)
        deduped.append(it)

    # Curate balanced featured news (1 per sector, mixing Global & Korean)
    featured: list[dict[str, Any]] = []
    used_urls: set[str] = set()
    for idx, sec in enumerate(SECTORS_META):
        prefer_kr = idx % 2 == 1
        pick = next(
            (x for x in deduped if x["sector_id"] == sec["id"] and x["is_korean"] == prefer_kr and x["url"] not in used_urls),
            None,
        ) or next((x for x in deduped if x["sector_id"] == sec["id"] and x["url"] not in used_urls), None)
        if pick:
            featured.append(pick)
            used_urls.add(pick["url"])

    # Add 2 more top fresh items (1 global, 1 KR) for 8 featured headlines
    for want_kr in (False, True):
        extra = next((x for x in deduped if x["is_korean"] == want_kr and x["url"] not in used_urls), None)
        if extra:
            featured.append(extra)
            used_urls.add(extra["url"])

    ok_global_feeds = sum(1 for f in GLOBAL_RSS_FEEDS if source_counts.get(f["source"], 0) > 0)
    ok_kr_feeds = sum(1 for k in KOREAN_GOOGLE_NEWS_FEEDS if source_counts.get(f"KR:{k['sector']}", 0) > 0)

    payload = {
        "total_count": len(deduped),
        "global_count": sum(1 for x in deduped if not x["is_korean"]),
        "korean_count": sum(1 for x in deduped if x["is_korean"]),
        "source_counts": source_counts,
        "featured": featured,
        "items": deduped[:120],
    }
    status = {
        "ok": len(deduped) >= 25,
        "count": len(deduped),
        "detail": f"글로벌 매체 {ok_global_feeds}/{len(GLOBAL_RSS_FEEDS)} · 한국 뉴스 {ok_kr_feeds}/{len(KOREAN_GOOGLE_NEWS_FEEDS)} (총 {len(deduped)}건)",
    }
    return payload, status


# ---------------------------------------------------------------------------
# Daily Executive Briefing Synthesizer
# ---------------------------------------------------------------------------
def build_daily_briefing(
    markets: dict[str, Any],
    clinical: dict[str, Any],
    arxiv: dict[str, Any],
    nih: dict[str, Any],
    sec: dict[str, Any],
    news: dict[str, Any],
    now_kst: datetime,
) -> dict[str, Any]:
    comp = markets.get("sector_comparison") or []
    valid_etf = [c for c in comp if c.get("etf_1y_pct") is not None]
    valid_kr = [c for c in comp if c.get("kr_1y_pct") is not None]

    top_etf = max(valid_etf, key=lambda x: x["etf_1y_pct"]) if valid_etf else None
    bot_etf = min(valid_etf, key=lambda x: x["etf_1y_pct"]) if valid_etf else None
    top_kr = max(valid_kr, key=lambda x: x["kr_1y_pct"]) if valid_kr else None

    bms = markets.get("benchmarks") or {}
    qqq = bms.get("QQQ") or {}
    nvda = bms.get("NVDA") or {}
    kospi = bms.get("^KS11") or {}
    tnx = bms.get("^TNX") or {}
    fx = markets.get("fx") or {}

    modalities = clinical.get("modalities") or []
    top_lq_mod = modalities[0] if modalities else None

    arxiv_secs = list((arxiv.get("sectors") or {}).values())
    top_arxiv = max(arxiv_secs, key=lambda x: x.get("total_results", 0)) if arxiv_secs else None

    recent_filings = sec.get("recent_filings") or []
    latest_filing = recent_filings[0] if recent_filings else None

    def fmt_pct(v: float | None) -> str:
        if v is None:
            return "N/A"
        return f"+{v:.1f}%" if v >= 0 else f"{v:.1f}%"

    bullets: list[dict[str, str]] = []
    if top_etf and top_kr:
        bullets.append({
            "tag": "시장 모멘텀",
            "text": (
                f"최근 1년 기준 글로벌 Post-AI ETF 선두는 {top_etf['sector_name']}({top_etf['etf_symbol']}, {fmt_pct(top_etf['etf_1y_pct'])}), "
                f"한국 대표주 선두는 {top_kr['kr_name']}({fmt_pct(top_kr['kr_1y_pct'])})입니다. "
                f"동기간 QQQ({fmt_pct(qqq.get('change_1y_pct'))})·NVDA({fmt_pct(nvda.get('change_1y_pct'))})·KOSPI({fmt_pct(kospi.get('change_1y_pct'))}) 대비 섹터 차별화가 뚜렷합니다."
            ),
        })
    if fx.get("usd_krw"):
        tnx_val = tnx.get("price")
        tnx_str = f"미국 10년물 국채금리 {tnx_val:.2f}%" if tnx_val else "글로벌 금리 동향"
        bullets.append({
            "tag": "매크로·환율",
            "text": (
                f"원/달러 환율은 {fx['usd_krw']:,.1f}원(일간 {fmt_pct(fx.get('change_1d_pct'))}), {tnx_str} 수준으로 "
                f"바이오·양자·AI보안 등 기술주 밸류에이션과 한국 수출주(원전·방산우주·CDMO) 수익성에 직접 영향을 주고 있습니다."
            ),
        })
    if top_lq_mod:
        bullets.append({
            "tag": "한국 바이오 LQ",
            "text": (
                f"ClinicalTrials.gov 실시간 집계 기준 글로벌 활성 임상 {clinical.get('global_active_total', 0):,}건 중 한국은 "
                f"{clinical.get('kr_active_total', 0):,}건({clinical.get('kr_baseline_share_pct', 0):.2f}%)을 차지하며, "
                f"특히 '{top_lq_mod['name_ko']}' 분야 한국 집중도 지수(LQ)가 {top_lq_mod['lq']:.2f}로 글로벌 평균(1.0)을 상회합니다."
            ),
        })
    if nih.get("total_projects") and top_arxiv:
        bullets.append({
            "tag": "R&D·학술 자금",
            "text": (
                f"NIH RePORTER FY{nih['fiscal_years'][0]}-{nih['fiscal_years'][1]} 연방 R&D 과제는 총 {nih['total_projects']:,}건"
                f"(상위 과제 합계 ${nih['total_top_awards_usd']/1e6:,.1f}M)이 집행 중이며, "
                f"arXiv 누적 논문은 {top_arxiv['label_ko']}({top_arxiv['total_results']:,}편)가 가장 높은 연구 밀도를 보입니다."
            ),
        })
    if latest_filing:
        bullets.append({
            "tag": "SEC 공시 레이더",
            "text": (
                f"미국 Post-AI 대표 상장사 {len(SEC_COMPANIES)}곳 중 최신 공시는 {latest_filing['company_ko']}({latest_filing['ticker']})의 "
                f"{latest_filing['form']}({latest_filing['filing_date']})이며, 최근 수집된 글로벌·한국 핵심 뉴스 {news.get('total_count', 0)}건이 7대 섹터별로 분류되었습니다."
            ),
        })

    headline = (
        f"{top_etf['sector_short']}({top_etf['etf_symbol']} {fmt_pct(top_etf['etf_1y_pct'])}) · "
        f"{top_kr['kr_name']}({fmt_pct(top_kr['kr_1y_pct'])}) 주도 장세 — "
        f"7대 Post-AI 실시간 인텔리전스"
        if (top_etf and top_kr)
        else "7대 Post-AI 섹터 글로벌·한국 투자동향 일일 브리핑"
    )

    return {
        "headline": headline,
        "generated_date_kst": now_kst.strftime("%Y년 %m월 %d일 %H:%M KST"),
        "bullets": bullets,
        "highlights": {
            "top_global_etf": {
                "symbol": top_etf["etf_symbol"],
                "sector": top_etf["sector_name"],
                "return_1y_pct": top_etf["etf_1y_pct"],
            } if top_etf else None,
            "lagging_global_etf": {
                "symbol": bot_etf["etf_symbol"],
                "sector": bot_etf["sector_name"],
                "return_1y_pct": bot_etf["etf_1y_pct"],
            } if bot_etf else None,
            "top_kr_stock": {
                "symbol": top_kr["kr_symbol"],
                "name": top_kr["kr_name"],
                "sector": top_kr["sector_name"],
                "return_1y_pct": top_kr["kr_1y_pct"],
            } if top_kr else None,
            "top_lq_modality": {
                "name": top_lq_mod["name_ko"],
                "lq": top_lq_mod["lq"],
                "kr_count": top_lq_mod["kr_count"],
            } if top_lq_mod else None,
        },
    }


# ---------------------------------------------------------------------------
# 7. Sector Recommended Portfolios (1Y / 3Y / 5Y Backtest via Yahoo Finance 5Y)
# ---------------------------------------------------------------------------
PORTFOLIO_BENCHMARKS = ["QQQ", "SPY", "^KS11"]

SECTOR_PORTFOLIOS: list[dict[str, Any]] = [
    {
        "sector_id": "food",
        "title_ko": "식량·푸드테크 코어-위성 포트폴리오",
        "strategy_ko": "글로벌 애그테크 ETF(MOO)를 중심으로 정밀농업·자율농기계(DE), 종자·생물농약(CTVA), 비료 공급망(NTR)과 한국 바이오식품 대표주(CJ제일제당)를 조합해 경기방어와 식량안보 성장성을 균형 배분합니다.",
        "risk_profile": "중립형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "MOO", "name_ko": "VanEck Agribusiness ETF", "type": "글로벌 ETF", "region": "global", "weight": 30, "rationale": "글로벌 농업·식품 밸류체인 분산 코어"},
            {"symbol": "DE", "name_ko": "디어앤컴퍼니 (Deere)", "type": "미국 주식", "region": "na", "weight": 25, "rationale": "AI 정밀살포(See & Spray)·자율트랙터 1위"},
            {"symbol": "CTVA", "name_ko": "코르테바 (Corteva)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "고수율 유전자 종자·친환경 생물농약"},
            {"symbol": "NTR", "name_ko": "뉴트리엔 (Nutrien)", "type": "북미 주식", "region": "na", "weight": 10, "rationale": "세계 최대 칼륨·질소 비료 공급망"},
            {"symbol": "097950.KS", "name_ko": "CJ제일제당", "type": "한국 주식", "region": "kr", "weight": 15, "rationale": "화이트바이오·그린바이오·글로벌 K-푸드"},
        ],
    },
    {
        "sector_id": "bio",
        "title_ko": "바이오·TechBio 혁신 신약 포트폴리오",
        "strategy_ko": "중소형 바이오 ETF(XBI)로 섹터 베타를 확보하고 GLP-1·대사질환 글로벌 1위(LLY), 유전자편집·희귀질환 선도(VRTX), AI 신약 플랫폼(RXRX), 글로벌 CDMO 1위(삼성바이오로직스)로 수익성과 성장성을 결합합니다.",
        "risk_profile": "성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "XBI", "name_ko": "SPDR S&P Biotech ETF", "type": "글로벌 ETF", "region": "global", "weight": 25, "rationale": "미국 중소형 혁신 바이오텍 동일가중 분산"},
            {"symbol": "LLY", "name_ko": "일라이릴리 (Eli Lilly)", "type": "미국 주식", "region": "na", "weight": 25, "rationale": "GLP-1 비만·당뇨·알츠하이머 글로벌 선두"},
            {"symbol": "VRTX", "name_ko": "버텍스 파마 (Vertex)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "CRISPR 유전자편집·비마약성 진통제 상용화"},
            {"symbol": "RXRX", "name_ko": "리커전 파마 (Recursion)", "type": "미국 주식", "region": "na", "weight": 10, "rationale": "NVIDIA 협업 생성형 AI 신약개발 플랫폼"},
            {"symbol": "207940.KS", "name_ko": "삼성바이오로직스", "type": "한국 주식", "region": "kr", "weight": 20, "rationale": "글로벌 최대 바이오의약품 CDMO 캐파·ADC 확장"},
        ],
    },
    {
        "sector_id": "quantum",
        "title_ko": "양자컴퓨팅·PQC 보안 바벨 포트폴리오",
        "strategy_ko": "순수 양자 스타트업의 높은 변동성을 제어하기 위해 QTUM ETF와 대형 테크 인프라(IBM·Honeywell/Quantinuum)를 70% 배치하고, 순수 이온트랩 성장주(IONQ)와 한국 양자암호 선도주(SK텔레콤)로 알파를 추구합니다.",
        "risk_profile": "공격성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "QTUM", "name_ko": "Defiance Quantum ETF", "type": "글로벌 ETF", "region": "global", "weight": 30, "rationale": "글로벌 양자컴퓨팅·AI 칩 밸류체인 분산"},
            {"symbol": "IBM", "name_ko": "IBM", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "초전도 양자 로드맵·Qiskit 글로벌 표준"},
            {"symbol": "HON", "name_ko": "허니웰 (Honeywell)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "이온트랩 최강자 Quantinuum 최대주주"},
            {"symbol": "IONQ", "name_ko": "아이온큐 (IonQ)", "type": "미국 주식", "region": "na", "weight": 15, "rationale": "상장 순수 양자컴퓨팅·네트워킹 선도주"},
            {"symbol": "017670.KS", "name_ko": "SK텔레콤", "type": "한국 주식", "region": "kr", "weight": 15, "rationale": "IDQ·PQC 양자암호통신 상용화 및 배당 안정성"},
        ],
    },
    {
        "sector_id": "energy",
        "title_ko": "차세대 에너지(원전·SMR·AI 전력) 포트폴리오",
        "strategy_ko": "AI 데이터센터 24/7 무탄소 전력 수요 급증에 맞춰 우라늄 ETF(URA), 미국 원전 발전 선두(CEG·VST), 우라늄 연료·웨스팅하우스(CCJ)와 글로벌 SMR 주기기 파운드리(두산에너빌리티)에 집중 투자합니다.",
        "risk_profile": "성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "URA", "name_ko": "Global X Uranium ETF", "type": "글로벌 ETF", "region": "global", "weight": 25, "rationale": "글로벌 우라늄 채굴·원전 밸류체인 코어"},
            {"symbol": "CEG", "name_ko": "컨스텔레이션 에너지", "type": "미국 주식", "region": "na", "weight": 25, "rationale": "미국 최대 원전 발전사·빅테크 직접 PPA"},
            {"symbol": "CCJ", "name_ko": "카메코 (Cameco)", "type": "북미 주식", "region": "na", "weight": 20, "rationale": "서방권 1위 우라늄 공급·Westinghouse 지분"},
            {"symbol": "VST", "name_ko": "비스트라 (Vistra)", "type": "미국 주식", "region": "na", "weight": 15, "rationale": "원전·가스·ESS 복합 AI 데이터센터 전력 수혜"},
            {"symbol": "034020.KS", "name_ko": "두산에너빌리티", "type": "한국 주식", "region": "kr", "weight": 15, "rationale": "대형원전·글로벌 SMR 주기기 핵심 제작사"},
        ],
    },
    {
        "sector_id": "aerospace",
        "title_ko": "우주항공·신우주(New Space) 포트폴리오",
        "strategy_ko": "우주경제 ETF(UFO)와 전통 국방우주 방어주(LMT)로 하방을 지지하면서 민간 발사체 2위(RKLB), 저궤도 위성통신(ASTS), 한국 차세대 발사체·방산우주 핵심(한화에어로스페이스)으로 고성장을 포착합니다.",
        "risk_profile": "공격성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "UFO", "name_ko": "Procure Space ETF", "type": "글로벌 ETF", "region": "global", "weight": 25, "rationale": "위성·발사체·우주데이터 글로벌 순수 우주 ETF"},
            {"symbol": "RKLB", "name_ko": "로켓랩 (Rocket Lab)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "일렉트론·뉴트론 발사체 및 우주시스템 상장 대장주"},
            {"symbol": "LMT", "name_ko": "록히드마틴 (Lockheed)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "국방위성·심우주 탐사 안정적 수주 기반"},
            {"symbol": "ASTS", "name_ko": "AST 스페이스모바일", "type": "미국 주식", "region": "na", "weight": 15, "rationale": "스마트폰 직접연결(Direct-to-Cell) 저궤도 위성망"},
            {"symbol": "012450.KS", "name_ko": "한화에어로스페이스", "type": "한국 주식", "region": "kr", "weight": 20, "rationale": "한국 차세대 발사체 총괄·글로벌 방산우주 수출"},
        ],
    },
    {
        "sector_id": "robotics",
        "title_ko": "로보틱스·피지컬 AI 풀스택 포트폴리오",
        "strategy_ko": "로보틱스 ETF(BOTZ)를 축으로 피지컬 AI 두뇌(NVDA), 글로벌 수술로봇 독점(ISRG), 협동·물류로봇 선도(TER/Universal Robots) 및 한국 휴머노이드 핵심(레인보우로보틱스)으로 하드웨어·SW 풀스택을 구성합니다.",
        "risk_profile": "성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "BOTZ", "name_ko": "Global X Robotics & AI", "type": "글로벌 ETF", "region": "global", "weight": 25, "rationale": "글로벌 산업·의료·AI 로보틱스 대표 ETF"},
            {"symbol": "ISRG", "name_ko": "인튜이티브 서지컬", "type": "미국 주식", "region": "na", "weight": 25, "rationale": "다빈치 수술로봇 글로벌 압도적 점유·반복매출"},
            {"symbol": "NVDA", "name_ko": "엔비디아 (NVIDIA)", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "Isaac Sim·GR00T 휴머노이드 파운데이션 플랫폼"},
            {"symbol": "TER", "name_ko": "테라다인 (Teradyne)", "type": "미국 주식", "region": "na", "weight": 15, "rationale": "협동로봇 1위 Universal Robots·자율이동로봇 MiR"},
            {"symbol": "277810.KQ", "name_ko": "레인보우로보틱스", "type": "한국 주식", "region": "kr", "weight": 15, "rationale": "삼성 휴머노이드·협동로봇 핵심 기술 플랫폼"},
        ],
    },
    {
        "sector_id": "ai_security",
        "title_ko": "AI 보안·제로트러스트 플랫폼 포트폴리오",
        "strategy_ko": "나스닥 사이버보안 ETF(CIBR)를 중심으로 AI 네이티브 엔드포인트(CRWD), 플랫폼 통합·자율 SOC 선두(PANW), 클라우드 제로트러스트(ZS) 및 한국 대표 보안주(안랩)로 고성장·고마진 SaaS 보안 포트폴리오를 구축합니다.",
        "risk_profile": "성장형",
        "rebalance_ko": "분기 리밸런싱 권장 (백테스트: 목표비중 유지 기준)",
        "holdings": [
            {"symbol": "CIBR", "name_ko": "First Trust Cyber ETF", "type": "글로벌 ETF", "region": "global", "weight": 25, "rationale": "글로벌 최상위 사이버보안 유동성 코어 ETF"},
            {"symbol": "CRWD", "name_ko": "크라우드스트라이크", "type": "미국 주식", "region": "na", "weight": 25, "rationale": "Falcon 플랫폼·Charlotte AI 엔드포인트 보안 1위"},
            {"symbol": "PANW", "name_ko": "팔로알토 네트웍스", "type": "미국 주식", "region": "na", "weight": 20, "rationale": "Precision AI·XSIAM 기반 보안 플랫폼 통합 리더"},
            {"symbol": "ZS", "name_ko": "지스케일러 (Zscaler)", "type": "미국 주식", "region": "na", "weight": 15, "rationale": "제로트러스트 SASE·생성형 AI 트래픽 보호"},
            {"symbol": "053800.KQ", "name_ko": "안랩 (AhnLab)", "type": "한국 주식", "region": "kr", "weight": 15, "rationale": "한국 대표 엔드포인트·AI XDR·N2SF 정책 수혜"},
        ],
    },
]


def fetch_yahoo_5y_weekly(symbol: str) -> dict[str, Any]:
    encoded = urllib.parse.quote(symbol, safe="")
    urls = [
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range=5y&interval=1wk",
        f"https://query2.finance.yahoo.com/v8/finance/chart/{encoded}?range=5y&interval=1wk",
    ]
    data: dict[str, Any] | None = None
    last_err = None
    for url in urls:
        try:
            raw = http_get(url, headers={"Accept": "application/json"}, timeout=16, retries=1)
            data = json.loads(raw.decode("utf-8"))
            break
        except Exception as exc:
            last_err = exc
    if not data or not data.get("chart", {}).get("result"):
        raise RuntimeError(f"5Y Yahoo Finance failed for {symbol}: {last_err}")

    result = data["chart"]["result"][0]
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    adj_list = (result.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose")
    close_list = (result.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    series_vals = adj_list if (adj_list and any(v is not None for v in adj_list)) else close_list

    wk_prices: dict[str, float] = {}
    wk_dates: dict[str, str] = {}
    ordered_pts: list[tuple[str, float]] = []
    for ts, val in zip(timestamps, series_vals):
        if val is None or val <= 0:
            continue
        dt_obj = datetime.fromtimestamp(ts, tz=timezone.utc)
        dt_str = dt_obj.strftime("%Y-%m-%d")
        iso = dt_obj.isocalendar()
        wk_key = f"{iso.year}-W{iso.week:02d}"
        wk_prices[wk_key] = float(val)
        wk_dates[wk_key] = dt_str
        ordered_pts.append((dt_str, float(val)))

    if not ordered_pts:
        raise RuntimeError(f"Empty 5Y series for {symbol}")

    last_price = float(meta.get("regularMarketPrice") or ordered_pts[-1][1])
    return {
        "symbol": symbol,
        "currency": meta.get("currency") or ("KRW" if symbol.endswith((".KS", ".KQ")) else "USD"),
        "price": safe_round(last_price, 2),
        "first_date": ordered_pts[0][0],
        "last_date": ordered_pts[-1][0],
        "wk_prices": wk_prices,
        "wk_dates": wk_dates,
    }


def collect_portfolios() -> tuple[dict[str, Any], dict[str, Any]]:
    all_symbols = sorted({
        *(h["symbol"] for p in SECTOR_PORTFOLIOS for h in p["holdings"]),
        *PORTFOLIO_BENCHMARKS,
    })

    series_map: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        fut_map = {ex.submit(fetch_yahoo_5y_weekly, sym): sym for sym in all_symbols}
        for fut in concurrent.futures.as_completed(fut_map):
            sym = fut_map[fut]
            try:
                series_map[sym] = fut.result()
            except Exception as exc:
                errors.append(f"{sym}: {exc}")

    # Master weekly axis from QQQ or SPY (fallback to union)
    anchor = series_map.get("QQQ") or series_map.get("SPY")
    if not anchor:
        return {"sectors": [], "benchmarks": {}}, {"ok": False, "count": 0, "detail": f"포트폴리오 기준선 오류 ({len(errors)}건)"}

    master_weeks = sorted(anchor["wk_prices"].keys())
    wk_to_date = {wk: anchor["wk_dates"].get(wk, wk) for wk in master_weeks}

    # Build forward-filled price arrays aligned to master_weeks (never backfill before IPO)
    aligned_prices: dict[str, list[float | None]] = {}
    for sym, info in series_map.items():
        wp = info["wk_prices"]
        arr: list[float | None] = []
        last_v: float | None = None
        for wk in master_weeks:
            if wk in wp:
                last_v = wp[wk]
            arr.append(last_v)
        aligned_prices[sym] = arr

    horizons_cfg = [
        ("1y", 52, 1.0, 1),
        ("3y", 156, 3.0, 2),
        ("5y", 260, 5.0, 4),
    ]

    def compute_curve_for_symbol(sym: str, start_i: int, end_i: int) -> tuple[list[float | None], float | None]:
        arr = aligned_prices.get(sym) or []
        sub = arr[start_i:end_i]
        first_valid = next((v for v in sub if v is not None and v > 0), None)
        if not first_valid:
            return [None] * len(sub), None
        curve = [safe_round((v / first_valid - 1.0) * 100.0, 2) if v is not None else None for v in sub]
        last_valid = next((v for v in reversed(curve) if v is not None), None)
        return curve, last_valid

    # Precompute benchmark horizon summaries & downsampled curves
    benchmarks_out: dict[str, dict[str, Any]] = {}
    n_total = len(master_weeks)
    for bm in PORTFOLIO_BENCHMARKS:
        bm_entry: dict[str, Any] = {"symbol": bm, "returns": {}, "curves": {}}
        for h_key, n_wks, years, stride in horizons_cfg:
            start_i = max(0, n_total - (n_wks + 1))
            curve, final_r = compute_curve_for_symbol(bm, start_i, n_total)
            idxs = list(range(0, len(curve), stride))
            if idxs and idxs[-1] != len(curve) - 1:
                idxs.append(len(curve) - 1)
            bm_entry["returns"][h_key] = final_r
            bm_entry["curves"][h_key] = [curve[i] for i in idxs]
        benchmarks_out[bm] = bm_entry

    # Compute each sector's recommended portfolio across 1Y, 3Y, 5Y
    sectors_out: list[dict[str, Any]] = []
    sec_meta_map = {s["id"]: s for s in SECTORS_META}

    for p_cfg in SECTOR_PORTFOLIOS:
        sec_id = p_cfg["sector_id"]
        sm = sec_meta_map.get(sec_id, {})
        holdings_cfg = p_cfg["holdings"]

        horizons_data: dict[str, Any] = {}
        holding_returns: dict[str, dict[str, float | None]] = {h["symbol"]: {} for h in holdings_cfg}

        for h_key, n_wks, years, stride in horizons_cfg:
            start_i = max(0, n_total - (n_wks + 1))
            wk_slice = master_weeks[start_i:n_total]
            dates_full = [wk_to_date[w] for w in wk_slice]
            length = len(wk_slice)

            # Target-weight rebalanced weekly portfolio index starting at 100.0
            p_index = [100.0]
            weekly_rets: list[float] = []
            for step in range(1, length):
                idx_curr = start_i + step
                idx_prev = idx_curr - 1
                w_sum = 0.0
                r_weighted = 0.0
                for h in holdings_cfg:
                    sym = h["symbol"]
                    arr = aligned_prices.get(sym)
                    if not arr:
                        continue
                    v0 = arr[idx_prev]
                    v1 = arr[idx_curr]
                    if v0 and v1 and v0 > 0:
                        w_sum += h["weight"]
                        r_weighted += h["weight"] * (v1 / v0 - 1.0)
                r_p = (r_weighted / w_sum) if w_sum > 0 else 0.0
                weekly_rets.append(r_p)
                p_index.append(p_index[-1] * (1.0 + r_p))

            # Metrics on full weekly path
            total_ret = safe_round(p_index[-1] - 100.0, 2)
            eff_years = max(0.25, (length - 1) / 52.0)
            cagr = safe_round(((p_index[-1] / 100.0) ** (1.0 / eff_years) - 1.0) * 100.0, 2) if p_index[-1] > 0 else None

            peak = p_index[0]
            mdd = 0.0
            for v in p_index:
                if v > peak:
                    peak = v
                dd = (v / peak - 1.0) * 100.0
                if dd < mdd:
                    mdd = dd

            if len(weekly_rets) > 1:
                mean_r = sum(weekly_rets) / len(weekly_rets)
                var_r = sum((x - mean_r) ** 2 for x in weekly_rets) / (len(weekly_rets) - 1)
                vol_ann = safe_round(math.sqrt(var_r) * math.sqrt(52.0) * 100.0, 2)
            else:
                vol_ann = None

            qqq_ret = benchmarks_out.get("QQQ", {}).get("returns", {}).get(h_key)
            alpha_qqq = safe_round(total_ret - qqq_ret, 2) if (total_ret is not None and qqq_ret is not None) else None

            # Downsample indices for lightweight smooth charting
            idxs = list(range(0, length, stride))
            if idxs and idxs[-1] != length - 1:
                idxs.append(length - 1)

            port_curve_ds = [safe_round(p_index[i] - 100.0, 2) for i in idxs]
            dates_ds = [dates_full[i] for i in idxs]

            holdings_curves_ds: dict[str, list[float | None]] = {}
            for h in holdings_cfg:
                sym = h["symbol"]
                h_curve_full, h_final = compute_curve_for_symbol(sym, start_i, n_total)
                holding_returns[sym][h_key] = h_final
                holdings_curves_ds[sym] = [h_curve_full[i] for i in idxs]

            horizons_data[h_key] = {
                "dates": dates_ds,
                "portfolio_pct": port_curve_ds,
                "holdings_pct": holdings_curves_ds,
                "metrics": {
                    "return_pct": total_ret,
                    "cagr_pct": cagr,
                    "mdd_pct": safe_round(mdd, 2),
                    "vol_annual_pct": vol_ann,
                    "alpha_vs_qqq_pp": alpha_qqq,
                },
            }

        holdings_enriched = []
        for h in holdings_cfg:
            sym = h["symbol"]
            s_info = series_map.get(sym, {})
            holdings_enriched.append({
                "symbol": sym,
                "name_ko": h["name_ko"],
                "type": h["type"],
                "region": h["region"],
                "weight": h["weight"],
                "rationale": h["rationale"],
                "currency": s_info.get("currency", "USD"),
                "price": s_info.get("price"),
                "first_date": s_info.get("first_date", ""),
                "returns": holding_returns[sym],
            })

        sectors_out.append({
            "sector_id": sec_id,
            "sector_name": sm.get("name_ko", sec_id),
            "sector_short": sm.get("short_ko", sec_id),
            "sector_en": sm.get("name_en", sec_id),
            "color": sm.get("color", "#0f172a"),
            "title_ko": p_cfg["title_ko"],
            "strategy_ko": p_cfg["strategy_ko"],
            "risk_profile": p_cfg["risk_profile"],
            "rebalance_ko": p_cfg["rebalance_ko"],
            "holdings": holdings_enriched,
            "horizons": horizons_data,
        })

    # Shared horizon dates for cross-sector overview chart
    shared_dates = {
        h_key: sectors_out[0]["horizons"][h_key]["dates"]
        for h_key in ("1y", "3y", "5y")
    } if sectors_out else {}

    payload = {
        "methodology_ko": "Yahoo Finance 주간 수정종가(Adj Close) 기반 목표비중 유지 리밸런싱 백테스트 (1년·3년·5년)",
        "shared_dates": shared_dates,
        "benchmarks": benchmarks_out,
        "sectors": sectors_out,
    }
    status = {
        "ok": len(series_map) >= 32,
        "count": len(series_map),
        "total": len(all_symbols),
        "detail": f"7대 섹터 추천 포트폴리오 {len(series_map)}/{len(all_symbols)} 종목 5년 시계열 백테스트 완료",
    }
    return payload, status


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------
def load_previous_data() -> dict[str, Any]:
    if OUTPUT_FILE.exists():
        try:
            return json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def main() -> int:
    t0 = time.time()
    now_utc = datetime.now(timezone.utc)
    now_kst = now_utc.astimezone(KST)
    prev = load_previous_data()

    print(f"[Post-AI Pipeline] Start: {now_kst.strftime('%Y-%m-%d %H:%M:%S KST')}")

    # Run independent API groups concurrently
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as ex:
        f_yahoo = ex.submit(collect_yahoo_finance)
        f_port = ex.submit(collect_portfolios)
        f_ct = ex.submit(collect_clinical_trials)
        f_arxiv = ex.submit(collect_arxiv)
        f_nih = ex.submit(collect_nih_reporter)
        f_sec = ex.submit(collect_sec_edgar)
        f_rss = ex.submit(collect_rss_news)

        markets, st_yahoo = f_yahoo.result()
        portfolios, st_port = f_port.result()
        clinical, st_ct = f_ct.result()
        arxiv, st_arxiv = f_arxiv.result()
        nih, st_nih = f_nih.result()
        sec, st_sec = f_sec.result()
        news, st_rss = f_rss.result()

    # Graceful per-source fallback to previous valid snapshot if an upstream API failed
    if not st_yahoo["ok"] and prev.get("markets"):
        markets = prev["markets"]
        st_yahoo["fallback_used"] = True
    if not st_port["ok"] and prev.get("portfolios"):
        portfolios = prev["portfolios"]
        st_port["fallback_used"] = True
    if not st_ct["ok"] and prev.get("clinical_trials"):
        clinical = prev["clinical_trials"]
        st_ct["fallback_used"] = True
    if not st_arxiv["ok"] and prev.get("arxiv"):
        arxiv = prev["arxiv"]
        st_arxiv["fallback_used"] = True
    if not st_nih["ok"] and prev.get("nih"):
        nih = prev["nih"]
        st_nih["fallback_used"] = True
    if not st_sec["ok"] and prev.get("sec_edgar"):
        sec = prev["sec_edgar"]
        st_sec["fallback_used"] = True
    if not st_rss["ok"] and prev.get("news"):
        news = prev["news"]
        st_rss["fallback_used"] = True

    # Enrich bio sector LQ with live clinical trials baseline average LQ if available
    sectors_enriched = json.loads(json.dumps(SECTORS_META))
    bio_mods = clinical.get("modalities") or []
    if bio_mods:
        avg_bio_lq = safe_round(sum((m.get("lq") or 0) for m in bio_mods) / len(bio_mods), 2)
        for s in sectors_enriched:
            if s["id"] == "bio" and avg_bio_lq and avg_bio_lq > 0:
                s["live_clinical_avg_lq"] = avg_bio_lq

    briefing = build_daily_briefing(markets, clinical, arxiv, nih, sec, news, now_kst)
    duration = round(time.time() - t0, 2)

    api_status = {
        "yahoo_finance": st_yahoo,
        "portfolios_5y": st_port,
        "clinical_trials": st_ct,
        "arxiv": st_arxiv,
        "nih_reporter": st_nih,
        "sec_edgar": st_sec,
        "rss_news": st_rss,
    }

    output = {
        "meta": {
            "generated_at_utc": now_utc.isoformat(),
            "generated_at_kst": now_kst.strftime("%Y-%m-%d %H:%M KST"),
            "date_kst": now_kst.strftime("%Y-%m-%d"),
            "pipeline_version": "1.2.0",
            "duration_sec": duration,
            "api_status": api_status,
        },
        "fx": markets.get("fx", {"usd_krw": 1420.0, "change_1d_pct": 0.0, "as_of": now_kst.strftime("%Y-%m-%d")}),
        "sectors": sectors_enriched,
        "markets": {
            "global_etfs": markets.get("global_etfs", {}),
            "kr_stocks": markets.get("kr_stocks", {}),
            "benchmarks": markets.get("benchmarks", {}),
            "sector_comparison": markets.get("sector_comparison", []),
            "aligned_weekly": markets.get("aligned_weekly", {"weeks": [], "returns_pct": {}}),
        },
        "portfolios": portfolios,
        "clinical_trials": clinical,
        "arxiv": arxiv,
        "nih": nih,
        "sec_edgar": sec,
        "news": news,
        "briefing": briefing,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[Post-AI Pipeline] Done in {duration}s -> {OUTPUT_FILE}")
    for k, v in api_status.items():
        mark = "OK" if v.get("ok") else "WARN"
        print(f"  - [{mark}] {k}: {v.get('detail')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
