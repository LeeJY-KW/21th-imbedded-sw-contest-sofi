"""사진 한 장을 받아 바코드 → 상품명, OCR → 알레르기·유통기한을 뽑는다.

한 식품을 여러 장(바코드 면, 성분표 면 등)으로 찍어 보내므로, 결과는 ScanSession에
모아 두었다가 /ImgReceive 요청이 오면 한 건으로 꺼낸다.
"""
from __future__ import annotations

import base64
import binascii
import html
import json
import logging
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from io import BytesIO
from typing import Callable, List, Optional

import requests
from PIL import Image, UnidentifiedImageError

from config import Settings
from food_parser import NO_DATE, find_allergens, find_expiry_date

logger = logging.getLogger(__name__)


class InvalidImageError(ValueError):
    """base64 디코딩이나 이미지 열기에 실패했을 때."""


# ---------------------------------------------------------------------------
# 바코드
# ---------------------------------------------------------------------------

def decode_barcodes(image: Image.Image) -> List[str]:
    """사진에서 상품 바코드(숫자 12~14자리)를 읽는다."""
    from pyzbar import pyzbar  # zbar 라이브러리가 필요해서, 실제로 쓸 때만 불러온다

    codes = []
    for result in pyzbar.decode(image):
        code = result.data.decode('ascii', errors='ignore').strip()
        if code.isdigit() and 12 <= len(code) <= 14:
            codes.append(code)
    return codes


# ---------------------------------------------------------------------------
# 바코드 → 상품명
# ---------------------------------------------------------------------------

_STRONG = re.compile(r'<strong[^>]*>(.*?)</strong>', re.S)
_TAG = re.compile(r'<[^>]+>')


class ProductLookup:
    """allproductkorea.or.kr 검색 결과 페이지에서 상품명을 찾는다."""

    def __init__(self, search_url: str, timeout: int):
        self.search_url = search_url
        self.timeout = timeout

    def __call__(self, barcode: str) -> Optional[str]:
        query = json.dumps({'mainKeyword': barcode, 'subKeyword': ''}, separators=(',', ':'))
        try:
            response = requests.get(self.search_url, params={'q': query}, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as error:
            logger.warning('상품 검색 실패 (바코드 %s): %s', barcode, error)
            return None
        return parse_product_name(response.text, barcode)


def parse_product_name(page: str, barcode: str) -> Optional[str]:
    """검색 결과 HTML에서 바코드 바로 뒤에 나오는 <strong> 안의 글자를 상품명으로 본다."""
    position = page.find(barcode)
    if position == -1:
        return None
    match = _STRONG.search(page, position)
    if not match:
        return None
    name = html.unescape(_TAG.sub('', match.group(1))).strip()
    if not name or '검색 결과가 없습니다' in name:
        return None
    return name


# ---------------------------------------------------------------------------
# CLOVA OCR
# ---------------------------------------------------------------------------

class ClovaOcrClient:
    """CLOVA OCR(General) API로 사진 속 글자를 읽는다."""

    def __init__(self, url: str, secret: str, timeout: int):
        self.url = url
        self.secret = secret
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.url and self.secret)

    def __call__(self, image_bytes: bytes, image_format: str) -> List[str]:
        if not self.enabled:
            logger.warning('CLOVA_OCR_URL / CLOVA_OCR_SECRET 이 설정되지 않아 OCR을 건너뜁니다.')
            return []
        message = {
            'images': [{'format': image_format, 'name': 'sofi'}],
            'requestId': str(uuid.uuid4()),
            'version': 'V2',
            'timestamp': int(time.time() * 1000),
        }
        try:
            response = requests.post(
                self.url,
                headers={'X-OCR-SECRET': self.secret},
                data={'message': json.dumps(message)},
                files=[('file', (f'image.{image_format}', image_bytes))],
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as error:
            logger.warning('OCR 요청 실패: %s', error)
            return []
        return [
            field_.get('inferText', '')
            for image in result.get('images', [])
            for field_ in image.get('fields', [])
        ]


# ---------------------------------------------------------------------------
# 여러 장의 결과 모으기
# ---------------------------------------------------------------------------

@dataclass
class ScanSession:
    """지금 스캔 중인 식품 한 건의 정보. 여러 요청이 동시에 접근하므로 잠금을 쓴다."""

    name: str = ''
    allergy: List[str] = field(default_factory=list)
    date: str = ''
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, name: Optional[str], allergies: List[str], expiry_date: str) -> None:
        with self._lock:
            if name:
                self.name = name
            for allergen in allergies:
                if allergen and allergen not in self.allergy:
                    self.allergy.append(allergen)
            if expiry_date:
                self.date = max(self.date, expiry_date)

    def pop(self) -> Optional[dict]:
        """상품명을 찾았으면 모은 결과를 돌려주고 비운다. 아직이면 None."""
        with self._lock:
            if not self.name:
                return None
            result = {'name': self.name, 'allergy': list(self.allergy), 'date': self.date or NO_DATE}
            self.name, self.allergy, self.date = '', [], ''
            return result


# ---------------------------------------------------------------------------
# 전체 흐름
# ---------------------------------------------------------------------------

_OCR_FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'TIFF': 'tiff'}


class FoodScanner:
    def __init__(
        self,
        settings: Settings,
        ocr: Optional[Callable[[bytes, str], List[str]]] = None,
        lookup: Optional[Callable[[str], Optional[str]]] = None,
        barcode_decoder: Callable[[Image.Image], List[str]] = decode_barcodes,
    ):
        self.settings = settings
        self.ocr = ocr or ClovaOcrClient(settings.clova_ocr_url, settings.clova_ocr_secret,
                                         settings.request_timeout)
        self.lookup = lookup or ProductLookup(settings.product_search_url, settings.request_timeout)
        self.barcode_decoder = barcode_decoder
        self.session = ScanSession()

    def process(self, encoded_image: str) -> dict:
        """ESP32·웹OS 앱 흐름: 사진 한 장을 분석해 지금 스캔 중인 식품에 더한다."""
        result = self.analyze(encoded_image, save_image=self.settings.save_images)
        self.session.add(result['name'], result['allergy'], result['date'])
        return result

    def analyze_many(self, encoded_images: List[str]) -> dict:
        """데모 흐름: 여러 장을 분석해 한 식품으로 합친다. 저장하지 않고, 공용 스캔 상태도 건드리지 않는다."""
        merged = ScanSession()
        for encoded_image in encoded_images:
            result = self.analyze(encoded_image, save_image=False)
            merged.add(result['name'], result['allergy'], result['date'])
        return {'name': merged.name or None, 'allergy': merged.allergy, 'date': merged.date or NO_DATE}

    def analyze(self, encoded_image: str, save_image: bool = False) -> dict:
        """base64 사진 한 장에서 상품명·알레르기·유통기한을 찾는다."""
        image_bytes, image = self._decode(encoded_image)
        if save_image:
            self._save(image)

        name = None
        try:
            for code in self.barcode_decoder(image):
                name = self.lookup(code) or name
        except Exception:  # zbar 미설치 등. 바코드가 안 돼도 OCR은 계속한다.
            logger.exception('바코드 인식 실패')

        image_format = _OCR_FORMATS.get(image.format or '', None)
        if image_format is None:  # OCR이 모르는 형식이면 JPEG로 바꿔 보낸다
            buffer = BytesIO()
            image.convert('RGB').save(buffer, 'JPEG')
            image_bytes, image_format = buffer.getvalue(), 'jpg'
        texts = self.ocr(image_bytes, image_format)

        allergies = find_allergens(texts)
        expiry_date = find_expiry_date(texts)
        logger.info('스캔 결과: 상품명=%s, 알레르기=%s, 유통기한=%s', name, allergies, expiry_date)
        return {'name': name, 'allergy': allergies, 'date': expiry_date}

    def pop_result(self) -> Optional[dict]:
        return self.session.pop()

    @staticmethod
    def _decode(encoded_image: str):
        try:
            image_bytes = base64.b64decode(encoded_image)
            image = Image.open(BytesIO(image_bytes))
            image.load()
        except (binascii.Error, ValueError, UnidentifiedImageError, OSError) as error:
            raise InvalidImageError(str(error)) from error
        return image_bytes, image

    def _save(self, image: Image.Image) -> None:
        try:
            os.makedirs(self.settings.image_dir, exist_ok=True)
            filename = time.strftime('%Y_%m_%d-%H_%M_%S') + f'_{uuid.uuid4().hex[:6]}.jpg'
            image.convert('RGB').save(os.path.join(self.settings.image_dir, filename), 'JPEG')
        except OSError:
            logger.exception('사진 저장 실패')
