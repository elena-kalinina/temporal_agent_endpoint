import asyncio, sys, requests
from temporalio.client import Client
from interfaces import VectorSearchParams, DataIngestionWorkflowInput


async def main():

    client = await Client.connect("localhost:7233")

    print("Enter the webpage(s) you want to process")
    url = input()
    urls = url.split(" ")
    if not urls:
        sys.exit(0)
    workflow_id = f"ingest-{hash(''.join(urls))}"
    print(f"Starting DataIngestionWorkflow with ID: {workflow_id}")
    inputs = DataIngestionWorkflowInput(urls=urls, collection=VectorSearchParams.collection_name)
    result = await client.execute_workflow(
        "DataIngestionWorkflow",
        inputs,
        id=workflow_id,
        task_queue="rag-agent-task-queue"
    )
    print("\n--- Ingestion Complete ---")
    print(result)


    while 1:
        agent_url = "http://localhost:9999/agent"
        print("Enter your request")
        query = input()
        workflow_id = f"agent-query-{hash(query)}"
        print(f"Starting ConversationalAgentWorkflow with ID: {workflow_id}")
        result = requests.post(agent_url, json={"query": query, "workflow_id": workflow_id})

        print("\n--- Agent Response ---")
        print(result.json()["assistant_reply"])


if __name__ == "__main__":
    asyncio.run(main())

