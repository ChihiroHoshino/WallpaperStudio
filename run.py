"""壁语 · 本地壁纸 —— 启动入口。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run())
