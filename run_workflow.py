# --- run_pipelines.py ---
import asyncio
import argparse
from temporalio.client import Client

from interfaces import DataIngestionWorkflowInput


async def main():
    parser = argparse.ArgumentParser(description="Run Temporal RAG Agent pipelines.")
    parser.add_argument("pipeline", choices=["ingest", "agent"], help="Which pipeline to run: 'ingest' or 'agent'.")
    parser.add_argument("--urls", nargs='+', help="List of URLs to ingest (for 'ingest' pipeline).")
    parser.add_argument("--query", type=str, help="The user query for the agent (for 'agent' pipeline).")
    parser.add_argument("--collection", type=str, default="default",
                        help="Name of the vector store collection.")

    args = parser.parse_args()

    client = await Client.connect("localhost:7233")

    if args.pipeline == "ingest":
        if not args.urls:
            print("Error: --urls are required for the 'ingest' pipeline.")
            return

        workflow_id = f"ingest-{hash(''.join(args.urls))}"
        print(f"Starting DataIngestionWorkflow with ID: {workflow_id}")
        inputs = DataIngestionWorkflowInput(urls=args.urls, collection=args.collection)
        result = await client.execute_workflow(
            "DataIngestionWorkflow",
            inputs,
            id=workflow_id,
            task_queue="rag-agent-task-queue"
        )
        print("\n--- Ingestion Complete ---")
        print(result)

    elif args.pipeline == "agent":
        if not args.query:
            print("Error: --query is required for the 'agent' pipeline.")
            return

        workflow_id = f"agent-query-{hash(args.query)}"
        print(f"Starting ConversationalAgentWorkflow with ID: {workflow_id}")
        result = await client.execute_workflow(
            "ConversationalAgentWorkflow",
           # (args.query, args.collection),
            args.query,
            id=workflow_id,
            task_queue="rag-agent-task-queue"
        )
        print("\n--- Agent Response ---")
        print(result)


if __name__ == "__main__":
    asyncio.run(main())