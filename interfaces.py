# --- interfaces.py ---
from temporalio import activity, workflow
from dataclasses import dataclass, field
from typing import List, Literal, Optional, Union

# Import your LLM client class for type hinting
from llm_client import LLMClient as MyLLMClient
from db_client import DBClient


# --- Data Classes for Ingestion Workflow ---
@dataclass
class ScrapedContent:
    url: str
    text: str
    error: Optional[str] = None



@dataclass
class VectorSearchParams:
    original_query: str = ''
    expanded_queries: Union[List[str], None] = None
    collection_name: str ='default'
    top_k: int = 4


@dataclass
class UpsertInput:
    content: ScrapedContent
    collection_name: str


@dataclass
class UpsertResult:
    num_chunks_added: int
    collection_name: str
    search_params: VectorSearchParams


@dataclass
class Message:
    """A single message in the conversation history."""
    role: Literal["user", "assistant", "tool", "system"]
    content: str


@dataclass
class LLMParams:
    """Parameters for the LLM call."""
    prompt: str
    history: List[Message] = field(default_factory=list)


@dataclass
class DataIngestionWorkflowInput:
    urls: List[str]
    collection: str


@dataclass
class LLMResponse:
    content: str
    is_final_answer: bool = False
    tool_to_call: Optional[str] = None
    tool_input: Optional[str] = None


@dataclass
class ToolResult:
    output: str


# --- Data Classes for Agent Workflow ---
@dataclass
class QueryExpansionParams:
    original_query: str
    num_queries_to_generate: int


@dataclass
class ExpandedQueries:
    queries: List[str]


@dataclass
class VectorSearchParams:
    original_query: str = ''
    expanded_queries: Union[List[str], None] = None
    collection_name: str ='default'
    top_k: int = 4
