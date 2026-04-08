# Changelog

## 2026-04-06

### 하이어라키 분류 워크플로우 추가
- `sam_hierarchy_2step.yml` - 2단계 워크플로우 (대분류 LLM -> 중+소 정의 매칭 LLM)
- `sam_hierarchy_3step.yml` - 3단계 워크플로우 (대 LLM -> 중 LLM -> 소 LLM/자동)
- Code 노드 4개 생성 (hierarchy_full.json 하드코딩, 추후 API 대체)
  - `code_get_large.py` - 대분류 42개+정의 반환
  - `code_get_mid_small.py` - 중+소 경로+정의 반환 (2단계용)
  - `code_get_mid.py` - 중분류+정의 반환 (3단계용)
  - `code_get_small.py` - 소분류+정의 반환, 없으면 자동 "없음" (3단계용)
- `hierarchy_api.py` - Mock API 모듈 (테스트용)
- `run_test.sh`, `dify_test.py`에 `hierarchy_2step`, `hierarchy_3step` 모드 추가

### 계층표 원본 Excel 기준으로 재구축
- 소스: `data/현업취합_ AI CSR 상담유형분류 및 정의_0406 수정.xlsx`
- `classification/hierarchy.json` - 채점용 (대->중 매핑, 42개 대분류)
- `classification/hierarchy_full.json` - 정의 포함 (대->중->소+정의)
- `classification/hierarchy_map.md` - 전체 계층표 문서
- 통계: 대분류 42개, 중분류 274개(고유), 소분류 177개(고유)

### 채점 로직 개선
- 하이어라키 일치 검증 추가 (대->중 조합이 계층표에서 유효한지)
- 소분류 채점 시 GT="없음"인 건 제외
- `generate_report.py` HTML에 하이어라키 일치율 카드 추가

## 2026-04-03

### Dify 워크플로우 테스트 프레임워크 구축
- `run_test.sh` - 메인 실행 스크립트 (직접 API + Dify 통합)
- `dify_test.py` - Dify 워크플로우 API 호출 + 정답 체크
- `generate_report.py` - HTML 리포트 생성기 (정확도 + 상세 오답 분석)
- 워크플로우 DSL 생성기 (`workflow/generate_dsl.py`)
- `sam_unified_v1.yml` - 통합 워크플로우 (mode 변수로 독립/연계/통합 분기)

### 결과 관리 체계
- 폴더 구조: `results/{모드}/{pre}_{날짜}_{시간}[_t]/`
- `--test` 옵션: 테스트 실행 시 폴더명 `_t` 접미
- `--pre` 옵션: 결과 폴더 접두사 지정
- 결과 파일: test.log, metadata.json, result.json, accuracy.txt, report.html

### 660건 전체 테스트 실행 (Qwen3.5-35B-A3B)
- 독립 분류: 대 68.2%, 중 60.8%, 소 93.3%(없음 제외), 전체 43.9%
- 연계 분류: 대 67.0%, 중 61.5%, 소 92.0%(없음 제외), 전체 46.5%
- 통합 분류: 대 65.6%, 중 41.7%, 소 76.0%(없음 제외), 전체 33.3%

## 2026-04-02

### 프로젝트 초기 구축
- `test_classification.py` - OpenAI-compatible API 직접 호출 테스트 (이후 삭제)
- 프롬프트 v1/v2 10건 테스트 (Qwen3.5 + Claude Haiku)
- 프롬프트 v2 최적화 (대분류 Step6 제거, few-shot 추가)
- `classification/evaluate.py` - Claude Code CLI 기반 평가 스크립트
- 하이어라키 일관성 분석 (독립 3회 호출 결과 대조)
