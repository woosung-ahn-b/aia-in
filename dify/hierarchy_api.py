"""
하이어라키 분류용 Mock API (테스트용)

hierarchy_full.json을 읽어 대분류/중분류/소분류 목록을 반환합니다.
추후 실제 API로 대체 예정.

사용:
    from hierarchy_api import HierarchyAPI
    api = HierarchyAPI()
    api.get_대분류_list()           # 42개 대분류 + 정의
    api.get_중소_list("변경관련")    # 해당 대분류 하위 전체 경로 + 정의
    api.get_중분류_list("변경관련")  # 해당 대분류 하위 중분류만 + 정의
    api.get_소분류_list("변경관련", "납입방법")  # 해당 중분류 하위 소분류 + 정의
"""

import json
from pathlib import Path


class HierarchyAPI:
    """하이어라키 데이터 조회 (hierarchy_full.json 기반)"""

    def __init__(self, data_path: str = None):
        if data_path is None:
            data_path = Path(__file__).parent.parent / "classification" / "hierarchy_full.json"
        with open(data_path, "r", encoding="utf-8") as f:
            self.data = json.load(f)

    def get_대분류_list(self) -> list[dict]:
        """
        42개 대분류 목록 + 대표 정의 반환.
        반환: [{"name": "변경관련", "definition": "...", "중분류_count": 7}, ...]
        """
        result = []
        for dae, jungs in sorted(self.data.items()):
            # 첫 번째 정의를 대표로 사용
            defn = ""
            for jung_data in jungs.values():
                for d in jung_data.values():
                    if d:
                        defn = d
                        break
                if defn:
                    break
            result.append({
                "name": dae,
                "definition": defn,
                "jung_count": len(jungs),
            })
        return result

    def get_대분류_prompt(self) -> str:
        """LLM 프롬프트용 대분류 목록 텍스트 생성"""
        items = self.get_대분류_list()
        lines = []
        for i, item in enumerate(items, 1):
            defn = item["definition"][:100] if item["definition"] else "(정의 없음)"
            lines.append(f"{i}. {item['name']} (하위 {item['jung_count']}개)")
            lines.append(f"   {defn}")
        return "\n".join(lines)

    def get_중소_list(self, dae: str) -> list[dict]:
        """
        특정 대분류의 전체 [중분류 > 소분류 + 정의] 경로 반환.
        반환: [{"jung": "납입방법", "so": "카드", "definition": "..."}, ...]
        """
        if dae not in self.data:
            return []

        result = []
        for jung, so_data in sorted(self.data[dae].items()):
            for so, defn in sorted(so_data.items()):
                result.append({
                    "jung": jung,
                    "so": so,
                    "definition": defn or "",
                })
        return result

    def get_중소_prompt(self, dae: str) -> str:
        """LLM 프롬프트용 중+소분류 경로 목록 텍스트 생성"""
        items = self.get_중소_list(dae)
        if not items:
            return f"(대분류 '{dae}'에 해당하는 중분류가 없습니다)"

        lines = []
        for i, item in enumerate(items, 1):
            so_part = f" > {item['so']}" if item["so"] != "없음" else ""
            defn = item["definition"][:100] if item["definition"] else "(정의 없음)"
            lines.append(f"{i}. [{item['jung']}{so_part}]")
            lines.append(f"   {defn}")
        return "\n".join(lines)

    def get_중분류_list(self, dae: str) -> list[dict]:
        """
        특정 대분류의 중분류만 반환 (소분류 제외, 중복 제거).
        반환: [{"name": "납입방법", "definition": "...", "so_count": 4}, ...]
        """
        if dae not in self.data:
            return []

        result = []
        for jung, so_data in sorted(self.data[dae].items()):
            # 첫 번째 정의를 대표로
            defn = next((d for d in so_data.values() if d), "") or ""
            so_count = sum(1 for k in so_data if k != "없음")
            result.append({
                "name": jung,
                "definition": defn,
                "so_count": so_count,
            })
        return result

    def get_중분류_prompt(self, dae: str) -> str:
        """LLM 프롬프트용 중분류 목록 텍스트 생성"""
        items = self.get_중분류_list(dae)
        if not items:
            return f"(대분류 '{dae}'에 해당하는 중분류가 없습니다)"

        lines = []
        for i, item in enumerate(items, 1):
            defn = item["definition"][:100] if item["definition"] else "(정의 없음)"
            so_info = f" [소분류 {item['so_count']}개]" if item["so_count"] > 0 else ""
            lines.append(f"{i}. {item['name']}{so_info}")
            lines.append(f"   {defn}")
        return "\n".join(lines)

    def get_소분류_list(self, dae: str, jung: str) -> list[dict]:
        """
        특정 대분류>중분류의 소분류 목록 반환.
        반환: [{"name": "카드", "definition": "..."}, ...] 또는 빈 리스트 (소분류 없으면)
        """
        if dae not in self.data or jung not in self.data[dae]:
            return []

        result = []
        for so, defn in sorted(self.data[dae][jung].items()):
            if so != "없음":
                result.append({
                    "name": so,
                    "definition": defn or "",
                })
        return result

    def get_소분류_prompt(self, dae: str, jung: str) -> str:
        """LLM 프롬프트용 소분류 목록 텍스트 생성"""
        items = self.get_소분류_list(dae, jung)
        if not items:
            return ""  # 소분류 없음 = LLM 호출 불필요

        lines = []
        for i, item in enumerate(items, 1):
            defn = item["definition"][:100] if item["definition"] else "(정의 없음)"
            lines.append(f"{i}. {item['name']}")
            lines.append(f"   {defn}")
        return "\n".join(lines)

    def has_소분류(self, dae: str, jung: str) -> bool:
        """해당 중분류에 소분류 경로가 있는지 확인"""
        return len(self.get_소분류_list(dae, jung)) > 0

    def validate(self, dae: str, jung: str, so: str = "없음") -> bool:
        """대>중>소 조합이 유효한지 검증"""
        if dae not in self.data:
            return False
        if jung not in self.data[dae]:
            return False
        if so != "없음" and so not in self.data[dae][jung]:
            return False
        return True


if __name__ == "__main__":
    api = HierarchyAPI()

    print(f"=== 대분류 ({len(api.data)}개) ===")
    print(api.get_대분류_prompt()[:500])

    print(f"\n=== 변경관련 > 중소 경로 ===")
    print(api.get_중소_prompt("변경관련")[:500])

    print(f"\n=== 변경관련 > 중분류만 ===")
    print(api.get_중분류_prompt("변경관련"))

    print(f"\n=== 변경관련 > 납입방법 > 소분류 ===")
    print(api.get_소분류_prompt("변경관련", "납입방법"))

    print(f"\n=== validate ===")
    print(f"  변경관련>납입방법>카드: {api.validate('변경관련', '납입방법', '카드')}")
    print(f"  변경관련>납입방법>없음: {api.validate('변경관련', '납입방법')}")
    print(f"  일반 상담>납입방법>카드: {api.validate('일반 상담', '납입방법', '카드')}")
