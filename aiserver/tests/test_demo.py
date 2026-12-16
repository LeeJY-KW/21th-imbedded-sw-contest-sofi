import base64
from io import BytesIO

from PIL import Image

from app import create_app
from config import Settings
from food_scanner import FoodScanner
from rate_limit import RateLimiter


def _jpeg_base64(color='white'):
    buffer = BytesIO()
    Image.new('RGB', (8, 8), color).save(buffer, 'JPEG')
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def _make_client(tmp_path, ocr_texts=None, barcodes=None, **overrides):
    """사진 색으로 서로 다른 OCR 결과를 흉내 낸다: 흰색=바코드 면, 검은색=성분표 면."""
    settings = Settings(data_dir=str(tmp_path), save_images=False, **overrides)

    def is_white(image):
        return image.convert('RGB').getpixel((0, 0))[0] > 128

    scanner = FoodScanner(
        settings,
        ocr=lambda image_bytes, image_format: (
            ocr_texts if ocr_texts is not None
            else (['바코드 면'] if is_white(Image.open(BytesIO(image_bytes))) else ['원재료: 우유, 땅콩', '2030.01.31'])
        ),
        lookup=lambda code: '테스트 과자',
        barcode_decoder=lambda image: (barcodes if barcodes is not None else (['8801234567890'] if is_white(image) else [])),
    )
    return create_app(settings, scanner=scanner).test_client()


def test_demo_page_and_assets(tmp_path):
    client = _make_client(tmp_path)
    page = client.get('/')
    assert page.status_code == 200
    assert '듣는' in page.get_data(as_text=True)
    assert client.get('/demo/logo.png').status_code == 200
    assert client.get('/demo/icon.png').status_code == 200
    assert client.get('/demo/../app.py').status_code == 404  # 폴더 밖 파일은 못 읽음


def test_demo_scan_merges_photos_and_saves_nothing(tmp_path):
    client = _make_client(tmp_path)
    response = client.post('/demo/scan', json={'images': [_jpeg_base64('white'), _jpeg_base64('black')]})
    assert response.status_code == 200
    assert response.get_json() == {'name': '테스트 과자', 'allergy': ['우유', '땅콩'], 'date': '2030년01월31일'}
    # 기기용 흐름(ImgReceive)·저장 목록에는 아무 영향이 없어야 한다
    assert client.get('/ImgReceive').get_json() == {}
    assert client.get('/getFood').get_json() == []


def test_demo_scan_with_nothing_found(tmp_path):
    client = _make_client(tmp_path, ocr_texts=[], barcodes=[])
    data = client.post('/demo/scan', json={'images': [_jpeg_base64()]}).get_json()
    assert data == {'name': None, 'allergy': [], 'date': '0'}


def test_demo_scan_validates_input(tmp_path):
    client = _make_client(tmp_path)
    assert client.post('/demo/scan', json={}).status_code == 400
    assert client.post('/demo/scan', json={'images': []}).status_code == 400
    assert client.post('/demo/scan', json={'images': [_jpeg_base64()] * 4}).status_code == 400
    assert client.post('/demo/scan', json={'images': [123]}).status_code == 400
    response = client.post('/demo/scan', json={'images': ['not-an-image']})
    assert response.status_code == 400
    assert '사진' in response.get_json()['message']


def test_demo_scan_rate_limit(tmp_path):
    client = _make_client(tmp_path, demo_rate_per_min=2)
    body = {'images': [_jpeg_base64()]}
    assert client.post('/demo/scan', json=body).status_code == 200
    assert client.post('/demo/scan', json=body).status_code == 200
    assert client.post('/demo/scan', json=body).status_code == 429


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(2, window_seconds=60, clock=lambda: now[0])
    assert limiter.allow('a') and limiter.allow('a')
    assert not limiter.allow('a')
    assert limiter.allow('b')            # IP마다 따로 센다
    now[0] = 61
    assert limiter.allow('a')            # 1분 지나면 다시 허용
    assert RateLimiter(0).allow('a')     # 0이면 제한 없음


def test_demo_can_be_turned_off(tmp_path):
    client = _make_client(tmp_path, enable_demo=False)
    assert client.get('/').status_code == 404
    assert client.post('/demo/scan', json={'images': [_jpeg_base64()]}).status_code == 404
    assert client.get('/health').status_code == 200


def test_basic_auth(tmp_path):
    client = _make_client(tmp_path, basic_auth_user='sofi', basic_auth_password='pw-123')
    good = {'Authorization': 'Basic ' + base64.b64encode(b'sofi:pw-123').decode()}
    bad = {'Authorization': 'Basic ' + base64.b64encode(b'sofi:wrong').decode()}

    assert client.get('/health').status_code == 200          # 상태 확인은 열어 둠
    response = client.get('/')
    assert response.status_code == 401
    assert 'Basic' in response.headers['WWW-Authenticate']
    assert client.get('/getUser', headers=bad).status_code == 401
    assert client.get('/getUser', headers=good).status_code == 200
    assert client.get('/', headers=good).status_code == 200
