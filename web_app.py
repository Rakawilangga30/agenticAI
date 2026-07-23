from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import os
import json

from presentation_agent import PresentationAgent
from llm_client import MockLLMClient, OpenAICompatibleClient

app = FastAPI(title="Presentation Agent Web")

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

def get_agent():
    if os.environ.get("LLM_API_KEY"):
        client = OpenAICompatibleClient()
    else:
        client = MockLLMClient()
    return PresentationAgent(llm_client=client)

@app.get("/", response_class=HTMLResponse)
async def read_root():
    with open("templates/index.html", "r", encoding="utf-8") as f:
        return f.read()

class ChatRequest(BaseModel):
    messages: List[Dict[str, str]]

@app.post("/api/chat")
async def chat(request: ChatRequest):
    agent = get_agent()
    try:
        reply = agent.chat_interview(request.messages)
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/extract_context")
async def extract_context(request: ChatRequest):
    agent = get_agent()
    try:
        context = agent.extract_context_from_interview(request.messages)
        return {"context": context}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class GenerateRequest(BaseModel):
    context: Dict[str, Any]

@app.post("/api/generate")
async def generate(request: GenerateRequest):
    agent = get_agent()
    try:
        presentation = agent.generate(request.context)
        return {"presentation": presentation}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class ReviseRequest(BaseModel):
    presentation: Dict[str, Any]
    instruction: str

@app.post("/api/revise")
async def revise(request: ReviseRequest):
    agent = get_agent()
    try:
        presentation = agent.revise(request.presentation, request.instruction)
        return {"presentation": presentation}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/system_prompt")
async def system_prompt():
    agent = get_agent()
    prompt = agent.INTERVIEW_SYSTEM_PROMPT if hasattr(agent, 'INTERVIEW_SYSTEM_PROMPT') else "Kamu adalah AI pembuat presentasi. Tanyakan proyeknya apa."
    return {"prompt": prompt}

@app.get("/api/greeting")
async def greeting():
    agent = get_agent()
    try:
        greeting_text = agent.generate_greeting()
        return {"greeting": greeting_text}
    except:
        return {"greeting": "Halo! Saya Presentation Agent. Ceritakan tentang proyek Anda!"}
