# your_client.py
import asyncio
from typing import List
from temporalio.client import Client

# --- Import your workflow and data structures ---
from workflows import ConversationalAgentWorkflow
from interfaces import Message

async def main():
    client = await Client.connect("localhost:7233")

    # Start the workflow. It will run and wait for the first message.
    handle = await client.start_workflow(
        ConversationalAgentWorkflow.run,
        id="conversational-agent-123", # Use a unique ID for each conversation
        task_queue="my-task-queue",
    )
    print(f"Started workflow with ID: {handle.id}")

    # --- Interactive Loop ---
    while True:
        # Check if the workflow is still running
        try:
            desc = await handle.describe()
            if desc.status != "Running":
                print("\nWorkflow has completed.")
                break
        except Exception:
            print("\nWorkflow not found or has failed.")
            break

        # Let's get the latest history to display to the user
        history: List[Message] = await handle.query(ConversationalAgentWorkflow.get_history)
        # (Here you would render the `history` in your UI)
        print("\n--- Conversation History ---")
        for msg in history:
            print(f"{msg.role}: {msg.content}")
        print("--------------------------")

        # Check if the agent is thinking before we prompt for input
        is_processing = await handle.query(ConversationalAgentWorkflow.is_agent_processing)
        if is_processing:
            print("\nAgent is thinking...")
            await asyncio.sleep(2) # Wait a bit before polling again
            continue

        # Get next user input
        user_input = input("\nYour message (or type 'exit' to end): ")
        if user_input.lower() == 'exit':
            print("Ending conversation...")
            await handle.signal(ConversationalAgentWorkflow.end_conversation)
            break

        # Send the user's message to the workflow via a signal
        print("Sending message to agent...")
        await handle.signal(ConversationalAgentWorkflow.add_user_message, user_input)

    # Wait for the workflow to finish and get the final result
    final_history = await handle.result()
    print("\n--- Final Conversation Transcript ---")
    for msg in final_history:
        print(f"{msg['role'].title()}: {msg['content']}")

if __name__ == "__main__":
    asyncio.run(main())