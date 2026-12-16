"""JSON 파일 하나에 목록(배열)을 저장하는 작은 저장소."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading

logger = logging.getLogger(__name__)


class JsonListStore:
    """user.json, product.json 처럼 `[{"id": 0, ...}, ...]` 모양의 파일을 다룬다.

    - 여러 요청이 동시에 써도 파일이 깨지지 않도록 잠금(lock)을 건다.
    - 임시 파일에 다 쓴 다음 바꿔치기해서, 쓰는 도중 서버가 꺼져도 기존 파일이 남는다.
    - id는 비어 있는 가장 작은 번호를 쓴다(예전 동작과 같음).
    """

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> list:
        with self._lock:
            return self._read()

    def add(self, fields: dict) -> dict:
        """새 항목을 저장하고, id가 붙은 항목을 돌려준다."""
        with self._lock:
            items = self._read()
            item = {'id': _smallest_free_id(items), **fields}
            items.append(item)
            self._write(items)
            return item

    def delete(self, item_id: int) -> bool:
        """id가 같은 항목을 지운다. 없으면 False."""
        with self._lock:
            items = self._read()
            remaining = [item for item in items if item.get('id') != item_id]
            if len(remaining) == len(items):
                return False
            self._write(remaining)
            return True

    def _read(self) -> list:
        try:
            with open(self.path, 'r', encoding='utf-8') as file:
                data = json.load(file)
        except FileNotFoundError:
            return []
        except json.JSONDecodeError:
            logger.error('%s 파일 형식이 올바르지 않아 빈 목록으로 처리합니다.', self.path)
            return []
        if not isinstance(data, list):
            logger.error('%s 파일이 배열(JSON list)이 아니어서 빈 목록으로 처리합니다.', self.path)
            return []
        return data

    def _write(self, items: list) -> None:
        directory = os.path.dirname(self.path) or '.'
        os.makedirs(directory, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as file:
                json.dump(items, file, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self.path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise


def _smallest_free_id(items: list) -> int:
    used = {item.get('id') for item in items}
    new_id = 0
    while new_id in used:
        new_id += 1
    return new_id
