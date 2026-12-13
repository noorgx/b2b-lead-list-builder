"""Write openapi.json from the FastAPI routes. CI runs this and fails if the file changed (contract drift)."""

import json
import pathlib
import tempfile

from leadlist.api import create_app
from leadlist.settings import Settings

app = create_app(Settings(data_dir=pathlib.Path(tempfile.mkdtemp()), api_keys="x" * 32), enqueue=lambda _c: None)
pathlib.Path("openapi.json").write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
print("wrote openapi.json")
