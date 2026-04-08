# Dify 분류 테스트 - 남은 작업

> 최종 업데이트: 2026-04-02

---

## 완료된 작업

### 1. 직접 API 테스트 (`test_classification.py`)
- [x] OpenAI-compatible API로 Qwen3.5-35B-A3B 직접 호출
- [x] 3가지 모드: separate / hierarchy / integrated
- [x] 정답 체크 + 하이어라키 일관성 검증 + 리포트
- [x] 병렬 워커, resume, cases 필터 지원
- [x] `.env` 설정 파일

### 2. 프롬프트 v2 최적화
- [x] 대분류 v2: Step 6 제거(-7.1%), 기타문의/보험금청구/직납방어 few-shot 추가
- [x] 중분류 v2: Self-verification 제거, 보험금지급관련 few-shot 추가
- [x] 소분류 v2: 변경 없음 (v1에서 100%)

### 3. 테스트 결과 (10건 샘플)

| 모드 | 모델 | 프롬프트 | 대분류 | 중분류 | 소분류 | 전체 |
|------|------|---------|:---:|:---:|:---:|:---:|
| separate | Qwen3.5 | v1 | 70% | **80%** | 100% | 70% |
| hierarchy | Qwen3.5 | v1 | 70% | 80% | 100% | 70% |
| integrated | Qwen3.5 | v1 | 60% | 40% | 90% | 40% |
| separate | Qwen3.5 | v2 | 70% | 70% | 100% | 70% |
| separate | Claude Haiku | v1 | 80% | 80% | 100% | - |
| integrated | Claude Haiku | v1 | **90%** | 70% | 100% | 70% |

**결론: Qwen3.5에서는 separate 모드 + v1 프롬프트가 최적 (중분류 80%)**

---

## 남은 작업

### 4. Dify 워크플로우 구성 (미완성)

#### 4.1 워크플로우 DSL 생성기 (`workflow/generate_dsl.py`) ✅ 완료
- [x] 프롬프트 파일 → Dify 워크플로우 YML 자동 생성
- [x] 3가지 워크플로우 DSL 생성됨:
  - `sam_separate_v1.yml` (130KB): Start → LLM(대) + LLM(중) + LLM(소) → End
  - `sam_hierarchy_v1.yml` (130KB): Start → LLM(대) → LLM(중) → LLM(소) → End
  - `sam_integrated_v1.yml` (34KB): Start → LLM(통합) → Code(파싱) → End
- [x] 모델: openai_api_compatible / Qwen3.5-35B-A3B / Temp 0.7, Top-P 0.8
- [x] 입출력: stt_text → 대분류, 중분류, 소분류

#### 4.2 Dify API 테스트 러너 (`dify_test.py`) ✅ 완료
- [x] Dify 워크플로우 API (`/v1/workflows/run`) 호출
- [x] Dify 채팅 API (`/v1/chat-messages`) 호출 (`--chat` 플래그)
- [x] 응답에서 대/중/소 분류 결과 파싱
- [x] 정답 체크 + 정확도 리포트 + JSON 저장
- [x] 병렬 워커 지원
- [ ] **실행 대기**: Dify에 워크플로우 import + API 키 발급 필요

#### 4.3 `.env` 추가 설정
```
# Dify 워크플로우 API (워크플로우별 API 키 필요)
DIFY_API_URL=http://dify.cognet9.in/v1
DIFY_SEPARATE_KEY=app-xxxx   # separate 워크플로우 API 키
DIFY_HIERARCHY_KEY=app-xxxx  # hierarchy 워크플로우 API 키
DIFY_INTEGRATED_KEY=app-xxxx # integrated 워크플로우 API 키
```

### 5. 확대 테스트 (50~100건)
- [ ] v1 separate 50건 → 통계적 신뢰도 확보
- [ ] 오답 패턴 분석 → 프롬프트 v3 개선 방향 도출

### 6. 오답 샘플 심층 분석
- [ ] #14 (변경관련 → 직납방어/일반상담 오분류): STT 내용 확인
- [ ] #345 (기타문의 → 일반 상담 오분류): 모든 모델/모드에서 공통 오답
- [ ] #583 (보험금청구상담/보험금지급관련 → 일반 상담/보장문의 오분류)

---

## 파일 구조

```
dify/
├── .env                          # API 설정 (완료)
├── .env.example                  # 설정 예시 (완료)
├── test_classification.py        # 직접 API 테스트 (완료)
├── run_test.sh                   # 실행 스크립트 (완료)
├── dify_test.py                  # Dify 워크플로우 테스트 (미완성)
├── TODO.md                       # 이 파일
├── results/                      # 테스트 결과 JSON (완료)
│   ├── eval_separate_v1_*.json
│   ├── eval_hierarchy_v1_*.json
│   ├── eval_integrated_v1_*.json
│   ├── eval_separate_v2_*.json
│   └── latest.json
└── workflow/                     # Dify 워크플로우 DSL (미완성)
    ├── generate_dsl.py           # DSL 생성기
    ├── sam_separate.yml          # 분리 모드 DSL
    ├── sam_hierarchy.yml         # 하이어라키 DSL
    └── sam_integrated.yml        # 통합 모드 DSL
```

## 관련 파일

| 파일 | 경로 |
|------|------|
| 대분류 v1 | `prompt/classification/qwen3_대분류_v1.txt` |
| 대분류 v2 | `prompt/classification/qwen3_대분류_v2.txt` |
| 중분류 v1 | `prompt/classification/qwen3_중분류_v1.txt` |
| 중분류 v2 | `prompt/classification/qwen3_중분류_v2.txt` |
| 소분류 v1 | `prompt/classification/qwen3_소분류_v1.txt` |
| 소분류 v2 | `prompt/classification/qwen3_소분류_v2.txt` (= v1 동일) |
| 통합 v1 | `prompt/classification/qwen3_통합_v1.txt` |
| 10건 샘플 | `data/test_samples_10.json` |
| 660건 테스트셋 | `data/STT_상담유형_테스트셋_660건.xlsx` |
| 한계사항 문서 | `docs/Qwen3_30B_A3B_한계사항.md` |
| Claude 평가 스크립트 | `classification/evaluate.py` |
| 통합 보고서 | `classification/통합프롬프트_작업보고서.md` |

## 모델 정보

| 모델 | 엔드포인트 | 상태 |
|------|-----------|:---:|
| Qwen3.5-35B-A3B | https://convmodel.mtcom.co.kr/v1 | ✓ |
| Qwen3-30B-A3B | http://211.115.223.57:18000/v1 | ✗ (서버 다운) |
| GPT-OSS-120B (평가용) | https://evalmodel.mtcom.co.kr/v1 | 미확인 |
| API Key (공통) | d7b7c1ee-7ca6-4c29-9bdc-3ade9310039e | |
