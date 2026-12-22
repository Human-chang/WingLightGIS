"""版本身分 (core/edition.py)：同一份程式可以打包成公開版或自訂版本，差別只在程式資料夾的 edition.json。

- 沒有 edition.json (開發版、公開版)：WingLightGIS，行為照舊。
- 有 edition.json (打包自訂版本時放進去)：
  換產品名、可以不顯示「關於」、設定／暫存／預設成果一律存在各人的 %APPDATA%。
  自訂版本可能放在共用資料夾給多人開，資料夾若可以寫入又照公開版的規則，所有人的設定與暫存會混在同一份。
- 檔案壞掉或欄位不對時當成公開版，不影響啟動。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, fields
from pathlib import Path

logger = logging.getLogger("core.edition")

EDITION_FILE: Path = Path(__file__).resolve().parent.parent / "edition.json"


@dataclass(frozen=True)
class Edition:
    """欄位名稱就是 edition.json 的鍵；預設值是公開版。"""

    app_name: str = "WingLightGIS"
    # 工作列用的程式識別碼 (ui/app_icon.py)
    app_user_model_id: str = "HumanChang.WingLightGIS"
    # %APPDATA% 底下的資料夾名稱
    data_dir_name: str = "WingLightGIS"
    show_about: bool = True
    # True：設定、暫存、預設成果一律存在 %APPDATA%，不管程式資料夾能不能寫
    per_user_data: bool = False


def load_edition(path: Path = EDITION_FILE) -> Edition:
    if not path.is_file():
        return Edition()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        values = {field.name: data[field.name] for field in fields(Edition) if field.name in data}
        for name, value in values.items():
            expected = type(getattr(Edition, name))
            if type(value) is not expected or value == "":
                raise ValueError(f"{name} 的值不對: {value!r}")
        return Edition(**values)
    except (OSError, ValueError, TypeError) as err:
        logger.warning("edition.json 讀取失敗，當成公開版: %s", err)
        return Edition()


EDITION: Edition = load_edition()
