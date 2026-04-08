# UXW 프롬프트 개선 작업 정리

> 작업 기간: 2026.03.30 ~ 진행 중
> 대상 모델: Qwen3-30B-A3B-Instruct (3B active MoE)
> 플랫폼: Dify 워크플로우

---

## 목차

1. [작업 배경](#1-작업-배경)
2. [프롬프트 버전 비교 분석](#2-프롬프트-버전-비교-분석)
3. [코드 후처리 접근 (보류)](#3-코드-후처리-접근-보류)
4. [v0.1 통합 프롬프트](#4-v01-통합-프롬프트)
5. [워크플로우 구조 분석](#5-워크플로우-구조-분석)
6. [Qwen3 3B 모델 한계와 프롬프트 설계 원칙](#6-qwen3-3b-모델-한계와-프롬프트-설계-원칙)
7. [미해결 이슈](#7-미해결-이슈)
8. [파일 인벤토리](#8-파일-인벤토리)

---

## 1. 작업 배경

### 현재 운영 구조 (2노드)

```
[답변 생성 노드] → [UXW 노드] → CSR 출력
   (qwen3-30b)       (qwen3-30b)
   - 답변 생성         - 어조 변환
   - 감정 분류         - 포맷 적용
```

### 작업 목표

1노드 통합 프롬프트로 답변 생성 + UX Writing을 동시에 수행하여:
- 응답 속도 개선 (LLM 호출 1회로 감소)
- 프롬프트 일관성 확보
- `<reasoning>` CoT로 정확도 유지

### 작업 흐름

```
추출.txt (156줄, 기존 답변생성)
    ↓ 감정 시스템 추가
내가 작성 중.txt (178줄, WIP)
    ↓ sulhwa.txt 포맷 규칙 통합
v0.1.txt (440줄, 현재 테스트 중)
```

---

## 2. 프롬프트 버전 비교 분석

### 2.1 분석 대상 파일

| 파일 | 줄수 | 역할 | 특징 |
|------|:---:|------|------|
| `답변생성_프롬프트_추출.txt` | 156 | 답변 생성 (기존) | `<reasoning>`, Step 0~3, 오답패턴 8개, Hallucination 6개, 체크리스트 7개, few-shot 2개 |
| `답변생성_UXW통합_현재사용버전_no_reasoning.txt` | 400 | 운영계 답변 생성 | Step 2.5 감정(answer-based), Priority 0~5, `<b>` 태그, Dify 변수, 체크리스트 9개 |
| `답변생성_UXW통합_비교.txt` (= sulhwa.txt) | 417 | UXW 후처리 | HARD BLOCK 톤, Original 필드 few-shot, 11개 예시, 상세 포맷팅 |
| `답변생성_프롬프트_내가 작성 중.txt` | 178 | WIP (추출 기반 + 감정) | 추출.txt + Step 2.5 감정 추가 |
| **`답변생성_프롬프트_v0.1.txt`** | **440** | **통합 버전 (테스트 중)** | WIP + sulhwa 포맷 규칙 통합 |

### 2.2 현재사용버전 vs sulhwa(비교.txt) 차이점

| 항목 | 현재사용버전 | sulhwa(비교.txt) |
|------|:---:|:---:|
| 오답 패턴 8개 | O | X (헤더만 존재) |
| Hallucination 규칙 | O | X |
| 감정 시스템 | O (answer-based) | X |
| 체크리스트 | O (9개) | X |
| `<b>` 태그 | X | O |
| Original 필드 few-shot | X | O |
| HARD BLOCK 톤 | X | O |
| Priority 0~5 | O | O |
| 꼭 알아두세요 상세 | 간략 | 상세 (트리거 2개) |
| 예시 수 | 2개 | 11개 |

### 2.3 감정 시스템 분석

**Answer-based (현재사용버전):**
- 답변 내용에서 감정 판단
- 문제: "보장 불가" 같은 단어만 있으면 over-trigger
- 단순 정보 안내도 [슬픔]으로 분류되는 경우 발생

**Question-keyword FIRST MATCH (WIP/v0.1):**
- Step 2까지 확정한 결론 기반으로 3가지 유형 판단
- [화남]: 보장 불가, 지급 거절, 시스템 오류
- [슬픔]: 사망보험금, 중대 질병, 계약 해약
- [평온]: 위 해당 없는 단순 정보

### 2.4 sulhwa에서 v0.1에 통합한 7개 블록

| # | 블록 | 출처 | 적용 방식 |
|---|------|------|-----------|
| 1 | Input Cleaning | sulhwa 27-37 | 신규 추가 |
| 2 | Opening Rule 상세 | sulhwa 45-79 | WIP 오프닝 교체 |
| 3 | Body Rule Priority 0~5 | sulhwa 81-153 | 신규 추가 |
| 4 | Body & Formatting 상세 | sulhwa 155-231 | WIP 포맷 교체 |
| 5 | Term/Notation/Spacing | sulhwa 243-323 | WIP 1줄 → 확장 |
| 6 | Completeness | sulhwa 234-240 | Step 3에 통합 |
| 7 | Few-shot 11개 | sulhwa 326-464 | 2개 → 11개 (형식 변환) |

---

## 3. 코드 후처리 접근 (보류)

### 3.1 개요

기계적 규칙(톤 교체, 용어 치환, 표기법)을 Dify 코드 노드로 분리하여 100% 적용 보장.

```
변경 전: [LLM] → [Answer]
변경 후: [LLM] → [Code 후처리] → [Answer]
```

### 3.2 구현 파일

- `post_processor_v0.2.py` — 기존 버전 (톤 교체, 용어 치환, 맞춤법)
- **`post_processor_v0.3.py`** — v0.2 + 5개 규칙 추가:
  1. 날짜 형식 (YYYY년→YYYY.MM.DD)
  2. 영업일 표기 ("3영업일"→"3일(영업일 기준)")
  3. (a)(b) → 하이픈 치환
  4. `**` 마크다운 제거
  5. `※` 기호 제거
  6. `~이/가 가능합니다` → `~할 수 있어요` 문법 교정
- `test_v0.3.py` — 58개 테스트 케이스 (전체 통과)

### 3.3 보류 사유

- 이해관계자가 코드 접근을 선호하지 않음
- 순수 프롬프트 방식(비교.txt)이 더 높은 정확도를 보임
- 프롬프트만으로 해결하는 방향(B안)으로 진행 중

### 3.4 재검토 조건

3B 모델의 프롬프트 한계로 규칙 준수율이 지속적으로 낮을 경우 코드 후처리 재검토 필요.

---

## 4. v0.1 통합 프롬프트

### 4.1 구조

```
[Role + 톤]                          1줄
[Dify 변수]                          2줄
[Input Cleaning]                     6줄    ← sulhwa 추가
[Step 0~3 + Step 2.5 감정]          ~55줄   ← WIP 유지
[Completeness]                       5줄    ← sulhwa 추가
[답변 길이 규칙]                      4줄
[오답 패턴 8개]                      ~44줄   ← WIP 유지
[Hallucination 6개]                  ~12줄   ← WIP 유지
[출력 형식 + 허용 태그]              ~15줄   ← 수정 (plain text only 삭제)
[톤 규칙]                            5줄    ← 수정 (할 수 없습니다 예외 명시)
[Term Substitution 8개]              10줄   ← sulhwa 확장
[Notation Rules]                     12줄   ← sulhwa 확장
[오프닝 상세]                        ~30줄   ← sulhwa 교체
[Body Rule Priority 0~5]            ~60줄   ← sulhwa 추가
[Body & Formatting 상세]            ~50줄   ← sulhwa 교체
[Few-shot 11개]                     ~120줄  ← sulhwa 추가 + <reasoning> 형식 통일
[출력 전 체크 9개]                    10줄   ← 수정 (<b> 위치 체크 추가)
```

### 4.2 주요 변경점

| 변경 | 이유 |
|------|------|
| "plain text only" 삭제 | `<reasoning>`, `<b>` 태그와 충돌하여 모델이 태그 생성 거부 |
| 허용 태그 명시 | `<reasoning>`, `<b>` — 이 4개만 허용. 본문 `<b>` 금지 |
| Few-shot 전체 `<reasoning>` 형식 | 3B 모델은 다수결로 패턴 따름. 11/11 통일 필수 |
| "할 수 없습니다" 예외 명시 | 부정 결론만 습니다체 허용 |
| `<reasoning>` 템플릿 다줄 | Step 0/1/2/2.5 구조화하여 모델이 따라하기 쉽게 |

### 4.3 테스트 결과 (진행 중)

현재 관찰된 이슈:
- `<reasoning>` 태그 미생성
- `<b>` 태그 본문 누출
- 꼭 알아두세요 미적용
- 줄바꿈 미적용
- 전반적으로 조건들이 무시되는 경향

원인 분석 → 섹션 6 참조

---

## 5. 워크플로우 구조 분석

### 5.1 답변 생성 흐름 (workflow_v4_0330_shared.yml)

```
[LLM 답변 생성] (노드 1761200858426)
   model: Qwen/Qwen3-30B-A3B-Instruct-2507
   temperature: 0
   max_tokens: 2000
   .text 출력
       │
       ├─→ [ANSWER_META_STREAMING]
       │     ||START||{{.text}}||END||
       │     → 클라이언트 스트리밍
       │
       ├─→ [대화이력관리]
       │     ||START||/||END|| 제거
       │     </reasoning> 뒤만 추출
       │     최근 3턴만 유지
       │
       └─→ [Response Builder]
              <reasoning>...</reasoning> 정규식 제거
              JSON 응답 생성 (message, sources, domains...)
```

### 5.2 `<reasoning>` 제거 위치

| 노드 | 방식 | 용도 |
|------|------|------|
| ANSWER_META_STREAMING | 제거 안 함 (그대로 전달) | 스트리밍 |
| 대화이력관리 | `split('</reasoning>')[1]` | 이력에 답변만 저장 |
| Response Builder | `re.search(r'<reasoning>.*?</reasoning>', re.DOTALL)` | JSON에 답변만 포함 |

**ANSWER_META_STREAMING에서 `<reasoning>`이 안 보이면 = LLM이 생성하지 않은 것**

### 5.3 answerType

- `NA` (Normal Answer) / `RA` (RAG Answer)
- 워크플로우 분기에 사용 안 함, Response Builder JSON 메타데이터로만 전달

### 5.4 Temperature 설정 문제

현재: `temperature: 0` (greedy decoding)

Qwen3 공식 문서 경고:
> Thinking 모드에서 greedy decoding 사용 시 **성능 저하와 무한 반복** 발생

원본 Qwen3-30B-A3B-Instruct는 thinking mode 지원 → `temperature: 0`이 문제를 일으킬 수 있음.
권장: **`temperature: 0.6`** (thinking mode) 또는 **`temperature: 0.7`** (non-thinking mode)

---

## 6. Qwen3 3B 모델 한계와 프롬프트 설계 원칙

> 상세: `/mnt/c/workspace/aia/aia-in/docs/Qwen3_30B_A3B_한계사항.md`

### 6.1 핵심 한계

| 항목 | 수치/설명 |
|------|-----------|
| Active Parameters | 3.3B (30.5B 중) |
| Instruction Following | 60.8% (58th percentile) |
| General Knowledge | 57.1/100 (Llama 3.2 3B보다 낮음) |
| 동시 추적 가능한 규칙 | ~3~5개 카테고리 |

### 6.2 3B 모델 행동 패턴

**되는 것:**
- Few-shot 패턴 모방 (가장 강력)
- 단순 규칙 1~3개 동시 준수
- CoT (few-shot에 패턴이 있을 때)

**안 되는 것:**
- 5개+ 규칙 카테고리 동시 추적
- 조건부 분기 로직 (Priority 0~5 같은)
- 태그 위치 구분 (오프닝에만 `<b>`, 본문 금지)
- Self-Verification 체크리스트
- 꼭 알아두세요 (조건 감지 + 톤 전환)

### 6.3 왜 조건이 씹히는가

```
440줄 프롬프트
├── 정확도 규칙 (~57줄)   ← 이것이 핵심
├── 포맷 규칙 (~145줄)   ← 이것이 attention을 뺏음
├── Few-shot (~150줄)    ← 이것만 모델이 따름
└── 기타 (~88줄)
```

포맷 규칙이 정확도 규칙의 2.5배 → 모델 attention이 포맷에 쏠리면서 **정확도도 포맷도 둘 다 나빠짐**

### 6.4 Few-shot이 규칙보다 강한 이유

```
예시: <b> 태그

규칙 텍스트: "오프닝에만 <b> 사용, 본문 금지"
Few-shot 11개: 모두 오프닝에 <b> 있음

→ 모델은 규칙을 "읽지" 않고 예시를 "모방"
→ 11/11 예시가 같은 패턴이면 높은 준수율
→ 예시끼리 형식이 다르면 다수결로 결정
```

### 6.5 `<think>` vs `<reasoning>` 충돌 가능성

원본 Instruct 모델은 thinking mode 지원:
1. 모델이 `<think>...</think>`를 자동 생성할 수 있음
2. Dify가 `<think>`를 `.text`에서 자동 분리할 수 있음
3. 프롬프트의 `<reasoning>` 지시와 충돌 → 둘 다 생성 안 할 수 있음

확인 필요: Dify LLM 노드에서 `.text` 외에 별도 `reasoning` 필드가 있는지

---

## 7. 미해결 이슈

### 7.1 긴급 (v0.1 테스트 관련)

| # | 이슈 | 원인 추정 | 대응 방안 |
|---|------|-----------|-----------|
| 1 | `<reasoning>` 미생성 | `<think>` 충돌 또는 "plain text" 잔존 | few-shot 통일 확인, temperature 조정 |
| 2 | `<b>` 본문 누출 | 3B 모델의 태그 위치 구분 불가 | few-shot에서만 학습, 규칙 간소화 |
| 3 | 꼭 알아두세요 미적용 | 조건 감지 + 톤 전환이 3B에 과도 | few-shot 1개로만 유도하거나 포기 |
| 4 | 줄바꿈 미적용 | 프롬프트 과부하 | 프롬프트 경량화 |
| 5 | temperature: 0 | 공식 권장 위반 (thinking mode + greedy) | 0.6으로 변경 테스트 |

### 7.2 구조적 판단 필요

| # | 이슈 | 선택지 |
|---|------|--------|
| 6 | 프롬프트 과부하 (440줄) | A) 경량화 (~200줄) + 코드 후처리 / B) 현행 유지 + 규칙 축소 |
| 7 | 1노드 vs 2노드 | 1노드: 속도 빠름, 규칙 경쟁 / 2노드: 속도 느림, 역할 분리 |
| 8 | `<reasoning>` vs `<think>` | 프롬프트 `<reasoning>` 유지 vs 네이티브 `<think>` 활용 |

### 7.3 향후 테스트 계획

1. v0.1 + `temperature: 0.6`으로 재테스트
2. `<reasoning>` 생성 여부 확인 (Dify LLM 노드 raw output)
3. 규칙 준수율 측정 (20~30건 샘플)
4. 결과에 따라 프롬프트 경량화 또는 코드 후처리 재검토

---

## 8. 파일 인벤토리

### 프롬프트 파일

| 파일 | 경로 | 상태 |
|------|------|------|
| 추출.txt (기존 답변생성) | `prompt/uxw/답변생성_프롬프트_추출.txt` | 기존 운영 |
| 현재사용버전 | `prompt/uxw/답변생성_UXW통합_현재사용버전_no_reasoning.txt` | 기존 운영 |
| sulhwa/비교 | `prompt/uxw/답변생성_UXW통합_sulhwa.txt` / `비교.txt` | 참조용 |
| WIP | `prompt/uxw/답변생성_프롬프트_내가 작성 중.txt` | 작업 중 |
| **v0.1 (통합)** | **`prompt/uxw/답변생성_프롬프트_v0.1.txt`** | **테스트 중** |
| v0.5 (코드 연동용) | `prompt/답변생성_UXW통합_현재사용버전_no_reasoning_v0.5.txt` | 보류 |

### 코드 파일

| 파일 | 경로 | 상태 |
|------|------|------|
| post_processor_v0.2 | `prompt/post_processor_v0.2.py` | 기존 |
| **post_processor_v0.3** | **`prompt/post_processor_v0.3.py`** | 보류 (58 tests pass) |
| test_v0.3 | `prompt/test_v0.3.py` | 테스트 통과 |

### 문서

| 파일 | 경로 |
|------|------|
| Qwen3 한계사항 | `docs/Qwen3_30B_A3B_한계사항.md` |
| UXW 인수인계 | `docs/UXW_인수인계_정리.md` |
| **본 문서** | **`../uxw/README.md`** |

### 워크플로우

| 파일 | 경로 |
|------|------|
| 현재 워크플로우 | `workflow/workflow_v4_0330_shared.yml` |
