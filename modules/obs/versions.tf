# obs 모듈 provider 요구 사항. 버전 범위는 envs/prod/versions.tf와 같게 유지함
# - 예외: aws 하한은 evaluation_window(www_cdn.tf)를 지원하는 6.69.0으로 더 높음

terraform {
  required_version = ">= 1.11.0, < 2.0.0"

  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = ">= 6.69.0, < 7.0.0"
      configuration_aliases = [aws.us_east_1] # us-east-1 자원·조회용. 호출부에서 providers = { aws = aws, aws.us_east_1 = aws.us_east_1 } 전달
    }
    # Discord Lambda 소스 zip(OBS-01-06)
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.0.0, < 3.0.0"
    }
  }
}
