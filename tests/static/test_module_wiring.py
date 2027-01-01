"""그룹 간 모듈 연결 및 순환 참조 점검 테스트 (STA-08, DEP-02-03).

- envs/prod/*.tf의 module 호출 그래프에 순환이 없는지 확인(STA-08-01)
- 계층 방향(network -> iam·storage -> compute·database -> cdn·deploy -> obs·params) 준수 확인
  - 이슈 #209 문구("network -> iam·params·storage·compute·database -> cdn·deploy")와 다른 점
    1) compute는 iam output(instance profile)을 참조하므로 iam보다 위 계층임
    2) obs는 compute·database output을, params는 compute·database·cdn·deploy output을 참조해 cdn·deploy보다 위 계층임
- compute·deploy가 다른 그룹 output으로만 참조하는지 확인(STA-08-02, DEP-02-03)
- modules/·envs/prod/*.tf에 자원 ID·계정 ID·ELB·CloudFront 도메인·리터럴 DNS가 없는지 확인(STA-08-02)
  - imports_*.tf는 import 절차상 id 조립이 허용되어 제외함(docs/guides/import-procedure.md 1-1절: 자원 ID는 그룹 값 또는 data source로 받음)
- IAM-03 P7(SSM 파라미터 값을 관리 자원 속성에서 가져옴) 검사
- 구 register-ssm-params.sh를 참조하지 않는지 확인(IAM-03-04)
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROD_DIR = ROOT / "envs" / "prod"

# STA-08-01 계층 순서: 낮은 계층에서 높은 계층으로의 참조(역방향) 및 동일 계층 간 순환을 금지
MODULE_LAYERS: dict[str, int] = {
    "network": 0,
    "iam": 1,
    "storage": 1,
    "compute": 2,
    "database": 2,
    "cdn": 3,
    "deploy": 3,
    "obs": 4,
    "params": 4,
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


def test_attendance_bucket_name_matches_iam_policy():
    """출결 증빙 버킷 이름과 EC2 롤 정책의 ARN이 같다(#350). 같은 계층이라 output으로 연결하지 못해 여기서 검사함."""
    name = re.search(r'^\s*attendance_bucket_name\s*=\s*"([^"]+)"', _extract_module_blocks()["storage"], re.MULTILINE).group(1)
    policies = _strip_hcl_comments((ROOT / "modules" / "iam" / "policies.tf").read_text(encoding="utf-8"))
    block = re.search(r"^    ec2_s3_attendance = \{\n(.*?)^    \}\n", policies, re.MULTILINE | re.DOTALL).group(1)
    # 객체 권한은 /* ARN, ListBucket은 버킷 ARN이어야 동작함
    pairs = re.findall(r'Action\s*=\s*(\[[^\]]*\]|"[^"]*")\s*Effect\s*=\s*"Allow"\s*Resource\s*=\s*"([^"]+)"', block)
    assert {resource: set(re.findall(r'"([^"]+)"', action)) for action, resource in pairs} == {
        f"arn:aws:s3:::{name}/*": {"s3:GetObject", "s3:PutObject", "s3:DeleteObject"},
        f"arn:aws:s3:::{name}": {"s3:ListBucket"},
    }
    assert re.search(r'^\s*ec2_s3_attendance\s*=\s*\{ role = "ec2", policy_arn = aws_iam_policy\.this\["ec2_s3_attendance"\]\.arn \}', policies, re.MULTILINE)


def test_sta08_obs_ec2_names_references_compute_output():
    """obs의 ec2_names 인자가 compute output을 참조한다(STA-08-02). 주석에 있는 참조는 세지 않음."""
    obs = _extract_module_blocks()["obs"]
    assert re.search(r"^\s*ec2_names\s*=\s*module\.compute\.ec2_names\s*$", obs, re.MULTILINE)
    # output이 EC2 자원을 참조하면 obs만 apply할 때 compute 자원이 plan에 들어와 apply-group.sh가 멈춤
    outputs = (ROOT / "modules" / "compute" / "outputs.tf").read_text(encoding="utf-8")
    assert "value       = { for k, v in var.instances : k => v.name }" in outputs


def test_sta08_obs_db_identifier_references_database_output():
    """obs의 RDS 식별자가 database output을 참조하고, 그 output은 자원 대신 입력값을 쓴다(#312). 이유는 위 테스트와 같음."""
    obs = _extract_module_blocks()["obs"]
    assert re.search(r"^\s*db_instance_identifier\s*=\s*module\.database\.db_instance_identifier\s*$", obs, re.MULTILINE)
    outputs = (ROOT / "modules" / "database" / "outputs.tf").read_text(encoding="utf-8")
    assert re.search(r"^\s*value\s*=\s*var\.instance\.identifier\s*$", outputs, re.MULTILINE)


def test_sta08_obs_alb_suffixes_reference_compute_outputs():
    """obs의 ALB ARN 접미사가 compute output을 참조하고, 대시보드가 ALB를 이름으로 조회하지 않는다(#212)."""
    obs = _extract_module_blocks()["obs"]
    for name, output in (("alb_arn_suffix", "alb_arn_suffix"), ("alb_target_group_arn_suffix", "target_group_arn_suffix")):
        assert re.search(rf"^\s*{name}\s*=\s*module\.compute\.{output}\s*$", obs, re.MULTILINE), name
    dashboard = (ROOT / "modules" / "obs" / "dashboard.tf").read_text(encoding="utf-8")
    assert 'data "aws_lb' not in _strip_hcl_comments(dashboard)


def test_sta08_no_legacy_register_ssm_script_referenced_in_code():
    """구 register-ssm-params.sh를 Terraform 코드나 실행 스크립트에서 참조하지 않는다(IAM-03-04)."""
    for folder in ("bootstrap", "envs", "modules", "scripts"):
        for path in sorted((ROOT / folder).rglob("*")):
            if not path.is_file() or path.suffix not in {".tf", ".py", ".sh"}:
                continue
            if path.name == "register-ssm-params.sh":  # 자기 파일의 사용법 주석은 참조가 아님(scripts/season/ 보관본, #266)
                continue
            text = path.read_text(encoding="utf-8")
            assert "register-ssm-params.sh" not in text, f"구 스크립트 참조 발견: {path.relative_to(ROOT)}"


# STA-08-02 하드코딩 검사. 주석을 뺀 코드에서 아래 패턴을 찾는다
_HARDCODE_PATTERNS: dict[str, re.Pattern[str]] = {
    "자원 ID": re.compile(r"\b(?:i|sg|subnet|vpc|vol|eni|eipalloc|eipassoc|ami|rtb|igw|nat|acl|snap)-[0-9a-f]{8,17}\b"),
    "계정 ID": re.compile(r"(?<![0-9A-Za-z])[0-9]{12}(?![0-9A-Za-z])"),
    "ELB 도메인": re.compile(r"[A-Za-z0-9.-]+\.elb\.[A-Za-z0-9.-]*amazonaws\.com"),
    "CloudFront 도메인": re.compile(r"\b[a-z0-9]+\.cloudfront\.net\b"),
    "CloudFront 배포 ID": re.compile(r"\bE[0-9A-Z]{12,13}\b"),
    # 리터럴 DNS. AWS 서비스 주소(*.amazonaws.com)와 OIDC 발급자 도메인은 자원 주소가 아니라 제외
    "리터럴 DNS": re.compile(
        r"(?<![\w.-])(?!(?:[\w-]+\.)*(?:amazonaws\.com|githubusercontent\.com))[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|kr|co\.kr)(?![\w-])"
    ),
}

# 허용 목록: (저장소 기준 경로, 일치한 문자열). 근거는 해당 코드의 주석에 적음
HARDCODE_ALLOWLIST: set[tuple[str, str]] = {
    # 도메인 이름을 정하는 곳(local.cdn_domain_name). 다른 파일은 이 local을 참조함
    ("envs/prod/cdn.tf", "bigdataboaz.com"),
}


def _hardcode_scan_files(root: Path = ROOT) -> list[Path]:
    """modules/**/*.tf와 envs/prod/*.tf(imports_*.tf 제외)."""
    files = list((root / "modules").rglob("*.tf"))
    files += [p for p in (root / "envs" / "prod").glob("*.tf") if not p.name.startswith("imports_")]
    return sorted(files)


def _find_hardcoded(files: list[Path], root: Path = ROOT) -> list[str]:
    found: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        code = _strip_hcl_comments(path.read_text(encoding="utf-8"))
        for label, pattern in _HARDCODE_PATTERNS.items():
            for m in pattern.finditer(code):
                if (rel, m.group(0)) not in HARDCODE_ALLOWLIST:
                    found.append(f"{rel}: {label} {m.group(0)}")
    return found


def test_sta08_no_hardcoded_ids_or_dns_in_modules_and_envs():
    """코드에 직접 적은 자원 ID·계정 ID·ELB·CloudFront 도메인·DNS가 없다(STA-08-02)."""
    files = _hardcode_scan_files()
    assert files, "검사 대상 .tf 파일이 없음"
    assert _find_hardcoded(files) == []


@pytest.mark.parametrize(
    "literal",
    [
        # 민감 정보 검사(scripts/check-sensitive.sh)에 걸리지 않게 조각을 이어 붙여 만듦(test_plan_summary.py와 같은 방식)
        '"' + "i-" + "0a" * 8 + "1" + '"',
        '"' + "subnet-" + "0a" * 8 + "1" + '"',
        '"' + "1234" * 3 + '"',
        '"' + "my-alb-" + "1234567890" + ".ap-northeast-2." + "elb.amazonaws.com" + '"',
        '"' + "d111111abcdef8" + ".cloudfront.net" + '"',
        '"' + "E" + "2ABCDEF3GHIJ" + '"',
        '"https://example.bigdataboaz.com/health"',
    ],
)
def test_sta08_hardcode_scan_detects_injected_literal(tmp_path, literal):
    """검사기가 실제로 하드코딩을 잡는지 확인한다. 주석 안의 값은 무시한다."""
    (tmp_path / "x.tf").write_text(f"locals {{\n  v = {literal}\n}}\n", encoding="utf-8")
    assert _find_hardcoded([tmp_path / "x.tf"], tmp_path)
    (tmp_path / "x.tf").write_text(f"locals {{\n  # v = {literal}\n}}\n", encoding="utf-8")
    assert _find_hardcoded([tmp_path / "x.tf"], tmp_path) == []


def test_P7_ssm_param_values_come_from_managed_resource_attributes():
    """Feature: product-infra-migration, Property 7: SSM 파라미터 값은 관리 자원 속성에서 가져온다(IAM-03-03).

    값을 고정 문자열로 두거나 ignore_changes로 막지 않고, params 모듈 호출이
    2차 그룹(compute·database·cdn·deploy) output을 받는다.
    """
    params_main = _strip_hcl_comments((ROOT / "modules" / "params" / "main.tf").read_text(encoding="utf-8"))
    assert "ignore_changes" not in params_main, "params 모듈이 value를 ignore_changes로 막고 있음"
    assert not re.search(r'\bvalue\s*=\s*"', params_main), "params 모듈 value가 고정 문자열임"

    params_call = _extract_module_blocks()["params"]
    for group in ("compute", "database", "cdn", "deploy"):
        assert f"module.{group}." in params_call, f"params 값 출처에 {group} output이 없음"


def test_api_target_group_health_check_timing():
    """대상 그룹 헬스체크는 10초 간격, 2번 실패로 제외함(#359). timeout은 간격보다 짧아야 함."""
    lb = _strip_hcl_comments((ROOT / "modules" / "compute" / "lb.tf").read_text(encoding="utf-8"))
    values = {k: int(v) for k, v in re.findall(r"\b(interval|timeout|healthy_threshold|unhealthy_threshold)\s*=\s*(\d+)", lb)}
    assert values == {"interval": 10, "timeout": 5, "healthy_threshold": 2, "unhealthy_threshold": 2}
