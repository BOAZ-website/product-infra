# FE와 BE가 함께 쓰는 dev 서버(#379). 앱과 DB는 이 서버 안에서 docker compose로 실행함(BOAZ-website/backend#391)
# 가짜 데이터만 씀. 운영 DB·버킷·파라미터에 연결하지 않음
# Lightsail 자원 이름은 종류가 달라도 같은 리전 안에서 겹칠 수 없어 서버와 고정 IP 이름을 다르게 둠

resource "aws_lightsail_instance" "dev" {
  name              = "boaz-dev"
  availability_zone = "ap-northeast-2a"
  blueprint_id      = "ubuntu_24_04"
  bundle_id         = "small_3_0" # 2GB. 바꾸면 서버가 교체되어 DB와 서버에 만든 설정이 사라짐

  # 기본값(dualstack)이면 IPv6 주소와 IPv6 방화벽이 따로 생겨 IPv4만 씀
  ip_address_type = "ipv4"

  # 스왑, Docker, 로그 크기 제한, 자동 보안 업데이트. 첫 apply 전에 연결돼 있어야 함(나중에 추가하면 아래 ignore_changes 때문에 무시됨)
  user_data = file("${path.module}/user_data.sh")

  lifecycle {
    # 초기 설정 스크립트는 서버를 처음 만들 때 한 번만 실행됨. 나중에 고쳐도 서버를 교체하지 않음(기존 서버에는 직접 반영)
    ignore_changes = [user_data]
  }
}

# 서버를 껐다 켜거나 교체해도 주소가 바뀌지 않게 함
resource "aws_lightsail_static_ip" "dev" {
  name = "boaz-dev-ip"
}

resource "aws_lightsail_static_ip_attachment" "dev" {
  static_ip_name = aws_lightsail_static_ip.dev.name
  instance_name  = aws_lightsail_instance.dev.name

  lifecycle {
    # 서버를 교체해도 이름은 그대로라 연결이 끊긴 것을 알 수 없음. 생성 시각이 바뀌면 다시 연결함
    replace_triggered_by = [aws_lightsail_instance.dev.created_at]
  }
}

# 아래에 적은 포트만 열림. 적지 않은 포트는 Lightsail 기본 규칙(22·80 전체 공개)까지 모두 닫힘
# 규칙을 하나라도 바꾸면 전체가 교체되어, 적용하는 동안 세 포트가 잠시 닫힘
resource "aws_lightsail_instance_public_ports" "dev" {
  instance_name = aws_lightsail_instance.dev.name

  # HTTP. Caddy가 HTTPS 인증서를 발급·갱신할 때 필요해 전체 공개
  port_info {
    protocol  = "tcp"
    from_port = 80
    to_port   = 80
    cidrs     = ["0.0.0.0/0"]
  }

  # HTTPS. 허용 범위는 커밋하지 않는 terraform.tfvars에서 정함
  port_info {
    protocol  = "tcp"
    from_port = 443
    to_port   = 443
    cidrs     = var.https_allowed_cidrs
  }

  # SSH. Lightsail 콘솔의 브라우저 SSH만 허용. cidrs를 적으면 그 IP에도 열리므로 적지 않음
  port_info {
    protocol          = "tcp"
    from_port         = 22
    to_port           = 22
    cidr_list_aliases = ["lightsail-connect"]
  }

  lifecycle {
    # 새 서버는 Lightsail 기본 규칙으로 시작하므로 서버를 교체하면 방화벽도 다시 적용함
    replace_triggered_by = [aws_lightsail_instance.dev.created_at]
  }
}
