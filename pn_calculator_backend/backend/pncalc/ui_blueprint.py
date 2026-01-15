from __future__ import annotations

from pathlib import Path
from flask import Blueprint, send_from_directory

ui_bp = Blueprint("ui", __name__)

_UI_DIR = Path(__file__).with_name("ui")

@ui_bp.get("/ui")
def ui_index():
    return send_from_directory(_UI_DIR, "index.html")

@ui_bp.get("/ui/<path:filename>")
def ui_static(filename: str):
    return send_from_directory(_UI_DIR, filename)
