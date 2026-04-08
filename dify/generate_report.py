#!/usr/bin/env python3
"""
정확도 리포트 HTML 생성기

결과 JSON 파일을 읽어 상세 HTML 리포트를 생성합니다.

사용법:
  python generate_report.py results/separate/test_20260403_120000/result.json
  python generate_report.py result.json --output report.html
"""

import json
import sys
import argparse
from pathlib import Path
from datetime import datetime


def load_results(filepath: str) -> dict:
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def generate_html(data: dict, output_path: str):
    meta = data.get("metadata", {})
    results = data.get("results", [])
    total = len(results)

    if total == 0:
        print("[WARN] 결과 없음")
        return

    # 정확도 계산
    accs = {}
    for lv in ["대", "중", "소"]:
        if lv == "소":
            # 소분류: GT가 "없음"인 건 제외
            target = [r for r in results if (r.get("gt_소", "") or "").strip() != "없음"]
            target_total = len(target) or 1
            correct = sum(1 for r in target if r.get("correct_소", False))
            accs[lv] = {"correct": correct, "total": target_total, "pct": correct / target_total * 100}
        else:
            correct = sum(1 for r in results if r.get(f"correct_{lv}", False))
            accs[lv] = {"correct": correct, "total": total, "pct": correct / total * 100}

    h_ok = sum(1 for r in results if r.get("hierarchy_ok", False))
    accs["하이어라키"] = {"correct": h_ok, "total": total, "pct": h_ok / total * 100}

    all_correct = sum(
        1 for r in results
        if all(r.get(f"correct_{lv}", False) for lv in ["대", "중", "소"])
    )
    accs["전체"] = {"correct": all_correct, "total": total, "pct": all_correct / total * 100}

    # 오답 분석
    errors = {lv: {} for lv in ["대", "중", "소"]}
    for r in results:
        for lv in ["대", "중", "소"]:
            if not r.get(f"correct_{lv}", False):
                key = (r.get(f"pred_{lv}", "?"), r.get(f"gt_{lv}", "?"))
                errors[lv].setdefault(key, []).append(r["id"])

    mode = meta.get("mode", "unknown")
    model = meta.get("model", meta.get("dify_url", "unknown"))
    prompt_ver = meta.get("prompt_version", "?")
    timestamp = meta.get("timestamp", "")
    elapsed = meta.get("elapsed_seconds", 0)

    mode_kr = {"separate": "독립 분류", "hierarchy": "연계 분류", "integrated": "통합 분류"}.get(mode, mode)

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<title>SAM 분류 정확도 리포트 - {mode_kr}</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', -apple-system, sans-serif; background: #f5f7fa; color: #333; padding: 24px; }}
  .container {{ max-width: 1400px; margin: 0 auto; }}
  h1 {{ font-size: 24px; margin-bottom: 8px; }}
  .meta {{ color: #666; font-size: 14px; margin-bottom: 24px; }}
  .meta span {{ margin-right: 16px; }}

  .summary {{ display: flex; gap: 16px; margin-bottom: 32px; flex-wrap: wrap; }}
  .card {{ background: #fff; border-radius: 12px; padding: 20px 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); min-width: 180px; flex: 1; }}
  .card .label {{ font-size: 13px; color: #888; margin-bottom: 4px; }}
  .card .value {{ font-size: 32px; font-weight: 700; }}
  .card .sub {{ font-size: 13px; color: #888; margin-top: 4px; }}
  .card.green .value {{ color: #16a34a; }}
  .card.yellow .value {{ color: #ca8a04; }}
  .card.red .value {{ color: #dc2626; }}

  .section {{ background: #fff; border-radius: 12px; padding: 24px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
  .section h2 {{ font-size: 18px; margin-bottom: 16px; border-bottom: 2px solid #e5e7eb; padding-bottom: 8px; }}

  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{ background: #f9fafb; padding: 10px 12px; text-align: left; font-weight: 600; border-bottom: 2px solid #e5e7eb; position: sticky; top: 0; }}
  td {{ padding: 8px 12px; border-bottom: 1px solid #f0f0f0; }}
  tr:hover {{ background: #f9fafb; }}
  .correct {{ color: #16a34a; font-weight: 600; }}
  .wrong {{ color: #dc2626; font-weight: 600; }}
  .tag {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-weight: 500; }}
  .tag-ok {{ background: #dcfce7; color: #166534; }}
  .tag-err {{ background: #fee2e2; color: #991b1b; }}

  .error-table td {{ vertical-align: top; }}
  .error-ids {{ font-size: 11px; color: #888; }}

  .filter-bar {{ margin-bottom: 16px; display: flex; gap: 8px; align-items: center; }}
  .filter-bar label {{ font-size: 13px; }}
  .filter-bar select, .filter-bar input {{ padding: 6px 10px; border: 1px solid #d1d5db; border-radius: 6px; font-size: 13px; }}
</style>
</head>
<body>
<div class="container">

<h1>SAM 분류 정확도 리포트</h1>
<div class="meta">
  <span>모드: <strong>{mode_kr}</strong></span>
  <span>모델: <strong>{model}</strong></span>
  <span>프롬프트: <strong>{prompt_ver}</strong></span>
  <span>샘플: <strong>{total}건</strong></span>
  <span>소요: <strong>{elapsed:.0f}초</strong></span>
  <span>시간: {timestamp[:19]}</span>
</div>

<!-- 요약 카드 -->
<div class="summary">
"""

    for lv_key, lv_name in [("대", "대분류"), ("중", "중분류"), ("소", "소분류"), ("하이어라키", "하이어라키 일치"), ("전체", "전체 정답")]:
        a = accs[lv_key]
        color = "green" if a["pct"] >= 80 else "yellow" if a["pct"] >= 60 else "red"
        html += f"""  <div class="card {color}">
    <div class="label">{lv_name}</div>
    <div class="value">{a['pct']:.1f}%</div>
    <div class="sub">{a['correct']}/{a['total']}</div>
  </div>
"""

    html += """</div>

<!-- 오답 패턴 분석 -->
<div class="section">
<h2>오답 패턴 분석</h2>
"""

    for lv, lv_name in [("대", "대분류"), ("중", "중분류"), ("소", "소분류")]:
        err = errors[lv]
        if not err:
            html += f"<p><strong>{lv_name}</strong>: 오답 없음</p><br>\n"
            continue

        html += f"""<h3 style="font-size:14px; margin: 12px 0 8px;">{lv_name} 오답 ({sum(len(v) for v in err.values())}건)</h3>
<table class="error-table">
<tr><th>예측</th><th>정답</th><th>건수</th><th>샘플 ID</th></tr>
"""
        for (pred, gt), ids in sorted(err.items(), key=lambda x: -len(x[1])):
            id_str = ", ".join(f"#{x}" for x in ids[:10])
            if len(ids) > 10:
                id_str += f" +{len(ids)-10}건"
            html += f'<tr><td class="wrong">{pred}</td><td>{gt}</td><td>{len(ids)}</td><td class="error-ids">{id_str}</td></tr>\n'
        html += "</table><br>\n"

    html += """</div>

<!-- 전체 상세 결과 -->
<div class="section">
<h2>전체 상세 결과</h2>

<div class="filter-bar">
  <label>필터:</label>
  <select id="filterSelect" onchange="filterTable()">
    <option value="all">전체</option>
    <option value="wrong">오답만</option>
    <option value="correct">정답만</option>
    <option value="wrong_dae">대분류 오답</option>
    <option value="wrong_jung">중분류 오답</option>
    <option value="wrong_so">소분류 오답</option>
  </select>
  <input type="text" id="searchInput" placeholder="ID 또는 키워드 검색" onkeyup="filterTable()" style="width: 200px;">
  <span id="filterCount" style="font-size: 12px; color: #888;"></span>
</div>

<table id="detailTable">
<tr>
  <th>ID</th>
  <th>대분류 예측</th><th>대분류 정답</th><th>대</th>
  <th>중분류 예측</th><th>중분류 정답</th><th>중</th>
  <th>소분류 예측</th><th>소분류 정답</th><th>소</th>
</tr>
"""

    for r in results:
        sid = r["id"]
        row_classes = []
        cells = f'<td>{sid}</td>'

        for lv in ["대", "중", "소"]:
            pred = r.get(f"pred_{lv}", "?")
            gt = r.get(f"gt_{lv}", "?")
            ok = r.get(f"correct_{lv}", False)
            tag = '<span class="tag tag-ok">O</span>' if ok else '<span class="tag tag-err">X</span>'
            pred_cls = "correct" if ok else "wrong"
            cells += f'<td class="{pred_cls}">{pred}</td><td>{gt}</td><td>{tag}</td>'
            if not ok:
                row_classes.append(f"wrong_{lv}")

        all_ok = all(r.get(f"correct_{lv}", False) for lv in ["대", "중", "소"])
        data_attr = "correct" if all_ok else "wrong"
        row_classes_str = " ".join(row_classes)

        html += f'<tr data-status="{data_attr}" data-wrong="{row_classes_str}" data-id="{sid}">{cells}</tr>\n'

    html += f"""</table>
</div>

</div>

<script>
function filterTable() {{
  const filter = document.getElementById('filterSelect').value;
  const search = document.getElementById('searchInput').value.toLowerCase();
  const rows = document.querySelectorAll('#detailTable tr:not(:first-child)');
  let count = 0;

  rows.forEach(row => {{
    const status = row.getAttribute('data-status');
    const wrongLevels = row.getAttribute('data-wrong');
    const id = row.getAttribute('data-id');
    const text = row.textContent.toLowerCase();

    let show = true;

    if (filter === 'wrong') show = status === 'wrong';
    else if (filter === 'correct') show = status === 'correct';
    else if (filter === 'wrong_dae') show = wrongLevels.includes('wrong_대');
    else if (filter === 'wrong_jung') show = wrongLevels.includes('wrong_중');
    else if (filter === 'wrong_so') show = wrongLevels.includes('wrong_소');

    if (search && show) {{
      show = text.includes(search) || id.includes(search);
    }}

    row.style.display = show ? '' : 'none';
    if (show) count++;
  }});

  document.getElementById('filterCount').textContent = count + '/' + rows.length + '건';
}}
filterTable();
</script>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"  HTML 리포트: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="정확도 리포트 HTML 생성")
    parser.add_argument("input", help="결과 JSON 파일")
    parser.add_argument("--output", default="", help="출력 HTML 파일 (기본: 같은 폴더에 report.html)")
    args = parser.parse_args()

    data = load_results(args.input)
    output = args.output or str(Path(args.input).parent / "report.html")
    generate_html(data, output)


if __name__ == "__main__":
    main()
