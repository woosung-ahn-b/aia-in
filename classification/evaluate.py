#!/usr/bin/env python3
"""
AIA SAM 상담 분류 정확도 평가 스크립트 (Claude Code CLI 기반)

사용법:
  # 분리 프롬프트 (대/중/소 각각) - 10건 샘플
  python evaluate.py --data test_samples_10.json --mode separate

  # 통합 프롬프트 - 10건 샘플
  python evaluate.py --data test_samples_10.json --mode integrated

  # 660건 전체 (시간 오래 걸림)
  python evaluate.py --data STT_상담유형_테스트셋_660건.xlsx --mode separate --limit 50

  # 모델 지정 (haiku=빠름, sonnet=기본, opus=정밀)
  python evaluate.py --data test_samples_10.json --model haiku

  # 특정 분류만 테스트
  python evaluate.py --data test_samples_10.json --levels 대

  # 이전 결과에서 이어서 실행 (resume)
  python evaluate.py --data test_samples_10.json --resume results/latest.json
"""

import json
import subprocess
import argparse
import time
import re
import sys
from pathlib import Path
from datetime import datetime

# ============================================================
# 경로 설정
# ============================================================

BASE_DIR = Path(__file__).parent.parent
PROMPT_DIR = BASE_DIR / "prompt" / "classification"
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = Path(__file__).parent / "results"


# ============================================================
# 데이터 로딩
# ============================================================

def load_test_data(filepath: str) -> list[dict]:
    """테스트 데이터 로딩 (JSON 또는 Excel)"""
    path = Path(filepath)
    if not path.is_absolute():
        path = DATA_DIR / filepath

    if not path.exists():
        print(f"[ERROR] 파일 없음: {path}")
        sys.exit(1)

    if path.suffix == ".json":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [
            {
                "id": d["id"],
                "stt_text": d["stt_text"],
                "gt_대": d["gt_대"],
                "gt_중": d["gt_중"],
                "gt_소": d["gt_소"] if d.get("gt_소") else "없음",
            }
            for d in data
        ]

    elif path.suffix == ".xlsx":
        try:
            import pandas as pd
        except ImportError:
            print("[ERROR] pandas 필요: pip install pandas openpyxl")
            sys.exit(1)
        df = pd.read_excel(path)
        return [
            {
                "id": int(row["번호"]),
                "stt_text": str(row["STT 텍스트"]),
                "gt_대": str(row["정답(대)"]),
                "gt_중": str(row["정답(중)"]),
                "gt_소": (
                    str(row["정답(소)"]) if pd.notna(row.get("정답(소)")) else "없음"
                ),
            }
            for _, row in df.iterrows()
        ]

    else:
        print(f"[ERROR] 지원하지 않는 형식: {path.suffix}")
        sys.exit(1)


def load_prompt(filename: str) -> str:
    """프롬프트 파일 로딩"""
    path = PROMPT_DIR / filename
    if not path.exists():
        print(f"[ERROR] 프롬프트 파일 없음: {path}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ============================================================
# Claude CLI 호출
# ============================================================

def call_claude(
    prompt_text: str,
    stt_text: str,
    model: str = "sonnet",
    level: str = "대분류",
    timeout: int = 180,
) -> str:
    """claude -p 를 subprocess로 호출하여 분류 결과를 받음"""

    # 분류 지시문 + 프롬프트 + STT 텍스트 결합
    combined = f"""{prompt_text}

---

아래 STT 텍스트를 위 규칙에 따라 {level}를 판단하세요.
반드시 카테고리명만 한 줄로 출력하세요. 설명, 이유, 추가 텍스트 없이 카테고리명만 출력하세요.

STT 텍스트:
{stt_text}"""

    cmd = [
        "claude",
        "-p",
        "--no-session-persistence",
        "--output-format",
        "text",
        "--model",
        model,
    ]

    try:
        result = subprocess.run(
            cmd,
            input=combined,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(BASE_DIR),
        )

        if result.returncode != 0:
            stderr = result.stderr.strip()
            if stderr:
                print(f"    [WARN] claude stderr: {stderr[:200]}")
            if result.stdout.strip():
                return result.stdout.strip()
            return f"ERROR: returncode={result.returncode}"

        return result.stdout.strip()

    except subprocess.TimeoutExpired:
        return "ERROR: timeout"
    except Exception as e:
        return f"ERROR: {e}"


def call_claude_integrated(
    prompt_text: str,
    stt_text: str,
    model: str = "sonnet",
    timeout: int = 180,
) -> str:
    """통합 프롬프트용 claude 호출"""

    combined = f"""{prompt_text}

---

아래 STT 텍스트를 위 규칙에 따라 분류하세요.

STT 텍스트:
{stt_text}"""

    cmd = [
        "claude",
        "-p",
        "--no-session-persistence",
        "--output-format",
        "text",
        "--model",
        model,
    ]

    try:
        result = subprocess.run(
            cmd,
            input=combined,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(BASE_DIR),
        )
        return result.stdout.strip() if result.stdout else f"ERROR: {result.stderr[:200]}"
    except subprocess.TimeoutExpired:
        return "ERROR: timeout"
    except Exception as e:
        return f"ERROR: {e}"


# ============================================================
# 출력 파싱
# ============================================================

def clean_output(text: str) -> str:
    """LLM 출력에서 카테고리명만 추출"""
    if text.startswith("ERROR:"):
        return text

    # <think>...</think> 제거
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = text.strip()

    # 첫 번째 유의미한 줄 추출
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        # 주석이나 설명 줄 건너뛰기
        if line.startswith("#") or line.startswith("(") or line.startswith("*"):
            continue
        text = line
        break

    # 대괄호, 따옴표, 마침표, 백틱 제거
    text = re.sub(r"[\[\]\"\'\.·`]", "", text)

    # 흔한 접두사 제거
    for prefix in [
        "대분류:",
        "중분류:",
        "소분류:",
        "분류:",
        "답:",
        "결과:",
        "대분류 :",
        "중분류 :",
        "소분류 :",
    ]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix) :]

    return text.strip()


def parse_integrated_output(text: str) -> dict:
    """통합 프롬프트 출력 파싱 (key-value 형식)"""
    if text.startswith("ERROR:"):
        return {"대": text, "중": text, "소": text, "요약": ""}

    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)

    result = {"대": "", "중": "", "소": "", "요약": ""}
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line or ":" not in line:
            continue

        key, _, val = line.partition(":")
        key = key.strip()
        val = re.sub(r"[\[\]\"\'\.·`]", "", val).strip()

        if "대분류" in key:
            result["대"] = val
        elif "중분류" in key:
            result["중"] = val
        elif "소분류" in key:
            result["소"] = val
        elif "요약" in key or "내부" in key:
            result["요약"] = val

    return result


# ============================================================
# 비교 로직
# ============================================================

def normalize(label: str) -> str:
    """비교를 위한 라벨 정규화"""
    label = label.strip()
    label = re.sub(r"\s+", " ", label)
    label = re.sub(r"[\[\]\"\'\.·`]", "", label)
    # 공통 변형 통일
    label = label.replace("청약 철회", "청약철회")
    return label


def compare(pred: str, gt: str) -> bool:
    """예측과 정답 비교 (정규화 후)"""
    p = normalize(pred)
    g = normalize(gt)

    if p == g:
        return True

    # 부분 매칭 (긴 쪽이 짧은 쪽을 포함)
    if len(p) > 2 and len(g) > 2:
        if p in g or g in p:
            return True

    return False


# ============================================================
# 평가 실행
# ============================================================

def evaluate_separate(
    test_data: list[dict],
    prompt_version: str,
    model: str,
    levels: list[str],
    delay: float,
    completed_ids: set = None,
) -> list[dict]:
    """분리 프롬프트 모드 (대/중/소 각각 호출)"""

    # 프롬프트 로드
    level_map = {
        "대": ("대분류", f"qwen3_대분류_{prompt_version}.txt"),
        "중": ("중분류", f"qwen3_중분류_{prompt_version}.txt"),
        "소": ("소분류", f"qwen3_소분류_{prompt_version}.txt"),
    }

    prompts = {}
    for lv in levels:
        label, fname = level_map[lv]
        prompts[lv] = load_prompt(fname)
        print(f"  {label} 프롬프트: {fname} ({len(prompts[lv]):,}자)")

    completed_ids = completed_ids or set()
    results = []

    for i, sample in enumerate(test_data):
        sid = sample["id"]
        if sid in completed_ids:
            print(f"  [{i+1}/{len(test_data)}] #{sid} - 건너뜀 (이미 완료)")
            continue

        stt_len = len(sample["stt_text"])
        print(f"\n  [{i+1}/{len(test_data)}] #{sid} (STT {stt_len:,}자)")

        result = {"id": sid, "stt_len": stt_len}

        for lv in levels:
            label, _ = level_map[lv]
            gt = sample[f"gt_{lv}"]

            raw = call_claude(prompts[lv], sample["stt_text"], model, label)
            pred = clean_output(raw)
            correct = compare(pred, gt)

            result[f"pred_{lv}"] = pred
            result[f"gt_{lv}"] = gt
            result[f"correct_{lv}"] = correct
            result[f"raw_{lv}"] = raw[:500]  # 원본 일부 저장

            mark = "✓" if correct else "✗"
            print(f"    {label}: {mark}  pred=\"{pred}\"  gt=\"{gt}\"")

            if delay > 0:
                time.sleep(delay)

        results.append(result)

    return results


def evaluate_integrated(
    test_data: list[dict],
    prompt_version: str,
    model: str,
    delay: float,
    completed_ids: set = None,
) -> list[dict]:
    """통합 프롬프트 모드 (1회 호출)"""

    prompt = load_prompt(f"qwen3_통합_{prompt_version}.txt")
    print(f"  통합 프롬프트: qwen3_통합_{prompt_version}.txt ({len(prompt):,}자)")

    completed_ids = completed_ids or set()
    results = []

    for i, sample in enumerate(test_data):
        sid = sample["id"]
        if sid in completed_ids:
            print(f"  [{i+1}/{len(test_data)}] #{sid} - 건너뜀")
            continue

        stt_len = len(sample["stt_text"])
        print(f"\n  [{i+1}/{len(test_data)}] #{sid} (STT {stt_len:,}자)")

        raw = call_claude_integrated(prompt, sample["stt_text"], model)
        parsed = parse_integrated_output(raw)

        result = {"id": sid, "stt_len": stt_len, "raw_output": raw[:500]}

        for lv in ["대", "중", "소"]:
            gt = sample[f"gt_{lv}"]
            pred = parsed[lv]
            correct = compare(pred, gt)

            result[f"pred_{lv}"] = pred
            result[f"gt_{lv}"] = gt
            result[f"correct_{lv}"] = correct

            label = {"대": "대분류", "중": "중분류", "소": "소분류"}[lv]
            mark = "✓" if correct else "✗"
            print(f"    {label}: {mark}  pred=\"{pred}\"  gt=\"{gt}\"")

        results.append(result)

        if delay > 0:
            time.sleep(delay)

    return results


# ============================================================
# 리포트 출력
# ============================================================

def print_report(results: list[dict], levels: list[str], mode: str):
    """정확도 리포트 출력"""
    total = len(results)
    if total == 0:
        print("\n결과 없음")
        return

    level_names = {"대": "대분류", "중": "중분류", "소": "소분류"}

    print(f"\n{'='*60}")
    print(f"  평가 결과 | 모드: {mode} | 샘플: {total}건")
    print(f"{'='*60}")

    accuracies = {}
    for lv in levels:
        key = f"correct_{lv}"
        correct = sum(1 for r in results if r.get(key, False))
        acc = correct / total * 100
        accuracies[lv] = acc

        print(f"\n  {'─'*40}")
        print(f"  {level_names[lv]}: {correct}/{total} = {acc:.1f}%")

        # 오답 분석
        errors = [r for r in results if not r.get(key, False)]
        if errors:
            # (pred, gt) 쌍으로 그룹핑
            pairs = {}
            for e in errors:
                p = e.get(f"pred_{lv}", "?")
                g = e.get(f"gt_{lv}", "?")
                pairs.setdefault((p, g), []).append(e["id"])

            print(f"  오답 패턴:")
            for (pred, gt), ids in sorted(pairs.items(), key=lambda x: -len(x[1])):
                id_str = ", ".join(str(x) for x in ids[:5])
                if len(ids) > 5:
                    id_str += f" 외 {len(ids)-5}건"
                print(f"    \"{pred}\" → \"{gt}\" ({len(ids)}건: #{id_str})")

    # 전체 정답률 (테스트한 레벨 모두 정답)
    if len(levels) > 1:
        all_correct = sum(
            1
            for r in results
            if all(r.get(f"correct_{lv}", False) for lv in levels)
        )
        print(f"\n  {'='*40}")
        print(f"  전체 정답 ({'+'.join(level_names[lv] for lv in levels)}): "
              f"{all_correct}/{total} = {all_correct/total*100:.1f}%")

    print(f"{'='*60}")
    return accuracies


# ============================================================
# 결과 저장/로딩
# ============================================================

def save_results(results: list[dict], metadata: dict, filepath: Path):
    """결과를 JSON으로 저장"""
    filepath.parent.mkdir(parents=True, exist_ok=True)

    # raw 필드 제거 (파일 크기 절약)
    clean_results = []
    for r in results:
        clean_r = {k: v for k, v in r.items() if not k.startswith("raw_")}
        clean_results.append(clean_r)

    output = {
        "metadata": metadata,
        "results": clean_results,
    }

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n  결과 저장: {filepath}")


def load_resume(filepath: str) -> set:
    """이전 결과에서 완료된 ID 로드"""
    path = Path(filepath)
    if not path.exists():
        return set()

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    ids = {r["id"] for r in data.get("results", [])}
    print(f"  이전 결과 {len(ids)}건 로드 (resume)")
    return ids


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="AIA SAM 상담 분류 정확도 평가 (Claude Code CLI 기반)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--data",
        required=True,
        help="테스트 데이터 (JSON 또는 Excel 파일명, data/ 기준 상대경로 가능)",
    )
    parser.add_argument(
        "--mode",
        choices=["separate", "integrated"],
        default="separate",
        help="평가 모드 (기본: separate)",
    )
    parser.add_argument(
        "--prompt-version",
        default="v1",
        help="프롬프트 버전 (기본: v1)",
    )
    parser.add_argument(
        "--model",
        default="sonnet",
        help="Claude 모델 (haiku/sonnet/opus, 기본: sonnet)",
    )
    parser.add_argument(
        "--levels",
        default="대,중,소",
        help="테스트할 분류 레벨 (기본: 대,중,소)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="샘플 수 제한 (0=전체)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="API 호출 간 지연 초 (기본: 1.0)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="결과 저장 파일명 (기본: 자동 생성)",
    )
    parser.add_argument(
        "--resume",
        default=None,
        help="이전 결과 파일에서 이어서 실행",
    )

    args = parser.parse_args()

    # 레벨 파싱
    levels = [lv.strip() for lv in args.levels.split(",")]
    valid_levels = {"대", "중", "소"}
    for lv in levels:
        if lv not in valid_levels:
            print(f"[ERROR] 잘못된 레벨: {lv} (대/중/소 중 선택)")
            sys.exit(1)

    # 헤더 출력
    print(f"\n{'='*60}")
    print(f"  AIA SAM 분류 정확도 평가")
    print(f"  모드: {args.mode} | 모델: {args.model} | 프롬프트: {args.prompt_version}")
    print(f"  레벨: {', '.join(levels)}")
    print(f"{'='*60}\n")

    # 데이터 로드
    test_data = load_test_data(args.data)
    if args.limit > 0:
        test_data = test_data[: args.limit]
    print(f"  테스트 데이터: {len(test_data)}건")

    # Resume 처리
    completed_ids = set()
    if args.resume:
        completed_ids = load_resume(args.resume)

    # 평가 실행
    start_time = time.time()

    if args.mode == "separate":
        results = evaluate_separate(
            test_data, args.prompt_version, args.model, levels, args.delay, completed_ids
        )
    else:
        results = evaluate_integrated(
            test_data, args.prompt_version, args.model, args.delay, completed_ids
        )

    elapsed = time.time() - start_time

    # 리포트
    accuracies = print_report(results, levels, args.mode)
    print(f"\n  소요시간: {elapsed:.0f}초 ({elapsed/max(len(results),1):.1f}초/샘플)")

    # 결과 저장
    if args.output:
        output_path = RESULTS_DIR / args.output
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = RESULTS_DIR / f"eval_{args.mode}_{args.prompt_version}_{args.model}_{ts}.json"

    metadata = {
        "mode": args.mode,
        "prompt_version": args.prompt_version,
        "model": args.model,
        "levels": levels,
        "timestamp": datetime.now().isoformat(),
        "total_samples": len(results),
        "elapsed_seconds": round(elapsed, 1),
        "accuracies": accuracies,
    }

    save_results(results, metadata, output_path)

    # latest 심볼릭 결과도 저장
    latest_path = RESULTS_DIR / "latest.json"
    save_results(results, metadata, latest_path)


if __name__ == "__main__":
    main()
