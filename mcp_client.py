from pydantic import BaseModel


class MCPServerClient(BaseModel):
    server_url: str
    server_api_key: Optional[str] = None