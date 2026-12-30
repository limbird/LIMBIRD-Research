"""Run on localhost with python app.py."""
import asyncio
import logging
import webbrowser
from assets import ROOT
from threading import Timer

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.responses import Response

from agents import MODEL, PUBLIC, RunError, investigate
from research_mcp import encode
from sources import MAX_SIZE

app = FastAPI(title="LIMBIRD Research", docs_url=None, redoc_url=None)
capacity = asyncio.Semaphore(2)


@app.get("/config")
async def settings():
    return {"demo": PUBLIC, "model": MODEL if not PUBLIC else None}


@app.post("/run")
async def start(request: Request):
    if request.headers.get("x-limbird") != "research":
        raise HTTPException(400, "Use the research form.")
    size = request.headers.get("content-length", "")
    if not size.isdigit() or int(size) > MAX_SIZE + 16384:
        raise HTTPException(413, "Choose a file up to 2 MiB.")
    async with request.form(max_files=1, max_fields=4, max_part_size=4096) as form:
        mode = form.get("mode")
        q = " ".join(str(form.get("question", "")).split())
        ai = form.get("engine") == "ai"
        if not 3 <= len(q) <= 350 or mode not in ("file", "papers", "demo"):
            raise HTTPException(422, "Choose a source and enter a question of 3–350 characters.")
        if PUBLIC and (ai or mode == "file"):
            raise HTTPException(403, "Use the local app for uploads and Ollama.")
        raw, name = b"", ""
        if mode == "file":
            f = form.get("file")
            if not getattr(f, "filename", ""):
                raise HTTPException(422, "Select a file first.")
            raw, name = await f.read(MAX_SIZE + 1), f.filename
            if len(raw) > MAX_SIZE:
                raise HTTPException(413, "Maximum file size is 2 MiB.")

    async def stream():
        async with capacity:
            try:
                async for item in investigate(q, ai, mode, name, raw):
                    yield encode(item) + "\n"
            except RunError as exc:
                yield encode({"error": str(exc)}) + "\n"
            except Exception:
                logging.exception("Research run failed")
                yield encode({"error": "Could not complete the run. Check the server terminal."}) + "\n"
    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# Serve only these three files. This also works inside a Python ZIP app.
@app.get("/")
async def home():
    return Response((ROOT / "static" / "index.html").read_bytes(), media_type="text/html")


@app.get("/app.js")
async def javascript():
    return Response((ROOT / "static" / "app.js").read_bytes(), media_type="application/javascript")


@app.get("/style.css")
async def stylesheet():
    return Response((ROOT / "static" / "style.css").read_bytes(), media_type="text/css")


def launch():
    Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:7860")).start()
    uvicorn.run(app, host="127.0.0.1", port=7860)


if __name__ == "__main__":
    launch()
