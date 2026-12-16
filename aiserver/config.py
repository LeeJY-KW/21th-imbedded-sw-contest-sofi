"""AI 서버 설정.

모든 값은 환경변수에서 읽는다. aiserver/.env 파일이 있고 python-dotenv가 설치돼 있으면
그 파일의 값도 환경변수로 읽어 온다. 비밀값(OCR 키 등)은 코드에 적지 않는다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv_file() -> None:
    """aiserver/.env 를 읽는다. python-dotenv가 없으면 아무것도 하지 않는다."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(os.path.join(BASE_DIR, '.env'))


def _env_str(name: str, default: str) -> str:
    return os.environ.get(name, default).strip()


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError(f'환경변수 {name} 는 정수여야 합니다: {value!r}') from None


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


@dataclass(frozen=True)
class Settings:
    # Flask 서버
    host: str = '0.0.0.0'
    port: int = 5501
    debug: bool = False  # 켜진 채 외부에 열리면 디버거로 임의 코드 실행이 가능하므로 기본은 끔

    # CLOVA OCR
    clova_ocr_url: str = ''
    clova_ocr_secret: str = ''

    # 바코드로 상품명을 찾는 사이트
    product_search_url: str = 'http://www.allproductkorea.or.kr/products/search'
    request_timeout: int = 10  # 외부 요청 제한 시간(초)

    # 위 사이트에 없을 때 한 번 더 찾는 식품안전나라(식약처) 바코드 API. 인증키가 비어 있으면 건너뛴다.
    foodsafety_api_url: str = 'https://openapi.foodsafetykorea.go.kr/api'
    foodsafety_api_key: str = ''

    # 데이터 저장 위치
    data_dir: str = BASE_DIR
    save_images: bool = True  # 받은 사진을 data_dir/image 에 남길지

    # 요청 본문 최대 크기(MB)
    max_upload_mb: int = 10

    # 사용자용 데모 페이지(/)를 켤지
    enable_demo: bool = True
    demo_max_images: int = 3          # 데모에서 한 번에 분석할 사진 수
    demo_rate_per_min: int = 6        # 같은 IP가 1분에 분석할 수 있는 횟수 (OCR 요금 보호). 0이면 제한 없음

    # 리버스 프록시(Caddy, nginx) 뒤에 둘 때 1로. X-Forwarded-For 로 방문자 IP를 알아낸다.
    trust_proxy: bool = False

    # 둘 다 정하면 서버 전체(/health 제외)에 아이디·비밀번호(HTTP Basic 인증)를 건다. 비공개로 시연할 때만 사용.
    # (ESP32·웹OS 앱은 인증을 보내지 않으므로 그 앱들과 함께 쓸 서버에서는 비워 둔다)
    basic_auth_user: str = ''
    basic_auth_password: str = ''

    @property
    def user_file(self) -> str:
        return os.path.join(self.data_dir, 'user.json')

    @property
    def product_file(self) -> str:
        return os.path.join(self.data_dir, 'product.json')

    @property
    def image_dir(self) -> str:
        return os.path.join(self.data_dir, 'image')

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def ocr_enabled(self) -> bool:
        return bool(self.clova_ocr_url and self.clova_ocr_secret)

    @property
    def basic_auth_enabled(self) -> bool:
        return bool(self.basic_auth_user and self.basic_auth_password)

    @classmethod
    def from_env(cls) -> 'Settings':
        load_dotenv_file()
        return cls(
            host=_env_str('FLASK_HOST', cls.host),
            port=_env_int('FLASK_PORT', cls.port),
            debug=_env_bool('FLASK_DEBUG', cls.debug),
            clova_ocr_url=_env_str('CLOVA_OCR_URL', ''),
            clova_ocr_secret=_env_str('CLOVA_OCR_SECRET', ''),
            product_search_url=_env_str('PRODUCT_SEARCH_URL', cls.product_search_url),
            request_timeout=_env_int('REQUEST_TIMEOUT', cls.request_timeout),
            foodsafety_api_url=_env_str('FOODSAFETY_API_URL', cls.foodsafety_api_url),
            foodsafety_api_key=_env_str('FOODSAFETY_API_KEY', ''),
            data_dir=_env_str('SOFI_DATA_DIR', cls.data_dir) or cls.data_dir,
            save_images=_env_bool('SAVE_IMAGES', cls.save_images),
            max_upload_mb=_env_int('MAX_UPLOAD_MB', cls.max_upload_mb),
            enable_demo=_env_bool('ENABLE_DEMO', cls.enable_demo),
            demo_max_images=_env_int('DEMO_MAX_IMAGES', cls.demo_max_images),
            demo_rate_per_min=_env_int('DEMO_RATE_PER_MIN', cls.demo_rate_per_min),
            trust_proxy=_env_bool('TRUST_PROXY', cls.trust_proxy),
            basic_auth_user=_env_str('BASIC_AUTH_USER', ''),
            basic_auth_password=os.environ.get('BASIC_AUTH_PASSWORD', ''),
        )
