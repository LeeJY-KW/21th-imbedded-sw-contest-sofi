"""SOFI AI 서버 (Flask).

ESP32-CAM / webOS 웹앱이 보낸 식품 사진에서 상품명·알레르기·유통기한을 뽑아 저장하고,
사용자(알레르기 정보) 목록을 관리한다. 일반 사용자가 체험할 수 있는 데모 페이지(/)도 제공한다.

실행:  python app.py        (설정은 .env 또는 환경변수, .env.example 참고)
"""
from __future__ import annotations

import hmac
import logging
import os
import time
from typing import Optional

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Settings
from food_scanner import FoodScanner, InvalidImageError
from rate_limit import RateLimiter
from storage import JsonListStore

MAX_NAME_LEN = 30      # 사용자 이름 최대 길이
MAX_ALLERGY_LEN = 200  # 알레르기 정보 최대 길이
DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo')

logger = logging.getLogger('sofi')


def create_app(settings: Optional[Settings] = None, scanner: Optional[FoodScanner] = None) -> Flask:
    _configure_logging()
    settings = settings or Settings.from_env()
    app = Flask(__name__, static_folder=None)
    app.config['MAX_CONTENT_LENGTH'] = settings.max_upload_bytes
    app.config['SOFI_SETTINGS'] = settings
    if settings.trust_proxy:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # 안드로이드 앱은 응답 문자열을 글자 위치로 잘라서 읽는다(TodayActivity 등).
    # 그래서 예전 응답 모양(키 정렬, 들여쓰기, 한글 \u 이스케이프)을 그대로 유지해야 한다.
    app.json.sort_keys = True
    app.json.compact = False
    app.json.ensure_ascii = True

    users = JsonListStore(settings.user_file)
    products = JsonListStore(settings.product_file)
    scanner = scanner or FoodScanner(settings)
    demo_limiter = RateLimiter(settings.demo_rate_per_min, window_seconds=60)

    if not settings.ocr_enabled:
        logger.warning('CLOVA OCR 설정이 없습니다. 알레르기·유통기한 인식이 동작하지 않습니다.')
    if not settings.foodsafety_api_key:
        logger.info('FOODSAFETY_API_KEY 가 없어 상품명은 유통상품 표준DB에서만 찾습니다.')

    # ---------------- 접속 비밀번호(선택) ----------------

    if settings.basic_auth_enabled:
        @app.before_request
        def require_basic_auth():
            if request.path == '/health':
                return None
            auth = request.authorization
            if (auth is not None
                    and _same_text(auth.username, settings.basic_auth_user)
                    and _same_text(auth.password, settings.basic_auth_password)):
                return None
            return Response('인증이 필요합니다.', 401,
                            {'WWW-Authenticate': 'Basic realm="SOFI", charset="UTF-8"'})

    # ---------------- 식품 스캔 (ESP32 · 웹OS 앱) ----------------

    @app.route('/ImgSend', methods=['POST'])
    def receive_image():
        """사진 한 장(base64)을 받아 처리한다. 요청: {"data": "<base64>"}"""
        body = request.get_json(silent=True) or {}
        image_data = body.get('data')
        if not isinstance(image_data, str) or not image_data:
            return jsonify({'status': 'error', 'message': 'data(base64 이미지)가 없습니다.'}), 400
        try:
            found = scanner.process(image_data)
        except InvalidImageError as error:
            logger.warning('이미지를 열 수 없음: %s', error)
            return jsonify({'status': 'error', 'message': '이미지를 열 수 없습니다.'}), 400
        except Exception:
            logger.exception('이미지 처리 중 오류')
            return jsonify({'status': 'error'}), 500
        # 이번 사진에서 찾은 내용도 함께 돌려준다(기존 클라이언트는 status만 보므로 영향 없음).
        return jsonify({'status': 'success', 'result': found})

    @app.route('/ImgReceive', methods=['GET', 'POST'])
    def send_scan_result():
        """지금까지 모은 스캔 결과를 product.json에 저장하고 돌려준다. 아직 없으면 {}."""
        result = scanner.pop_result()
        if result is None:
            return jsonify({})
        result['time'] = _korean_timestamp()
        saved = products.add(result)
        return jsonify(saved)

    @app.route('/getFood', methods=['GET', 'POST'])
    def get_food():
        return jsonify(products.load())

    # ---------------- 사용자 ----------------

    @app.route('/getUser', methods=['GET', 'POST'])
    def get_user():
        return jsonify(users.load())

    @app.route('/saveUser', methods=['GET', 'POST'])
    def save_user():
        body = request.get_json(silent=True) or {}
        name = body.get('name')
        allergy = body.get('allergy')
        if not _valid_name(name) or not _valid_allergy(allergy):
            return 'Invalid name or allergy.', 400
        users.add({'name': name.strip(), 'allergy': allergy})
        return 'Data has been successfully saved.', 200

    @app.route('/deleteUser', methods=['DELETE'])
    def delete_user():
        body = request.get_json(silent=True) or {}
        try:
            user_id = int(body.get('id'))
        except (TypeError, ValueError):
            return 'Invalid id.', 400
        if not users.delete(user_id):
            return 'User not found.', 404
        return 'Data has been successfully deleted.', 200

    # ---------------- 상태 확인 ----------------

    @app.route('/health', methods=['GET'])
    def health():
        return jsonify({'status': 'ok', 'ocr': settings.ocr_enabled})

    # ---------------- 사용자용 데모 ----------------

    if settings.enable_demo:
        @app.route('/', methods=['GET'])
        def demo_page():
            response = send_from_directory(DEMO_DIR, 'index.html')
            response.headers['Cache-Control'] = 'no-cache'
            return response

        @app.route('/demo/<path:filename>', methods=['GET'])
        def demo_asset(filename):
            return send_from_directory(DEMO_DIR, filename, max_age=3600)

        @app.route('/demo/scan', methods=['POST'])
        def demo_scan():
            """데모: 사진 1~N장을 받아 한 식품으로 분석해 돌려준다. 아무것도 저장하지 않는다.

            요청: {"images": ["<base64>", ...]}
            응답: {"name": "상품명 또는 null", "allergy": [...], "date": "2024년05월12일 또는 0"}
            """
            body = request.get_json(silent=True) or {}
            images = body.get('images')
            if (not isinstance(images, list) or not images
                    or len(images) > settings.demo_max_images
                    or not all(isinstance(item, str) and item for item in images)):
                return jsonify({'message': f'사진을 1~{settings.demo_max_images}장 보내 주세요.'}), 400
            if not demo_limiter.allow(request.remote_addr or 'unknown'):
                return jsonify({'message': '요청이 많아요. 1분 뒤에 다시 시도해 주세요.'}), 429
            try:
                result = scanner.analyze_many(images)
            except InvalidImageError:
                return jsonify({'message': '사진을 열 수 없어요. 다른 사진으로 시도해 주세요.'}), 400
            except Exception:
                logger.exception('데모 분석 중 오류')
                return jsonify({'message': '분석 중 문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.'}), 500
            return jsonify(result)

    return app


def _configure_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')


def _same_text(given: Optional[str], expected: str) -> bool:
    """비밀번호 비교. 걸리는 시간으로 값을 추측하지 못하게 compare_digest를 쓴다."""
    return hmac.compare_digest((given or '').encode('utf-8'), expected.encode('utf-8'))


def _valid_name(name) -> bool:
    return isinstance(name, str) and 0 < len(name.strip()) <= MAX_NAME_LEN


def _valid_allergy(allergy) -> bool:
    if isinstance(allergy, str):
        return len(allergy) <= MAX_ALLERGY_LEN
    if isinstance(allergy, list):
        return all(isinstance(item, str) for item in allergy) and len(''.join(allergy)) <= MAX_ALLERGY_LEN
    return False


def _korean_timestamp() -> str:
    """예) '2023년 10월 21일 9시 5분 3초'. 안드로이드 앱이 이 모양(0 채움 없음)을 기준으로 오늘 날짜를 비교한다."""
    t = time.localtime()
    return f'{t.tm_year}년 {t.tm_mon}월 {t.tm_mday}일 {t.tm_hour}시 {t.tm_min}분 {t.tm_sec}초'


if __name__ == '__main__':
    app_settings = Settings.from_env()
    create_app(app_settings).run(host=app_settings.host, port=app_settings.port, debug=app_settings.debug)
