"""Process entry for the invoice app.

PM2 starts it the same way as the HRMS python-backend app:
    pm2 start venv/bin/python --name invoice-backend --cwd <this folder> -- app.py
"""
import importlib.util
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = ROOT_DIR / "Invoice-backend" / "backend"
MAIN_FILE = PACKAGE_DIR / "main.py"


def _load_asgi_app():
    if not MAIN_FILE.is_file():
        raise SystemExit(
            f"Cannot find {MAIN_FILE}. Run python app.py from the cloned project folder."
        )
    sys.path.insert(0, str(PACKAGE_DIR.parent))
    for name in list(sys.modules):
        if name == "backend" or name.startswith("backend."):
            del sys.modules[name]

    pkg_spec = importlib.util.spec_from_file_location(
        "backend",
        PACKAGE_DIR / "__init__.py",
        submodule_search_locations=[str(PACKAGE_DIR)],
    )
    pkg = importlib.util.module_from_spec(pkg_spec)
    sys.modules["backend"] = pkg
    pkg_spec.loader.exec_module(pkg)

    main_spec = importlib.util.spec_from_file_location("backend.main", MAIN_FILE)
    main_mod = importlib.util.module_from_spec(main_spec)
    sys.modules["backend.main"] = main_mod
    main_spec.loader.exec_module(main_mod)
    return main_mod.app


from a2wsgi import ASGIMiddleware

app = ASGIMiddleware(_load_asgi_app())

if __name__ == "__main__":
    from waitress import serve

    # .env is loaded by the backend import above. On the Hostinger VPS set PORT=8010.
    # Port 5000 is the HRMS Python API and port 8000 is the HRMS Node API.
    port = int(os.environ.get("PORT", "8000"))
    print(f"Invoice app is running. Open http://127.0.0.1:{port}", flush=True)
    print("This window stays open while the app is running. Press Ctrl+C to stop it.", flush=True)
    serve(app, host="0.0.0.0", port=port, threads=8)
