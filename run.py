"""Local development server: serves the frontend and the API on http://127.0.0.1:5000"""
import os

from backend import create_app

app = create_app(serve_static=True)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
