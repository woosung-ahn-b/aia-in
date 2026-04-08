"""
Dify 코드 노드용 텍스트 후처리기 v0.3.
LLM 답변에서 기계적 규칙(톤 교체, 용어 치환, 표기법, 표기 정규화)을 100% 적용한다.

v0.3 변경사항:
  - 날짜 형식 정규화: YYYY년 MM월 DD일 → YYYY.MM.DD (zero-padded)
  - 영업일 표기: N영업일 → N일(영업일 기준)
  - 리스트 마커: (a)(b)(A)(B) → 하이픈(-)
  - 마크다운 볼드(**) 제거
  - ※ 기호 제거
  - "~이/가/은/는 가능합니다/해요" 문법 교정 (변경이 할 수 있어요 → 변경할 수 있어요)

v0.2 변경사항:
  - "습니다" → "아요/어요" 모음조화 적용 (않습니다→않아요, 맞습니다→맞아요 등)
  - 양성모음(ㅏ/ㅗ/ㅘ) 뒤 → 아요, 그 외 → 어요
  - 과거형 종성(ㅆ)은 예외로 어요 유지 (갔습니다→갔어요)
  - 마무리멘트 자동 관리: 공감멘트 유무로 화남/슬픔 vs 평온 판별 → 마무리 추가/제거

v0.1 변경사항:
  - 시간 범위 물결표→하이픈 변환 추가
  - "되어" 축약 범위 확대 (되어서→돼서, 되어야→돼야 등)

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

    # 시간 범위 물결표 → 하이픈: 08:00~23:30 → 08:00-23:30
    text = re.sub(r"(\d{1,2}:\d{2})~(\d{1,2}:\d{2})", r"\1-\2", text)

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
_JUNGSEONG_COUNT = 21  # 중성 개수

# 모음조화: 양성모음 뒤 → 아요, 그 외 → 어요
_BRIGHT_VOWELS = {0, 8, 9}  # ㅏ(0), ㅗ(8), ㅘ(9)
_JONGSEONG_SSANG_SIOT = 20  # ㅆ — 과거형 종성 (갔/했/왔 등)


def _has_batchim(char: str) -> bool:
    """한글 글자의 받침(종성) 유무를 판별한다."""
    if not char:
        return False
    code = ord(char)
    if _HANGUL_START <= code <= _HANGUL_END:
        return (code - _HANGUL_START) % _JONGSEONG_COUNT != 0
    return False


def _get_vowel_idx(char: str) -> int:
    """한글 글자의 중성(모음) 인덱스를 반환한다. 한글이 아니면 -1."""
    code = ord(char)
    if _HANGUL_START <= code <= _HANGUL_END:
        return ((code - _HANGUL_START) // _JONGSEONG_COUNT) % _JUNGSEONG_COUNT
    return -1


def _get_jongseong_idx(char: str) -> int:
    """한글 글자의 종성 인덱스를 반환한다. 한글이 아니면 -1."""
    code = ord(char)
    if _HANGUL_START <= code <= _HANGUL_END:
        return (code - _HANGUL_START) % _JONGSEONG_COUNT
    return -1


# 보호할 패턴: 이들은 습니다체를 유지해야 한다
_PROTECT_PATTERNS = [
    # "~을 수 없습니다" 전체를 보호 (할 수/받을 수/지급받을 수 등)
    (re.compile(r"수\s*없습니다"), "<<PROTECT_SU_CANNOT>>"),
    (re.compile(r"하십시오"), "<<PROTECT_HASIPSIO>>"),
    (re.compile(r"주십시오"), "<<PROTECT_JUSIPSIO>>"),
    (re.compile(r"바랍니다"), "<<PROTECT_BARAMNIDA>>"),
]

_RESTORE_PATTERNS = [
    ("<<PROTECT_CANNOT>>", "할 수 없습니다"),     # 불가능/불가 → 할 수 없습니다 변환용
    ("<<PROTECT_SU_CANNOT>>", "수 없습니다"),      # 원래 "수 없습니다" 보호용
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


def _convert_tone(text: str) -> str:
    text = _protect_patterns(text)

    # --- 금지 표현 교체 ---
    # 불가능/불가 패턴을 먼저 처리 (가능 패턴보다 먼저 — "불가능" 안의 "가능"이 잡히지 않도록)
    text = re.sub(r"불가능합니다", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"불가능해요", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"불가합니다", "<<PROTECT_CANNOT>>", text)
    text = re.sub(r"안\s*됩니다", "<<PROTECT_CANNOT>>", text)

    # --- "~이/가/은/는 가능" 문법 교정 (v0.3) ---
    # "변경이 가능합니다" → "변경할 수 있어요" (NOT "변경이 할 수 있어요")
    # 반드시 일반 "가능합니다" 변환보다 먼저 실행
    text = re.sub(r"(\S+)(이|가)\s*가능합니다", r"\1할 수 있어요", text)
    text = re.sub(r"(\S+)(이|가)\s*가능해요", r"\1할 수 있어요", text)
    text = re.sub(r"(\S+)(은|는)\s*가능합니다", r"\1할 수 있어요", text)
    text = re.sub(r"(\S+)(은|는)\s*가능해요", r"\1할 수 있어요", text)

    # 가능합니다 / 가능해요 → 할 수 있어요 (위에서 안 잡힌 나머지)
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

    # 나머지 ~습니다 → ~아요/어요 (모음조화 적용)
    # 양성모음(ㅏ/ㅗ/ㅘ) 뒤 → 아요, 그 외 → 어요
    # 단, 과거형 종성(ㅆ)은 어요 유지 (갔습니다→갔어요)
    text_working2 = text
    result_parts2 = []
    last_end2 = 0
    for m in re.finditer(r"습니다", text_working2):
        result_parts2.append(text_working2[last_end2:m.start()])
        start = m.start()
        if start > 0:
            prev_char = text_working2[start - 1]
            vowel_idx = _get_vowel_idx(prev_char)
            jong_idx = _get_jongseong_idx(prev_char)
            if vowel_idx in _BRIGHT_VOWELS and jong_idx != _JONGSEONG_SSANG_SIOT:
                result_parts2.append("아요")
            else:
                result_parts2.append("어요")
        else:
            result_parts2.append("어요")
        last_end2 = m.end()
    result_parts2.append(text_working2[last_end2:])
    text = "".join(result_parts2)

    text = _restore_patterns(text)
    return text


# ─────────────────────────────────────────────
# 4. 표기법 교정
# ─────────────────────────────────────────────
_ORTHO_RULES: list[tuple[re.Pattern, str]] = [
    # 되어요 → 돼요
    (re.compile(r"되어요"), "돼요"),
    # 되어서 → 돼서
    (re.compile(r"되어서"), "돼서"),
    # 되어야 → 돼야
    (re.compile(r"되어야"), "돼야"),
    # 되어 → 돼 (문장 끝, 쉼표, 마침표, 공백 앞)
    (re.compile(r"되어(?=\s|$|[,.])"), "돼"),
    # 수입율 → 수입률
    (re.compile(r"수입율"), "수입률"),
    # 이율은 맞는 표현 (유지 — no-op)
    (re.compile(r"이율"), "이율"),
]


def _fix_orthography(text: str) -> str:
    for pattern, replacement in _ORTHO_RULES:
        text = pattern.sub(replacement, text)
    return text


# ─────────────────────────────────────────────
# 5. 표기 정규화 & 서식 교정 (v0.3 신규)
# ─────────────────────────────────────────────
def _fix_notation(text: str) -> str:
    """날짜 형식, 영업일, (a)(b), **, ※ 등 기계적 표기 규칙을 적용한다."""

    # 1. YYYY년 MM월 DD일 → YYYY.MM.DD (zero-padded)
    def _date_replacer(m):
        y = m.group(1)
        month = int(m.group(2))
        day = int(m.group(3))
        return f"{y}.{month:02d}.{day:02d}"

    text = re.sub(
        r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일",
        _date_replacer,
        text,
    )

    # 2. N영업일 → N일(영업일 기준)
    # "3영업일" → "3일(영업일 기준)", "10영업일" → "10일(영업일 기준)"
    # 이미 "N일(영업일 기준)" 형태이면 매치하지 않음 (숫자 바로 뒤 "영업일"만 매치)
    text = re.sub(r"(\d+)\s*영업일", r"\1일(영업일 기준)", text)

    # 3. (a), (b), (A), (B) 등 줄 시작 리스트 마커 → 하이픈
    text = re.sub(r"(?m)^(\s*)\([a-zA-Z]\)\s*", r"\1- ", text)

    # 4. ** 마크다운 볼드 제거: **텍스트** → 텍스트
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)

    # 5. ※ 기호 제거 (내용은 유지)
    text = re.sub(r"※\s?", "", text)

    return text


# ─────────────────────────────────────────────
# 6. 마무리멘트 자동 관리
# ─────────────────────────────────────────────
_CLOSING = "더 궁금한 점이 있으시면 언제든지 말씀해 주세요."


def _handle_closing(text: str) -> str:
    """공감멘트 유무로 [화남/슬픔] vs [평온]을 판별하여 마무리멘트를 추가/제거한다.

    판별 로직: 첫 번째 <b> 태그 앞에 텍스트가 있으면 → 공감멘트 있음 → [화남/슬픔]
    """
    first_b = text.find("<b>")
    if first_b < 0:
        return text  # <b> 태그 없으면 처리 불가

    before_b = text[:first_b].strip()
    has_empathy = len(before_b) > 0
    has_closing = _CLOSING in text

    if has_empathy and not has_closing:
        # [화남/슬픔]인데 마무리 없음 → 추가
        text = text.rstrip() + "\n" + _CLOSING
    elif not has_empathy and has_closing:
        # [평온]인데 마무리 있음 → 제거
        text = text.replace("\n" + _CLOSING, "").replace(_CLOSING, "")
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = text.rstrip()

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
    answer = _fix_notation(answer)
    answer = _handle_closing(answer)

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
