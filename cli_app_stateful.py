# cli_app.py

import asyncio
import argparse
import uuid
from typing import List

from temporalio.client import Client
from temporalio.exceptions import WorkflowNotFound

# --- Adjust these imports to match your project structure ---
from your_workflows import ConversationalAgentWorkflow
from your_types import Message
from your_data_converter import dataclass_converter

# --- Configuration ---
TEMPORAL_SERVER_URL = "localhost:7233"
TASK_QUEUE = "my-task-queue"


def setup_arg_parser() -> argparse.ArgumentParser:
    """Sets up the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="CLI for interacting with a Temporal Conversational Agent."
    )
    parser.add_argument(
        "--workflow-id",
        help="The ID of an existing workflow to resume a conversation.",
        type=str,
        default=None,
    )
    return parser


def print_history(history: List[Message]):
    """Clears the screen and prints the conversation history beautifully."""
    # A simple clear screen for better UX in terminals
    # print("\033[H\033[J", end="")
    print("--- Conversation History ---")
    if not history:
        print("No messages yet.")
    for msg in history:
        role = msg.role.title()
        if msg.role == "user":
            # Using ANSI escape codes for color
            print(f"\n\x1b[32m> {role}:\x1b[0m {msg.content}")  # Green for user
        elif msg.role == "assistant":
            print(f"\x1b[34m🤖 {role}:\x1b[0m {msg.content}")  # Blue for assistant
        else:  # Tool
            print(f"\x1b[33m🔧 {role}:\x1b[0m {msg.content}")  # Yellow for tool
    print("--------------------------\n")


async def main():
    """The main entry point for the CLI application."""
    parser = setup_arg_parser()
    args = parser.parse_args()

    print("Connecting to Temporal server...")
    client = await Client.connect(
        TEMPORAL_SERVER_URL,
        # IMPORTANT: The client MUST use the same data converter as the worker!
        data_converter=dataclass_converter,
    )

    try:
        if args.workflow_id:
            # Connect to an existing workflow
            handle = client.get_workflow_handle(
                args.workflow_id,
            )
            # Check if it actually exists
            await handle.describe()
            print(f"Successfully resumed conversation with workflow ID: {handle.id}")
        else:
            # Start a new workflow
            workflow_id = f"conv-agent-{uuid.uuid4()}"
            print(f"Starting new conversation with workflow ID: {workflow_id}")
            print("Feel free to use this ID with the --workflow-id flag to resume later.")
            handle = await client.start_workflow(
                ConversationalAgentWorkflow.run,
                id=workflow_id,
                task_queue=TASK_QUEUE,
            )

    except WorkflowNotFound:
        print(f"Error: Workflow with ID '{args.workflow_id}' not found.")
        return
    except Exception as e:
        print(f"An error occurred: {e}")
        return

    # --- The main interactive loop ---
    while True:
        try:
            # Check if the workflow is still running before we do anything
            desc = await handle.describe()
            if desc.status != "Running":
                print("\nWorkflow has finished. Exiting.")
                break

            # Poll until the agent is no longer processing a previous message
            is_thinking = True
            while is_thinking:
                is_thinking = await handle.query(ConversationalAgentWorkflow.is_agent_processing)
                if is_thinking:
                    print("Agent is thinking...", end="\r")
                    await asyncio.sleep(1)

            # Clear the "thinking" message and display the latest history
            print(" " * 20, end="\r")
            history = await handle.query(ConversationalAgentWorkflow.get_history)
            print_history(history)

            # Get user input in a non-blocking way
            user_input = await asyncio.to_thread(input, "Your message (or type 'exit' to end)> ")

            if user_input.lower() == 'exit':
                print("Ending conversation...")
                await handle.signal(ConversationalAgentWorkflow.end_conversation)
                break

            # Send the user message to the workflow via a signal
            await handle.signal(ConversationalAgentWorkflow.add_user_message, user_input)

        except (KeyboardInterrupt, EOFError):
            print("\nExiting forcefully. Sending end signal to workflow...")
            await handle.signal(ConversationalAgentWorkflow.end_conversation)
            break
        except Exception as e:
            print(f"\nAn error occurred during interaction: {e}")
            break

    print("Waiting for workflow to complete...")
    final_result = await handle.result()
    print("\n--- Final Conversation Transcript ---")
    print_history(final_result)


if __name__ == "__main__":
    asyncio.run(main())