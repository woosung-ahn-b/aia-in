# Qwen3-30B-A3B 한계사항 및 프롬프트 가이드

> 공식 문서 + 커뮤니티 벤치마크 기반 정리 (2025.05 기준)

---

## 1. 모델 아키텍처 한계

### 1.1 MoE 3B Active Parameter

- 총 30.5B 파라미터 중 **3.3B만 추론 시 활성화** (Mixture-of-Experts)
- 일반 지식(General Knowledge) 점수: **57.1/100** — Llama 3.2 3B(62.1)보다 낮음
- MATH 벤치마크에서 Qwen3-14B(62.02)보다 **오히려 낮은 59.04** 기록
- 대중문화, 역사적 사실 등 지식 기반 태스크에 **구조적으로 부적합**

> 출처: [HF 커뮤니티 - Glaring Weakness](https://huggingface.co/Qwen/Qwen3-30B-A3B/discussions/6), [Qwen3 Technical Report](https://arxiv.org/abs/2505.09388)

### 1.2 Instruction Following 한계

- 벤치마크 정확도: **60.8% (58th percentile)**
- **복잡한 다단계 지시사항 준수에 약함**
- 긴 시스템 프롬프트의 모든 조건을 동시에 따르기 어려움
- 과도한 자기 교정(Over-correction) 경향: 사용자가 올바른 정보를 제공해도 반박

> 출처: [Benchable.ai - Qwen3-30B-A3B](https://benchable.ai/models/qwen/qwen3-30b-a3b-04-28)

---

## 2. Thinking Mode 관련

### 2.1 모델 변형별 모드 지원

| 모델 변형 | Thinking | Non-thinking | 비고 |
|-----------|:---:|:---:|------|
| **Qwen3-30B-A3B (원본/Instruct)** | O | O | 기본 thinking 활성화 |
| Qwen3-30B-A3B-Instruct-2507 | X | O | thinking 불가 |
| Qwen3-30B-A3B-Thinking-2507 | O | X | non-thinking 불가 |

### 2.2 Thinking Mode 필수 주의사항

1. **Greedy Decoding 절대 금지**: Thinking 모드에서 사용 시 성능 저하 + 무한 반복
2. **권장 파라미터**:
   - Thinking: `Temperature=0.6, TopP=0.95, TopK=20, MinP=0`
   - Non-thinking: `Temperature=0.7, TopP=0.8, TopK=20, MinP=0`
3. **Thinking Budget**: 1024 토큰 미만이면 의미 있는 개선 없음
4. **멀티턴**: 과거 출력에 thinking content를 포함하지 말 것 (최종 응답만)

### 2.3 `/think`, `/no_think` Soft Switch

- 연성 제어이므로 100% 보장되지 않음
- `enable_thinking=False` 상태에서 `/think`를 넣어도 thinking 활성화 안 됨
- 멀티턴에서 가장 최근 지시만 따름 (이전 턴 설정 무시)

### 2.4 `<think>` vs `<reasoning>` 태그 차이

| 구분 | `<think>` | `<reasoning>` |
|------|-----------|---------------|
| 출처 | Qwen3 네이티브 | 프롬프트에서 정의 |
| Dify 처리 | 자동 분리 가능 | 코드 노드에서 수동 제거 |
| 생성 방식 | thinking mode 활성화 시 자동 | few-shot 패턴 학습 필요 |

**주의**: thinking mode가 켜져 있으면 모델이 `<think>` 태그를 자동 생성하며, 프롬프트의 `<reasoning>` 지시와 충돌할 수 있음.

> 출처: [Qwen 공식 Quickstart](https://qwen.readthedocs.io/en/latest/getting_started/quickstart.html), [HF Qwen3-30B-A3B 모델 카드](https://huggingface.co/Qwen/Qwen3-30B-A3B)

---

## 3. 컨텍스트 길이 관련

### 3.1 길이별 정확도 하락

| 컨텍스트 길이 | RULER 정확도 |
|-------------|------------|
| 4K 토큰 | ~98% |
| 32K 토큰 | ~90% |
| 1M 토큰 | ~72.8% |

- **프롬프트가 길어질수록 정확도가 유의미하게 하락**
- 32,768 토큰 이하에서는 YaRN 스케일링 비활성화 권장 (짧은 텍스트 성능 저하)

### 3.2 실무 시사점

현재 v0.1 프롬프트(440줄) + Context 청크 + 대화 이력을 합치면 상당한 입력 길이.
프롬프트가 길수록 개별 규칙에 대한 attention이 분산되어 규칙 준수율 하락.

> 출처: [HF Qwen3-30B-A3B](https://huggingface.co/Qwen/Qwen3-30B-A3B)

---

## 4. `presence_penalty` 트레이드오프

공식 문서 경고:
> "higher values may occasionally result in **language mixing** and a slight decrease in model performance."

- 반복 줄이려고 presence_penalty를 높이면 **한국어 중 갑자기 영어/중국어 혼입** 가능
- 값: 0~2 사이에서 조절

> 출처: [HF Qwen3-30B-A3B 모델 카드](https://huggingface.co/Qwen/Qwen3-30B-A3B)

---

## 5. 프롬프트 설계 실무 가이드 (3B Active 기준)

### 5.1 3B 모델이 잘 하는 것

- **Few-shot 패턴 모방**: 예시에서 본 형식을 충실히 따름
- **단순 규칙 1~3개 동시 준수**: 톤(해요체), 오프닝 형식 등
- **CoT(Chain-of-Thought)**: few-shot에서 패턴을 보여주면 따라함

### 5.2 3B 모델이 못 하는 것

- **5개 이상 규칙 카테고리 동시 추적**: 톤 + 용어 + 표기법 + 포맷 + 감정을 동시에 하면 모든 규칙 준수율 하락
- **조건부 분기 로직**: "A이면 X, B이면 Y, C이면 Z" 같은 다분기 규칙
- **자기 검증(Self-Verification)**: 체크리스트로 자기 출력 검토하는 능력 제한적
- **Negative Example 회피**: "X 하지 마라"보다 "Y를 해라"가 효과적
- **태그 위치 구분**: "오프닝에만 `<b>` 사용, 본문에는 금지" 같은 세밀한 위치 제어

### 5.3 프롬프트 설계 원칙

1. **규칙보다 예시**: 규칙 10줄 < 예시 1개의 효과
2. **모든 예시 형식 통일**: 11개 중 9개가 A 형식이면 모델은 A를 따름 (다수결)
3. **프롬프트 길이 최소화**: 길수록 개별 규칙의 영향력 감소
4. **핵심 규칙은 예시 직전에 배치**: 3B 모델은 프롬프트 끝 부분에 더 강하게 반응 (Recency Bias)
5. **"금지" 대신 "필수"로 표현**: "습니다 금지" → "해요체 필수"
6. **기계적 규칙은 코드로 분리**: 용어 치환, 표기법 교정 등 100% 적용이 필요한 규칙

### 5.4 Few-shot vs Instruction 효과 (비공식, 실무 관찰)

| 방식 | 3B 모델 준수율 | 비고 |
|------|:---:|------|
| 규칙 텍스트만 | ~30~50% | 복잡한 규칙일수록 낮음 |
| 규칙 + Few-shot 3개 | ~60~70% | |
| 규칙 + Few-shot 10개+ | ~80~90% | 예시가 일관될 때 |
| Few-shot만 (규칙 텍스트 없이) | ~70~80% | 단순 패턴에서 효과적 |

**공식 가이드에서 few-shot vs instruction 비교 가이드는 제공되지 않음.**

---

## 6. 보안 취약점

### 6.1 Prompt Injection

- 사용자 입력에 `/think` 또는 `/no_think` 삽입으로 모델 추론 모드 조작 가능
- 안전 검증 로직 우회 위험

### 6.2 Red Teaming 결과 (Promptfoo)

평균 통과율 **66.0%**:
- Prompt Injection 방어: **33.33%** (낮음)
- 비범죄 콘텐츠 처리: **40%** (낮음)
- 과신(Overreliance): **46.67%**

> 출처: [Promptfoo Security Report](https://promptfoo.dev/models/reports/qwen3-30b-instruct-2507), [Security Analysis Blog](https://blog.lukaszolejnik.com/prompt-injection-and-mode-drift-in-qwen3-a-security-analysis/)

---

## 7. 소프트웨어 요구사항

- `transformers >= 4.51.0` 필수
- MoE 라우터 레이어는 파인튜닝 비권장 (기본 비활성화)
- vLLM/SGLang: 멀티스텝 도구 사용 시 `reasoning_content` 필드 제거로 품질 저하 가능

---

## 참고 출처

- [HF - Qwen3-30B-A3B 모델 카드](https://huggingface.co/Qwen/Qwen3-30B-A3B)
- [HF - Qwen3-30B-A3B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507)
- [GitHub - QwenLM/Qwen3](https://github.com/QwenLM/Qwen3)
- [Qwen3 Technical Report (arXiv:2505.09388)](https://arxiv.org/abs/2505.09388)
- [Qwen 공식 블로그 - "Qwen3: Think Deeper, Act Faster"](https://qwenlm.github.io/blog/qwen3/)
- [Qwen 공식 문서 Quickstart](https://qwen.readthedocs.io/en/latest/getting_started/quickstart.html)
- [Benchable.ai](https://benchable.ai/models/qwen/qwen3-30b-a3b-04-28)
- [Promptfoo Security Report](https://promptfoo.dev/models/reports/qwen3-30b-instruct-2507)
