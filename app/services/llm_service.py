from typing import List, Dict, Any, AsyncGenerator
from settings import LLM_API_URL
from logging import getLogger
import aiohttp
import json

logger = getLogger(__name__)

class ChatLLMService:
    _instances = {}

    def __new__(cls, conversation_id: str, *args, **kwargs):
        if conversation_id not in cls._instances:
            instance = super(ChatLLMService, cls).__new__(cls)
            cls._instances[conversation_id] = instance
        return cls._instances[conversation_id]

    def __init__(self, conversation_id: str, *args, **kwargs):
        if hasattr(self, "_initialized") and self._initialized:
            return
        self.conversation_id = conversation_id
        self.chat_history = ""
        self._initialized = True
    


    # async def chat(self, user_text: str) -> Dict[str, Any]:
    #     history = self.chat_history
    #     headers = {
    #         'accept': 'application/json'
    #     }
    #     payload = {
    #         'msg': user_text,
    #         'history': history
    #     }

    #     async with aiohttp.ClientSession() as session:
    #         async with session.post(
    #             LLM_API_URL,
    #             headers=headers,
    #             json=payload
    #         ) as response:
    #             if response.status == 200:
    #                 result = await response.text()
    #                 print("LLM REQUEST:", payload)
    #                 self.chat_history += "\n\n user message: " + user_text + "\n\n llm message: " + result
    #                 print("LLM RESPONSE: ", result)
    #                 return result
    #             else:
    #                 error_text = await response.text()
    #                 logger.error(f"LLM API request failed: {response.status} - {error_text}")
    #                 return None

    async def chat(self, user_text: str) -> Dict[str, Any]:
        history = self.chat_history
        headers = {"accept": "application/json"}
        payload = {"msg": user_text, "history": history}

        async with aiohttp.ClientSession() as session:
            async with session.post(
                url="http://10.10.200.171:9005/chat_bot/chat_for_assistant/",
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    collected = []
                    async for line_bytes in response.content:
                        line_str = line_bytes.decode("utf-8").strip()
                        if not line_str:
                            continue

                        if line_str.startswith("data: "):
                            try:
                                json_data = json.loads(line_str[6:])
                                if "content" in json_data:
                                    collected.append(json_data["content"])
                                    print(json_data["content"], end="", flush=True)
                                elif "done" in json_data:
                                    print("\n\nStreaming completed!")
                                    break
                                elif "error" in json_data:
                                    print(f"\nError: {json_data['error']}")
                                    break
                            except json.JSONDecodeError:
                                print(f"Could not parse: {line_str}")

                    final_text = "".join(collected)
                    print("LLM RESPONSE:", final_text)
                    self.chat_history += f"\n\n user: {user_text}\n\n llm: {final_text}"
                    return final_text
                else:
                    error_text = await response.text()
                    logger.error(f"LLM API failed: {response.status} - {error_text}")
                    return None
    
    
    
    
    async def stream_chat(self, user_text: str):
        history = self.chat_history
        headers = {"accept": "application/json"}
        payload = {"msg": user_text, "history": history}

        async with aiohttp.ClientSession() as session:
            async with session.post(
                url="http://10.10.200.171:9005/chat_bot/chat_for_assistant/",
                headers=headers,
                json=payload
            ) as response:
                if response.status == 200:
                    async for line_bytes in response.content:
                        line_str = line_bytes.decode("utf-8").strip()
                        if not line_str:
                            continue
                        if line_str.startswith("data: "):
                            try:
                                json_data = json.loads(line_str[6:])
                                if "content" in json_data:
                                    yield json_data["content"]  # ⚡ stream one chunk
                                elif "done" in json_data:
                                    return
                            except json.JSONDecodeError:
                                continue