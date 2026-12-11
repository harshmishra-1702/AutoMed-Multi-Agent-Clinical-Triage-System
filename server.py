import json
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from agents import run_consultation, stream_consultation

app = FastAPI(title="AutoMed AG2 Multi-Agent Triage")


class ConsultRequest(BaseModel):
    symptoms: str


@app.post("/api/consult")
def consult(req: ConsultRequest):
    if not req.symptoms.strip():
        raise HTTPException(status_code=400, detail="Please enter your symptoms.")
    try:
        return run_consultation(req.symptoms.strip())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/consult/stream")
def consult_stream(req: ConsultRequest):
    if not req.symptoms.strip():
        raise HTTPException(status_code=400, detail="Please enter your symptoms.")

    def event_generator():
        for payload in stream_consultation(req.symptoms.strip()):
            yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_home():
    return FileResponse("static/index.html")