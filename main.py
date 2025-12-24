import os
import asyncio
import uuid
import requests
from typing import List, Dict, Optional, Any
from temporalio.client import Client
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from openai import AsyncAzureOpenAI


"""
like agent space of pre-built agents and like generators - 
1. customizable
2. optimizable
3. debuggable
4. expose agents as an mcp server
5. can be used in production

Request examples:

curl -X POST "http://127.0.0.1:8000/agent" \
     -H "Content-Type: application/json" \
     -d '{
           "session_id": "<GENERATED_SESSION_ID_1>",
           "user_input": "Hello! I bought an item in ganni webshop, can I exchange for a smaller size?"
         }'
         
{
    "assistant_reply": "<LLM_GENERATED_REPLY>",
    "session_id": "<GENERATED_SESSION_ID_1>"
}

"""


# --- Pydantic Models ---
class ChatRequest(BaseModel):
    query: str
    workflow_id: Optional[str] = None


class ChatResponse(BaseModel):
    assistant_reply: str
    session_id: str


# --- FastAPI App Initialization ---
app = FastAPI(
    title="LLM Agent API",
    description="An API to interact with an LLM-powered Agent, with highly configurable sessions via dedicated endpoints.",
    version="1.2.0"
)

# --- Agent Endpoint ---
@app.post("/agent", response_model=ChatResponse, tags=["Chat"])
async def chat_with_assistant(request: ChatRequest):
    session_id = str(uuid.uuid4())
    client = await Client.connect("localhost:7233")
    result = await client.execute_workflow(
        "ConversationalAgentWorkflow",
        request.query,
        id=request.workflow_id,
        task_queue="rag-agent-task-queue"
    )

    return ChatResponse(assistant_reply=result, session_id=session_id)


@app.post("/mcp_agent", response_model=ChatResponse, tags=["Chat"])
async def chat_with_assistant(request: ChatRequest):
    session_id = str(uuid.uuid4())
    client = await Client.connect("localhost:7233")
    result = await client.execute_workflow(
        "MCPAgentWorkflow",
        request.query,
        id=request.workflow_id,
        task_queue="mcp-agent-task-queue"
    )

    return ChatResponse(assistant_reply=result, session_id=session_id)

@app.get("/", include_in_schema=False)  # Hide from docs for cleaner API view
async def read_root():
    return {"message": "Welcome to the LLM Chatbot API. See /docs for API details."}

# To run (as main.py or app.py):
# 1. Ensure environment variables for Azure OpenAI are set:
#    OPENAI_API_KEY, OPENAI_API_VERSION, OPENAI_API_ENDPOINT, AZURE_OPENAI_MODEL_NAME
# 2. Run with Uvicorn:
#    uvicorn main:app --reload
#
# You can then access the API docs at http://127.0.0.1:8000/docs