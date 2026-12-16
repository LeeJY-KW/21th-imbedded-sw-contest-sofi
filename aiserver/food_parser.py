"""OCR로 읽은 글자에서 알레르기 유발 식품과 유통기한을 찾는다.

외부 서비스나 파일을 전혀 쓰지 않는 순수 함수만 있어서 따로 테스트하기 쉽다.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Iterable, List, Optional

# (저장할 이름, 글자에서 찾을 낱말들, 낱말 단위로만 찾을지)
# 저장할 이름은 웹/음성에서 사용자가 등록하는 이름(식품 알레르기 표시 기준 19종)과 맞춘다.
# 낱말 단위: '밀'·'게'·'잣'처럼 한 글자라 다른 낱말(메밀, 게맛살 등) 안에 섞이기 쉬운 것은
#           따로 떨어진 낱말일 때만 인정한다. 예) "밀, 대두" → 밀 O / "메밀" → 밀 X
#           대신 '밀가루'·'대게' 같은 흔한 낱말은 따로 적어 두어 놓치지 않게 한다.
ALLERGEN_RULES = (
    ('난류', ('난류', '계란', '달걀', '알류'), False),
    ('우유', ('우유',), False),
    ('메밀', ('메밀',), False),
    ('땅콩', ('땅콩',), False),
    ('대두', ('대두',), False),
    ('밀', ('밀', '밀가루', '소맥분', '통밀', '밀전분', '밀글루텐'), True),
    ('고등어', ('고등어',), False),
    ('게', ('게', '꽃게', '대게', '홍게', '게살', '꽃게살', '대게살', '게장'), True),
    ('새우', ('새우',), False),
    ('돼지고기', ('돼지고기',), False),
    ('복숭아', ('복숭아',), False),
    ('토마토', ('토마토',), False),
    ('아황산류', ('아황산',), False),
    ('호두', ('호두',), False),
    ('닭고기', ('닭고기',), False),
    ('쇠고기', ('쇠고기', '소고기'), False),
    ('오징어', ('오징어',), False),
    ('조개류', ('조개류',), False),
    ('굴', ('굴',), False),
    ('전복', ('전복',), False),
    ('홍합', ('홍합',), False),
    ('잣', ('잣',), True),
)

# 굴·전복·홍합은 표시 기준상 조개류에 포함되므로, 찾으면 '조개류'도 함께 넣는다.
SHELLFISH = ('굴', '전복', '홍합')

_NON_HANGUL = re.compile(r'[^가-힣]+')

# 24.05.12 / 2024.05.12 / 05-12-2024 / 2024/5/1 같은 날짜. 앞뒤에 숫자가 더 붙어 있으면 제외.
_DATE_PATTERN = re.compile(r'(?<!\d)(\d{4}|\d{2})[.\-/](\d{1,2})[.\-/](\d{4}|\d{1,2})(?!\d)')

NO_DATE = '0'  # 날짜를 못 찾았을 때 값(예전 동작과 같음)


def find_allergens(texts: Iterable[str]) -> List[str]:
    """글자 조각들에서 알레르기 유발 식품을 찾아 중복 없이 순서대로 돌려준다."""
    found: List[str] = []
    for text in texts:
        if not text:
            continue
        tokens = set(_NON_HANGUL.split(text))
        for name, keywords, whole_word in ALLERGEN_RULES:
            if whole_word:
                matched = any(keyword in tokens for keyword in keywords)
            else:
                matched = any(keyword in text for keyword in keywords)
            if matched:
                _append_unique(found, name)
                if name in SHELLFISH:
                    _append_unique(found, '조개류')
    return found


def find_expiry_date(texts: Iterable[str]) -> str:
    """글자 조각들에서 날짜를 찾아 가장 늦은 날짜를 'YYYY년MM월DD일'로 돌려준다. 없으면 '0'."""
    candidates = []
    for text in texts:
        if not text:
            continue
        for match in _DATE_PATTERN.finditer(text):
            parsed = _parse_date_parts(*match.groups())
            if parsed is not None:
                candidates.append(parsed)
    if not candidates:
        return NO_DATE
    latest = max(candidates)
    return f'{latest.year:04d}년{latest.month:02d}월{latest.day:02d}일'


def _parse_date_parts(first: str, second: str, third: str) -> Optional[date]:
    """세 덩어리 숫자를 날짜로 해석한다. 실제로 있는 날짜만 받아들인다.

    - YYYY.MM.DD
    - YY.MM.DD (국내 식품 표기 방식) → 날짜가 안 되면 DD.MM.YY 로 다시 시도
    - MM.DD.YYYY → 날짜가 안 되면 DD.MM.YYYY 로 다시 시도
    """
    a, b, c = int(first), int(second), int(third)
    if len(first) == 4 and len(third) <= 2:
        orders = [(a, b, c)]
    elif len(first) == 2 and len(third) <= 2:
        orders = [(2000 + a, b, c), (2000 + c, b, a)]
    elif len(first) == 2 and len(third) == 4:
        orders = [(c, a, b), (c, b, a)]
    else:
        return None
    for year, month, day in orders:
        try:
            return date(year, month, day)
        except ValueError:
            continue
    return None


def _append_unique(items: List[str], value: str) -> None:
    if value not in items:
        items.append(value)
