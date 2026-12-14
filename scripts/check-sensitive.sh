#!/usr/bin/env bash
#
# 공개 저장소 민감 정보 검사
#   - 모든 파일: 공인 IP 주소, AWS 액세스 키, 개인 키 금지
#   - docs/records/ 밖: AWS 계정 ID, 계정 ID가 들어간 ARN, AWS 자원 ID, IAM 고유 ID, ELB·RDS·CloudFront 엔드포인트, UUID(KMS 키 ID 등) 금지
#
# 사용법:
#   scripts/check-sensitive.sh            # 추적 중인 전체 파일 검사 (CI)
#   scripts/check-sensitive.sh --staged   # 커밋 대기 파일만 검사 (pre-commit)
#
# 규칙 설명: README.md "보안 정보 공개 금지"
#
# 식별자 기준(공인 IP, EC2 DNS, 액세스 키, 계정 ID·ARN, 자원 ID, CloudFront·Route53 ID, IAM 고유 ID, 엔드포인트, UUID)은
# scripts/plan_summary.py _REDACT_PATTERNS(redact(): PR·이슈 댓글 마스킹)와 같다. 한쪽을 고치면 다른 쪽도 함께 고친다.
# 두 기준이 같은지는 tests/static/test_sensitive_redact_parity.py가 검사한다(#194)

set -uo pipefail

# 파일 목록은 NUL 구분(-z)으로 받는다. 기본 출력은 한글·줄바꿈 등 특수 문자가 든 파일명을 따옴표로 감싸 실제 경로와 달라짐
if [ "${1:-}" = "--staged" ]; then
  list_files() { git diff --cached --name-only --diff-filter=ACMR -z; }
else
  list_files() { git ls-files -z; }
fi

read_file() {
  if [ "${MODE:-}" = "--staged" ]; then git show ":$1" 2>/dev/null; else cat "$1" 2>/dev/null; fi
}
MODE="${1:-}"

fail=0
report() { echo "  $1:$2: $3"; fail=1; }

ipv4='([0-9]{1,3}\.){3}[0-9]{1,3}'
placeholder='^((var|local|env|secrets|data|module)\..+|aws_[a-z0-9_]+\..+|x{3,}|\*{3,}|example|examples|placeholder|sensitive|changeme|dummy|redacted)$'
cred_key='(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|client[_-]?secret|private[_-]?key)'
cred_sep="[\"']?[[:space:]]*[:=][[:space:]]*"
cred_quoted='[A-Za-z0-9+/_.@!#%^&*=~:;,?()[:space:]-]'
private_ip='^(10\.|127\.|0\.0\.0\.0|169\.254\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)'

while IFS= read -r -d '' f; do
  [ -f "$f" ] || [ "$MODE" = "--staged" ] || continue

  # 내용을 검사할 수 없는 바이너리(이미지·PDF·압축·오피스 문서)는 올리지 않는다
  case "$f" in
    *.png|*.jpg|*.jpeg|*.gif|*.ico|*.webp|*.pdf|*.zip|*.tar|*.gz|*.7z|*.docx|*.xlsx|*.pptx)
      report "$f" 0 "내용을 검사할 수 없는 바이너리 파일. 이 저장소에는 올리지 않는다(필요하면 노션에 첨부)"
      continue ;;
  esac
  if ! content=$(read_file "$f"); then
    report "$f" 0 "파일을 읽을 수 없어 검사하지 못함(권한·인코딩 확인 필요)"
    continue
  fi

  # 1) 공인 IP (사설 대역·0.0.0.0 제외)
  while IFS= read -r hit; do
    [ -z "$hit" ] && continue
    line=${hit%%:*}; ip=${hit#*:}
    if ! printf '%s' "$ip" | grep -qE "$private_ip"; then
      report "$f" "$line" "공인 IP 주소: $ip"
    fi
  done < <(printf '%s\n' "$content" | grep -noE "\b$ipv4\b" || true)
  printf '%s\n' "$content" | grep -noE 'ec2-[0-9]{1,3}-[0-9]{1,3}-[0-9]{1,3}-[0-9]{1,3}\.' \
    | while IFS=: read -r line dns; do echo "  $f:$line: 공인 IP가 들어간 EC2 DNS: $dns"; done | grep . && fail=1

  # 2) AWS 액세스 키, 개인 키
  printf '%s\n' "$content" | grep -nE 'AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}' | while IFS=: read -r line _; do echo "  $f:$line: AWS 액세스 키 형식"; done | grep . && fail=1
  printf '%s\n' "$content" | grep -nE -- '-----BEGIN [A-Z ]*PRIVATE KEY-----' | while IFS=: read -r line _; do echo "  $f:$line: 개인 키"; done | grep . && fail=1

  # IAM 사용자명: 이 계정의 사용자명 규칙(admin_ + 소문자 이름). 이름 목록은 스크립트에 넣지 않고 규칙으로만 잡음
  # 앞에 영문·숫자·_가 붙은 식별자(frontend_admin_…)는 \b가 걸러내 제외됨. 역할명(관리자 N명, 읽기 전용 팀원)으로 적음
  printf '%s\n' "$content" | grep -nE '\badmin_[a-z]{3,}\b' \
    | while IFS=: read -r line _; do echo "  $f:$line: IAM 사용자명(admin_ 규칙). 역할명으로 적음"; done | grep . && fail=1

  # 일반 자격 증명: 키=값 형태의 비밀번호·토큰·시크릿
  #   값 전체가 변수 참조·자리표시자일 때만 제외: var.·local.·env.·secrets.·aws_* 참조, example, xxx, *** 등
  #   ${...}, <...> 형태는 값 문자 범위에 들지 않아 처음부터 잡히지 않는다
  #   값이 줄 끝·따옴표·쉼표·}·주석으로 끝날 때만 잡는다(값 뒤로 문장이 이어지는 설명문 오탐 방지)
  #   따옴표 안 값은 공백·등호가 있어도 잡는다(예: "Correct Horse Battery Staple", base64의 == 패딩)
  #   그래서 문서에 token = "설명 문장" 형태로 쓰면 오탐이 난다. 유출을 놓치는 것보다 낫다고 보고 허용하며, 걸리면 문장을 키=값 형태가 아니게 고쳐 쓴다
  while IFS= read -r hit; do
    [ -z "$hit" ] && continue
    line=${hit%%:*}
    value=$(printf '%s' "${hit#*:}" | sed -E "s/^[^:=]*[:=][[:space:]]*[\"']?//; s/([\"',;}]|[[:space:]]*(#|\/\/)|[[:space:]]*)$//")
    printf '%s' "$value" | grep -qiE "$placeholder" && continue
    report "$f" "$line" "비밀번호·토큰·시크릿 값으로 보이는 키=값"
  done < <(printf '%s\n' "$content" \
    | grep -noiE "${cred_key}${cred_sep}(\"${cred_quoted}{8,}\"|'${cred_quoted}{8,}'|[\"']?[A-Za-z0-9+/_.@!#%^&*=-]{8,}([\"',;}]|[[:space:]]*(#|//)|[[:space:]]*$))" \
    | sort -t: -k1,1n -u || true)
  # 서비스 토큰 형식: GitHub, Slack, OpenAI 형식, Context7
  printf '%s\n' "$content" \
    | grep -nE '\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b|\bxox[abprs]-[A-Za-z0-9-]{10,}\b|\bsk-[A-Za-z0-9]{20,}\b|\bctx7sk-[A-Za-z0-9-]{20,}\b' \
    | while IFS=: read -r line _; do echo "  $f:$line: 서비스 토큰 형식"; done | grep . && fail=1

  # 3) docs/records/ 밖: 계정 ID·ARN·자원 ID
  case "$f" in docs/records/*) continue ;; esac
  # sha256 해시(64자리 16진수: 의존성 잠금 파일·provider 잠금 파일)는 계정 ID 검사에서 뺌. 줄 번호는 그대로 유지됨
  printf '%s\n' "$content" | sed -E 's/[0-9a-fA-F]{64}/<sha256>/g' \
    | grep -nE 'arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:[0-9]{12}:|(^|[^0-9])[0-9]{12}([^0-9]|$)' \
    | while IFS=: read -r line _; do echo "  $f:$line: AWS 계정 ID(12자리 숫자) 또는 계정 ID가 들어간 ARN"; done | grep . && fail=1
  printf '%s\n' "$content" | grep -noE '\b(vpc|subnet|sg|sgr|igw|eigw|rtb|rtbassoc|acl|aclassoc|eipalloc|eipassoc|pl|i|ami|vol|snap|eni|nat|vpce|tgw|tgw-attach|pcx|dopt|lt|cgw|vgw|vpn|fl|fs|fsap|vpce-svc|ipam|ipam-pool)-[0-9a-f]{8,17}\b' \
    | while IFS=: read -r line id; do echo "  $f:$line: AWS 자원 ID: $id"; done | grep . && fail=1
  # CloudFront 배포 ID(E…), Route53 호스팅 영역 ID(Z…): 대문자·숫자 혼합만
  #   AWS 공개 상수(CloudFront 별칭용 영역 ID 등)도 걸린다. 코드에서는 리터럴 대신 hosted_zone_id 속성 참조로 쓴다
  printf '%s\n' "$content" | grep -noE '\b(E[0-9A-Z]{11,13}|Z[0-9A-Z]{10,21})\b' | grep -E ':[A-Z]*[0-9]' \
    | while IFS=: read -r line id; do echo "  $f:$line: CloudFront·Route53 ID: $id"; done | grep . && fail=1
  # IAM 고유 ID(사용자·역할·그룹 등, 접두어 뒤 16~17자): 액세스 키처럼 단어 경계 없이 잡음
  printf '%s\n' "$content" | grep -noE '(AIDA|AROA|AIPA|ANPA|ANVA|AGPA|ASCA|APKA)[0-9A-Z]{16,17}' \
    | while IFS=: read -r line id; do echo "  $f:$line: IAM 고유 ID: $id"; done | grep . && fail=1
  # 엔드포인트: ELB DNS(…elb.amazonaws.com·…elb.<리전>.amazonaws.com), RDS·Aurora 엔드포인트(12자리 고유 문자열 포함, monitoring.rds 같은 서비스 주체는 제외), CloudFront 도메인
  printf '%s\n' "$content" \
    | grep -noE '[A-Za-z0-9.-]+\.elb\.([a-z0-9-]+\.)?amazonaws\.com|[a-z0-9-]+\.(cluster-(ro-)?)?[a-z0-9]{12}\.[a-z0-9-]+\.rds\.amazonaws\.com|\bd[a-z0-9]{12,14}\.cloudfront\.net' \
    | while IFS=: read -r line id; do echo "  $f:$line: ELB·RDS·CloudFront 엔드포인트: $id"; done | grep . && fail=1
  # UUID(KMS 키 ID 등). 앞뒤에 _가 붙어도 잡도록 \b 대신 영숫자 경계를 씀. Kiro 명세 설정(.config.kiro)의 specId는 AWS 식별자가 아니라 제외
  case "$f" in *.config.kiro) continue ;; esac
  printf '%s\n' "$content" | grep -noE '(^|[^0-9A-Za-z])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}([^0-9A-Za-z]|$)' \
    | while IFS=: read -r line id; do echo "  $f:$line: UUID(KMS 키 ID 등): $id"; done | grep . && fail=1
done < <(list_files)

if [ "$fail" -ne 0 ]; then
  echo ""
  echo "❌ 공개하면 안 되는 정보가 있습니다. (규칙: README.md '보안 정보 공개 금지')"
  echo "   - 공인 IP·액세스 키·개인 키는 어디에도 적지 않습니다."
  echo "   - 계정 ID·자원 ID는 docs/records/ 에만 적고, 다른 곳에는 역할명(EC2-A, api CloudFront 등)으로 씁니다."
  exit 1
fi
exit 0
