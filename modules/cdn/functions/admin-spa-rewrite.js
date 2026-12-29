// 관리자(admin) SPA 경로 재작성 (product-infra #160). 규칙은 www-spa-rewrite.js와 같고 로그는 남기지 않는다
// 마지막 경로 조각에 점(.)이 없으면 /index.html을 주고, 점이 있으면 그대로 S3에 요청한다. 없는 파일은 S3가 403을 돌려준다
function handler(event) {
  var request = event.request;
  var last = request.uri.substring(request.uri.lastIndexOf('/') + 1);
  if (last.indexOf('.') === -1) {
    request.uri = '/index.html';
  }
  return request;
}
