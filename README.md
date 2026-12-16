# SOFI - 시각 장애인을 위한 음성 인식 식품 스캐너

**제21회 임베디드 SW 경진대회 대상 수상 (산업통상자원부 장관상)**

SOFI는 시각 장애인을 위한 스마트 식품 정보 인식 시스템입니다.  
웹 앱에서 식품을 촬영하면 AI 서버가 바코드 및 식품 정보를 분석하고,  
음성으로 식품명, 유통기한, 사용자의 알레르기 여부를 경고합니다.  
Google Assistant와 TTS 기능을 통해 모든 기능을 음성으로 제어할 수 있도록 구성했습니다.
- [YouTube 시연 영상](https://youtu.be/GVSaJLW1eDQ)
- [프로젝트 보고서 보기 (PDF)](./docs/report.pdf)

---

## 📌 주요 기능

- ESP32-CAM으로 식품 이미지 촬영 및 서버 전송
- 바코드 인식(Pyzbar), 유통기한 및 성분 정보 추출(OCR)
- 사용자 등록 알레르기 정보와 비교 후 TTS로 경고
- Google Assistant API와 webOS 기반 음성 명령 처리
- 사용자 정보 및 스캔 결과 저장(json)

---

## 🧠 기술 스택

- **Frontend**: HTML, JavaScript (webOS 호환)
- **Backend**: Python (Flask)
- **AI/인식 처리**: CLOVA OCR, Pyzbar
- **음성 처리**: Google Assistant API, Google TTS, LS2 API
- **Hardware**: ESP32-CAM, Arduino, Servo Motor

---

## 🧩 시스템 구성도

사용자 → Web App → Camera 촬영 요청<br>
 ↓<br>
ESP32-CAM → Flask 서버 → 이미지 저장 및 처리<br>
 ↓<br>
바코드 / 텍스트 인식<br>
 ↓<br>
사용자 알레르기 정보와 대조 → TTS 경고

---

## 🗂 프로젝트 구조

- `aiserver/`: Flask 기반의 AI 서버 코드
- `arduino/`: ESP32-CAM 관련 아두이노 코드
- `mobile_app/`: 모바일 애플리케이션 코드
- `website/`: webOS 기반의 웹 애플리케이션 코드
- `docs/`: 프로젝트 보고서 (PDF)
- `appinfo.json`: webOS 앱 설정 (진입점 `website/index.html`)

---

## 🔐 실행 전 설정

API 키·Wi-Fi 비밀번호·서버 주소는 코드에 적지 않고 아래 파일에서 읽습니다. `.env`, `secrets.h`, `local.properties`는 git에 올라가지 않습니다.

| 구성 요소 | 설정 방법 |
|---|---|
| `aiserver/` (Flask) | `pip install -r aiserver/requirements.txt` 후 `aiserver/.env.example`을 `aiserver/.env`로 복사하고 CLOVA OCR 주소·시크릿을 채웁니다. 디버그 모드는 기본으로 꺼져 있습니다(`FLASK_DEBUG=0`). 자세한 내용은 [aiserver/README.md](aiserver/README.md)에 있습니다. |
| `arduino/esp-32cam/` | `secrets.example.h`를 같은 폴더에 `secrets.h`로 복사하고 Wi-Fi와 서버 주소를 채웁니다. |
| `mobile_app/` | `mobile_app/local.properties`에 `sofi.serverUrl=http://서버주소:5501`을 추가합니다. |
| `website/` | `website/js/config.js`의 `server_ip`를 실제 서버 주소로 바꿉니다. |

---
