# cdn 모듈
# 담당 명세서: CDN (docs/wbs/26-cdn.md) · 이슈: #60 CDN-01, #61 CDN-02, #62 CDN-03, #245 static 배포
# 관리 자원: CloudFront 배포 4개, OAC 3개, www CloudFront Function, static 응답 헤더 정책, Route53 영역·레코드 4개, ACM 인증서(us-east-1)
#
# - 작성 규칙: docs/guides/import-procedure.md 1절 "모듈 작성 규칙"
# - 값은 2026-12-22 재조사한 운영 설정과 같게 둠. 설정 변경은 import(#61) 뒤 별도 PR로 함
# - WAF 웹 ACL은 참조만 함(decisions.md "WAF WebACL 관리 방식"). web_acl_id를 빼면 plan이 WAF 연결을 해제함
# - api 배포의 추가 지표(monitoring subscription)는 obs 그룹이 관리하므로 여기에 선언하지 않음
#
# 파일 구성
# - cloudfront_frontend.tf: www·admin 배포, OAC, www SPA 경로 함수
# - cloudfront_api.tf: api 배포와 시즌별 원본 선택
# - cloudfront_static.tf: static 배포(아카이브 이미지)와 응답 헤더 정책
# - dns.tf: Route53 영역과 배포 별칭 레코드
# - acm.tf: 배포 4개가 함께 쓰는 인증서

# AWS 관리형 정책은 이름으로 조회함
data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

data "aws_cloudfront_origin_request_policy" "all_viewer_and_cloudfront_headers" {
  name = "Managed-AllViewerAndCloudFrontHeaders-2022-06"
}

data "aws_cloudfront_response_headers_policy" "security_headers" {
  name = "Managed-SecurityHeadersPolicy"
}
