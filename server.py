from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from agents import run_consultation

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

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def serve_home():
    return FileResponse("static/index.html")