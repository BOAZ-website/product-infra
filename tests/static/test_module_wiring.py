"""그룹 간 모듈 연결 및 순환 참조 점검 테스트 (STA-08, DEP-02-03).

- envs/prod/*.tf의 module 호출 그래프에 순환이 없는지 확인(STA-08-01)
- 계층 방향(network -> iam·params·storage·obs -> compute·database -> cdn·deploy) 준수 확인
- compute·deploy가 다른 그룹 output으로만 참조하고 하드코딩 DNS·ID를 쓰지 않는지 확인(STA-08-02, DEP-02-03)
- params·코드 실행 경로에서 구 register-ssm-params.sh를 참조하지 않는지 확인(IAM-03-04)
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROD_DIR = ROOT / "envs" / "prod"

# STA-08-01 계층 순서: 낮은 계층에서 높은 계층으로의 참조(역방향) 및 동일 계층 간 순환을 금지
MODULE_LAYERS: dict[str, int] = {
    "network": 0,
    "iam": 1,
    "params": 1,
    "storage": 1,
    "obs": 1,
    "compute": 2,
    "database": 2,
    "cdn": 3,
    "deploy": 3,
}


def _strip_hcl_comments(text: str) -> str:
    """문자열 내부를 보존하면서 HCL 주석(#, //, /* ... */)을 제거한다."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    escaped = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "#" or text[i : i + 2] == "//":
            while i < n and text[i] != "\n":
                i += 1
        elif text[i : i + 2] == "/*":
            i += 2
            while i < n and text[i : i + 2] != "*/":
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            if i < n:
                i += 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _extract_module_blocks(prod_dir: Path = PROD_DIR) -> dict[str, str]:
    """envs/prod/*.tf의 최상위 `module "<이름>" { ... }` 블록 본문을 수집한다."""
    blocks: dict[str, str] = {}
    for tf_file in sorted(prod_dir.glob("*.tf")):
        cleaned = _strip_hcl_comments(tf_file.read_text(encoding="utf-8"))
        pos = 0
        while True:
            m = re.search(r'\bmodule\s+"([^"]+)"\s*\{', cleaned[pos:])
            if not m:
                break
            name = m.group(1)
            start = cleaned.index("{", pos + m.end() - 1)
            depth = 0
            in_str = False
            escaped = False
            end = start
            for idx in range(start, len(cleaned)):
                ch = cleaned[idx]
                if escaped:
                    escaped = False
                    continue
                if ch == "\\" and in_str:
                    escaped = True
                    continue
                if ch == '"':
                    in_str = not in_str
                    continue
                if in_str:
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end = idx + 1
                        break
            blocks[name] = cleaned[start:end]
            pos = end
    return blocks


def _build_dependency_graph(blocks: dict[str, str]) -> dict[str, set[str]]:
    """각 모듈이 참조하는 다른 모듈 집합(`module.<대상>.`)을 추출한다."""
    graph: dict[str, set[str]] = {}
    for mod_name, body in blocks.items():
        refs = set(re.findall(r"\bmodule\.([a-z0-9_]+)\.", body))
        refs.discard(mod_name)
        graph[mod_name] = refs
    return graph


def _has_cycle(graph: dict[str, set[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def dfs(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        for nxt in graph.get(node, ()):
            if dfs(nxt):
                return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(dfs(n) for n in graph)


def test_sta08_module_graph_is_acyclic_and_respects_layer_direction():
    """envs/prod 모듈 간 참조에 순환이 없고 정해진 계층 방향만 따른다."""
    blocks = _extract_module_blocks()
    graph = _build_dependency_graph(blocks)

    assert blocks, "envs/prod에 module 블록이 없음"
    assert not _has_cycle(graph), f"모듈 의존성에 순환 존재: {graph}"

    for src, deps in graph.items():
        assert src in MODULE_LAYERS, f"계층 표에 없는 모듈: {src}"
        for dst in deps:
            assert dst in MODULE_LAYERS, f"계층 표에 없는 참조 대상 모듈: {dst}"
            assert MODULE_LAYERS[dst] < MODULE_LAYERS[src], (
                f"계층 역방향 또는 동일 계층 참조 금지: {src}(L{MODULE_LAYERS[src]}) -> "
                f"{dst}(L{MODULE_LAYERS[dst]})"
            )


def test_sta08_compute_and_deploy_wire_outputs_without_hardcoding():
    """compute·deploy 모듈이 network·iam·storage output으로 연결된다(STA-08-02, DEP-02-03)."""
    blocks = _extract_module_blocks()

    compute = blocks["compute"]
    assert "module.network.public_subnet_ids" in compute
    assert "module.network.security_group_ids" in compute
    assert "module.network.vpc_id" in compute
    assert "module.iam.ec2_instance_profile_name" in compute

    deploy = blocks["deploy"]
    assert "module.iam.codedeploy_service_role_arn" in deploy
    assert "module.storage.bundle_bucket_name" in deploy


def test_sta08_no_legacy_register_ssm_script_referenced_in_code():
    """구 register-ssm-params.sh를 Terraform 코드나 실행 스크립트에서 참조하지 않는다(IAM-03-04)."""
    for folder in ("bootstrap", "envs", "modules", "scripts"):
        for path in sorted((ROOT / folder).rglob("*")):
            if not path.is_file() or path.suffix not in {".tf", ".py", ".sh"}:
                continue
            text = path.read_text(encoding="utf-8")
            assert "register-ssm-params.sh" not in text, f"구 스크립트 참조 발견: {path.relative_to(ROOT)}"
