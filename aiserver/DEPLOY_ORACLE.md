# 오라클 클라우드 서버에 SOFI 데모 올리기

Oracle Cloud 인스턴스(Ubuntu 기준)에 Docker로 AI 서버를 띄웁니다. 다 띄우고 나면 누구나 브라우저에서 `http://<서버 공인 IP>:5501/`로 데모를 써볼 수 있습니다.

데모에서 방문자가 할 수 있는 것:
- 휴대폰으로 식품을 찍어(최대 3장) 상품명, 유통기한(D-day), 알레르기 성분 확인
- 결과를 음성으로 듣기 (SOFI의 핵심 기능)
- 알레르기가 있는 사람을 등록해 두고, 해당 성분이 있으면 이름을 불러 경고 받기

방문자의 사진과 결과는 서버에 저장되지 않습니다. 등록한 사람과 최근 기록은 방문자 브라우저에만 남습니다.

---

## 1. 포트 열기 (두 군데 다 열어야 함)

**① OCI 콘솔 (클라우드 방화벽)**
네트워킹 → 가상 클라우드 네트워크 → (내 VCN) → 보안 목록 → Default Security List → 수신 규칙 추가
- 소스 CIDR: `0.0.0.0/0` (누구나 접속하는 데모)
- IP 프로토콜: TCP, 대상 포트: `5501` (HTTPS를 쓸 거면 `80`, `443`)

**② 서버 안 방화벽**
Oracle의 Ubuntu 이미지는 iptables로 기본 포트 외에는 다 막혀 있습니다.

```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 5501 -j ACCEPT
sudo netfilter-persistent save
```

Oracle Linux라면 다음과 같이 엽니다.

```bash
sudo firewall-cmd --permanent --add-port=5501/tcp && sudo firewall-cmd --reload
```

## 2. Docker 설치 (Ubuntu, 이미 있으면 건너뛰기)

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER      # 적용하려면 로그아웃 후 다시 접속
```

## 3. 코드 받기

```bash
git clone https://github.com/LeeJY-KW/21th-imbedded-sw-contest-sofi.git
cd 21th-imbedded-sw-contest-sofi/aiserver
```

## 4. 설정 파일(.env) 만들기

```bash
cp .env.example .env
nano .env
```

```ini
CLOVA_OCR_URL=...           # CLOVA OCR API Gateway 주소
CLOVA_OCR_SECRET=...        # CLOVA OCR 시크릿 키
DEMO_RATE_PER_MIN=6         # 같은 IP가 1분에 분석할 수 있는 횟수 (OCR 요금 보호)
```

- 공개 데모라서 OCR 호출 횟수가 곧 요금입니다. NAVER Cloud 콘솔에서 CLOVA OCR 월 사용량 알림이나 한도를 꼭 걸어 두세요.
- 지인에게만 보여주려면 `BASIC_AUTH_USER`·`BASIC_AUTH_PASSWORD`를 채워 비밀번호를 걸 수 있습니다.

## 5. 실행

```bash
mkdir -p data                  # 데이터 폴더를 내 계정으로 먼저 만들어야 컨테이너가 쓸 수 있음
docker compose up -d --build
docker compose logs -f         # 로그 보기 (Ctrl+C로 빠져나옴)
curl http://localhost:5501/health
```

`{"ocr": true, "status": "ok"}`가 나오면 정상입니다. 휴대폰 브라우저로 `http://<서버 공인 IP>:5501/`에 접속해 보세요.

| 할 일 | 명령 |
|---|---|
| 중지 | `docker compose down` |
| 코드 업데이트 후 다시 띄우기 | `git pull && docker compose up -d --build` |
| 기기용 데이터 위치 | `aiserver/data/` (`user.json`, `product.json`, `image/`) |

## 6. (권장) 도메인 + HTTPS

도메인이 있다면 Caddy를 앞에 두는 걸 권장합니다. 인증서가 자동으로 붙어 `https://sofi.example.com`처럼 접속할 수 있습니다. 일부 휴대폰 브라우저는 HTTPS가 아닌 페이지에서 카메라·음성 기능을 제한하기도 합니다.

```bash
sudo apt install -y caddy
sudo tee /etc/caddy/Caddyfile >/dev/null <<'EOF'
sofi.example.com {
    reverse_proxy localhost:5501
}
EOF
sudo systemctl reload caddy
```

- `.env`에 `TRUST_PROXY=1`을 넣고 `docker compose up -d`로 다시 띄우세요. 이래야 요청 횟수 제한이 방문자 IP별로 제대로 동작합니다.
- 80·443 포트를 1단계처럼 두 군데에서 열고, 5501은 보안 목록에서 닫아도 됩니다.

## 문제 해결

| 증상 | 확인할 것 |
|---|---|
| 브라우저에서 접속이 안 됨 | 1단계의 두 방화벽, `docker compose ps`로 컨테이너 상태 |
| `Permission denied: '/data/...'` | `data` 폴더를 docker가 root로 만든 경우. `sudo chown -R 1000:1000 data` |
| 결과가 계속 "찾지 못했어요" | `curl localhost:5501/health`에서 `"ocr": false`면 `.env`의 OCR 설정 확인 후 `docker compose up -d` |
| "요청이 많아요" 메시지 | `DEMO_RATE_PER_MIN` 제한에 걸린 것. 프록시 뒤라면 `TRUST_PROXY=1`인지 확인 (아니면 모든 방문자가 같은 IP로 보임) |
| 음성이 안 나옴 | 휴대폰 무음 모드, 또는 브라우저에 한국어 음성이 없는 경우 (안드로이드: 설정 → 텍스트 음성 변환에서 한국어 설치) |
