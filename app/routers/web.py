"""Serves the built React app (frontend/dist) under /app."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse, Response

from app.errors import NotFoundError

router = APIRouter(include_in_schema=False)

DIST = (Path(__file__).parent.parent.parent / "frontend" / "dist").resolve()


@router.get("/")
def root() -> RedirectResponse:
    return RedirectResponse("/app" if (DIST / "index.html").is_file() else "/docs")


@router.get("/demo")
def demo() -> RedirectResponse:
    return RedirectResponse("/app/assistant")


@router.get("/app")
@router.get("/app/{path:path}")
def web_app(path: str = "") -> Response:
    index = DIST / "index.html"
    if not index.is_file():
        raise NotFoundError("APP_NOT_BUILT", "Run `npm run build` in frontend/")
    file = (DIST / path).resolve()
    if path and file.is_relative_to(DIST) and file.is_file():
        return FileResponse(file)
    if path.startswith("assets/"):
        raise NotFoundError("NOT_FOUND", "Not Found")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
