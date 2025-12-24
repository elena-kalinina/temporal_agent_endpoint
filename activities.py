# --- activity_implementations.py ---
import asyncio
import os
import pdb
from typing import Optional
import re
from temporalio import activity
from dataclasses import dataclass
from db_client import DBClient
from interfaces import VectorSearchParams
from llm_client import LLMClient
from gcp_client import GCPClient
from interfaces import LLMResponse, LLMParams, ScrapedContent, UpsertInput, UpsertResult

# --- Activity Class Definitions ---


class AgentToolActivities:
    """Activities that function as tools for the conversational agent."""

    def __init__(self, db_client: DBClient):
        # self.llm_client = llm_client
        self.db_client = db_client

    @activity.defn(name="KnowledgeSearch")
    async def vector_search_kb(self, params: LLMResponse) -> str:
        # This single activity will internally perform expansion and then search
        # We could also make query expansion its own activity, but this encapsulates the tool well.
        search_params = VectorSearchParams()
        search_params.original_query = params.tool_input

        try:
            collection = self.db_client.client.get_collection(name=search_params.collection_name)
        except ValueError:
            # This is good practice: handle the case where the collection doesn't exist
            activity.logger.error(f"Collection '{search_params.collection_name}' not found!")
            return "Error: The knowledge base has not been created yet."

            # Now perform the query. Chroma will use the collection's internal
            # embedding function to process 'query_texts'.
        results = collection.query(
            query_texts=[search_params.original_query],  # Query expects a list of strings
            n_results=3  # Or whatever number you prefer
        )

        # Format the results for the LLM
        if not results or not results.get("documents") or not results["documents"][0]:
            return "No relevant information found in the knowledge base."


        # --- Step 3: De-duplicate and format results ---
        unique_documents = {}
        if results and results.get("documents"):
            # Chroma returns a list of lists of documents, one for each query
            for doc_list in results["documents"]:
                for doc in doc_list:
                    # Use first 50 chars as a rough key to deduplicate
                    doc_key = doc[:50]
                    if doc_key not in unique_documents:
                        unique_documents[doc_key] = doc

        if not unique_documents:
            return "No relevant information found in the knowledge base."

        formatted_context = "\n\n---\n\n".join(unique_documents.values())
        return formatted_context


class DataPipelineActivities:
    """Activities for scraping and populating the vector store."""

    @activity.defn
    async def scrape_url(self, url: str) -> ScrapedContent:
        raise NotImplementedError

    @activity.defn
    async def chunk_and_embed_and_upsert(self, inputs: UpsertInput) -> UpsertResult:
        raise NotImplementedError


# --- Implementation of Data Pipeline Activities ---
class DataPipelineActivitiesImpl(DataPipelineActivities):
    def __init__(self, db_client: DBClient, embedding_model_name: str):
        from chromadb.utils import embedding_functions

        self.db_client = db_client
        # Use SentenceTransformerEmbeddingFunction for ChromaDB to handle embedding internally
        self.embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=embedding_model_name)

    @activity.defn
    async def scrape_url(self, url: str) -> ScrapedContent:
        from temporalio import activity
        from langchain_community.document_loaders import AsyncHtmlLoader
        from langchain_community.document_transformers import Html2TextTransformer

        activity.logger.info(f"Scraping URL: {url}")
        os.environ["USER_AGENT"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        try:
            loader = AsyncHtmlLoader(url)
            docs = await loader.aload()
            if not docs: return ScrapedContent(url=url, text="", error="Loader returned no documents.")
            loop = asyncio.get_running_loop()
            html2text = Html2TextTransformer()
            docs_transformed = await loop.run_in_executor(
                None, html2text.transform_documents, docs
            )
            # pdb.set_trace()
            cleaned_text = re.sub(r'\n\s*\n', '\n', docs_transformed[0].page_content).strip()
            return ScrapedContent(url=url, text=cleaned_text)
        except Exception as e:
            activity.logger.error(f"Failed to scrape {url}: {e}")
            return ScrapedContent(url=url, text="", error=str(e))

    @activity.defn
    async def chunk_and_embed_and_upsert(self, inputs: UpsertInput) -> UpsertResult:
        from temporalio import activity
        from langchain.text_splitter import RecursiveCharacterTextSplitter
        content = inputs.content
        collection_name = inputs.collection_name
        search_params = VectorSearchParams(collection_name=collection_name)
        activity.logger.info(f"Processing content from: {content.url}")
        text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        chunks = text_splitter.split_text(content.text)
        if not chunks:
            return UpsertResult(num_chunks_added=0, collection_name=collection_name)

        collection = self.db_client.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.embedding_function
        )

        # Create unique IDs for each chunk to allow for upserting
        chunk_ids = [f"{content.url}#chunk{i}" for i in range(len(chunks))]

        collection.add(
            ids=chunk_ids,
            documents=chunks,
            metadatas=[{"source": content.url} for _ in chunks]
        )

        activity.logger.info(f"Added {len(chunks)} chunks from {content.url} to '{collection_name}'.")
        return UpsertResult(num_chunks_added=len(chunks), collection_name=collection_name, search_params=search_params)


class LLMActivities:
    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client
        print("LLMActivities instance created, LLM client injected.")

    @activity.defn(name="MyCustomLLMCall")
    async def call_llm(self, params: LLMParams) -> LLMResponse:
        """This is the actual activity method the workflow will call."""
        activity.logger.info(f"Executing call_llm activity with prompt: {params.prompt[:50]}...")
        result = await self.llm_client.acall(params.prompt)

        # Your parsing logic here...
        import re  # Keep imports local to where they are used in activities
        regex_pattern = r'Tool_name:\s*(?P<tool_name>\w+),\s*tool_input:\s*"(?P<tool_input>[^"]+)"'
        tool_match = re.search(regex_pattern, result)

        if tool_match:
            tool_name = tool_match.group("tool_name")
            tool_input = tool_match.group("tool_input")
            response = LLMResponse(content='', is_final_answer=False, tool_to_call=tool_name, tool_input=tool_input)
        else:
            response = LLMResponse(content=result, is_final_answer=True)
        return response


class GCPActivities:
    def __init__(self, llm_client: GCPClient):
        self.llm_client = llm_client
        print("LLMActivities instance created, LLM client injected.")

    @activity.defn(name="MyCustomGCPCall")
    async def call_gemini(self, params: LLMParams) -> LLMResponse:
        """This is the actual activity method the workflow will call."""
        activity.logger.info(f"Executing call_llm activity with prompt: {params.prompt[:50]}...")
        # loop = asyncio.get_running_loop()
        # result = await loop.run_in_executor(
        #    None, self.llm_client.call_chat, params.prompt
        #)

        result = await self.llm_client.acall(params.prompt)
        # Your parsing logic here...
        import re  # Keep imports local to where they are used in activities
        regex_pattern = r'Tool_name:\s*(?P<tool_name>\w+),\s*tool_input:\s*(?P<tool_input>.*)'
        tool_match = re.search(regex_pattern, result)

        if tool_match:
            tool_name = tool_match.group("tool_name")
            tool_input = tool_match.group("tool_input")
            response = LLMResponse(content='', is_final_answer=False, tool_to_call=tool_name, tool_input=tool_input)
        else:
            response = LLMResponse(content=result, is_final_answer=True)
        return response


class MCPServerActivities:
    def __init__(self, mcp_server: MCPServerClient):
        self.mcp_server = mcp_server

        @activity.defn(name="FetchMCPTools")
        async def fetch_mcp_tool_schemas(self) -> List[Dict[str, Any]]:
            """Fetches the list of available tools and their schemas from the MCP server."""
            activity.logger.info("Fetching tool schemas from MCP server...")
            headers = {"Authorization": f"Bearer {self.mcp_server.server_api_key}"}
            response = requests.get(f"{self.mcp_server.server_url}/v1/tools", headers=headers) # TODO CHECK
            response.raise_for_status()  # Raise an exception for bad responses
            return response.json()["tools"]  # Assuming the response is {"tools": [...]}

        @activity.defn(name="ExecuteMCPTool")
        async def execute_mcp_tool(self, params: McpToolParams) -> str:
            """Executes a specific tool via the MCP server."""
            activity.logger.info(f"Executing tool '{params.tool_name}' via MCP server with args: {params.tool_args}")
            headers = {"Authorization": f"Bearer {self.mcp_server.server_api_key}"}
            payload = {
                "tool_name": params.tool_name,
                "arguments": params.tool_args,
            }
            response = requests.post(f"{self.mcp_server.server_url}/v1/execute_tool", json=payload, headers=headers) # TODO CHECK
            response.raise_for_status()
            # Assuming the server returns a JSON with an "output" field
            return response.json()["output"]