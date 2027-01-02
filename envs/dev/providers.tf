# dev는 모두 새로 만드는 자원이라 기존 자원 import가 없음. bootstrap처럼 default_tags를 처음부터 적용함
# (envs/prod는 import한 자원에 태그가 없어 아직 넣지 않음. docs/records/decisions.md "default_tags 적용 시점")

provider "aws" {
  region = "ap-northeast-2"

  # 다른 계정 자격 증명으로 실행하면 plan 단계에서 실패시킴
  allowed_account_ids = [var.expected_account_id]

  default_tags {
    tags = {
      Project     = "boaz"
      Environment = "dev"
      ManagedBy   = "terraform"
      Repository  = "BOAZ-website/product-infra"
    }
  }
}
