# 스킨매치 (SkinMatch)

RAG 기반 피부 고민 맞춤 화장품 추천 서비스 — 3팀 프로젝트 (2026.07.29 ~ 2026.08.06)

성분 근거(PMID/DOI) 기반으로, 화장품 제품이 내 피부 고민(모공/여드름/미백/주름/붉어짐)에
얼마나 맞는지 매칭 점수로 보여주는 데스크톱 앱입니다.

## 현재 상태

| 구성요소 | 상태 | 담당 |
|---|---|---|
| PySide6 클라이언트 (화면 5개) | ✅ 완료, mock 데이터로 전체 흐름 테스트 가능 | 김예지 |
| MariaDB (회원·상품·즐겨찾기) | ⏳ 미구현 | 원상우 |
| Chroma + RAG 매칭엔진 | ⏳ 미구현 | 고세석 |
| FastAPI 서버 | ⏳ 미구현 | 문정서 |

클라이언트는 서버 없이도 바로 실행되며, API 호출이 실패하면 `core/mock_data.py`로 자동
폴백합니다. 서버가 준비되면 클라이언트 코드 수정 없이 실제 API로 자연스럽게 전환됩니다.

## 실행 방법

```bash
git clone https://github.com/yegi1929-svg/skinmatch.git
cd skinmatch
python3 -m venv venv
source venv/bin/activate   # Windows는 venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## 프로젝트 구조

```
skinmatch/
├── main.py               # 앱 진입점, 화면 전환, 폰트 로드
├── core/                 # 공통 로직
│   ├── state.py          # 로그인 상태 · 프로필 · 즐겨찾기
│   ├── api_client.py     # FastAPI 호출 (실패 시 mock_data로 폴백)
│   ├── mock_data.py      # 목업 카테고리/제품/분석결과
│   └── widgets.py        # chip, card, tag 등 공통 위젯
├── screens/              # 화면 단위 UI
│   ├── home_screen.py
│   ├── product_list_screen.py
│   ├── product_detail_screen.py
│   ├── myinfo_screen.py
│   └── login_dialog.py
├── resources/            # 스타일 · 폰트
│   ├── style.qss
│   └── fonts/
└── docs/                 # 문서
    ├── DESIGN.md         # 색상 · 폰트 · 금지 요소
    └── PRODUCT.md        # 제품 개요
```

## 팀 구성 및 역할

| 역할 | 담당 | 주요 산출물 |
|---|---|---|
| 데이터·큐레이션 + MariaDB 구축 | 원상우 | 성분 지식 데이터, 제품 카탈로그, MariaDB 스키마·데이터 |
| RAG·매칭엔진 | 고세석 | build_index.py, retriever.py, Chroma 인덱스 |
| 백엔드·인증·제품API | 문정서 | FastAPI 서버, API 명세 구현 |
| 프론트엔드·UI | 김예지 | PySide6 화면, 데모 시나리오 |

## 기술 스택

Python 3.12 · PySide6 · FastAPI · MariaDB · Chroma DB · Ollama

## 점수 산정 공식

```
최종 점수 = 기본점수 50 + 긍정 성분 기여도 - 주의 성분 감점  (0~100 범위)
긍정 성분 기여도 = 유사도 × 고민별 가중치 × 성분 중요도
주의 성분 감점   = 주의 문서 유사도 × 민감도 가중치
```

유사도 임계값 0.75 이상만 매칭으로 채택. 가중치 세부 값은 아직 미정 — 팀 실험으로 조정 예정.

## 일정 (7/29 수 ~ 8/6 목, 토·일 휴무)

| 날짜 | 데이터/DB (원상우) | RAG/매칭 (고세석) | 백엔드 (문정서) | 프론트 (김예지) |
|---|---|---|---|---|
| 7/29 (수) | 데이터 정리 착수, ERD 설계 | Chroma 환경 세팅 | FastAPI 뼈대 | 와이어프레임 |
| 7/30 (목) | 제품 카탈로그·성분표 완성 | 인덱싱 완료 | 로그인/프로필 API | 로그인 화면 |
| 7/31 (금) | MariaDB 생성·데이터 적재 | 매칭 로직 + API화 | 리스트/상세 API | 화면 연결 |
| 8/3 (월) | - | 매칭 API 완성, 정확도 점검 | 정렬/조건부 로직 | 상세 UI |
| 8/4 (화) | 여유일 | 정확도 점검 마무리 | API 통합 | 점수뱃지 UI |
| 8/5 (수) | 전체 통합 · 버그 픽스 (전원) | | | |
| 8/6 (목) | 데모 리허설 · 발표자료 · 제출 (전원) | | | |
