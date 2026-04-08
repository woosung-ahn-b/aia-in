#!/bin/bash
# ============================================================
# AIA SAM 분류 테스트 실행 스크립트
# ============================================================
#
# 사용법:
#   bash run_test.sh --mode separate --api-key app-xxx --pre test1
#   bash run_test.sh --mode separate --api-key app-xxx --pre test1 --test
#   bash run_test.sh --all --api-key app-xxx --pre compare
#   bash run_test.sh --mode hierarchy --api-key app-xxx --limit 50 --workers 8 --pre quick
#   nohup bash run_test.sh --all --api-key app-xxx --pre full > /dev/null 2>&1 &
#
# 결과 구조:
#   results/{모드}/{pre}_{날짜}_{시간}/        (본 테스트)
#   results/{모드}/{pre}_{날짜}_{시간}_t/      (--test 옵션)
#     ├── test.log         실행 로그
#     ├── metadata.json    실행 메타 정보
#     ├── result.json      건별 분류 결과
#     ├── accuracy.txt     정확도 리포트 (텍스트)
#     └── report.html      정확도 리포트 (HTML, 상세 오답 분석)

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ============================================================
# 기본값
# ============================================================
MODE=""
DATA="test_samples_10.json"
LIMIT=0
WORKERS=4
CASES=""
PRE=""
API_KEY=""
API_URL=""
RUN_ALL=false
IS_TEST=false

# ============================================================
# 사용법
# ============================================================
usage() {
    echo "Usage: bash run_test.sh --api-key APP_KEY [OPTIONS]"
    echo ""
    echo "AIA SAM 분류 테스트 프레임워크 (Dify 워크플로우)"
    echo ""
    echo "필수:"
    echo "  --api-key KEY      Dify 워크플로우 API 키 (app-xxx)"
    echo ""
    echo "Options:"
    echo "  --mode MODE        분류 모드: separate(독립), hierarchy(연계), integrated(통합),"
    echo "                     hierarchy_2step(하이어라키2단계), hierarchy_3step(하이어라키3단계),"
    echo "                     hierarchy_mini(미니-요약텍스트 3단계)"
    echo "  --all              3가지 모드 전부 실행"
    echo "  --data FILE        테스트 데이터 (data/ 기준, 기본: test_samples_10.json)"
    echo "  --limit N          샘플 수 제한 (0=전체)"
    echo "  --workers N        병렬 워커 수 (기본: 4)"
    echo "  --cases CASES      케이스 번호 (예: \"1-5\", \"1,3,7\")"
    echo "  --pre NAME         결과 폴더 접두사 -> results/{모드}/{pre}_{날짜}_{시간}/"
    echo "  --test             테스트 실행 모드 -> 폴더명 끝에 _t 추가"
    echo "  --api-url URL      Dify API URL (기본: .env의 DIFY_API_URL)"
    echo "  --chat             chat-messages API 사용 (advanced-chat 모드)"
    echo "  -h, --help         도움말"
    echo ""
    echo "Examples:"
    echo "  bash run_test.sh --mode separate --api-key app-xxx --pre test1"
    echo "  bash run_test.sh --mode separate --api-key app-xxx --pre test1 --test"
    echo "  bash run_test.sh --all --api-key app-xxx --pre compare"
    echo "  bash run_test.sh --mode separate --api-key app-xxx --data STT_상담유형_테스트셋_660건.xlsx --pre full"
    echo ""
    echo "결과: results/{모드}/{pre}_{YYYYMMDD_HHMMSS}[_t]/"
    exit 0
}

# ============================================================
# 인자 파싱
# ============================================================
EXTRA_ARGS=""
while [[ $# -gt 0 ]]; do
    case $1 in
        --mode)     MODE="$2"; shift 2 ;;
        --data)     DATA="$2"; shift 2 ;;
        --limit)    LIMIT="$2"; shift 2 ;;
        --workers)  WORKERS="$2"; shift 2 ;;
        --cases)    CASES="$2"; shift 2 ;;
        --pre)      PRE="$2"; shift 2 ;;
        --api-key)  API_KEY="$2"; shift 2 ;;
        --api-url)  API_URL="$2"; shift 2 ;;
        --all)      RUN_ALL=true; shift ;;
        --test)     IS_TEST=true; shift ;;
        --chat)     EXTRA_ARGS="${EXTRA_ARGS} --chat"; shift ;;
        -h|--help)  usage ;;
        *) echo "Unknown option: $1"; usage ;;
    esac
done

# API 키 필수
if [ -z "$API_KEY" ]; then
    echo "[ERROR] --api-key 는 필수입니다."
    echo ""
    usage
fi

# 모드 결정
if [ "$RUN_ALL" = true ]; then
    MODES=("separate" "hierarchy" "integrated")
elif [ -n "$MODE" ]; then
    MODES=("$MODE")
else
    MODES=("separate")
fi

# pre 기본값
[ -z "$PRE" ] && PRE="run"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")

# 폴더 접미사: --test면 _t
SUFFIX=""
[ "$IS_TEST" = true ] && SUFFIX="_t"

# ============================================================
# 배너
# ============================================================
echo "=========================================="
echo "  AIA SAM 분류 테스트"
echo "=========================================="
echo "  모드: ${MODES[*]}"
echo "  데이터: ${DATA}"
echo "  워커: ${WORKERS}"
[ "$LIMIT" -gt 0 ] && echo "  제한: ${LIMIT}건"
[ -n "$CASES" ] && echo "  케이스: ${CASES}"
echo "  API Key: ${API_KEY:0:15}..."
[ "$IS_TEST" = true ] && echo "  테스트 모드: ON (폴더 _t 접미)"
echo "  결과: results/{모드}/${PRE}_${TIMESTAMP}${SUFFIX}/"
echo "=========================================="
echo ""

# ============================================================
# 공통 옵션 구성
# ============================================================
build_args() {
    local mode=$1
    local args="--mode ${mode} --data ${DATA} --workers ${WORKERS} --api-key ${API_KEY}"
    [ "$LIMIT" -gt 0 ] && args="${args} --limit ${LIMIT}"
    [ -n "$CASES" ] && args="${args} --cases ${CASES}"
    [ -n "$API_URL" ] && args="${args} --api-url ${API_URL}"
    [ -n "$EXTRA_ARGS" ] && args="${args} ${EXTRA_ARGS}"
    echo "$args"
}

# ============================================================
# 모드별 실행
# ============================================================
TOTAL_MODES=${#MODES[@]}
STEP=0
START_TIME=$(date +%s)
ALL_RESULT_DIRS=()

for MODE_NAME in "${MODES[@]}"; do
    STEP=$((STEP + 1))

    case $MODE_NAME in
        separate)          MODE_KR="독립 분류" ;;
        hierarchy)         MODE_KR="연계 분류" ;;
        integrated)        MODE_KR="통합 분류" ;;
        hierarchy_2step)   MODE_KR="하이어라키 2단계" ;;
        hierarchy_3step)   MODE_KR="하이어라키 3단계" ;;
        hierarchy_mini)    MODE_KR="미니 3단계 (요약)" ;;
    esac

    # 결과 디렉토리: results/{모드}/{pre}_{날짜}_{시간}[_t]/
    RESULT_DIR="results/${MODE_NAME}/${PRE}_${TIMESTAMP}${SUFFIX}"
    mkdir -p "$RESULT_DIR"
    ALL_RESULT_DIRS+=("$RESULT_DIR")

    LOG_FILE="${RESULT_DIR}/test.log"
    RESULT_FILE="${RESULT_DIR}/result.json"
    ACCURACY_FILE="${RESULT_DIR}/accuracy.txt"
    REPORT_FILE="${RESULT_DIR}/report.html"

    # 메타 정보 저장
    cat > "${RESULT_DIR}/metadata.json" << METAEOF
{
  "mode": "${MODE_NAME}",
  "mode_kr": "${MODE_KR}",
  "data": "${DATA}",
  "workers": ${WORKERS},
  "limit": ${LIMIT},
  "cases": "${CASES}",
  "pre": "${PRE}",
  "is_test": ${IS_TEST},
  "timestamp": "${TIMESTAMP}",
  "result_dir": "${RESULT_DIR}"
}
METAEOF

    echo ""
    echo "[${STEP}/${TOTAL_MODES}] ${MODE_KR} (${MODE_NAME}) 시작..."
    echo "  결과: ${RESULT_DIR}"
    echo "──────────────────────────────────────────"

    # Python 실행 (unbuffered 실시간 로그)
    ARGS=$(build_args "$MODE_NAME")
    python3 -u dify_test.py ${ARGS} 2>&1 | tee "${LOG_FILE}" | tee "${ACCURACY_FILE}"

    # 최신 결과 파일을 결과 폴더로 복사
    if [ -f "results/latest_dify.json" ]; then
        cp "results/latest_dify.json" "$RESULT_FILE"
        echo ""
        echo "  결과 저장: ${RESULT_FILE}"

        # HTML 리포트 생성
        python3 -u generate_report.py "$RESULT_FILE" --output "$REPORT_FILE" 2>&1
    fi

    echo ""
    echo "[${STEP}/${TOTAL_MODES}] ${MODE_KR} 완료"
    echo "──────────────────────────────────────────"
done

# ============================================================
# 완료 요약
# ============================================================
END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))
MINUTES=$((ELAPSED / 60))
SECONDS=$((ELAPSED % 60))

echo ""
echo "=========================================="
echo "  테스트 완료 (${MINUTES}분 ${SECONDS}초)"
echo "=========================================="

for RDIR in "${ALL_RESULT_DIRS[@]}"; do
    echo ""
    echo "  ${RDIR}/"
    for f in "${RDIR}"/*; do
        [ -f "$f" ] || continue
        SIZE=$(du -h "$f" 2>/dev/null | cut -f1)
        echo "    $(basename $f) (${SIZE})"
    done
done

echo ""
echo "=========================================="
