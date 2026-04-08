import re

def main(stt_text: str) -> dict:
    """
    STT 텍스트를 구조화하여 LLM 입력용으로 변환.
    - 고객 첫 3문장 (최초 요청)
    - 상담사 마지막 5문장 (최종 행위)
    - 처리완료 키워드 감지
    - 원본 STT는 그대로 유지
    """
    if not stt_text:
        return {"structured_stt": "", "stt_original": ""}

    # 화자별 발화 분리
    lines = stt_text.replace('_x000D_\n', '\n').replace('_x000D_', '\n').split('\n')

    customer_lines = []
    agent_lines = []

    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith('고객:') or line.startswith('고객 :'):
            text = re.sub(r'^고객\s*:\s*', '', line).strip()
            if text and len(text) > 3:  # 추임새 제외
                customer_lines.append(text)
        elif line.startswith('상담사:') or line.startswith('상담사 :'):
            text = re.sub(r'^상담사\s*:\s*', '', line).strip()
            if text and len(text) > 3:
                agent_lines.append(text)

    # 추임새/인사말 필터 (너무 짧거나 의미없는 발화)
    noise = {'네', '네네', '예', '아', '음', '네에', '아니요', '네네네', '예예', '아아', '네 네', '예 예'}
    customer_lines = [l for l in customer_lines if l not in noise]
    agent_lines = [l for l in agent_lines if l not in noise]

    # 고객 첫 3문장 (인사 제외)
    customer_first = []
    for l in customer_lines:
        if any(kw in l for kw in ['안녕', '수고', '반갑', '여보세요']):
            continue
        customer_first.append(l)
        if len(customer_first) >= 3:
            break

    # 상담사 마지막 5문장 (인사/마무리 제외)
    agent_last = []
    for l in reversed(agent_lines):
        if any(kw in l for kw in ['감사합니다', '건강하세요', '좋은 하루', '안녕히']):
            continue
        agent_last.append(l)
        if len(agent_last) >= 5:
            break
    agent_last.reverse()

    # 처리완료 키워드 감지
    completion_keywords = [
        '처리 완료', '접수 완료', '변경 완료', '등록 완료', '발급 완료', '발행 완료',
        '입금 확인', '승인 완료', '해지접수', '해지 접수', '즉시출금완료', '즉출완료',
        '접수후 취소', '2시간이내 지급', '2시간 이내 지급',
        '자동이체 정지함', '자동이체 해지함', '해지녹취', '철회녹취',
        '카드번호 유효기간 확인', '주소변경 처리', '주소변경완료'
    ]
    transfer_keywords = [
        '콜백 생성', '콜백 남김', '메모전달', '부서에서 연락', '이관하겠',
        '전달하겠', '전달해드림', '요청해드림', '연락드릴 예정'
    ]

    stt_lower = stt_text
    has_completion = any(kw in stt_lower for kw in completion_keywords)
    has_transfer = any(kw in stt_lower for kw in transfer_keywords)

    # 구조화된 출력 생성
    parts = []

    if customer_first:
        parts.append("[고객 최초 요청]")
        for l in customer_first:
            parts.append(f"- {l}")

    if agent_last:
        parts.append("\n[상담사 최종 행위]")
        for l in agent_last:
            parts.append(f"- {l}")

    signals = []
    if has_completion:
        signals.append("처리완료 표현 감지")
    if has_transfer:
        signals.append("호전환/메모전달 표현 감지")
    if not signals:
        signals.append("특이 신호 없음")
    parts.append(f"\n[신호]: {', '.join(signals)}")

    structured = '\n'.join(parts)

    return {
        "structured_stt": structured,
        "stt_original": stt_text
    }
