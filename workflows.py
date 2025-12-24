import asyncio
from temporalio import activity, workflow
from datetime import timedelta
from typing import List, Dict

from interfaces import UpsertResult, ScrapedContent, UpsertInput
from activities import fetch_mcp_tool_schemas, execute_mcp_tool
from interfaces import LLMResponse, LLMParams, ToolResult, DataIngestionWorkflowInput, McpToolParams


# --- Workflow Definitions ---

@workflow.defn
class DataIngestionWorkflow:
    """A workflow to populate the vector store from a list of URLs."""

    @workflow.run
    async def run(self, inputs: DataIngestionWorkflowInput) -> str:
        urls = inputs.urls
        collection_name = inputs.collection
        workflow.logger.info(f"Starting data ingestion for {len(urls)} URLs into collection '{collection_name}'.")

        scrape_tasks = [
            workflow.start_activity("scrape_url", url, start_to_close_timeout=timedelta(minutes=2))
            for url in urls
        ]

        workflow.logger.info("Scraping URLs in parallel...")
        scraped_contents = await asyncio.gather(*scrape_tasks)

        total_chunks_added = 0
        successful_scrapes = 0
        failed_scrapes = []

        upsert_tasks = []
        for content in scraped_contents:
            scraped_content = ScrapedContent(**content)
            if not scraped_content.error and scraped_content.text:
                upsert_input = UpsertInput(content=scraped_content, collection_name=collection_name)
                # Fire and forget the upsert tasks for now, or await them if you need to be sure.
                upsert_tasks.append(
                    workflow.start_activity(
                        "chunk_and_embed_and_upsert",
                        upsert_input,
                        start_to_close_timeout=timedelta(minutes=5)  # Embedding can be slow
                    )
                )
                successful_scrapes += 1
            else:
                failed_scrapes.append(scraped_content.url)

        workflow.logger.info(f"Upserting content from {successful_scrapes} successfully scraped URLs in parallel...")
        upsert_results = await asyncio.gather(*upsert_tasks)

        for result in upsert_results:
            upsert_result = UpsertResult(**result)
            total_chunks_added += upsert_result.num_chunks_added

        summary = (
            f"Data ingestion complete for collection '{collection_name}'.\n"
            f"Successfully scraped: {successful_scrapes} URLs.\n"
            f"Failed to scrape: {len(failed_scrapes)} URLs.\n"
            f"Total new text chunks added to vector store: {total_chunks_added}."
        )
        workflow.logger.info(summary)
        return summary


@workflow.defn
class ConversationalAgentWorkflow:
    """The main conversational agent that uses the pre-populated vector store."""

    @workflow.run
    async def run(self, initial_query: str) -> str:
        self.current_prompt = initial_query
        self.max_steps = 5
        self.history = []  # Can store interaction history as workflow state

        for i in range(self.max_steps):
            llm_result_dict: Dict = await workflow.execute_activity(
                "MyCustomGCPCall",
                LLMParams(prompt=self.current_prompt), # + "\nHistory:" + str(self.history)),  # Simplified history
                start_to_close_timeout=timedelta(seconds=60),
            )
            llm_result = LLMResponse(**llm_result_dict)
            self.history.append({"user": self.current_prompt, "assistant_thought": llm_result.content})

            if llm_result.is_final_answer:
                return llm_result.content

            if llm_result.tool_to_call:
                workflow.logger.info(f"Calling tool: {llm_result.tool_to_call}")
                tool_output: str = await workflow.execute_activity(  # TODO fix to make dict
                    llm_result.tool_to_call,
                    llm_result,
                    start_to_close_timeout=timedelta(seconds=120),
                )
                tool_result = ToolResult(output=tool_output)
                self.current_prompt = f"Observation from tool {llm_result.tool_to_call}: {tool_result.output}"
                self.history.append({"tool_observation": tool_result.output})
            else:
                # If no tool call and not a final answer, it might be a thought to continue with
                self.current_prompt = "Based on your last thought, what is the next step or final answer?"  # Simplified prompt

        return "Agent could not reach a final answer within max steps."



@workflow.defn
class MCPAgentWorkflow:
    def __init__(self):
        self.current_prompt: str = ""
        self.max_steps: int = 5
        self.history: List[Dict] = []
        # New state to hold the tool schemas for the lifetime of the workflow
        self.tool_schemas: List[Dict[str, Any]] = []

    @workflow.run
    async def run(self, initial_query: str) -> str:
        # --- 1. DISCOVERY STEP ---
        # Fetch the tools from the MCP server at the beginning of the workflow.
        self.tool_schemas = await workflow.execute_activity(
            fetch_mcp_tool_schemas,
            start_to_close_timeout=timedelta(seconds=30),
        )
        workflow.logger.info(f"Loaded {len(self.tool_schemas)} tools from MCP server.")

        self.current_prompt = initial_query
        self.history = []

        # --- 2. REASONING & EXECUTION LOOP ---
        for i in range(self.max_steps):
            # Pass the discovered tool schemas to the LLM for every thought step.
            llm_params = LLMParams(prompt=self.current_prompt, tool_schemas=self.tool_schemas)

            llm_result_dict: Dict = await workflow.execute_activity(
                "MyCustomGCPCall",
                llm_params,
                start_to_close_timeout=timedelta(seconds=60),
            )
            llm_result = LLMResponse(**llm_result_dict)
            self.history.append({"user": self.current_prompt, "assistant_thought": llm_result.content})

            if llm_result.is_final_answer:
                return llm_result.content

            if llm_result.tool_to_call:
                workflow.logger.info(f"Calling tool: {llm_result.tool_to_call} with args: {llm_result.tool_args}")

                # --- THIS IS THE KEY CHANGE ---
                # Call the single, generic execution activity instead of a dynamic one.
                tool_output: str = await workflow.execute_activity(
                    execute_mcp_tool,
                    McpToolParams(tool_name=llm_result.tool_to_call, tool_args=llm_result.tool_args),
                    start_to_close_timeout=timedelta(seconds=120),
                )

                tool_result = ToolResult(output=tool_output)
                self.current_prompt = f"Observation from tool {llm_result.tool_to_call}: {tool_result.output}"
                self.history.append({"tool_observation": tool_result.output})
            else:
                self.current_prompt = "Based on your last thought, what is the next step or final answer?"

        return "Agent could not reach a final answer within max steps."