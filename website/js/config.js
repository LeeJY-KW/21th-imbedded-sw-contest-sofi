// 서버 주소는 이 파일 한 곳에서만 관리합니다. 배포할 때 실제 주소로 바꾸세요.
var server_ip = "http://SERVER_IP:5501";

// 서버에서 받은 값을 innerHTML에 넣기 전에 HTML 특수문자를 바꿔
// 이름·식품명 등에 섞인 <script> 같은 코드가 실행되지 않게 합니다(XSS 방지).
function escapeHtml(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}
