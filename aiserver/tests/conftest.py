import os
import sys

# aiserver 폴더의 모듈(app, config ...)을 바로 import 할 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
