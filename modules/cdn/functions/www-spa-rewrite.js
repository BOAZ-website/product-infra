// 홈페이지(www) SPA 경로 재작성 (product-infra #160)
// 마지막 경로 조각에 점(.)이 없으면 SPA 경로로 보고 /index.html을 준다(/apply, /auth/callback 등)
// 점이 있는 경로(/assets/*.js, /landing.html 등)는 그대로 S3에 요청한다. 없는 파일은 S3가 403을 돌려준다
function handler(event) {
  var request = event.request;
  var uri = request.uri;
  var last = uri.substring(uri.lastIndexOf('/') + 1);
  if (last.indexOf('.') === -1) {
    request.uri = '/index.html';
  }
  return request;
}
