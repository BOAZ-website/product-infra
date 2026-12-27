// 홈페이지(www) SPA 경로 재작성 (product-infra #160)
// 마지막 경로 조각에 점(.)이 없으면 SPA 경로로 보고 /index.html을 준다(/apply, /auth/callback 등)
// 점이 있는 경로(/assets/*.js, /landing.html 등)는 그대로 S3에 요청한다. 없는 파일은 S3가 403을 돌려준다
// 로그(product-infra #191): 점이 있는 경로의 uri와 User-Agent를 남긴다(IP 제외). 4xx 경보 때 실패한 요청의 경로를 확인하는 데 쓴다
// 홈페이지 가용성 점검(modules/obs/lambda/health_check의 USER_AGENT) 요청은 남기지 않는다
function handler(event) {
  var request = event.request;
  var uri = request.uri;
  var last = uri.substring(uri.lastIndexOf('/') + 1);
  if (last.indexOf('.') === -1) {
    request.uri = '/index.html';
  } else {
    var ua = request.headers['user-agent'] ? request.headers['user-agent'].value : '-';
    if (ua !== 'boaz-health-check') {
      console.log('dot ' + (uri.indexOf('/assets/') === 0 ? 'assets' : 'other') + ' ' + uri + ' ua=' + ua.substring(0, 200));
    }
  }
  return request;
}
