"""Vercel Python serverless entry point. Vercel detects the module-level WSGI `app`.
Static pages are served from public/ by Vercel; /api/* is rewritten here (see vercel.json)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import create_app  # noqa: E402

app = create_app(serve_static=False)
