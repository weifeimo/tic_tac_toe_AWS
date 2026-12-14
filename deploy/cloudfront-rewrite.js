// CloudFront Function（Viewer request）。S3 を OAC で配信するとき、/login/ や /login を
// S3 上の login/index.html に対応させる（S3 の REST エンドポイントは index.html を自動で補わない）。
// next.config.ts の trailingSlash: true で、各ページは <path>/index.html として書き出される。
function handler(event) {
  var request = event.request;
  var uri = request.uri;

  if (uri.endsWith('/')) {
    request.uri = uri + 'index.html';
  } else if (uri.indexOf('.') === -1) {
    // 拡張子のないパス（/login）は /login/index.html へ
    request.uri = uri + '/index.html';
  }
  return request;
}
