# AIA SAM 상담 분류 테스트

AIA 생명 고객센터 상담 STT 텍스트를 대분류/중분류/소분류로 자동 분류하고 정답률을 측정하는 테스트 프레임워크.
Dify 워크플로우 API를 통해 테스트하며, 결과를 폴더별로 관리하고 HTML 리포트를 생성합니다.

## 파일 구조

```
dify/
├── .env                          # API 설정 (수정 필요)
├── .env.example                  # 설정 예시
├── run_test.sh                   # 메인 실행 스크립트
├── dify_test.py                  # Dify 워크플로우 API 호출 + 정답 체크
├── generate_report.py            # HTML 리포트 생성기
├── hierarchy_api.py              # 하이어라키 Mock API (테스트용)
├── TODO.md                       # 작업 현황
├── CHANGELOG.md                  # 변경 이력
├── workflow/
│   ├── generate_dsl.py           # 워크플로우 DSL 생성기
│   ├── sam_hierarchy_2step.yml   # 하이어라키 2단계 워크플로우 (권장)
│   ├── sam_hierarchy_3step.yml   # 하이어라키 3단계 워크플로우
│   ├── sam_unified_v1.yml        # 통합 워크플로우 (mode 변수로 독립/연계/통합 분기)
│   ├── code_get_large.py         # Code 노드: 대분류 목록+정의 반환
│   ├── code_get_mid_small.py     # Code 노드: 중+소분류 경로+정의 반환 (2단계용)
│   ├── code_get_mid.py           # Code 노드: 중분류 목록+정의 반환 (3단계용)
│   └── code_get_small.py         # Code 노드: 소분류 목록+정의 반환 (3단계용)
└── results/                      # 테스트 결과 (모드별 > 실행별 폴더 관리)
```

## 사전 준비

```bash
# 필수 패키지
pip install openai pandas openpyxl python-dotenv pyyaml requests

# .env 설정
cp .env.example .env
# .env 편집하여 Dify API URL 및 워크플로우별 API 키 설정
```

---

## 1. 5가지 분류 모드

| 모드 | 한글명 | 한글 지시 | 동작 방식 | LLM 호출 |
|------|--------|----------|----------|---------|
| `separate` | 독립 분류 | "독립" | 대/중/소 각각 독립 호출 | 3회 |
| `hierarchy` | 연계 분류 | "연계" | 대->중->소 순차, 이전 결과 전달 | 3회 |
| `integrated` | 통합 분류 | "통합" | 통합 프롬프트 1회 호출 | 1회 |
| `hierarchy_2step` | 하이어라키 2단계 | **"2단계"** | 대분류 LLM -> 중+소 정의 매칭 LLM | **2회** |
| `hierarchy_3step` | 하이어라키 3단계 | **"3단계"** | 대분류 LLM -> 중분류 LLM -> 소분류 LLM/자동 | **2~3회** |
| `hierarchy_mini` | 미니 3단계 (요약) | **"미니"** | 상담 요약 텍스트 기반 3단계 분류 | **2~3회** |

### 모드별 상세

**독립 분류 (`separate`) - "독립"**
- 대/중/소를 각각 별도의 프롬프트로 호출, 서로의 결과를 모름
- 장점: 서로 간섭 없음 / 단점: 하이어라키 일관성 미보장

**연계 분류 (`hierarchy`) - "연계"**
- 대분류 먼저 -> 그 결과를 중분류에 전달 -> 대+중 결과를 소분류에 전달
- 장점: 하이어라키 일관성 향상 / 단점: 대분류 오답 시 연쇄

**통합 분류 (`integrated`) - "통합"**
- 하나의 통합 프롬프트로 대/중/소를 한 번에 분류
- 장점: 1회 호출, 빠름 / 단점: 프롬프트 길어 소형 모델 정확도 하락

**하이어라키 2단계 (`hierarchy_2step`) - "2단계"**
```
[Code] 대분류 42개+정의 조회
  -> [LLM] 대분류 선택
  -> [Code] 해당 대분류의 중+소 경로+정의 조회
  -> [LLM] 중+소분류 동시 선택 (정의 매칭)
  -> 출력
```
- 장점: 2회 호출, 정의 기반이라 정확, 중+소 동시 결정
- 단점: 대분류 오답 시 연쇄, 경로 많은 대분류(바이탈리티 79개) 주의

**하이어라키 3단계 (`hierarchy_3step`) - "3단계"**
```
[Code] 대분류 42개+정의 조회
  -> [LLM] 대분류 선택
  -> [Code] 해당 대분류의 중분류+정의 조회
  -> [LLM] 중분류 선택
  -> [Code] 소분류 경로 확인
    -> 경로 있음(12%): [LLM] 소분류 선택
    -> 경로 없음(88%): 자동 "없음" (LLM 안 탐)
  -> 출력
```
- 장점: 각 단계 선택지 최소, 소분류 88% 자동 처리
- 단점: 호출 수 많음 (2~3회), 대분류 오답 시 연쇄

### 워크플로우와 모드 매핑

| 모드 | 워크플로우 YML | 입력 데이터 | Dify API 키 환경변수 |
|------|---------------|------------|---------------------|
| separate, hierarchy, integrated | `sam_unified_v1.yml` | STT 원문 | `DIFY_SEPARATE_KEY` 등 |
| **hierarchy_2step** | `sam_hierarchy_2step.yml` | STT 원문 | `DIFY_HIERARCHY_2STEP_KEY` |
| **hierarchy_3step** | `sam_hierarchy_3step.yml` | STT 원문 | `DIFY_HIERARCHY_3STEP_KEY` |
| **hierarchy_mini** | `sam_hierarchy_3step_mini_v1.yml` | **상담 요약** | `DIFY_HIERARCHY_MINI_KEY` |

> **미니 모드 (`hierarchy_mini`)**: STT 원문 대신 **상담 요약 텍스트**를 입력으로 사용하는 3단계 분류입니다.
> 프롬프트에서 STT 관련 규칙(화자 구분, 인사말/추임새 무시, 음성 인식 오류 추론)을 제거하고
> 요약 텍스트 특성(3인칭 서술형, 짧고 정제된 텍스트)에 맞게 수정되었습니다.
> 분류 규칙, few-shot, 혼동 방지 규칙은 v15와 동일하게 유지합니다.
> 테스트 데이터: `data/test_mini_660.xlsx`

---

## 2. 실행 방법 (`run_test.sh`)

### 필수 옵션

`--api-key` : Dify 워크플로우 API 키 (app-xxx 형태)

### 실행 예시

```bash
# ── 기본 모드 ──

# 독립 분류, 10건
bash run_test.sh --mode separate --api-key app-xxx --pre test1

# 연계 분류
bash run_test.sh --mode hierarchy --api-key app-xxx --pre test1

# 통합 분류
bash run_test.sh --mode integrated --api-key app-xxx --pre test1

# ── 하이어라키 모드 (정의 기반) ──

# 2단계 (대 -> 중소 동시)
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --pre h2step

# 3단계 (대 -> 중 -> 소)
bash run_test.sh --mode hierarchy_3step --api-key app-xxx --pre h3step

# ── mini (상담 요약 텍스트) ──

# 미니 660건 전체 (요약 텍스트 기반)
bash run_test.sh --mode hierarchy_mini --api-key app-xxx --data test_mini_660.xlsx --workers 10 --pre mini_v1

# ── 옵션 조합 ──

# 660건 전체, 워커 10개
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --data STT_상담유형_테스트셋_660건.xlsx --workers 10 --pre h2step_full

# 테스트 실행 (폴더 _t 접미)
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --pre h2step --test

# 50건만
bash run_test.sh --mode hierarchy_3step --api-key app-xxx --limit 50 --pre h3step_quick

# 특정 케이스만
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --cases "1-5,10" --pre debug

# 백그라운드 실행
nohup bash run_test.sh --mode hierarchy_2step --api-key app-xxx --data STT_상담유형_테스트셋_660건.xlsx --workers 10 --pre h2step > /dev/null 2>&1 &
```

### 전체 옵션

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--api-key` | (필수) | Dify 워크플로우 API 키 (app-xxx) |
| `--mode` | `separate` | 분류 모드 (아래 표 참조) |
| `--all` | - | 기존 3모드(독립/연계/통합) 전부 실행 |
| `--data` | `test_samples_10.json` | 테스트 데이터 파일 (data/ 기준) |
| `--limit` | `0` (전체) | 샘플 수 제한 |
| `--workers` | `4` | 병렬 워커 수 |
| `--cases` | - | 케이스 번호 필터 (예: `"1-5"`, `"1,3,7"`) |
| `--pre` | `run` | 결과 폴더 접두사 |
| `--test` | - | 테스트 모드, 폴더명 끝에 `_t` 추가 |
| `--api-url` | .env에서 로드 | Dify API URL 직접 지정 |
| `--chat` | - | chat-messages API 사용 (advanced-chat 모드) |

### 한글 지시 -> 모드 매핑

| 한글 지시 | `--mode` 값 | 워크플로우 |
|----------|------------|-----------|
| "독립" | `separate` | sam_unified_v1.yml |
| "연계" | `hierarchy` | sam_unified_v1.yml |
| "통합" | `integrated` | sam_unified_v1.yml |
| **"2단계"** | `hierarchy_2step` | sam_hierarchy_2step.yml |
| **"3단계"** | `hierarchy_3step` | sam_hierarchy_3step.yml |
| **"미니"** | `hierarchy_mini` | sam_hierarchy_3step_mini_v1.yml |

---

## 3. 결과 폴더 구조

```
results/{모드}/{pre}_{YYYYMMDD_HHMMSS}/        # 본 테스트
results/{모드}/{pre}_{YYYYMMDD_HHMMSS}_t/      # --test 옵션 시
```

예시:
```
results/
├── separate/
│   └── test1_20260403_120000/
├── hierarchy_2step/
│   ├── h2step_20260406_140000_t/   # --test
│   └── h2step_full_20260406_150000/
└── hierarchy_3step/
    └── h3step_20260406_160000/
```

### 결과 파일

| 파일 | 설명 |
|------|------|
| `test.log` | 전체 실행 로그 (실시간 기록) |
| `metadata.json` | 실행 설정 (모드, 데이터, 워커 수 등) |
| `result.json` | 건별 분류 결과 (예측/정답/정오 판정) |
| `accuracy.txt` | 정확도 리포트 (텍스트) |
| `report.html` | 상세 HTML 리포트 (오답 분석, 필터, 검색) |

### 채점 기준

- 대분류/중분류: 전체 건수 대비 정답 수
- 소분류: **GT가 "없음"인 건은 제외**하고 실제 소분류가 있는 건만 채점
- 하이어라키 일치: 예측한 대->중 조합이 계층표에서 유효한지 검증
  - 계층표 소스: `classification/hierarchy.json` (원본: `현업취합_AI CSR 상담유형분류 및 정의_0406 수정.xlsx`)

---

## 4. 워크플로우 관리

### Dify import 절차

1. `dify/workflow/` 에서 원하는 YML 선택
2. Dify에서 '앱 가져오기' -> YML 파일 선택
3. 모델 설정(API endpoint) 확인
4. 워크플로우 게시(Publish)
5. API 키 복사 -> `run_test.sh`의 `--api-key` 옵션으로 전달

### 워크플로우 DSL 재생성

프롬프트나 하이어라키 데이터 변경 시:
```bash
cd dify/workflow/

# 통합 워크플로우 (독립/연계/통합 분기)
python generate_dsl.py --mode unified

# 하이어라키 2단계/3단계는 code_get_*.py 내 데이터 재생성 필요
# classification/hierarchy_full.json 변경 시 code_get_*.py 재생성
```

### Code 노드 (하이어라키 워크플로우용)

| 파일 | 용도 | 사용처 |
|------|------|--------|
| `code_get_large.py` | 대분류 42개 + 정의 반환 | 2단계, 3단계 공통 |
| `code_get_mid_small.py` | 대분류 -> 중+소 경로+정의 반환 | 2단계 전용 |
| `code_get_mid.py` | 대분류 -> 중분류+정의 반환 | 3단계 전용 |
| `code_get_small.py` | 대+중분류 -> 소분류+정의 반환 (없으면 자동 "없음") | 3단계 전용 |

Code 노드에 `hierarchy_full.json` 데이터가 하드코딩되어 있음. 추후 실제 API로 대체 예정.

---

## 5. 테스트 데이터

| 파일 | 건수 | 용도 |
|------|:---:|------|
| `data/test_samples_10.json` | 10 | 빠른 검증 |
| `data/STT_상담유형_테스트셋_660건.xlsx` | 660 | 전체 평가 (STT 원문) |
| `data/test_mini_660.xlsx` | 660 | 전체 평가 (상담 요약 텍스트) |

---

## 6. 하이어라키 계층표

| 파일 | 설명 |
|------|------|
| `classification/hierarchy.json` | 채점용 (대->중분류 매핑) |
| `classification/hierarchy_full.json` | 정의 포함 (대->중->소+정의) |
| `classification/hierarchy_map.md` | 전체 계층표 문서 |

소스: `data/현업취합_ AI CSR 상담유형분류 및 정의_0406 수정.xlsx`

통계: 대분류 42개, 중분류 274개(고유), 소분류 177개(고유)

---

## 7. .env 설정

```env
# Dify 워크플로우 API
DIFY_API_URL=http://dify.cognet9.in/v1

# 워크플로우별 API 키 (Dify에서 게시 후 발급)
DIFY_SEPARATE_KEY=
DIFY_HIERARCHY_KEY=
DIFY_INTEGRATED_KEY=
DIFY_HIERARCHY_2STEP_KEY=
DIFY_HIERARCHY_3STEP_KEY=
DIFY_HIERARCHY_MINI_KEY=

# 실행 설정
REQUEST_TIMEOUT=60
RETRY_COUNT=2
RETRY_DELAY=3
```

---

## 8. 빠른 시작

```bash
cd dify/

# 1) Dify에 워크플로우 import
#    sam_hierarchy_2step.yml (권장) 또는 sam_hierarchy_3step.yml

# 2) 테스트 (10건, 2단계)
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --pre quick --test

# 3) 전체 660건 (2단계)
bash run_test.sh --mode hierarchy_2step --api-key app-xxx --data STT_상담유형_테스트셋_660건.xlsx --workers 10 --pre h2step

# 4) HTML 리포트 확인
#    results/hierarchy_2step/{폴더}/report.html 을 브라우저에서 열기
```
