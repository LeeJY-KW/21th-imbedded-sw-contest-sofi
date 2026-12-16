import base64
from io import BytesIO

import pytest
from PIL import Image

from app import create_app
from config import Settings
from food_scanner import (ChainedLookup, FoodScanner, FoodSafetyLookup, parse_food_safety_name,
                          parse_product_name)


def _jpeg_base64():
    buffer = BytesIO()
    Image.new('RGB', (8, 8), 'white').save(buffer, 'JPEG')
    return base64.b64encode(buffer.getvalue()).decode('ascii')


@pytest.fixture
def client(tmp_path):
    settings = Settings(data_dir=str(tmp_path), save_images=False)
    scanner = FoodScanner(
        settings,
        ocr=lambda image_bytes, image_format: ['원재료: 우유, 대두', '2024.06.30'],
        lookup=lambda code: '테스트 우유' if code == '8801234567890' else None,
        barcode_decoder=lambda image: ['8801234567890'],
    )
    app = create_app(settings, scanner=scanner)
    return app.test_client()


def test_scan_flow(client):
    assert client.get('/ImgReceive').get_json() == {}

    response = client.post('/ImgSend', json={'data': _jpeg_base64()})
    assert response.status_code == 200
    assert response.get_json()['status'] == 'success'  # 기존 클라이언트가 보는 값

    food = client.get('/ImgReceive').get_json()
    assert food['id'] == 0
    assert food['name'] == '테스트 우유'
    assert food['allergy'] == ['우유', '대두']
    assert food['date'] == '2024년06월30일'
    assert '년 ' in food['time'] and '초' in food['time']

    # 한 번 꺼내면 비워짐, 저장된 목록에는 남음
    assert client.get('/ImgReceive').get_json() == {}
    assert [item['name'] for item in client.get('/getFood').get_json()] == ['테스트 우유']


def test_img_send_rejects_bad_input(client):
    assert client.post('/ImgSend', json={}).status_code == 400
    assert client.post('/ImgSend', json={'data': 'not-an-image'}).status_code == 400


def test_img_send_rejects_too_large_body(client):
    big = 'x' * (11 * 1024 * 1024)
    response = client.post('/ImgSend', data=big, content_type='application/json')
    assert response.status_code == 413


def test_user_crud(client):
    assert client.post('/saveUser', json={'name': ' 홍길동 ', 'allergy': '땅콩'}).status_code == 200
    assert client.post('/saveUser', json={'name': '김철수', 'allergy': '우유'}).status_code == 200
    users = client.get('/getUser').get_json()
    assert users == [
        {'id': 0, 'name': '홍길동', 'allergy': '땅콩'},
        {'id': 1, 'name': '김철수', 'allergy': '우유'},
    ]

    assert client.delete('/deleteUser', json={'id': '0'}).status_code == 200  # 음성 명령은 문자열 id
    assert client.delete('/deleteUser', json={'id': 0}).status_code == 404
    assert client.delete('/deleteUser', json={'id': 'abc'}).status_code == 400

    # 비어 있는 가장 작은 id를 다시 씀
    client.post('/saveUser', json={'name': '이영희', 'allergy': '게'})
    assert [user['id'] for user in client.get('/getUser').get_json()] == [1, 0]


@pytest.mark.parametrize('body', [
    {'name': '', 'allergy': '땅콩'},
    {'name': 'x' * 31, 'allergy': '땅콩'},
    {'name': '홍길동', 'allergy': 3},
    {'name': '홍길동', 'allergy': 'x' * 201},
    {},
])
def test_save_user_rejects_invalid(client, body):
    assert client.post('/saveUser', json=body).status_code == 400


def test_response_shape_matches_android_parser(client):
    """안드로이드 앱이 글자 위치로 잘라 읽으므로, 예전 응답 모양(정렬·들여쓰기·\\u 이스케이프)을 유지한다."""
    client.post('/saveUser', json={'name': '홍길동', 'allergy': '땅콩'})
    raw = client.get('/getUser').get_data(as_text=True)
    assert raw == (
        '[\n  {\n    "allergy": "\\ub545\\ucf69",\n    "id": 0,\n'
        '    "name": "\\ud64d\\uae38\\ub3d9"\n  }\n]\n'
    )


def test_health_reports_ocr_status(client):
    assert client.get('/health').get_json() == {'status': 'ok', 'ocr': False}


def test_parse_product_name():
    page = '<li>8801234567890</li><li><strong>맛있는 &amp; 우유</strong></li>'
    assert parse_product_name(page, '8801234567890') == '맛있는 & 우유'
    assert parse_product_name(page, '0000000000000') is None
    assert parse_product_name('<p>1234567890123</p><strong>에 대한 검색 결과가 없습니다.</strong>',
                              '1234567890123') is None


def test_parse_food_safety_name():
    found = {'C005': {'total_count': '1', 'row': [
        {'PRDLST_NM': '요거트 시리얼', 'BAR_CD': '8809261539906', 'BSSH_NM': '(주)씨알푸드'}],
        'RESULT': {'CODE': 'INFO-000', 'MSG': '정상처리되었습니다.'}}}
    assert parse_food_safety_name(found, '8809261539906') == '요거트 시리얼'
    assert parse_food_safety_name(found, '8800000000000') is None   # 다른 바코드 줄은 무시
    empty = {'C005': {'total_count': '0', 'RESULT': {'CODE': 'INFO-200', 'MSG': '해당하는 데이터가 없습니다.'}}}
    assert parse_food_safety_name(empty, '8809261539906') is None
    bad_key = {'RESULT': {'CODE': 'INFO-100', 'MSG': '인증키가 유효하지 않습니다.'}}
    assert parse_food_safety_name(bad_key, '8809261539906') is None


def test_food_safety_lookup_skips_without_key(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError('인증키가 없으면 요청하지 않아야 함')
    monkeypatch.setattr('food_scanner.requests.get', fail)
    assert FoodSafetyLookup('https://example.invalid/api', '', 5)('8809261539906') is None


def test_chained_lookup_uses_next_source_only_when_needed():
    calls = []

    def first(code):
        calls.append('first')
        return '신라면' if code == '1' else None

    def second(code):
        calls.append('second')
        return '요거트 시리얼'

    lookup = ChainedLookup(first, second)
    assert lookup('1') == '신라면' and calls == ['first']
    assert lookup('2') == '요거트 시리얼' and calls == ['first', 'first', 'second']
