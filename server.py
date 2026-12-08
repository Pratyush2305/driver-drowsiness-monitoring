"""Main entry point for starting the Driver Drowsiness Monitor web service.

Serves the FastAPI backend on /api and static UI assets if built (dist/).
"""
import logging
import os
from pathlib import Path

from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from backend.api.app import app

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("ddm.server")

DIST_DIR = Path(__file__).parent / "dist"

if DIST_DIR.is_dir():
    logger.info(f"Serving built frontend from {DIST_DIR}")
    app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="frontend")
else:
    @app.get("/", response_class=HTMLResponse)
    def index_placeholder():
        return """
        <!doctype html>
        <html>
        <head>
            <title>Driver Drowsiness Monitor API</title>
            <style>
                body { font-family: system-ui, sans-serif; background: #0d1214; color: #dfe9e6; padding: 40px; line-height: 1.6; }
                a { color: #ffb347; text-decoration: none; }
                code { background: #172226; padding: 2px 6px; border-radius: 4px; }
                .card { max-width: 600px; background: #131c1f; border: 1px solid #25373c; border-radius: 8px; padding: 24px; margin-top: 20px; }
            </style>
        </head>
        <body>
            <h1>Driver Drowsiness Monitor API</h1>
            <p>The backend service is running successfully.</p>
            <div class="card">
                <h3>Getting Started:</h3>
                <ul>
                    <li>Interactive API documentation: <a href="/docs">/docs (Swagger UI)</a> or <a href="/redoc">/redoc</a></li>
                    <li>Health check endpoint: <a href="/api/health">/api/health</a></li>
                    <li>To run the React frontend in development: <code>npm run dev</code> (default: http://localhost:5173)</li>
                    <li>To build production UI bundle: <code>npm run build</code></li>
                </ul>
            </div>
        </body>
        </html>
        """

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    reload_enabled = os.getenv("RELOAD", "false").lower() in ("1", "true")
    logger.info(f"Starting server on http://{host}:{port}")
    uvicorn.run("backend.api.app:app", host=host, port=port, reload=reload_enabled)
