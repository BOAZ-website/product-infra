# AWS 운영 자원 현황 인벤토리

조사 프로파일: `--profile tf --region ap-northeast-2` (CloudFront/ACM/WAF는 `us-east-1`)
조사 계정: `156312218841` (조사자 IAM 사용자명은 공개 저장소이므로 기재하지 않습니다)
조사 시점(UTC): 2026-09-23
조사 방식: read-only (describe/list/get). secret 값·RDS password·SSM SecureString 복호화 미실행.
현행 상태: 평시(`season_capacity = "off"`, `api_origin = "ec2"`)와 일치 (ALB·listener 없음, EC2-B stopped·`app` 태그 없음, Target Group 등록 대상은 EC2-A뿐, CloudFront api origin EC2-A:8080, RDS Multi-AZ false).

ownership 구분: `managed`(Terraform 관리 대상) / `data_source`(참조만) / `excluded`(관리 제외) / `unconfirmed`(추가 확인 필요)

공개 저장소이므로 개인 IP·개인 계정명은 기재하지 않습니다. 필요하면 AWS에서 직접 조회합니다

## 1. 계정

| 항목 | 값 |
|---|---|
| Account | `156312218841` |
| Region | `ap-northeast-2` |
| 계정 수준 S3 PublicAccessBlock | 미설정(공개 읽기 `boaz-archiving` 전환 뒤 적용, #242). 전환 절차: [`archive-public-block.md`](archive-public-block.md) |
| 콘솔 비밀번호 정책 | 14자, 대문자·소문자·숫자·특수문자 필수, 최근 24개 재사용 금지, 본인 변경 허용, 만료 없음(2026-12-21 설정, `bootstrap/` import #241, 2026-12-29 apply #286) |
| EBS 기본 암호화(서울) | 켬, 키 `alias/aws/ebs`(2026-12-21 설정, `bootstrap/` import #241, 2026-12-29 apply #286). 기존 EC2 볼륨 2개·스냅샷 1개·AMI 1개는 암호화되어 있지 않습니다 |
| CloudTrail | 추적 `boaz-prod-management`(홈 리전 서울, 멀티 리전, 로그 파일 검증 켬). 관리 이벤트 전체 + `boaz-recruitment` 객체 쓰기·삭제. 로그 버킷 `boaz-prod-cloudtrail-156312218841`(2026-12-21 생성, `bootstrap/` import #241, 2026-12-29 apply #286) |
| 사람 계정 MFA | 필수. 정책 `require-mfa`를 그룹 `terraform-readonly`·`Admin`에 연결(2026-12-22 `bootstrap/` apply, #238) |

## 2. 네트워크

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| VPC | `vpc-0767ac83c72b3cf40` | `boaz-prod-vpc`, `10.0.0.0/16`, 비default | managed |
| Public Subnet 2a | `subnet-092734d1357224a25` | `boaz-public-a`, `10.0.1.0/24`, MapPublicIp=true | managed |
| Public Subnet 2c | `subnet-02fd34391da42563b` | `boaz-public-c`, `10.0.2.0/24`, MapPublicIp=true | managed |
| Private Subnet 2a | `subnet-000d98c349b771ee1` | `boaz-private-a`, `10.0.11.0/24`, MapPublicIp=false | managed |
| Private Subnet 2c | `subnet-04cc7bdb725c4f5a6` | `boaz-private-c`, `10.0.12.0/24`, MapPublicIp=false | managed |
| Route Table (main) | `rtb-062f6a4eb965b312e` | main, local 라우트만 | managed |
| Route Table (public) | `rtb-09c3c941b458da9fb` | public subnet 2개 연결, `0.0.0.0/0`→IGW | managed |
| Route Table (private) | `rtb-02a4df14844468ea8` | private subnet 2개 연결, local만 (NAT 없음) | managed |
| Internet Gateway | `igw-0c71eb6adda55dbaf` | VPC attached, available | managed |
| Network ACL | `acl-07ffd275e736d47f0` | default NACL 1개, subnet 4개 연결, 사용자 정의 NACL 없음 | managed (`aws_default_network_acl`, decisions.md "Network ACL 관리 방식") |
| NAT Gateway | 없음 | private subnet은 외부 아웃바운드 경로 없음 | data_source |

- 2026-10-26 재조사(NET-01 착수 후): 위 표와 같습니다. 추가 확인 값은 아래와 같습니다
  - VPC: DNS 지원(`enableDnsSupport`)·DNS 호스트 이름(`enableDnsHostnames`) 켜짐, 네트워크 주소 사용량 지표 꺼짐, tenancy `default`, IPv6 없음, 태그 `Name`만. 계정에 default VPC가 없습니다
  - 서브넷 4개: 태그 `Name`만, IPv6 없음, 리소스 이름 DNS 레코드는 꺼져 있습니다(hostname type `ip-name`)
  - 라우트 테이블 태그: public·private는 `Name`(`boaz-rtb-public`·`boaz-rtb-private`), main은 태그가 없습니다. 라우트는 각 테이블의 local과 public의 `0.0.0.0/0`→IGW 1개뿐
  - 인터넷 게이트웨이 태그: `Name`(`boaz-igw`)
  - Network ACL 규칙: ingress·egress 모두 100번 전체 허용, 32767번 기본 거부. 태그는 없습니다
  - EC2-A는 public subnet 2a, EC2-B는 public subnet 2c에 있습니다(compute 그룹은 `public_subnet_ids` 사용)

| 라우트 테이블 연결 | 연결 ID | 대상 |
|---|---|---|
| main | `rtbassoc-0407c9d8d9766a933` | main 연결(서브넷 없음) |
| public ↔ public subnet 2a | `rtbassoc-09c2a2719feac263a` | `subnet-092734d1357224a25` |
| public ↔ public subnet 2c | `rtbassoc-0b2d01dc8648a9d46` | `subnet-02fd34391da42563b` |
| private ↔ private subnet 2a | `rtbassoc-0f480ae5a1729cff4` | `subnet-000d98c349b771ee1` |
| private ↔ private subnet 2c | `rtbassoc-028dbfe54a9bbe3c0` | `subnet-04cc7bdb725c4f5a6` |

## 3. 보안그룹

현재 규칙은 모두 각 SG에 직접 정의되어 있습니다. 코드 편입 시 규칙별 개별 리소스(`aws_vpc_security_group_ingress_rule`·`aws_vpc_security_group_egress_rule`)로 관리하고, `aws_security_group`의 인라인 `ingress`·`egress` 블록과 섞지 않습니다(설계 문서 `modules/network`와 같은 기준)

| 자원 | 식별자 | ingress | egress | ownership |
|---|---|---|---|---|
| ALB SG | `sg-0b98cad292282ebe5` | `boaz-alb-sg`, TCP 80 ← prefix list `pl-22a6434b` | all → `0.0.0.0/0` | managed |
| ALB→EC2 SG | `sg-0a1b971b7c6ecca6b` | `prod-alb-to-ec2-sg`, TCP 8080 ← ALB SG | all → `0.0.0.0/0` | managed |
| CloudFront→EC2 SG | `sg-0f687731f48f23809` | `prod-cf-to-ec2-sg`, TCP 8080 ← prefix list `pl-22a6434b` | all → `0.0.0.0/0` | managed |
| RDS SG | `sg-031dfbcef8f27664b` | `prod-rds-sg`, TCP 3306 ← EC2→RDS SG | all → `0.0.0.0/0` | managed |
| EC2→RDS SG | `sg-0b85c4efb533a1fe4` | `prod-ec2-to-rds-sg`, 없음 | TCP 3306 → RDS SG만 (기본 egress 제거됨) | managed |
| SSH SG | `sg-05b499bad8d9637d1` | `prod-ssh-sg`, TCP 22 ← 개인 IP `/32` 1개(2026-10-26 재조사, 2개에서 1개로 줄어듦) | all → `0.0.0.0/0` | managed |
| default SG | `sg-07142d09e8f0ba4f1` | VPC default, self-ref | all → `0.0.0.0/0` | excluded (기본 SG) |
| CloudFront prefix list | `pl-22a6434b` | AWS 관리형 `com.amazonaws.global.cloudfront.origin-facing` | - | data_source |

- 기본 egress(`all → 0.0.0.0/0`)도 코드에 명시해야 합니다. 명시하지 않으면 plan이 egress 삭제를 제안할 수 있습니다
- SSH ingress는 `/32`로 제한되어 있습니다. EC2 role에 `AmazonSSMManagedInstanceCore`가 있으므로 Session Manager 대체 여부를 decisions에 기록합니다
- 2026-10-26 재조사(NET-01 착수 후): SSH ingress가 `/32` 2개에서 1개로 줄었습니다. 네트워크 담당이 외부 접속용으로 추가했던 임시 규칙을 콘솔에서 삭제했습니다. 남은 규칙은 백엔드 PM 개인 IP입니다. 같은 날 규칙 설명(description)의 개인 식별 표기를 역할 표기 `backend-pm-home`으로 바꿨습니다(포트·허용 대상·규칙 ID 변경 없음, #49 코멘트)
- 2026-10-26 재조사: 보안 그룹 설명·태그는 아래와 같습니다. 규칙에는 SSH 인바운드 규칙 설명(`backend-pm-home`) 외 설명·태그가 없습니다

| 보안 그룹 | 설명(description) | 태그 |
|---|---|---|
| `boaz-alb-sg` | `for prod alb` | 없음 |
| `prod-alb-to-ec2-sg` | `for alb to ec2` | 없음 |
| `prod-cf-to-ec2-sg` | `cloudfront to ec2` | `Name` = 그룹 이름 |
| `prod-rds-sg` | `sg for rds` | `Name` = 그룹 이름 |
| `prod-ec2-to-rds-sg` | `ec2 to rds` | `Name` = 그룹 이름 |
| `prod-ssh-sg` | `ec2 ssh` | `Name` = 그룹 이름 |

규칙 ID(2026-10-26 재조사, NET-01-01). default SG 규칙은 관리 제외라 제외합니다

| 보안 그룹 | 규칙 ID | 방향 | 프로토콜·포트 | 출발지·목적지 |
|---|---|---|---|---|
| `boaz-alb-sg` | `sgr-08cd179c6f3982e5b` | ingress | TCP 80 | prefix list `pl-22a6434b` |
| `boaz-alb-sg` | `sgr-0056c43a05df279a0` | egress | all | `0.0.0.0/0` |
| `prod-alb-to-ec2-sg` | `sgr-023b8f6d6329a4210` | ingress | TCP 8080 | `boaz-alb-sg` |
| `prod-alb-to-ec2-sg` | `sgr-085f2abccb05f3c65` | egress | all | `0.0.0.0/0` |
| `prod-cf-to-ec2-sg` | `sgr-02619855024459ff5` | ingress | TCP 8080 | prefix list `pl-22a6434b` |
| `prod-cf-to-ec2-sg` | `sgr-019d7d199a405a17f` | egress | all | `0.0.0.0/0` |
| `prod-rds-sg` | `sgr-087edd2b95c5401c9` | ingress | TCP 3306 | `prod-ec2-to-rds-sg` |
| `prod-rds-sg` | `sgr-0a33dc805a1f4af49` | egress | all | `0.0.0.0/0` |
| `prod-ec2-to-rds-sg` | `sgr-0a1bdd6d861a8157c` | egress | TCP 3306 | `prod-rds-sg` |
| `prod-ssh-sg` | `sgr-095a471b2b78cbed7` | ingress | TCP 22 | 개인 IP `/32`(값 미기재) |
| `prod-ssh-sg` | `sgr-0f533664843421d49` | egress | all | `0.0.0.0/0` |

## 4. 컴퓨팅 (EC2)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| EC2-A | `i-08bb34407c19504cf` | `boaz-api-prod-A`, running, t3.small, 2a, subnet `...224a25`, private 10.0.1.44, AMI `ami-0fc2b553b2bbfaee0`, 태그 `app=boaz-api` 있음, key pair `boaz_codedeploy`, IMDSv2 required, root volume `vol-011d957b0eda19d75` | managed |
| EC2-B | `i-05405847d3897364a` | `boaz-api-prod-B`, stopped, t3.small, 2c, subnet `...42563b`, private 10.0.2.35, AMI `ami-071edff9d93c43c82`, 태그 `app` 없음, key pair `boaz_codedeploy`, IMDSv2 required, root volume `vol-0ac810fb890bf0c4d` | managed |
| Elastic IP (EC2-A) | `eipalloc-0d58d66169c7560bb` | 공인 IP 1개(주소는 공개 저장소라 기재하지 않음, AWS에서 조회), association `eipassoc-0549083bd71126507` → EC2-A | managed |
| Instance Profile | `arn:aws:iam::156312218841:instance-profile/role-prod-ec2` | EC2-A/B 공통 | managed |
| Launch Template / ASG | 없음 | 조회 결과 0개 | - |

- EC2-A/B는 4개 SG를 공유한다: `prod-ec2-to-rds-sg`, `prod-ssh-sg`, `prod-cf-to-ec2-sg`, `prod-alb-to-ec2-sg`.
- EC2-A에는 EIP가 연결되어 있습니다. api CloudFront origin(EC2 퍼블릭 DNS)은 EIP에서 파생된 주소이므로 stop/start 후에도 바뀌지 않습니다
- EC2-A/B의 AMI가 서로 다릅니다. drift 여부는 compute 코드 편입 시 확인합니다
- 2026-11-17 재조사(CMP-01 착수 후, 05:18 UTC): 위 표의 식별자·상태·타입·서브넷·사설 IP·AMI·key pair·보안 그룹 4개·인스턴스 프로파일·EIP 연결이 모두 같습니다. Launch Template·ASG 0개. 추가 확인 값은 아래와 같습니다
  - 태그: EC2-A는 `Name`·`app=boaz-api`·`Environment=prod`, EC2-B는 `Name`·`Environment=prod`(`app` 없음). 위 표에 없던 `Environment=prod` 태그가 두 인스턴스에 있습니다. 코드에 넣지 않으면 plan에 태그 삭제가 나옵니다
  - AMI: EC2-A `ami-0fc2b553b2bbfaee0`은 Canonical 공개 이미지(`ubuntu/images/hvm-ssd-gp3/ubuntu-resolute-26.04-amd64-server-20260421`, 소유자 Canonical). EC2-B `ami-071edff9d93c43c82`은 이 계정 소유 이미지(`boaz-api-prod-img`, 2026-05-24 생성)
  - 공통 설정(EC2-A/B 같음): CPU 크레딧 `unlimited`, 종료 방지(`disableApiTermination`) 꺼짐, 중지 방지(`disableApiStop`) 꺼짐, OS 종료 시 동작 `stop`, 상세 모니터링 꺼짐, EBS 최적화 켜짐, 원본·대상 확인(source/dest check) 켜짐, CPU 1코어·코어당 2스레드, 최대 절전 꺼짐, Nitro Enclaves 꺼짐, tenancy `default`
  - 메타데이터: IMDSv2 필수(`HttpTokens=required`), 엔드포인트 켜짐, 홉 제한 2, IPv6 엔드포인트 꺼짐, 인스턴스 태그 메타데이터 노출은 꺼져 있습니다
  - 호스트 이름: `ip-name`, 리소스 이름 DNS A·AAAA 레코드는 꺼져 있습니다. 유지 관리 옵션 자동 복구·재부팅 마이그레이션 모두 `default`
  - 루트 볼륨(`/dev/sda1`, EC2-A/B 같음): gp3 20GB, IOPS 3000, 처리량 125, **암호화 안 됨**, 인스턴스 종료 시 삭제 켜짐, 태그는 없습니다. 추가 볼륨도 없습니다
  - 네트워크 인터페이스: EC2-A `eni-06b2c8487552453a9`(EIP 연결됨), EC2-B `eni-0211b139f57147dfc`(공인 IP 없음, stopped)
  - Elastic IP: domain `vpc`, 주소 풀 `amazon`, 네트워크 경계 그룹 `ap-northeast-2`, 태그는 없습니다. 연결 대상은 EC2-A 인스턴스(위 ENI)
  - `user_data`는 조회하지 않습니다(시크릿 포함 가능성. 코드에서는 `ignore_changes` 대상, CMP-01-03)

## 5. 데이터베이스 (RDS)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| RDS instance | `boaz-prod-db` | MySQL 8.4.11, db.t3.micro, AZ 2a, Multi-AZ false, 비공개, deletion_protection true, available | managed |
| 스토리지 | - | gp3 20GB, iops 3000, throughput 125, max_allocated_storage 100, 암호화 true, KMS `arn:aws:kms:ap-northeast-2:156312218841:key/0274f4c7-b58a-4721-b0b0-6571745a562c` | managed |
| 백업·유지보수 | - | backup retention 7일, backup window `19:00-19:30`, maintenance window `thu:20:00-thu:20:30`, copy_tags_to_snapshot true, auto minor upgrade true | managed |
| 기타 | - | CloudWatch log export `error`, `slowquery`(2026-12-27 재조사), CA `rds-ca-rsa2048-g1`, 태그 `app = boaz-api`·`Environment = prod` | managed |
| DB Subnet Group | `boaz-prod-rds-subnet-group` | VPC `...3cf40`, private subnet 2c/2a | managed |
| DB Parameter Group | `boaz-prod-mysql84` | RDS 연결. family `mysql8.4`. 기본값과 다른 값(2026-12-27 재조사): `time_zone = Asia/Seoul`(pending-reboot), `slow_query_log = 1`·`long_query_time = 1`·`log_output = FILE`(immediate) | managed |
| Option Group | `default:mysql-8-4` | AWS 기본 | data_source |
| RDS SG | `sg-031dfbcef8f27664b` | (보안그룹 참조) | managed |

- `storage_encrypted`와 `kms_key_id`는 코드 값이 다르면 replace를 유발합니다
  - 코드에는 위 ARN을 복사하지 않습니다
  - 작업 직전에 직접 조회한 값을 아래 둘 중 한 방식으로 전달합니다
    - data source 참조: AWS 관리형 기본 키는 `data "aws_kms_alias"`의 `alias/aws/rds`
    - SSM 그룹 값: `docs/guides/import-procedure.md` 1-1절
- password는 조회하지 않았으며, Terraform에서 값을 관리하지 않습니다

## 6. 로드밸런싱

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| Target Group | `arn:aws:elasticloadbalancing:ap-northeast-2:156312218841:targetgroup/boaz-api-tg/d42747d4f4ff49e6` | `boaz-api-tg`, HTTP 8080, HC `/actuator/health`, target type instance | managed |
| TG 등록 대상 | `i-08bb34407c19504cf:8080` | EC2-A만 등록, 상태 `unused` (LB 없음) | managed (`aws_lb_target_group_attachment`) |
| ALB / Listener | 없음 | `season_capacity = "on"`에서만 생성 | managed (조건부) |

- 2026-11-17 재조사(CMP-01 착수 후, 05:18 UTC): Target Group 1개, 등록 대상은 EC2-A:8080 하나(상태 `unused`, 사유 `Target.NotInUse`), 연결된 로드 밸런서 없음, 계정에 ALB 0개. 위 표와 같습니다. 추가 확인 값은 아래와 같습니다
  - 프로토콜 `HTTP`, 프로토콜 버전 `HTTP1`, IP 주소 유형 `ipv4`, VPC `vpc-0767ac83c72b3cf40`
  - 상태 확인: 켜짐, `HTTP`, 포트 `traffic-port`, 경로 `/actuator/health`, 간격 30초, 제한 시간 5초, 정상 임계 2, 비정상 임계 3, 성공 코드 `200`. 2026-12-31 compute apply로 간격 10초, 비정상 임계 2로 바꿨습니다(#361)
  - 속성: 등록 해제 지연 300초, 고정 세션(stickiness) 꺼짐(`lb_cookie`, 86400초), 느린 시작 0초, 알고리즘 `round_robin`, 이상 완화 꺼짐, 교차 영역 `use_load_balancer_configuration`, 대상 그룹 상태 기반 DNS 장애 조치·비정상 라우팅 최소 정상 대상 수 1·비율 off(기본값)
  - 태그: `app=boaz-api`, `Environment=prod`. 코드에 넣지 않으면 plan에 태그 삭제가 나옵니다

## 7. CDN (CloudFront)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| CloudFront api | `E2SER81QYNPRO9` | alias `api.bigdataboaz.com`, origin 1개 → EC2-A DNS:8080, http-only, viewer redirect-to-https, cache policy CachingDisabled `4135ea2d-6df8-44a3-9df3-4b5a84be39ad`, origin request policy AllViewerAndCloudFrontHeaders-2022-06 `33f36d7e-f396-46d9-90e0-52428a34d9dc`, response headers policy SecurityHeadersPolicy `67f7725c-6f97-4210-82d7-5512b31e9d03`, custom error 6개(403/404/500/502/503/504, 응답 페이지 없이 오류 캐싱 설정만) | managed |
| CloudFront www | `EAK2LBIAYWPBV` | alias `www.bigdataboaz.com`, origin → `boaz-prod-frontend` S3, OAC `E1FNQ7TE1SQXLA`, default root `index.html`, cache policy CachingOptimized `658327ea-f89d-4fab-a63d-7e88639e58f6`, custom error 없음, SPA 라우팅은 viewer-request 함수 `boaz-prod-www-spa-rewrite` | managed |
| CloudFront admin | `E2GM63NBDWPND0` | alias `admin.bigdataboaz.com`, origin → `boaz-prod-frontend-admin` S3, OAC `E12ZM8KVUOM9GD`, default root `index.html`, cache policy CachingOptimized, response headers policy SecurityHeadersPolicy, custom error 없음(2026-12-29 제거, #160), SPA 라우팅은 viewer-request 함수 `boaz-prod-admin-spa-rewrite` | managed |
| CloudFront static | `EWSG45MSQXWYX` | alias `static.bigdataboaz.com`, origin → `boaz-archiving` S3, OAC `E8JF16J59065R`(`oac-boaz-archiving`), cache policy CachingOptimized, response headers policy `boaz-prod-static-image-headers`, 웹 ACL 없음. 2026-12-31 cdn apply로 생성(#245) | managed |
| CloudFront Function | `boaz-prod-www-spa-rewrite` | 런타임 `cloudfront-js-2.0`, www 배포 기본 동작에 연결. 점 있는 경로의 uri·User-Agent 로그(#191)를 정식 설정으로 유지합니다(로그 그룹 `/aws/cloudfront/function/boaz-prod-www-spa-rewrite`, us-east-1, 보관 7일). 가용성 점검 요청은 로그에서 뺍니다(2026-12-28 cdn apply로 반영). 2026-12-30 기준 DEVELOPMENT·LIVE·저장소 코드가 같습니다 | managed |
| CloudFront Function | `boaz-prod-admin-spa-rewrite` | admin 배포 기본 동작에 연결(viewer-request). 마지막 경로 조각에 점이 없으면 `/index.html`로 바꿉니다. 2026-12-29 cdn apply로 생성(#160) | managed |
| WAF WebACL (api) | `CreatedByCloudFront-930c5257` (`f0d71842-100a-4ab8-83cf-9f2dfce907b9`) | us-east-1, CloudFront 콘솔 생성 | data_source (연결만 참조) |
| WAF WebACL (www) | `CreatedByCloudFront-5c92f680` (`9cd516fe-bcbd-4aae-ba62-b72814b0d3bc`) | us-east-1, CloudFront 콘솔 생성 | data_source (연결만 참조) |
| WAF WebACL (admin) | `CreatedByCloudFront-7ae4f702` (`d6dbf300-fce0-4da7-b428-10e20148cd41`) | us-east-1, CloudFront 콘솔 생성 | data_source (연결만 참조) |
| 레거시 OAI | `E26A1E75IVQXNC`, `E94HALX0MGFFC` | 현재 배포 3개 중 사용하는 곳이 없습니다. `E17AB8M3IVDOMU`, `E1LMKYP1IJ04II`는 2026-12-22 삭제(engineering-playbook#231) | excluded (정리 대상) |

- 2026-12-22 재조사(#61): 이 절의 배포·함수 설정과 8·9절의 영역·레코드·인증서를 다시 조회해 갱신했습니다. 레코드 15개 중 AAAA는 없습니다
- 세 배포 공통: viewer cert `arn:aws:acm:us-east-1:156312218841:certificate/1f7185b8-b897-4fb2-b7f9-eccc7b23a80b`, `TLSv1.2_2021`, `PriceClass_All`, 로깅은 꺼져 있습니다.
- 배포 코드에 `web_acl_id`를 적지 않으면 plan이 WAF 연결을 해제합니다. 보안 설정이 약해지므로 반드시 WebACL ARN을 명시합니다
- 세 번째 배포가 admin인 것은 계획서(현 `docs/overview/migration-plan.md`, `docs/overview/current-infra.md`)와 일치합니다. `dev` 배포는 티켓 문구에만 있었습니다

## 8. DNS (Route53)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| Hosted Zone | `Z06161783647LR0PZWA47` | `bigdataboaz.com.`, public, 레코드 15개 | managed |
| A(alias) `api` | - | `api.bigdataboaz.com` → `dsa1wlpkbaoop.cloudfront.net` | managed |
| A(alias) `www` | - | `www.bigdataboaz.com` → `d3dli2v91bzf4q.cloudfront.net` | managed |
| A(alias) `admin` | - | `admin.bigdataboaz.com` → `d1twazwh9pa6be.cloudfront.net` | managed |
| A(alias) `static` | - | `static.bigdataboaz.com` → `d37r2rqwidogf8.cloudfront.net` | managed |
| A `dev` | - | `dev.bigdataboaz.com` → 외부 IP 직결 (값 비기재) | unconfirmed (대상 여부) |
| A `dev-back` | - | 2026-12-30 삭제. 가리키던 외부 IP가 서울·us-east-1의 계정 자원이 아니고 HTTP·HTTPS 응답이 없었습니다 | 없음 (삭제) |
| ACM 검증 CNAME (`www`, apex, `dev`, `dev-back`) | - | 인증서 발급·갱신용 | data_source |
| ACM 검증 CNAME (`back`, `cdn`, `server`) | - | 대응하는 A 레코드·인증서 없음 | excluded (고아 레코드 추정) |
| NS/SOA/TXT | - | 위임·도메인 검증용 | data_source |

## 9. 인증서 (ACM)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| ACM certificate | `arn:aws:acm:us-east-1:156312218841:certificate/1f7185b8-b897-4fb2-b7f9-eccc7b23a80b` | `*.bigdataboaz.com` wildcard, ISSUED, AMAZON_ISSUED, CloudFront 3개 사용 중, region `us-east-1` | managed |

ap-northeast-2에는 인증서가 없습니다

## 10. 배포 (CodeDeploy)

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| CodeDeploy App | `boaz-backend` | - | managed |
| Deployment Group | `codedeploy-prod` | config `CodeDeployDefault.AllAtOnce`, IN_PLACE, WITHOUT_TRAFFIC_CONTROL, service role `role-prod-codedeploy`, 대상 `ec2TagSet` = `app=boaz-api` (KEY_AND_VALUE), auto rollback enabled (DEPLOYMENT_FAILURE) | managed |
| Service Role | `arn:aws:iam::156312218841:role/role-prod-codedeploy` | - | managed |

- 대상 지정은 `ec2TagFilters`(null)가 아니라 `ec2TagSet`에 설정되어 있으며, 계획서의 `app=boaz-api` 태그 타겟과 일치합니다
- deploy 모듈은 `ec2_tag_filter`가 아니라 `ec2_tag_set` 블록으로 작성해야 plan diff가 생기지 않습니다
- 2026-10-20 재조사(DEP-01 착수 전): 위 표와 같습니다. 추가 확인 값은 앱 compute platform `Server`, outdated instances strategy `UPDATE`, termination hook 꺼짐, 로드밸런서·알람·트리거·ASG 없음, 앱·배포 그룹 태그가 없습니다. 번들 버킷은 배포 그룹 설정에 없습니다(backend `cd.yml`이 배포마다 지정)

## 11. IAM

| 자원 | 식별자 | 현재 설정 | ownership |
|---|---|---|---|
| Role backend deploy | `arn:aws:iam::156312218841:role/role-prod-github-actions` | - | managed |
| Role frontend deploy | `arn:aws:iam::156312218841:role/role-prod-github-actions-frontend` | 신뢰: `repo:BOAZ-website/frontend:environment:production`(`StringEquals`, `aud=sts.amazonaws.com`). 연결 정책 `boaz-prod-frontend-deploy`(www·dev 버킷 쓰기, CloudFront 무효화 2건) | managed |
| Role frontend_admin deploy | `arn:aws:iam::156312218841:role/role-prod-github-actions-frontend-admin` | IAM-01에서 신규 생성(2026-10-13). 신뢰: `repo:BOAZ-website@258640138/frontend_admin@1351152812:environment:production`, `repo:BOAZ-website@258640138/frontend_recruiting_admin@1473617601:environment:production`(immutable, 와일드카드 없음, #134), `aud=sts.amazonaws.com`. 연결 정책 `boaz-prod-frontend-admin-deploy`(admin 버킷 `boaz-prod-frontend-admin` 쓰기·삭제·목록 조회, admin CloudFront `E2GM63NBDWPND0` 무효화). 최대 세션 시간(max session) 3600초 | managed |
| Role CodeDeploy | `arn:aws:iam::156312218841:role/role-prod-codedeploy` | - | managed |
| Role EC2 | `arn:aws:iam::156312218841:role/role-prod-ec2` | instance profile 연결. 관리형 정책 6개(`AmazonS3ReadOnlyAccess`, `AmazonSSMManagedInstanceCore`, `CloudWatchAgentServerPolicy`, `boaz-ec2-s3-archiving-policy`, `boaz-ec2-s3-recruitment-policy`, `boaz-ec2-s3-attendance-policy`), 인라인 정책 3개(`boaz-codedeploy-read`, `boaz-ssm-read`, `cloudwatch-list-metric`). `boaz-ec2-s3-attendance-policy`는 2026-12-31 iam apply로 생성(#348) | managed |
| GitHub OIDC provider | `arn:aws:iam::156312218841:oidc-provider/token.actions.githubusercontent.com` | - | managed |

- role만 import하면 정책 연결은 관리되지 않습니다. policy attachment와 인라인 정책도 import 대상에 포함합니다
- `AmazonS3ReadOnlyAccess`는 전체 버킷 읽기 권한. 버킷별 정책이 이미 있으므로 과권한 여부를 검토합니다

## 12. 파라미터 (SSM)

`/boaz/infra/*`는 12개 (값 미조회, 이름·type·KMS만). `describe-parameters`의 결과가 페이지로 나뉘어 반환되므로(10개 + 2개) 개수는 전체 페이지를 합산해 확인합니다

- 2026-10-15 재조사(IAM-03, 값 미조회): 12개 이름·type 변동이 없습니다. 12개 모두 tier `Standard`, data type `text`, description·allowed pattern 없음, 태그 0개. params 모듈은 이 속성을 코드에 적지 않습니다
- 계정 전체 파라미터는 27개 = `/boaz/infra/*` 12개 + 앱 파라미터 14개 + 그룹 값 `/boaz/terraform/group-vars` 1개(String, Terraform 그룹 값 저장용, 2026-10-13 추가)

| 이름 | Type | KMS |
|---|---|---|
| `/boaz/infra/ALB_SG_ID` | String | 없음 |
| `/boaz/infra/ALB_SUBNETS` | String | 없음 |
| `/boaz/infra/ALB_PORT` | String | 없음 |
| `/boaz/infra/CLOUDFRONT_DIST_ID` | String | 없음 |
| `/boaz/infra/CODEDEPLOY_APP` | String | 없음 |
| `/boaz/infra/CODEDEPLOY_GROUP` | String | 없음 |
| `/boaz/infra/EC2_A_DOMAIN` | String | 없음 |
| `/boaz/infra/EC2_A_PORT` | String | 없음 |
| `/boaz/infra/EC2_B_ID` | String | 없음 |
| `/boaz/infra/RDS_IDENTIFIER` | String | 없음 |
| `/boaz/infra/TARGET_GROUP_ARN` | String | 없음 |
| `/boaz/infra/S3_BUCKET` | String | 없음 |

앱 파라미터 14개는 루트 네임스페이스(`/boaz/app/*` 아님)에 있습니다. Terraform에서 값을 관리하지 않습니다. 2026-10-15 재조사에서 이름·type·KMS 변동이 없습니다. 2026-11-08 `DB_URL`, `DB_USERNAME`을 SecureString으로 전환했고(backend#219), 2026-11-23 재조사(값 미조회, 이름·type·KMS·버전만)에서 SecureString 8개, String 6개를 확인했습니다

| Type | 이름 | KMS |
|---|---|---|
| SecureString | `DB_PASSWORD`, `DB_URL`, `DB_USERNAME`, `JWT_SECRET`, `GOOGLE_CLIENT_SECRET`, `KAKAO_CLIENT_SECRET`, `NAVER_CLIENT_SECRET`, `SWAGGER_PASSWORD` | `alias/aws/ssm` |
| String | `GOOGLE_CLIENT_ID`, `KAKAO_CLIENT_ID`, `NAVER_CLIENT_ID`, `SWAGGER_USER`, `S3_ARCHIVING_BUCKET_NAME`, `S3_RECRUITMENT_BUCKET_NAME` | 없음 |

- `DB_URL`, `DB_USERNAME`은 콘솔에서 삭제한 뒤 SecureString으로 다시 만들어 버전이 1이고 이전 String 버전 기록이 없습니다. 삭제로 없어진 태그(`Project`, `Environment`)는 다시 붙였습니다
- 출결 증빙 버킷 이름 `S3_ATTENDANCE_BUCKET_NAME`(String)은 위 조사 뒤에 추가한 파라미터입니다. 2026-12-31에 등록했습니다(#348)

## 13. 스토리지 (S3)

| 버킷 | versioning | 암호화 | PublicAccessBlock | 실제 공개 여부(PolicyStatus) | policy·lifecycle | ownership |
|---|---|---|---|---|---|---|
| `boaz-codedeploy-bucket` | None | AES256 | 전체 True | 비공개 | - | managed |
| `boaz-prod-frontend` | None | AES256 | 전체 True(2026-12-31 storage apply, #229) | 비공개 (OAC 전용 policy) | OAC policy | managed |
| `boaz-prod-frontend-admin` | None | AES256 | 전체 True | 비공개 | OAC policy | managed |
| `boaz-dev-frontend` | None | AES256 | 전체 True | 비공개 | policy가 존재하지 않는 배포 `E35Q1HDBWZRJF5`를 SourceArn으로 지정 | excluded (서비스 중인 배포 없음) |
| `boaz-recruitment` | None | AES256 | 전체 True | 비공개 | lifecycle `expire-after-30days` (Enabled, 30일 만료) | managed |
| `boaz-archiving` | None | AES256 | 전체 False | **공개** (`Principal:*` `s3:GetObject`) | 공개 읽기 policy | managed |
| `survey-da.bigdataboaz.com` | None | AES256 | 전체 True | - | - | excluded |
| `survey-dv.bigdataboaz.com` | None | AES256 | 전체 True | - | - | excluded |

- 모든 버킷은 `ap-northeast-2`에 있습니다
- 2023 레거시 버킷 `boaz-website`, `boaz-website-dev`, `boazweb`(공개)은 2026-12-22 삭제했습니다. 소스는 소스맵에서 복원해 `BOAZ-website/legacy-website-2023`(공개·Archived)에 두고, `boaz-website` 원본 빌드는 아래 보관 버킷에 Deep Archive로 보관했습니다(engineering-playbook#231)
- `boaz-recruitment`의 lifecycle을 코드에 적지 않으면 삭제되어 데이터 보존 동작이 바뀝니다
- `boaz-prod-frontend`는 조사 때 PAB가 꺼져 있었습니다. 2026-12-31 storage apply로 admin 버킷과 같이 켰습니다(#229)
- 기존 Terraform state 후보 버킷은 11개 버킷 중에 없습니다
- 관리 대상 5개 버킷 모두 기본 암호화에 S3 버킷 키가 켜져 있습니다(`BucketKeyEnabled = true`, 2026-11-15 재조사)
- 버킷 태그는 `boaz-prod-frontend`에만 있습니다(`Environment = prod`). 나머지 4개는 태그가 없습니다(2026-11-15 재조사)
- 버킷 정책 조건: `boaz-prod-frontend`는 `StringEquals`, `boaz-prod-frontend-admin`은 `ArnLike`(`AWS:SourceArn`). `boaz-archiving` 공개 읽기 정책 Sid는 `Statement1`
- 2026-11-15 storage 그룹 import 완료(STO-01, #94)

### Terraform으로 새로 만든 버킷 (조사 이후)

| 버킷 | 생성 | versioning | 암호화 | PublicAccessBlock | policy·lifecycle | ownership |
|---|---|---|---|---|---|---|
| `boaz-terraform-state-156312218841` | 2026-09-27, `bootstrap/` apply (STA-03, #25) | Enabled | AES256 | 전체 True | TLS 강제 Deny policy, lifecycle 3개(noncurrent 90일·최근 20개 보관, multipart 7일, 삭제 마커 정리), BucketOwnerEnforced | managed (`bootstrap/`) |
| `aws-waf-logs-boaz-prod-api` | 2026-11-26, `envs/prod` storage 그룹 apply(STO-01-06, #120) | None | AES256 | 전체 True | 로그 전달 서비스 쓰기 허용 policy, lifecycle `expire-after-90days`, BucketOwnerEnforced | managed (`envs/prod`) |
| `boaz-prod-cloudtrail-156312218841` | 2026-12-21 CLI 생성, `bootstrap/` import(#241, 2026-12-29 apply #286) | Enabled | AES256 | 전체 True | CloudTrail 쓰기 허용·TLS 강제 Deny policy, lifecycle 없음, BucketOwnerEnforced | managed (`bootstrap/`) |
| `boaz-archive-156312218841` | 2026-12-22 CLI 생성, `bootstrap/` import(#241, 2026-12-29 apply #286) | Enabled | AES256 | 전체 True | policy·lifecycle은 없습니다. 객체 `legacy/2023-boaz-website-build.tar.gz` 1개(DEEP_ARCHIVE, 약 30MB), BucketOwnerEnforced | managed (`bootstrap/`) |
| `boaz-prod-attendance` | 2026-12-31, `envs/prod` storage 그룹 apply(STO-01-07, #350) | None | AES256 | 전체 True | TLS 강제 Deny policy, lifecycle 없음, BucketOwnerEnforced | managed |

- state 키: `bootstrap/terraform.tfstate`(bootstrap), `envs/prod/terraform.tfstate`(STA-04에서 연결)
- bootstrap을 다시 실행할 때 `bootstrap/terraform.tfvars`·`bootstrap/backend.hcl`(gitignore 대상)에 이 버킷 이름과 계정 ID를 넣습니다

## 14. 모니터링 (CloudWatch·SNS)

조사 시점 2026-11-15. 서울 자원은 2026-05~06 콘솔 생성이며 2026-11-15 obs 그룹으로 import했습니다(OBS-01, #95)

| 자원 | 리전 | 식별자·현재 설정 | ownership |
|---|---|---|---|
| SNS 주제 | ap-northeast-2 | `boaz-alerts`(표시 이름 같음, 기본 정책). 이메일 구독 3개(2026-11-15 1개 추가). 2026-11-24 팀 공용 그룹 주소 구독 1개로 정리(개인 주소 구독 3개 삭제), 승인됐습니다 | managed |
| SNS 주제 | us-east-1 | `boaz-prod-alerts-us-east-1`(2026-11-15 Terraform 생성). 이메일 구독 3개. 2026-11-24 팀 공용 그룹 주소 구독 1개로 정리, 승인됐습니다. 같은 날 만든 개인 주소 구독 2개는 승인 대기 상태라 삭제 API로 지울 수 없어 Terraform state에서만 빠졌습니다(관리 대상 아님). 승인하지 않으면 생성 3일 뒤 AWS가 자동 삭제합니다 | managed |
| 로그 그룹 | ap-northeast-2 | `/boaz/api/application`, 보관 30일, 2026-05-16 생성 | managed |
| 로그 그룹 | ap-northeast-2 | `/aws/rds/instance/boaz-prod-db/error`(RDS log export) | unconfirmed (obs 그룹에서 import 예정, `docs/wbs/20-obs.md` OBS-01-07. database 코드에는 넣지 않습니다) |
| CloudWatch Agent | - | EC2에서 동작 중. 사용자 지정 네임스페이스 `BOAZ/Backend`(`mem_used_percent`, `disk_used_percent`) | 해당 없음(EC2 안 설정) |

경보(모두 `boaz-alerts`로 알림, 회복 알림은 RDS 저장 공간·여유 메모리만)

| 경보 이름 | 지표 | 조건 |
|---|---|---|
| `EC2-A-StatusCheckFailed` | AWS/EC2 StatusCheckFailed | 평균 ≥ 1, 300초 1회 |
| `EC2 - B -  StatusCheckFailed` | AWS/EC2 StatusCheckFailed | 평균 ≥ 1, 300초 1회 |
| `EC2-A-CPU 과부하` | AWS/EC2 CPUUtilization | 평균 ≥ 80, 300초 1회 |
| `EC2 - B - CPU 과부하` | AWS/EC2 CPUUtilization | 평균 ≥ 80, 600초 1회 |
| `EC2-A-Memory-80 초과` | BOAZ/Backend mem_used_percent | 평균 ≥ 80, 600초 1회 |
| `EC2-B-메모리 과부하` | BOAZ/Backend mem_used_percent | 평균 > 80, 600초 1회 |
| `EC2-A-디스크 과부하` | BOAZ/Backend disk_used_percent(`/`) | 평균 > 80, 600초 1회 |
| `EC2-B-디스크 과부하` | BOAZ/Backend disk_used_percent(`/`) | 평균 > 80, 600초 1회 |
| `boaz-prod-db-High-CPUUtilization` | AWS/RDS CPUUtilization | 평균 > 80, 300초 1회 |
| `boaz-prod-db-High-DatabaseConnections` | AWS/RDS DatabaseConnections | 평균 > 50, 300초 1회 |
| `boaz-prod-db-Low-FreeStorageSpace` | AWS/RDS FreeStorageSpace | 최소 < 4GiB, 300초 1회, 데이터 없음은 정상 |
| `boaz-prod-db-Low-FreeableMemory` | AWS/RDS FreeableMemory | 평균 < 80MB, 300초 3회 연속, 데이터 없음은 정상. decisions.md 결정값 50MB와 다릅니다("RDS 여유 메모리 경보 임계값 차이" 행) |
| `boaz-prod-cloudfront-api-5xx-rate-high`(us-east-1, 2026-11-15 생성) | AWS/CloudFront 5xxErrorRate(api 배포) | 평균 > 10%, 300초 2회, 데이터 없음은 정상 |

- 경보 이름의 공백·한글은 콘솔 생성 그대로입니다. 이름이 import id라 바꾸면 교체가 됩니다
- 수신 이메일 주소는 SSM 그룹 값 `obs.alert_emails`에만 둡니다(이 문서에 적지 않습니다)

시즌 중 콘솔로 만든 자원(2026-12, #174). 조사 시점 2026-12-20, 모두 ap-northeast-2

| 자원 | 식별자·현재 설정 | ownership |
|---|---|---|
| 지표 필터 12개(2026-12-05 생성분) | 로그 그룹 `/boaz/api/application`, 네임스페이스 `BOAZ/Api`, 2026-12-05 생성. `boaz-api-requests`·`boaz-api-routed-requests`·`boaz-api-5xx`·`boaz-api-latency`(값 `$.durationMs`, 단위 Milliseconds), 경로별 요청·5xx 쌍 4개(`submit`·`draft`·`admin-login`·`eval-view`). latency 외에는 일치 시 1, 기본값 0, 단위 Count | managed (#174에서 import) |
| 지표 필터 2개 | `boaz-api-eval-write-requests`·`boaz-api-eval-write-5xx`(지표 `EvalWriteRequests`·`EvalWrite5xx`, PUT 개인 평가·PATCH 최종 결정 경로), 2026-12-11 생성 | managed (#174에서 import) |
| 경보 | `boaz-prod-api-5xx-count`: `BOAZ/Api` Api5xx 합계 ≥ 1, 300초 1회, 데이터 없음은 정상, 경보·회복 모두 `boaz-alerts` | managed (#174에서 import) |
| 경보 | `boaz-prod-ec2-a-agent-data-missing`: `BOAZ/Backend` mem_used_percent(EC2-A) 표본 수 < 1, 300초 2회 중 2회, 데이터 없음은 경보, 경보·회복 모두 `boaz-alerts` | managed (#174에서 import) |
| 경보 | `boaz-prod-api-latency-p95-high`(2026-12-11 생성): `BOAZ/Api` ApiLatencyMs 수식 `IF(cnt >= 10, p95, 0)` > 1000, 300초 3회 중 2회, 데이터 없음은 정상, 경보·회복 모두 `boaz-alerts` | managed (#174에서 import) |
| 경보 | `boaz-prod-app-log-missing`: `AWS/Logs` IncomingLogEvents(`/boaz/api/application`) 합계 < 1, 3600초 6회 중 6회, 데이터 없음은 경보, 경보·회복 모두 `boaz-alerts` | managed (2027-01-01 obs apply로 생성, #233) |
| 대시보드 | `boaz-prod-ops`, 위젯 39개(서비스 상태·가용성 SLI·API·EC2·ALB·RDS), 마지막 수정 2026-12-11 | managed (#174에서 import). `season_capacity`가 `on`이면 시즌 모양(위젯 39개), `off`면 ALB 구역 위젯 3개와 경보 상태 위젯의 시즌 경보 참조 2개를 뺀 모양(위젯 36개)으로 렌더합니다 |

## 계획서와의 차이 (요약)

| 항목 | 계획서 | 실측 | 처리 |
|---|---|---|---|
| EC2-A EIP | 구 `infra-spec.md` §14: "EIP 미적용" | EIP `eipalloc-0d58d66169c7560bb` 연결됨 | `docs/overview/current-infra.md`에 반영 완료(#14), EIP import 대상 추가 |
| EC2-B ID | 계획서는 `i-05405847d3897364a`로 일치 | `i-05405847d3897364a` | `design.md` 사전 인벤토리 표의 잘린 값만 오타 → 수정 |
| 3번째 CloudFront | 계획서는 admin `E2GM63NBDWPND0`로 일치 | admin | 차이 없음 (티켓 문구의 `dev`만 다름) |
| CodeDeploy 태그 타겟 | `app=boaz-api` | `ec2TagSet` = `app=boaz-api` | 차이 없음 |
| 앱 secret 저장 방식 | (SecureString 검토) | secret 6개는 이미 SecureString | 차이 없음, decisions 항목 재작성 |
| CloudFront WAF | 명시 없음 | 3개 배포 모두 WebACL 연결 | decisions 기록 |
| 공개 S3 버킷 | 명시 없음 | `boaz-archiving` 공개 읽기(`boazweb`은 2026-12-22 삭제) | decisions 기록 |
| 관리 대상 외 버킷·레코드·OAI | 명시 없음 | `survey-*`, 레거시 OAI 2개, 고아 ACM CNAME 3개(`boaz-website*`·`boazweb`·OAI 2개는 2026-12-22 삭제) | excluded 기록 |
