#!/usr/bin/env python3
"""
Dify 워크플로우 API 기반 분류 테스트 + 정답 체크

Dify에 import된 워크플로우를 호출하여 분류 결과를 받고,
정답(GT)과 비교하여 정확도를 리포트합니다.

사전 조건:
  1. dify/workflow/sam_*.yml 을 Dify에 import
  2. Dify에서 워크플로우 '게시(Publish)' 완료
  3. API 키를 .env에 설정 (DIFY_SEPARATE_KEY 등)

사용법:
  # separate 워크플로우 테스트 (10건)
  python dify_test.py --mode separate --data test_samples_10.json

  # hierarchy 워크플로우 테스트
  python dify_test.py --mode hierarchy

  # integrated 워크플로우 테스트 (660건 중 50건)
  python dify_test.py --mode integrated --data STT_상담유형_테스트셋_660건.xlsx --limit 50

  # 병렬 8 워커
  python dify_test.py --mode separate --workers 8

  # 3가지 모드 전부
  python dify_test.py --mode all
"""

import json
import os
import re
import sys
import time
import argparse
import requests
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

from dotenv import load_dotenv

_script_dir = Path(__file__).parent
load_dotenv(_script_dir / ".env")

# ============================================================
# 경로 및 설정
# ============================================================

BASE_DIR = _script_dir.parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = _script_dir / "results"

DIFY_API_URL = os.getenv("DIFY_API_URL", "http://dify.cognet9.in/v1")
DIFY_KEYS = {
    "separate": os.getenv("DIFY_SEPARATE_KEY", ""),
    "hierarchy": os.getenv("DIFY_HIERARCHY_KEY", ""),
    "integrated": os.getenv("DIFY_INTEGRATED_KEY", ""),
    "hierarchy_2step": os.getenv("DIFY_HIERARCHY_2STEP_KEY", ""),
    "hierarchy_3step": os.getenv("DIFY_HIERARCHY_3STEP_KEY", ""),
    "hierarchy_mini": os.getenv("DIFY_HIERARCHY_MINI_KEY", ""),
}

REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "60"))
RETRY_COUNT = int(os.getenv("RETRY_COUNT", "2"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "3"))

_print_lock = Lock()


# ============================================================
# 데이터 로딩 (test_classification.py와 동일)
# ============================================================

def load_test_data(filepath: str) -> list[dict]:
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
            {"id": d["id"], "stt_text": d["stt_text"],
             "gt_대": d["gt_대"], "gt_중": d["gt_중"],
             "gt_소": d["gt_소"] if d.get("gt_소") else "없음"}
            for d in data
        ]
    elif path.suffix == ".xlsx":
        import pandas as pd
        df = pd.read_excel(path)
        return [
            {"id": int(row["번호"]), "stt_text": str(row["STT 텍스트"]),
             "gt_대": str(row["정답(대)"]), "gt_중": str(row["정답(중)"]),
             "gt_소": str(row["정답(소)"]) if pd.notna(row.get("정답(소)")) else "없음"}
            for _, row in df.iterrows()
        ]
    print(f"[ERROR] 지원하지 않는 형식: {path.suffix}")
    sys.exit(1)


# ============================================================
# Dify API 호출
# ============================================================

def call_dify_workflow(api_key: str, stt_text: str, mode: str = "separate") -> dict:
    """
    Dify 워크플로우 실행 API 호출.
    반환: {"대분류": "...", "중분류": "...", "소분류": "..."}
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    # hierarchy_2step/3step은 mode 입력 없이 stt_text만 전달
    if mode in ("hierarchy_2step", "hierarchy_3step", "hierarchy_mini"):
        inputs = {"stt_text": stt_text}
    else:
        inputs = {"stt_text": stt_text, "mode": mode}
    payload = {
        "inputs": inputs,
        "response_mode": "blocking",
        "user": "classification-eval",
    }

    for attempt in range(RETRY_COUNT + 1):
        try:
            resp = requests.post(
                f"{DIFY_API_URL}/workflows/run",
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()

            # 워크플로우 출력 파싱
            outputs = data.get("data", {}).get("outputs", {})
            return {
                "대분류": clean(outputs.get("대분류", "") or outputs.get("large", "") or outputs.get("pred_large", "")),
                "중분류": clean(outputs.get("중분류", "") or outputs.get("mid", "") or outputs.get("pred_mid", "")),
                "소분류": clean(outputs.get("소분류", "") or outputs.get("small", "") or outputs.get("pred_small", "") or "없음"),
                "raw": outputs,
            }

        except Exception as e:
            if attempt < RETRY_COUNT:
                time.sleep(RETRY_DELAY)
            else:
                return {"대분류": f"ERROR: {e}", "중분류": f"ERROR: {e}",
                        "소분류": f"ERROR: {e}", "raw": {}}


def call_dify_chat(api_key: str, stt_text: str, mode: str = "separate") -> dict:
    """
    Dify advanced-chat API 호출 (워크플로우가 chat 모드인 경우).
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "inputs": {"stt_text": stt_text, "mode": mode},
        "query": stt_text,
        "response_mode": "blocking",
        "user": "classification-eval",
    }

    for attempt in range(RETRY_COUNT + 1):
        try:
            resp = requests.post(
                f"{DIFY_API_URL}/chat-messages",
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()

            answer = data.get("answer", "")
            parsed = parse_answer(answer)
            parsed["raw"] = {"answer": answer}
            return parsed

        except Exception as e:
            if attempt < RETRY_COUNT:
                time.sleep(RETRY_DELAY)
            else:
                return {"대분류": f"ERROR: {e}", "중분류": f"ERROR: {e}",
                        "소분류": f"ERROR: {e}", "raw": {}}


def parse_answer(text: str) -> dict:
    """LLM 텍스트 응답에서 대/중/소분류 파싱"""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    result = {"대분류": "", "중분류": "", "소분류": "없음"}
    for line in text.split("\n"):
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, val = line.partition(":")
        val = clean(val)
        if "대분류" in key:
            result["대분류"] = val
        elif "중분류" in key:
            result["중분류"] = val
        elif "소분류" in key:
            result["소분류"] = val
    return result


# ============================================================
# 비교 로직
# ============================================================

def clean(text: str) -> str:
    if not text or text.startswith("ERROR:"):
        return text or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    for line in text.split("\n"):
        line = line.strip()
        if line and not line.startswith(("#", "(", "*")):
            text = line
            break
    text = re.sub(r'[\[\]"\'\.`]', "", text)
    for pfx in ["대분류:", "중분류:", "소분류:", "분류:", "답:", "결과:"]:
        if text.startswith(pfx):
            text = text[len(pfx):]
    return text.strip()


# ============================================================
# 하이어라키 계층표 (대분류 -> 유효 중분류 목록)
# 소스: sulhwa/현업취합_ AI CSR 상담유형분류 및 정의_20250822_반출요청.xlsx
# 데이터: classification/hierarchy.json
# ============================================================

HIERARCHY_FILE = BASE_DIR / "classification" / "hierarchy.json"


def _load_hierarchy() -> dict:
    """hierarchy.json에서 대분류->중분류 매핑 로드"""
    if HIERARCHY_FILE.exists():
        with open(HIERARCHY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    print(f"[WARN] 계층표 파일 없음: {HIERARCHY_FILE}")
    return {}


HIERARCHY = _load_hierarchy()


def check_hierarchy(pred_대: str, pred_중: str) -> bool:
    """예측된 대분류->중분류 조합이 계층표에서 유효한지 확인"""
    if pred_대 in HIERARCHY:
        return pred_중 in HIERARCHY[pred_대]
    return False


def normalize(label: str) -> str:
    label = re.sub(r"\s+", " ", label).strip()
    label = re.sub(r'[\[\]"\'\.`]', "", label)
    label = label.replace("청약 철회", "청약철회")
    return label


def compare(pred: str, gt: str) -> bool:
    p, g = normalize(pred), normalize(gt)
    if p == g:
        return True
    if len(p) > 2 and len(g) > 2 and (p in g or g in p):
        return True
    return False


# ============================================================
# 평가 실행
# ============================================================

def run_eval(test_data: list[dict], api_key: str, mode: str,
             workers: int, use_chat: bool = False) -> list[dict]:
    """워크플로우 평가 실행"""
    call_fn = call_dify_chat if use_chat else call_dify_workflow
    results = []
    total = len(test_data)
    completed = 0

    def process(sample):
        nonlocal completed
        sid = sample["id"]
        resp = call_fn(api_key, sample["stt_text"], mode)

        result = {"id": sid, "stt_len": len(sample["stt_text"])}
        for lv in ["대", "중", "소"]:
            key = f"{lv}분류"
            pred = resp.get(key, "")
            gt = sample[f"gt_{lv}"]
            result[f"pred_{lv}"] = pred
            result[f"gt_{lv}"] = gt
            result[f"correct_{lv}"] = compare(pred, gt)

        # 하이어라키 일관성 검증 (소스: prompt/classification/qwen3_통합_v1.txt Section 4)
        result["hierarchy_ok"] = check_hierarchy(result["pred_대"], result["pred_중"])

        with _print_lock:
            completed += 1
            marks = " ".join(
                f"{lv}:{'✓' if result[f'correct_{lv}'] else '✗'}"
                for lv in ["대", "중", "소"]
            )
            h = "H:✓" if result["hierarchy_ok"] else "H:✗"
            print(f"  [{completed:>3}/{total}] #{sid:<5} {marks}  {h}")
        return result

    if workers <= 1:
        results = [process(s) for s in test_data]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(process, s): s for s in test_data}
            for f in as_completed(futures):
                results.append(f.result())

    results.sort(key=lambda r: r["id"])
    return results


# ============================================================
# 리포트
# ============================================================

def print_report(results: list[dict], mode: str):
    total = len(results)
    if not total:
        print("\n결과 없음")
        return {}

    names = {"대": "대분류", "중": "중분류", "소": "소분류"}

    print(f"\n{'='*60}")
    print(f"  Dify 워크플로우 평가 | 모드: {mode} | 샘플: {total}건")
    print(f"{'='*60}")

    accs = {}
    for lv in ["대", "중", "소"]:
        # 소분류: GT가 "없음"인 건은 채점에서 제외
        if lv == "소":
            target = [r for r in results if normalize(r.get("gt_소", "")) != "없음"]
            target_total = len(target)
            if target_total == 0:
                accs[lv] = 0.0
                print(f"\n  {names[lv]}: 해당 건 없음 (GT가 모두 \"없음\")")
                continue
            correct = sum(1 for r in target if r.get("correct_소"))
            acc = correct / target_total * 100
            accs[lv] = acc
            print(f"\n  {names[lv]}: {correct}/{target_total} = {acc:.1f}% (GT=\"없음\" {total - target_total}건 제외)")
            errors = [r for r in target if not r.get("correct_소")]
        else:
            correct = sum(1 for r in results if r.get(f"correct_{lv}"))
            acc = correct / total * 100
            accs[lv] = acc
            print(f"\n  {names[lv]}: {correct}/{total} = {acc:.1f}%")
            errors = [r for r in results if not r.get(f"correct_{lv}")]

        if errors:
            pairs = {}
            for e in errors:
                key = (e.get(f"pred_{lv}", "?"), e.get(f"gt_{lv}", "?"))
                pairs.setdefault(key, []).append(e["id"])
            print(f"  오답:")
            for (pred, gt), ids in sorted(pairs.items(), key=lambda x: -len(x[1])):
                id_str = ", ".join(str(x) for x in ids[:5])
                print(f'    "{pred}" -> "{gt}" ({len(ids)}건: #{id_str})')

    # 하이어라키 일치율
    h_ok = sum(1 for r in results if r.get("hierarchy_ok", False))
    accs["hierarchy"] = h_ok / total * 100
    print(f"\n  하이어라키 일치 (대->중): {h_ok}/{total} = {accs['hierarchy']:.1f}%")
    print(f"  (계층표 소스: classification/hierarchy.json <- 현업취합_AI CSR 상담유형분류_20250822.xlsx)")

    all_ok = sum(1 for r in results if all(r.get(f"correct_{lv}") for lv in ["대", "중", "소"]))
    accs["all"] = all_ok / total * 100
    print(f"\n  전체 정답: {all_ok}/{total} = {accs['all']:.1f}%")
    print(f"{'='*60}")
    return accs


def save_results(results, metadata):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"dify_{metadata['mode']}_{ts}.json"
    filepath = RESULTS_DIR / filename

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump({"metadata": metadata, "results": results}, f, ensure_ascii=False, indent=2)
    with open(RESULTS_DIR / "latest_dify.json", "w", encoding="utf-8") as f:
        json.dump({"metadata": metadata, "results": results}, f, ensure_ascii=False, indent=2)

    print(f"\n  결과 저장: {filepath}")


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Dify 워크플로우 분류 테스트 + 정답 체크",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--mode", choices=["separate", "hierarchy", "integrated",
                                          "hierarchy_2step", "hierarchy_3step",
                                          "hierarchy_mini", "all"],
                        default="separate", help="워크플로우 모드")
    parser.add_argument("--data", default="test_samples_10.json", help="테스트 데이터 파일")
    parser.add_argument("--limit", type=int, default=0, help="샘플 수 제한")
    parser.add_argument("--workers", type=int, default=4, help="병렬 워커 수")
    parser.add_argument("--cases", default="", help='케이스 지정 (예: "1-5")')
    parser.add_argument("--chat", action="store_true", help="chat-messages API 사용 (advanced-chat 모드)")
    parser.add_argument("--api-key", default="", help="API 키 직접 지정 (환경변수 대신)")
    parser.add_argument("--api-url", default="", help="Dify API URL 직접 지정")

    args = parser.parse_args()

    if args.api_url:
        global DIFY_API_URL
        DIFY_API_URL = args.api_url

    modes = ["separate", "hierarchy", "integrated", "hierarchy_2step", "hierarchy_3step"] if args.mode == "all" else [args.mode]

    # 데이터 로드
    test_data = load_test_data(args.data)
    if args.cases:
        ids = set()
        for part in args.cases.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                ids.update(range(int(a), int(b) + 1))
            else:
                ids.add(int(part))
        test_data = [d for d in test_data if d["id"] in ids]
    if args.limit > 0:
        test_data = test_data[:args.limit]

    print(f"\n  Dify API: {DIFY_API_URL}")
    print(f"  테스트 데이터: {len(test_data)}건")
    print(f"  워커: {args.workers}\n")

    for mode in modes:
        api_key = args.api_key or DIFY_KEYS.get(mode, "")
        if not api_key:
            print(f"[WARN] {mode} API 키 미설정. .env의 DIFY_{mode.upper()}_KEY를 확인하세요.")
            print(f"  건너뜀: {mode}\n")
            continue

        print(f"{'='*60}")
        print(f"  모드: {mode}")
        print(f"  API Key: {api_key[:15]}...")
        print(f"{'='*60}")

        start = time.time()
        results = run_eval(test_data, api_key, mode, args.workers, args.chat)
        elapsed = time.time() - start

        accs = print_report(results, mode)
        print(f"  소요시간: {elapsed:.0f}초 ({elapsed/max(len(results),1):.1f}초/샘플)")

        save_results(results, {
            "mode": mode,
            "dify_url": DIFY_API_URL,
            "total_samples": len(results),
            "elapsed_seconds": round(elapsed, 1),
            "timestamp": datetime.now().isoformat(),
            "accuracies": accs,
        })
        print()


if __name__ == "__main__":
    main()
