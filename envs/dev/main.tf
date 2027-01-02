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
