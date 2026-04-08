#!/usr/bin/env python3
"""
Dify 워크플로우 DSL 생성기

프롬프트 파일을 읽어 Dify에서 import 가능한 워크플로우 YML을 생성합니다.

사용법:
  python generate_dsl.py                          # 3가지 모드 전부 생성
  python generate_dsl.py --mode separate           # separate만
  python generate_dsl.py --prompt-version v2       # v2 프롬프트 사용
  python generate_dsl.py --model-name "Qwen3.5-35B-A3B"

생성 파일:
  sam_separate_v1.yml   - 대/중/소 독립 3회 호출
  sam_hierarchy_v1.yml  - 대→중→소 순차 전달 3회 호출
  sam_integrated_v1.yml - 통합 프롬프트 1회 호출
"""

import argparse
import json
import sys
import uuid
from pathlib import Path

import yaml

PROMPT_DIR = Path(__file__).parent.parent.parent / "prompt" / "classification"
OUTPUT_DIR = Path(__file__).parent


def load_prompt(name: str, version: str) -> str:
    path = PROMPT_DIR / f"qwen3_{name}_{version}.txt"
    if not path.exists():
        print(f"[ERROR] 프롬프트 파일 없음: {path}")
        sys.exit(1)
    return path.read_text(encoding="utf-8")


def make_id() -> str:
    return str(int(uuid.uuid4().int % 1e16))


# ============================================================
# 공통 노드 빌더
# ============================================================

def start_node(variables: list[dict], x=80, y=300) -> dict:
    return {
        "data": {
            "desc": "",
            "selected": False,
            "title": "시작",
            "type": "start",
            "variables": variables,
        },
        "height": 120,
        "id": "start",
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "type": "custom",
        "width": 242,
    }


def llm_node(
    node_id: str,
    title: str,
    system_prompt: str,
    user_prompt: str,
    model_name: str,
    provider: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    x: int,
    y: int,
    variables: list = None,
) -> dict:
    return {
        "data": {
            "context": {"enabled": False, "variable_selector": []},
            "desc": "",
            "memory": {
                "role_prefix": {"assistant": "", "user": ""},
                "window": {"enabled": False, "size": 0},
            },
            "model": {
                "completion_params": {
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "top_p": top_p,
                },
                "mode": "chat",
                "name": model_name,
                "provider": provider,
            },
            "prompt_template": [
                {"id": f"{node_id}-sys", "role": "system", "text": system_prompt},
                {"id": f"{node_id}-user", "role": "user", "text": user_prompt},
            ],
            "selected": False,
            "title": title,
            "type": "llm",
            "variables": variables or [],
            "vision": {"enabled": False},
        },
        "height": 147,
        "id": node_id,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "type": "custom",
        "width": 242,
    }


def code_node(node_id: str, title: str, code: str, inputs: dict, outputs: dict, x: int, y: int) -> dict:
    return {
        "data": {
            "code": code,
            "code_language": "python3",
            "desc": "",
            "outputs": outputs,
            "selected": False,
            "title": title,
            "type": "code",
            "variables": [{"value_selector": v, "variable": k} for k, v in inputs.items()],
        },
        "height": 120,
        "id": node_id,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "type": "custom",
        "width": 242,
    }


def end_node(node_id: str, outputs: list[dict], x: int, y: int) -> dict:
    return {
        "data": {
            "desc": "",
            "outputs": outputs,
            "selected": False,
            "title": "출력",
            "type": "end",
        },
        "height": 120,
        "id": node_id,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "type": "custom",
        "width": 242,
    }


def edge(source: str, target: str, src_type: str = "llm", tgt_type: str = "llm") -> dict:
    return {
        "data": {"sourceType": src_type, "targetType": tgt_type},
        "id": f"{source}-to-{target}",
        "source": source,
        "sourceHandle": "source",
        "target": target,
        "targetHandle": "target",
        "type": "custom",
        "zIndex": 0,
    }


def wrap_workflow(name: str, nodes: list, edges: list) -> dict:
    return {
        "app": {
            "description": "AIA SAM 상담 분류 워크플로우",
            "icon": "\U0001f4cb",
            "icon_background": "#D1E0FF",
            "mode": "workflow",
            "name": name,
            "use_icon_as_answer_icon": False,
        },
        "kind": "app",
        "version": "0.4.0",
        "workflow": {
            "conversation_variables": [],
            "environment_variables": [],
            "graph": {
                "edges": edges,
                "nodes": nodes,
            },
        },
    }


# ============================================================
# 모드별 워크플로우 생성
# ============================================================

def gen_separate(version: str, model_name: str, provider: str, temp: float, top_p: float) -> dict:
    """대/중/소 독립 3회 호출 워크플로우"""
    p_대 = load_prompt("대분류", version)
    p_중 = load_prompt("중분류", version)
    p_소 = load_prompt("소분류", version)

    stt_var = [{"label": "STT 텍스트", "max_length": 0, "required": True, "type": "paragraph", "variable": "stt_text"}]

    nodes = [
        start_node(stt_var, 80, 300),
        llm_node("llm_대", "대분류", p_대, "{{#start.stt_text#}}", model_name, provider, temp, top_p, 100, 400, 100),
        llm_node("llm_중", "중분류", p_중, "{{#start.stt_text#}}", model_name, provider, temp, top_p, 100, 400, 350),
        llm_node("llm_소", "소분류", p_소, "{{#start.stt_text#}}", model_name, provider, temp, top_p, 100, 400, 600),
        end_node("end", [
            {"value_selector": ["llm_대", "text"], "variable": "대분류"},
            {"value_selector": ["llm_중", "text"], "variable": "중분류"},
            {"value_selector": ["llm_소", "text"], "variable": "소분류"},
        ], 750, 300),
    ]

    edges_list = [
        edge("start", "llm_대", "start", "llm"),
        edge("start", "llm_중", "start", "llm"),
        edge("start", "llm_소", "start", "llm"),
        edge("llm_대", "end", "llm", "end"),
        edge("llm_중", "end", "llm", "end"),
        edge("llm_소", "end", "llm", "end"),
    ]

    return wrap_workflow(f"SAM 분류 (separate {version})", nodes, edges_list)


def gen_hierarchy(version: str, model_name: str, provider: str, temp: float, top_p: float) -> dict:
    """대→중→소 순차 전달 워크플로우"""
    p_대 = load_prompt("대분류", version)
    p_중 = load_prompt("중분류", version)
    p_소 = load_prompt("소분류", version)

    stt_var = [{"label": "STT 텍스트", "max_length": 0, "required": True, "type": "paragraph", "variable": "stt_text"}]

    user_중 = "이 상담의 대분류: {{#llm_대.text#}}\n\n아래 STT 텍스트의 중분류를 판단하세요. 카테고리명만 출력하세요.\n\nSTT 텍스트:\n{{#start.stt_text#}}"
    user_소 = "이 상담의 대분류: {{#llm_대.text#}}, 중분류: {{#llm_중.text#}}\n\n아래 STT 텍스트의 소분류를 판단하세요. 카테고리명만 출력하세요. (없으면 \"없음\")\n\nSTT 텍스트:\n{{#start.stt_text#}}"

    nodes = [
        start_node(stt_var, 80, 300),
        llm_node("llm_대", "대분류", p_대, "{{#start.stt_text#}}", model_name, provider, temp, top_p, 100, 400, 300),
        llm_node("llm_중", "중분류 (대분류 참조)", p_중, user_중, model_name, provider, temp, top_p, 100, 750, 300),
        llm_node("llm_소", "소분류 (대+중 참조)", p_소, user_소, model_name, provider, temp, top_p, 100, 1100, 300),
        end_node("end", [
            {"value_selector": ["llm_대", "text"], "variable": "대분류"},
            {"value_selector": ["llm_중", "text"], "variable": "중분류"},
            {"value_selector": ["llm_소", "text"], "variable": "소분류"},
        ], 1450, 300),
    ]

    edges_list = [
        edge("start", "llm_대", "start", "llm"),
        edge("llm_대", "llm_중", "llm", "llm"),
        edge("llm_중", "llm_소", "llm", "llm"),
        edge("llm_소", "end", "llm", "end"),
    ]

    return wrap_workflow(f"SAM 분류 (hierarchy {version})", nodes, edges_list)


def gen_integrated(version: str, model_name: str, provider: str, temp: float, top_p: float) -> dict:
    """통합 프롬프트 1회 호출 워크플로우"""
    p_통합 = load_prompt("통합", version)

    stt_var = [{"label": "STT 텍스트", "max_length": 0, "required": True, "type": "paragraph", "variable": "stt_text"}]

    parse_code = '''import re

def main(raw_output: str) -> dict:
    raw_output = re.sub(r"<think>.*?</think>", "", raw_output, flags=re.DOTALL).strip()
    result = {"대분류": "", "중분류": "", "소분류": ""}
    for line in raw_output.split("\\n"):
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, val = line.partition(":")
        val = re.sub(r\'[\\[\\]"\\'.\\'\\`]\', "", val).strip()
        if "대분류" in key:
            result["대분류"] = val
        elif "중분류" in key:
            result["중분류"] = val
        elif "소분류" in key:
            result["소분류"] = val
    return result
'''

    nodes = [
        start_node(stt_var, 80, 300),
        llm_node("llm_통합", "통합 분류", p_통합, "{{#start.stt_text#}}", model_name, provider, temp, top_p, 400, 400, 300),
        code_node(
            "parse", "결과 파싱", parse_code,
            inputs={"raw_output": ["llm_통합", "text"]},
            outputs={"대분류": {"type": "string"}, "중분류": {"type": "string"}, "소분류": {"type": "string"}},
            x=750, y=300,
        ),
        end_node("end", [
            {"value_selector": ["parse", "대분류"], "variable": "대분류"},
            {"value_selector": ["parse", "중분류"], "variable": "중분류"},
            {"value_selector": ["parse", "소분류"], "variable": "소분류"},
        ], 1100, 300),
    ]

    edges_list = [
        edge("start", "llm_통합", "start", "llm"),
        edge("llm_통합", "parse", "llm", "code"),
        edge("parse", "end", "code", "end"),
    ]

    return wrap_workflow(f"SAM 분류 (integrated {version})", nodes, edges_list)


# ============================================================
# if-else 노드 빌더
# ============================================================

def ifelse_node(node_id: str, title: str, variable_selector: list, value: str, x: int, y: int) -> dict:
    """조건 분기 노드. variable == value 이면 true 분기."""
    return {
        "data": {
            "conditions": [
                {
                    "comparison_operator": "is",
                    "id": f"{node_id}-cond",
                    "value": value,
                    "variable_selector": variable_selector,
                }
            ],
            "desc": "",
            "logical_operator": "and",
            "selected": False,
            "title": title,
            "type": "if-else",
        },
        "height": 120,
        "id": node_id,
        "position": {"x": x, "y": y},
        "positionAbsolute": {"x": x, "y": y},
        "selected": False,
        "type": "custom",
        "width": 242,
    }


def edge_ifelse(source: str, target: str, handle: str, tgt_type: str = "llm") -> dict:
    """if-else 분기 엣지. handle: 'true' 또는 'false'."""
    return {
        "data": {"sourceType": "if-else", "targetType": tgt_type},
        "id": f"{source}-{handle}-to-{target}",
        "source": source,
        "sourceHandle": handle,
        "target": target,
        "targetHandle": "target",
        "type": "custom",
        "zIndex": 0,
    }


# ============================================================
# 통합 워크플로우 (mode 변수로 분기)
# ============================================================

def gen_unified(version: str, model_name: str, provider: str, temp: float, top_p: float) -> dict:
    """
    단일 워크플로우에서 mode 변수로 3가지 경로 분기:
      - integrated: llm_통합 → parse → end
      - separate/hierarchy: llm_대 → code(중입력) → llm_중 → code(소입력) → llm_소 → end
        (hierarchy이면 이전 결과를 user prompt에 포함, separate이면 stt만)
    """
    p_대 = load_prompt("대분류", version)
    p_중 = load_prompt("중분류", version)
    p_소 = load_prompt("소분류", version)
    p_통합 = load_prompt("통합", version)

    # --- 입력 변수 ---
    stt_var = [
        {"label": "STT 텍스트", "max_length": 0, "required": True, "type": "paragraph", "variable": "stt_text"},
        {"label": "모드", "max_length": 48, "required": True, "type": "select",
         "options": ["separate", "hierarchy", "integrated"], "variable": "mode"},
    ]

    # --- 코드: 중분류 입력 구성 ---
    code_build_jung = '''def main(mode: str, pred_dae: str, stt_text: str) -> dict:
    if mode == "hierarchy":
        msg = f"이 상담의 대분류: {pred_dae}\\n\\n아래 STT 텍스트의 중분류를 판단하세요. 카테고리명만 출력하세요.\\n\\nSTT 텍스트:\\n{stt_text}"
        return {"user_msg": msg}
    else:
        return {"user_msg": stt_text}
'''

    # --- 코드: 소분류 입력 구성 ---
    code_build_so = '''def main(mode: str, pred_dae: str, pred_jung: str, stt_text: str) -> dict:
    if mode == "hierarchy":
        msg = f"이 상담의 대분류: {pred_dae}, 중분류: {pred_jung}\\n\\n아래 STT 텍스트의 소분류를 판단하세요. 카테고리명만 출력하세요. (없으면 \\"없음\\")\\n\\nSTT 텍스트:\\n{stt_text}"
        return {"user_msg": msg}
    else:
        return {"user_msg": stt_text}
'''

    # --- 코드: 통합 출력 파싱 ---
    code_parse = '''import re

def main(raw_output: str) -> dict:
    raw_output = re.sub(r"<think>.*?</think>", "", raw_output, flags=re.DOTALL).strip()
    result = {"pred_dae": "", "pred_jung": "", "pred_so": ""}
    for line in raw_output.split("\\n"):
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, val = line.partition(":")
        val = re.sub(r\'[\\\\[\\\\]"\\'.\\'\\\\`]\', "", val).strip()
        if "대분류" in key:
            result["pred_dae"] = val
        elif "중분류" in key:
            result["pred_jung"] = val
        elif "소분류" in key:
            result["pred_so"] = val
    return result
'''

    # --- 노드 배치 ---
    nodes = [
        # Start
        start_node(stt_var, 80, 350),

        # 분기: integrated 인가?
        ifelse_node("check_mode", "모드 분기", ["start", "mode"], "integrated", 400, 350),

        # === integrated 경로 (위쪽) ===
        llm_node("llm_통합", "통합 분류", p_통합, "{{#start.stt_text#}}",
                 model_name, provider, temp, top_p, 400, 700, 100),
        code_node("parse_통합", "통합 결과 파싱", code_parse,
                  inputs={"raw_output": ["llm_통합", "text"]},
                  outputs={"pred_dae": {"type": "string"}, "pred_jung": {"type": "string"}, "pred_so": {"type": "string"}},
                  x=1050, y=100),
        end_node("end_통합", [
            {"value_selector": ["parse_통합", "pred_dae"], "variable": "대분류"},
            {"value_selector": ["parse_통합", "pred_jung"], "variable": "중분류"},
            {"value_selector": ["parse_통합", "pred_so"], "variable": "소분류"},
        ], 1400, 100),

        # === separate/hierarchy 경로 (아래쪽) ===
        llm_node("llm_대", "대분류", p_대, "{{#start.stt_text#}}",
                 model_name, provider, temp, top_p, 100, 700, 550),

        code_node("build_jung", "중분류 입력 구성", code_build_jung,
                  inputs={
                      "mode": ["start", "mode"],
                      "pred_dae": ["llm_대", "text"],
                      "stt_text": ["start", "stt_text"],
                  },
                  outputs={"user_msg": {"type": "string"}},
                  x=1050, y=550),

        llm_node("llm_중", "중분류", p_중, "{{#build_jung.user_msg#}}",
                 model_name, provider, temp, top_p, 100, 1400, 550),

        code_node("build_so", "소분류 입력 구성", code_build_so,
                  inputs={
                      "mode": ["start", "mode"],
                      "pred_dae": ["llm_대", "text"],
                      "pred_jung": ["llm_중", "text"],
                      "stt_text": ["start", "stt_text"],
                  },
                  outputs={"user_msg": {"type": "string"}},
                  x=1750, y=550),

        llm_node("llm_소", "소분류", p_소, "{{#build_so.user_msg#}}",
                 model_name, provider, temp, top_p, 100, 2100, 550),

        end_node("end_분리", [
            {"value_selector": ["llm_대", "text"], "variable": "대분류"},
            {"value_selector": ["llm_중", "text"], "variable": "중분류"},
            {"value_selector": ["llm_소", "text"], "variable": "소분류"},
        ], 2450, 550),
    ]

    # --- 엣지 ---
    edges_list = [
        # start → 분기
        edge("start", "check_mode", "start", "if-else"),

        # integrated 경로 (true 분기)
        edge_ifelse("check_mode", "llm_통합", "true", "llm"),
        edge("llm_통합", "parse_통합", "llm", "code"),
        edge("parse_통합", "end_통합", "code", "end"),

        # separate/hierarchy 경로 (false 분기)
        edge_ifelse("check_mode", "llm_대", "false", "llm"),
        edge("llm_대", "build_jung", "llm", "code"),
        edge("build_jung", "llm_중", "code", "llm"),
        edge("llm_중", "build_so", "llm", "code"),
        edge("build_so", "llm_소", "code", "llm"),
        edge("llm_소", "end_분리", "llm", "end"),
    ]

    return wrap_workflow(f"SAM 분류 (unified {version})", nodes, edges_list)


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Dify 워크플로우 DSL 생성기")
    parser.add_argument("--mode", choices=["separate", "hierarchy", "integrated", "unified", "all"], default="unified")
    parser.add_argument("--prompt-version", default="v1")
    parser.add_argument("--model-name", default="Qwen3.5-35B-A3B")
    parser.add_argument("--provider", default="langgenius/openai_api_compatible/openai_api_compatible")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--top-p", type=float, default=0.8)
    args = parser.parse_args()

    generators = {
        "separate": gen_separate,
        "hierarchy": gen_hierarchy,
        "integrated": gen_integrated,
        "unified": gen_unified,
    }

    if args.mode == "all":
        modes = list(generators.keys())
    else:
        modes = [args.mode]

    for mode in modes:
        wf = generators[mode](args.prompt_version, args.model_name, args.provider, args.temperature, args.top_p)
        filename = f"sam_{mode}_{args.prompt_version}.yml"
        filepath = OUTPUT_DIR / filename

        with open(filepath, "w", encoding="utf-8") as f:
            yaml.dump(wf, f, allow_unicode=True, default_flow_style=False, sort_keys=False, width=200)

        size_kb = filepath.stat().st_size / 1024
        print(f"  {filename} ({size_kb:.0f}KB)")

    print(f"\n  Dify에서 '앱 가져오기' -> YML 파일 선택으로 import하세요.")
    print(f"  import 후 모델 설정(API endpoint)을 확인하세요.")


if __name__ == "__main__":
    main()
