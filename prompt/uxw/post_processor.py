"""
Dify 코드 노드용 텍스트 후처리기.
LLM 답변에서 기계적 규칙(톤 교체, 용어 치환, 표기법)을 100% 적용한다.

Dify 코드 노드 설정:
  - 입력 변수: answer_text (string) ← 답변 생성 노드의 .text 출력
  - 출력 변수: result (string)
"""

import re


# ─────────────────────────────────────────────
# 0. <reasoning> 태그 분리
# ─────────────────────────────────────────────
def _split_reasoning(text: str):
    """<reasoning>...</reasoning> 부분과 답변 부분을 분리한다."""
    pattern = re.compile(r"(<reasoning>.*?</reasoning>)", re.DOTALL)
    match = pattern.search(text)
    if match:
        reasoning = match.group(1)
        answer = text[:match.start()] + text[match.end():]
        return reasoning, answer, match.start()
    return None, text, -1


# ─────────────────────────────────────────────
# 1. Input Cleaning
# ─────────────────────────────────────────────
def _clean_input(text: str) -> str:
    # \n 리터럴(백슬래시+n 문자열) 제거 → 실제 줄바꿈으로 변환
    text = text.replace("\\n", "\n")

    # 시간 초단위 제거: 14:00:00 → 14:00, 14:00:01 → 14:00
    text = re.sub(r"(\d{1,2}:\d{2}):\d{2}", r"\1", text)

    return text


# ─────────────────────────────────────────────
# 2. 용어 치환 (8개 규칙)
# ─────────────────────────────────────────────
_TERM_RULES: list[tuple[re.Pattern, str]] = [
    # 1. 해지 → 해약 (단, "해지환급금"은 보험 용어이므로 유지)
    (re.compile(r"해지환급금"), "<<TERM_HJH>>"),  # 보호
    # 조사 적응: 해지를→해약을, 해지가→해약이 등
    (re.compile(r"해지를"), "해약을"),
    (re.compile(r"해지가"), "해약이"),
    (re.compile(r"해지는"), "해약은"),
    (re.compile(r"해지"), "해약"),
    (re.compile(r"<<TERM_HJH>>"), "해지환급금"),  # 복원

    # 2. 명의변경 → 계약관계자(명의) 변경
    (re.compile(r"명의\s*변경"), "계약관계자(명의) 변경"),

    # 3. 콜센터/고객센터 계열 → AIA생명 고객센터
    (re.compile(r"당\s*센터"), "AIA생명 고객센터"),
    (re.compile(r"고객\s*서비스\s*센터"), "AIA생명 고객센터"),
    (re.compile(r"콜\s*센터"), "AIA생명 고객센터"),
    # "AIA생명 고객센터"가 아닌 단독 "고객센터"만 치환
    (re.compile(r"(?<!AIA생명 )고객센터"), "AIA생명 고객센터"),

    # 4. 당사 전산/시스템 → AIA생명 시스템
    (re.compile(r"당사\s*전산"), "AIA생명 시스템"),
    (re.compile(r"당사\s*시스템"), "AIA생명 시스템"),
    (re.compile(r"(?<!AIA생명 )전산(?!화)"), "AIA생명 시스템"),

    # 5. 휴대폰 소액 결제 → 휴대폰 결제
    (re.compile(r"휴대폰\s*소액\s*결제"), "휴대폰 결제"),

    # 6. 제1회 보험료 → 첫 회 보험료
    (re.compile(r"제\s*1\s*회\s*보험료"), "첫 회 보험료"),

    # 7. "돈" 금전적 맥락
    (re.compile(r"내는\s*돈"), "납입 금액"),
    (re.compile(r"드는\s*돈"), "비용"),
    (re.compile(r"받는\s*돈"), "수령 금액"),

    # 8. 제출이 가능해요 / 제출 가능해요 → 제출해 주세요
    (re.compile(r"제출이?\s*가능해요"), "제출해 주세요"),
]


def _replace_terms(text: str) -> str:
    for pattern, replacement in _TERM_RULES:
        text = pattern.sub(replacement, text)
    return text


# ─────────────────────────────────────────────
# 3. 톤 교체 — 습니다체 → 해요체
# ─────────────────────────────────────────────

# 한글 유니코드 범위
_HANGUL_START = 0xAC00
_HANGUL_END = 0xD7A3
_JONGSEONG_COUNT = 28  # 종성 없음(0) 포함 28개


def _has_batchim(char: str) -> bool:
    """한글 글자의 받침(종성) 유무를 판별한다."""
    if not char:
        return False
    code = ord(char)
    if _HANGUL_START <= code <= _HANGUL_END:
        return (code - _HANGUL_START) % _JONGSEONG_COUNT != 0
    return False


# 보호할 패턴: 이들은 습니다체를 유지해야 한다
_PROTECT_PATTERNS = [
    (re.compile(r"할\s*수\s*없습니다"), "<<PROTECT_CANNOT>>"),
    (re.compile(r"하십시오"), "<<PROTECT_HASIPSIO>>"),
    (re.compile(r"주십시오"), "<<PROTECT_JUSIPSIO>>"),
    (re.compile(r"바랍니다"), "<<PROTECT_BARAMNIDA>>"),  # "참고해 주시기 바랍니다" 등
]

_RESTORE_PATTERNS = [
    ("<<PROTECT_CANNOT>>", "할 수 없습니다"),
    ("<<PROTECT_HASIPSIO>>", "하십시오"),
    ("<<PROTECT_JUSIPSIO>>", "주십시오"),
    ("<<PROTECT_BARAMNIDA>>", "바랍니다"),
]


def _protect_patterns(text: str) -> str:
    for pattern, marker in _PROTECT_PATTERNS:
        text = pattern.sub(marker, text)
    return text


def _restore_patterns(text: str) -> str:
    for marker, original in _RESTORE_PATTERNS:
        text = text.replace(marker, original)
    return text


# 톤 교체 규칙 (순서 중요 — 구체적인 것부터)
def _convert_tone(text: str) -> str:
    text = _protect_patterns(text)

    # --- 금지 표현 교체 ---
    # 불가능/불가 패턴을 먼저 처리 (가능 패턴보다 먼저 — "불가능" 안의 "가능"이 잡히지 않도록)
    text = re.sub(r"불가능합니다", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"불가능해요", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"불가합니다", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"안\s*됩니다", "<<PROTECT_CANNOT>>", text)

    # 가능합니다 / 가능해요 → 할 수 있어요
    text = re.sub(r"가능합니다", "할 수 있어요", text)
    text = re.sub(r"가능해요", "할 수 있어요", text)

    # --- 습니다체 → 해요체 변환 ---
    # 드립니다 → 드려요
    text = re.sub(r"드립니다", "드려요", text)

    # 필요합니다 → 필요해요
    text = re.sub(r"필요합니다", "필요해요", text)

    # 있습니다 → 있어요
    text = re.sub(r"있습니다", "있어요", text)

    # 없습니다 → 없어요
    text = re.sub(r"없습니다", "없어요", text)

    # 됩니다 → 돼요
    text = re.sub(r"됩니다", "돼요", text)

    # 합니다 → 해요
    text = re.sub(r"합니다", "해요", text)

    # 입니다 → 이에요/예요 (받침 유무에 따라)
    def _replace_imnida(m):
        start = m.start()
        # 입니다 앞 글자 확인
        if start > 0:
            prev_char = text_working[start - 1]
            if _has_batchim(prev_char):
                return "이에요"
            else:
                return "예요"
        return "이에요"  # 문장 시작이면 기본값

    # 입니다 변환은 위치 기반이므로 반복 처리
    text_working = text
    result_parts = []
    last_end = 0
    for m in re.finditer(r"입니다", text_working):
        result_parts.append(text_working[last_end:m.start()])
        start = m.start()
        if start > 0:
            prev_char = text_working[start - 1]
            if _has_batchim(prev_char):
                result_parts.append("이에요")
            else:
                result_parts.append("예요")
        else:
            result_parts.append("이에요")
        last_end = m.end()
    result_parts.append(text_working[last_end:])
    text = "".join(result_parts)

    # 나머지 ~ㅂ니다 패턴 처리 (위에서 안 잡힌 것들)
    # ~습니다 → ~어요 (일반적 변환)
    # 이 패턴은 매우 다양하므로, 남아있는 "습니다"를 찾아서 처리
    text = re.sub(r"습니다", "어요", text)

    text = _restore_patterns(text)
    return text


# ─────────────────────────────────────────────
# 4. 표기법 교정
# ─────────────────────────────────────────────
_ORTHO_RULES: list[tuple[re.Pattern, str]] = [
    # 되어요 → 돼요
    (re.compile(r"되어요"), "돼요"),
    # 되어 → 돼 (어미 축약)
    (re.compile(r"되어(?=\s|$|[,.])"), "돼"),
    # 수입율 → 수입률
    (re.compile(r"수입율"), "수입률"),
    # 비율 관련 일반 교정: ~율 → ~률 (받침 뒤)
    # "율"은 모음이나 ㄴ받침 뒤에서는 "율", 그 외 받침 뒤에서는 "률"
    # 여기서는 명시적 케이스만 처리
    (re.compile(r"이율"), "이율"),  # 이율은 맞는 표현 (유지)
]


def _fix_orthography(text: str) -> str:
    for pattern, replacement in _ORTHO_RULES:
        text = pattern.sub(replacement, text)
    return text


# ─────────────────────────────────────────────
# 메인 처리 함수
# ─────────────────────────────────────────────
def process(answer_text: str) -> str:
    """답변 텍스트를 후처리하여 반환한다."""
    if not answer_text:
        return ""

    # <reasoning> 태그 분리
    reasoning, answer, insert_pos = _split_reasoning(answer_text)

    # 처리 파이프라인 (답변 부분만)
    answer = _clean_input(answer)
    answer = _replace_terms(answer)
    answer = _convert_tone(answer)
    answer = _fix_orthography(answer)

    # reasoning이 있었으면 재결합
    if reasoning is not None:
        return reasoning + answer
    return answer


# ─────────────────────────────────────────────
# Dify 코드 노드 엔트리포인트
# ─────────────────────────────────────────────
def main(answer_text: str) -> dict:
    """
    Dify 코드 노드에서 호출되는 함수.
    입력: answer_text (string)
    출력: {"result": string}
    """
    return {"result": process(answer_text)}
