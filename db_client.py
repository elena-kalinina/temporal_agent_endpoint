

class DBClient:
    def __init__(self, client_name: str) -> None:
        if client_name == "chroma":
            import chromadb
            self.client = chromadb.PersistentClient(path="../chroma_db_store")
