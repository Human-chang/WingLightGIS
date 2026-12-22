"""產品名稱、版本與作者 (ui/app_info.py)：視窗標題、「關於」視窗、啟動畫面共用。

產品名與要不要顯示「關於」看是哪個版本 (core/edition.py)：公開版是 WingLightGIS，自訂版本照 edition.json。
"""

from __future__ import annotations

from core.edition import EDITION
from ui import __version__

APP_NAME: str = EDITION.app_name
SHOW_ABOUT: bool = EDITION.show_about
APP_VERSION: str = __version__
APP_AUTHOR: str = "Char"
APP_URL: str = "https://github.com/Human-chang"
