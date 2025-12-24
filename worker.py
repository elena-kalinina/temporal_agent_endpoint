# --- worker.py ---
import asyncio

from temporalio.client import Client as TemporalClient
from temporalio.worker import Worker
from dotenv import load_dotenv

from workflows import DataIngestionWorkflow, ConversationalAgentWorkflow
from activities import DataPipelineActivitiesImpl, GCPActivities, AgentToolActivities
from db_client import DBClient
from llm_client import LLMClient as MyLLMClient
from gcp_client import GCPClient as MyGCPClient
from prompt_reference import system_prompt_reference


async def main():
    load_dotenv()
    print("Environment variables loaded.")
    default_personality = "friendly and neutral"
    default_company = "Ganni"
    default_name = "Fanny"

    print ("Enter the assistant's name")
    name = input()
    if not name:
        name = default_name

    print("Enter the assistant's company")
    company = input()
    if not company:
        company = default_company

    print("Enter the assistant's personality")
    personality = input()
    if not personality:
        personality = default_personality

    system_prompt_personalized = system_prompt_reference.format(name = name, company = company, personality = personality)

    # --- Initialize Shared Resources ---
    llm_client = MyGCPClient(system_prompt_personalized) # MyLLMClient(system_prompt_reference)
    # Initialize ChromaDB client with a persistent directory
    chroma_client = DBClient("chroma")
    embedding_model_name = "sentence-transformers/all-MiniLM-L6-v2"  # Centralize model name

    # --- Instantiate Activity Classes with Dependencies ---
    data_pipeline_activities = DataPipelineActivitiesImpl(chroma_client, embedding_model_name)
    agent_llm_activities = GCPActivities(llm_client) # LLMActivities(llm_client)
    agent_tool_activities = AgentToolActivities(chroma_client)

    # --- Setup Temporal Worker ---
    temporal_client = await TemporalClient.connect("localhost:7233")
    worker = Worker(
        temporal_client,
        task_queue="rag-agent-task-queue",
        workflows=[DataIngestionWorkflow, ConversationalAgentWorkflow],
        activities=[
            data_pipeline_activities.scrape_url,
            data_pipeline_activities.chunk_and_embed_and_upsert,
            agent_llm_activities.call_gemini,
            agent_tool_activities.vector_search_kb,
        ],
    )

    print("Worker started. Waiting for tasks on 'rag-agent-task-queue'.")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())