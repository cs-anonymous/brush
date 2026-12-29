"""Local-first FastAPI app. Only named public resources and the selected gallery are served."""
import asyncio
import json
import os
from pathlib import Path
import sys

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import ROOT, BUILD
from .inputs import has_models, MAX_BYTES
from .pipeline import PRESETS, encode

WEB=ROOT/"web"


def read_gallery():
    root=Path(os.environ.get("BRUSH_GALLERY",BUILD/"gallery"))
    if not (root/"manifest.json").exists():
        root=ROOT/"demo"
    source=root/"manifest.json"
    if not source.is_file():
        return root, {"collection":"empty","items":[]}
    return root,json.loads(source.read_text(encoding="utf-8"))


def create_app():
    app=FastAPI(title="Brush Studio",docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(GZipMiddleware,minimum_size=2000)
    gallery,info=read_gallery()
    cards={str(card["id"]):card for card in info["items"]}
    slots=asyncio.Semaphore(max(1,int(os.environ.get("BRUSH_JOBS",2))))
    model_slots=asyncio.Semaphore(1)
    models=has_models() and os.environ.get("BRUSH_MODELS","1")!="0"

    @app.middleware("http")
    async def headers(request:Request,call_next):
        r=await call_next(request)
        r.headers["X-Content-Type-Options"]="nosniff"
        r.headers["Referrer-Policy"]="no-referrer"
        r.headers["Content-Security-Policy"]=(
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.url.path.startswith("/api/convert"):
            r.headers["Cache-Control"]="no-store"
        return r

    @app.get("/")
    def root():
        return FileResponse(WEB/"index.html")

    @app.get("/assets/codec.js")
    def codec():
        raw=(ROOT/"src/brush-gallery/renderer.js").read_text(encoding="utf-8")
        js=raw.split("// Offset both sides",1)[0]+"\nexport {decodeLayer, spline, dist};"
        return Response(js,media_type="text/javascript")

    @app.get("/api/gallery")
    def index():
        return dict(**info,models=models,limit=MAX_BYTES)

    @app.get("/api/gallery/{key}/{asset}")
    def resource(key:str,asset:str):
        if key not in cards or asset not in ("project.json","reference.png","thumb.webp","preview.webp"):
            raise HTTPException(404,"样例不存在")
        filename=gallery/key/asset
        if not filename.is_file():
            raise HTTPException(404,"没有这个文件")
        return FileResponse(filename, headers={"Cache-Control":"private, max-age=3600"})

    @app.post("/api/convert")
    async def upload(request:Request,preset:str="balanced",mode:str="cpu"):
        if preset not in PRESETS or mode not in ("cpu","restore") or (mode=="restore" and not models):
            raise HTTPException(422,"所选处理方式不可用")
        length=request.headers.get("content-length","")
        if length.isdecimal() and int(length)>MAX_BYTES:
            raise HTTPException(413,"请上传不超过 16 MB 的图片")
        if request.headers.get("content-type","").split(";")[0] not in (
            "image/png","image/jpeg","image/webp","application/octet-stream"):
            raise HTTPException(415,"请选择 PNG、JPEG 或 WebP 图片")
        if slots.locked() or (mode=="restore" and model_slots.locked()):
            raise HTTPException(429,"转换任务已满，请稍后重试")
        data=bytearray()
        async for piece in request.stream():
            if len(data)+len(piece)>MAX_BYTES:
                raise HTTPException(413,"请上传不超过 16 MB 的图片")
            data.extend(piece)
        if not data:
            raise HTTPException(400,"请先选择一张图片")

        async def stream():
            # Keep progress available even if the project is compressed by an
            # upstream proxy. The worker exits on completion or early disconnect.
            async with slots:
                if mode=="restore":
                    await model_slots.acquire()
                proc=None
                try:
                    yield encode(dict(step="prepare"))+b"\n"
                    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
                    proc=await asyncio.create_subprocess_exec(
                        sys.executable,"-m","src.studio.worker",preset,mode,cwd=ROOT,env=env,
                        stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
                        stderr=None if os.getenv("BRUSH_DEBUG") else asyncio.subprocess.DEVNULL,
                        limit=32*1024*1024)
                    async with asyncio.timeout(900 if mode=="restore" else 150):
                        proc.stdin.write(data)
                        await proc.stdin.drain()
                        proc.stdin.close()
                        while line:=await proc.stdout.readline():
                            yield line
                        if await proc.wait():
                            yield encode(dict(error="转换未完成，请改用较小的图片或快速模式。"))+b"\n"
                except TimeoutError:
                    yield encode(dict(error="处理超时，请尝试精简档或裁剪图片。"))+b"\n"
                except (OSError,ValueError):
                    yield encode(dict(error="服务暂时无法完成转换，请稍后重试。"))+b"\n"
                finally:
                    if mode=="restore":
                        model_slots.release()
                    if proc and proc.returncode is None:
                        try:
                            proc.kill()
                        except ProcessLookupError:
                            pass
                        await proc.wait()
        return StreamingResponse(stream(),media_type="application/x-ndjson",
                                headers={"X-Accel-Buffering":"no","Content-Encoding":"identity"})

    app.mount("/assets", StaticFiles(directory=WEB), name="assets")
    return app
