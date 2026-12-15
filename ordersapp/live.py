"""Deployment entry point using quantized MiniLM for low-memory hosting."""
import sys
import live_text
sys.modules["src.text"] = live_text
from app import app, SESSIONS
from fastapi.responses import FileResponse, JSONResponse

@app.middleware("http")
async def limit_demo(request, call_next):
    if request.method == 'POST' and (not request.headers.get('content-length','').isdigit() or int(request.headers['content-length']) > 4096):
        return JSONResponse({'detail':'Keep demo requests below 4 KB.'},status_code=413)
    if request.url.path == '/ask':
        for key in list(SESSIONS):
            if len(SESSIONS[key].buffer) >= 60 or len(SESSIONS) >= 64:
                SESSIONS.pop(key,None)
    return await call_next(request)

@app.get("/",include_in_schema=False)
def home():
    return FileResponse('index.html')
