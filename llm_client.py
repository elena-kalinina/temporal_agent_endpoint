import os, pdb
from typing import List, Any



class LLMClient:
    def __init__(self, system_prompt: str) -> None:
        from openai import AsyncAzureOpenAI
        self.system_prompt = system_prompt
        self.api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.base_url = os.getenv("AZURE_OPENAI_BASE_URL")
        self.model = os.getenv("AZURE_OPENAI_MODEL_NAME")
        self.api_version = os.getenv("AZURE_OPENAI_API_VERSION")
        self.api = AsyncAzureOpenAI(api_key=self.api_key,
                                  api_version=self.api_version,
                                  azure_endpoint = self.base_url)

    async def acall(self, input: str) -> Any:
        messages = [{"role": "system", "content": self.system_prompt}, {"role": "user", "content": input}]
        completion = await self.api.chat.completions.create(
                model=self.model,
                temperature=0.0,
                messages=messages,
                top_p=1.0,
                max_tokens=1024,
                stream=False
            )
        return completion.choices[0].message.content