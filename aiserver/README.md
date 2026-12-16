# SOFI AI 서버 (Flask)

ESP32-CAM과 webOS 웹앱이 보낸 식품 사진에서 상품명(바코드), 알레르기 유발 식품과 유통기한(CLOVA OCR)을 뽑아 저장하고, 사용자별 알레르기 정보를 관리합니다. 일반 사용자가 브라우저로 체험할 수 있는 데모 페이지(`/`)도 함께 제공합니다.

## 파일 구성

| 파일 | 역할 |
|---|---|
| `app.py` | Flask 앱과 API 경로. 실행 시작점 |
| `config.py` | 설정값을 환경변수나 `.env`에서 읽음 |
| `food_scanner.py` | 사진 디코딩, 바코드 인식(pyzbar), 상품명 검색(유통상품 표준DB → 식품안전나라), CLOVA OCR 호출, 여러 장의 결과 합치기 |
| `food_parser.py` | OCR 글자에서 알레르기 유발 식품과 유통기한 찾기 (외부 호출 없는 순수 함수) |
| `storage.py` | `user.json`·`product.json` 읽기와 쓰기 (동시 쓰기 잠금, 안전한 저장) |
| `rate_limit.py` | 데모 분석 요청의 IP별 횟수 제한 |
| `demo/` | 사용자용 데모 페이지 (`/`) |
| `tests/` | pytest 테스트 |
| `Dockerfile`, `docker-compose.yml`, `deploy/` | 서버 배포용 파일 (Docker, systemd) |

## 실행

```bash
cd aiserver
pip install -r requirements.txt
cp .env.example .env        # CLOVA OCR 주소·시크릿 입력
python app.py
```

- pyzbar를 쓰려면 zbar 라이브러리가 필요합니다. Windows는 pip 설치에 포함돼 있고, Linux는 `sudo apt install libzbar0`, macOS는 `brew install zbar`로 설치합니다.
- OCR 설정이 없어도 서버는 켜집니다. 다만 알레르기와 유통기한 인식은 건너뜁니다. 상태는 `GET /health`로 확인할 수 있습니다.
- `python app.py`는 Flask 개발용 서버입니다. 오래 띄워 둘 서버라면 `waitress-serve --port=5501 --call app:create_app`(requirements에 포함)이나 Docker(`docker compose up -d --build`)로 실행하세요.

## 데모 페이지

서버를 띄운 뒤 브라우저에서 `http://서버주소:5501/`로 접속합니다. 휴대폰으로 식품을 찍으면(최대 3장) 상품명, 유통기한(D-day), 알레르기 성분을 보여주고 음성으로 읽어 줍니다. 알레르기가 있는 사람을 등록해 두면, 해당 성분이 있을 때 이름을 불러 경고합니다.

- 방문자끼리 섞이지 않도록 데모는 아무것도 저장하지 않습니다(사진, 결과 모두). 등록한 사람과 최근 기록은 방문자 브라우저(localStorage)에만 남습니다.
- 기기용 흐름(`/ImgSend`·`/ImgReceive`, `user.json`·`product.json`)과는 완전히 분리돼 있습니다.
- OCR 요금 보호를 위해 IP마다 1분에 `DEMO_RATE_PER_MIN`번(기본 6번)까지만 분석합니다.

오라클 클라우드 서버에 올리는 방법은 [DEPLOY_ORACLE.md](DEPLOY_ORACLE.md)에 있습니다.

## 설정 (`.env` 또는 환경변수)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `CLOVA_OCR_URL` | (없음) | CLOVA OCR API Gateway 주소 |
| `CLOVA_OCR_SECRET` | (없음) | CLOVA OCR 시크릿 키 |
| `FOODSAFETY_API_KEY` | (없음) | 식품안전나라 인증키(무료). 표준DB에 없는 상품명을 한 번 더 찾음. 비우면 건너뜀 |
| `FLASK_HOST` / `FLASK_PORT` | `0.0.0.0` / `5501` | 서버 주소와 포트 |
| `FLASK_DEBUG` | `0` | 외부에 열린 서버에서는 켜지 마세요 (디버거로 원격 코드 실행 가능) |
| `REQUEST_TIMEOUT` | `10` | OCR·상품 검색 요청 제한 시간(초) |
| `MAX_UPLOAD_MB` | `10` | 요청 본문 최대 크기 |
| `SAVE_IMAGES` | `1` | 받은 사진을 `image/`에 남길지 |
| `SOFI_DATA_DIR` | `aiserver/` | `user.json`·`product.json`·`image/` 위치 |
| `ENABLE_DEMO` | `1` | 데모 페이지(`/`, `/demo/*`)를 켤지 |
| `DEMO_RATE_PER_MIN` | `6` | IP마다 1분에 허용하는 데모 분석 횟수 (0이면 제한 없음) |
| `DEMO_MAX_IMAGES` | `3` | 데모에서 한 번에 분석할 사진 수 |
| `TRUST_PROXY` | `0` | Caddy·nginx 뒤에 둘 때 1 (`X-Forwarded-For`로 방문자 IP 확인) |
| `BASIC_AUTH_USER` / `BASIC_AUTH_PASSWORD` | (없음) | 둘 다 정하면 서버 전체(`/health` 제외)에 아이디·비밀번호가 걸림. 비공개로 시연할 때만 사용 |

## API

| 경로 | 메서드 | 요청 | 응답 |
|---|---|---|---|
| `/ImgSend` | POST | `{"data": "<base64 이미지>"}` | `{"status": "success", "result": {"name", "allergy", "date"}}` 또는 400/413/500 |
| `/ImgReceive` | GET, POST | | 모인 스캔 결과를 저장한 뒤 돌려줌 `{"id", "name", "allergy", "date", "time"}`. 아직 결과가 없으면 `{}` |
| `/getFood` | GET, POST | | 저장된 식품 목록 |
| `/getUser` | GET, POST | | 사용자 목록 |
| `/saveUser` | POST | `{"name": "홍길동", "allergy": "땅콩"}` | 200 / 400 |
| `/deleteUser` | DELETE | `{"id": 0}` | 200 / 400 / 404 |
| `/health` | GET | | `{"status": "ok", "ocr": true/false}` |
| `/` | GET | | 데모 페이지 |
| `/demo/scan` | POST | `{"images": ["<base64>", ...]}` (1~3장) | `{"name": "상품명 또는 null", "allergy": [...], "date": "..."}`. 저장하지 않음. 400/429/500 |

> 안드로이드 앱은 `/getFood`·`/getUser` 응답 문자열을 글자 위치로 잘라 읽습니다. 그래서 응답 모양(키 정렬, 들여쓰기 2칸, 한글 `\u` 이스케이프)을 바꾸면 앱이 깨집니다. `tests/test_app.py`의 `test_response_shape_matches_android_parser`가 이 모양을 확인합니다.

## 인식 규칙

- **알레르기**: 식품 알레르기 표시 기준 19종 이름으로 저장합니다(웹·음성 등록 이름과 같음). 계란·달걀은 `난류`, 소고기는 `쇠고기`, 아황산은 `아황산류`로 저장합니다. 굴·전복·홍합을 찾으면 `조개류`도 함께 넣습니다. `밀`·`게`·`잣`은 따로 떨어진 낱말일 때만 인정합니다(`메밀`은 밀이 아님).
- **유통기한**: `2024.05.12`, `24.05.12`(YY.MM.DD), `05.12.2024` 같은 날짜를 찾아 그중 가장 늦은 날짜를 `2024년05월12일` 모양으로 저장합니다. 실제로 없는 날짜는 버립니다. 못 찾으면 `0`입니다.

## 테스트

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```
