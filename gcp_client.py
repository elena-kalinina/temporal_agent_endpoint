import os
from typing import Any

from interfaces import LLMParams


# Gemini API in Vertex AI https://cloud.google.com/vertex-ai/generative-ai/docs/migrate/migrate-google-ai
# Google Gen AI SDK with Vertex AI https://cloud.google.com/vertex-ai/generative-ai/docs/sdks/overview#googlegenaisdk_quickstart-python_genai_sdk

class GCPClient:
    def __init__(self, system_prompt: str) -> None:
        from google import genai
        from google.genai.types import GenerateContentConfig
        self.system_prompt = system_prompt
        self.vertex_ai = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "True")
        self.project_id = os.getenv("GOOGLE_PROJECT_ID")
        self.location = os.getenv("GOOGLE_LOCATION")
        self.model_id = os.getenv("GOOGLE_CHAT_MODEL_ID")
        self.api = genai.Client(vertexai=True, project=self.project_id, location=self.location)
        self.chat = self.api.chats.create(
            model=self.model_id,
            config=GenerateContentConfig(
            system_instruction=self.system_prompt,
            temperature=1.0,
            ))


    def call_chat(self, input: str) -> Any:

        completion = self.chat.send_message(input)
        response = completion.text
        return response

    async def acall(self, input: str) -> Any:
        from google.genai import types
        from google.genai.types import GenerateContentConfig
        user_content = types.Content(
            role='user',
            parts=[types.Part.from_text(text=input)]
        )
        completion = await self.api.aio.models.generate_content(
            model=self.model_id,
            contents=user_content,
            config=GenerateContentConfig(
            system_instruction=self.system_prompt,
            ),
        )
        response = completion.text
        return response



    async def acall_stream(self, input: str) -> Any:
        user_content = types.Content(
            role='user',
            parts=[types.Part.from_text(text=input)]
        )
        async for chunk in await client.aio.models.generate_content_stream(
            model=self.model_id, contents=user_content,
            config=GenerateContentConfig(
                    system_instruction=self.system_prompt,
                ),

        ):
            print(chunk.text, end='')