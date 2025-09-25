from typing import Dict, Any
from logging import getLogger

import os
import json
import aiohttp
import aiofiles
from settings import TTS_API_URL
from settings import TTS_PASS


logger = getLogger(__name__)


class TTSService:
    _instances = {}

    def __new__(cls, conversation_id: str, *args, **kwargs):
        if conversation_id not in cls._instances:
            instance = super(TTSService, cls).__new__(cls)
            cls._instances[conversation_id] = instance
        return cls._instances[conversation_id]
    

    def __init__(self, conversation_id: str, *args, **kwargs):
        self.conversation_id = conversation_id



    async def tts(self, text: str) -> dict:
        headers = {
            "accept": "application/json",
            "Authorization": f"Bearer {TTS_PASS}",
            "Content-Type": "application/json"
        }
        payload = {
            "text": text,
            "gender": "male",
            "speed": 0.9
        }

        tts_results_dir = "tts_results"
        os.makedirs(tts_results_dir, exist_ok=True)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(TTS_API_URL, headers=headers, json=payload) as response:
                    response.raise_for_status()
                    result = await response.json()
                    file_path = os.path.join(tts_results_dir, f"{self.conversation_id}.json")
                    async with aiofiles.open(file_path, "w") as f:
                        await f.write(json.dumps(result))
                    return result
        except Exception as e:
            logger.error(f"TTS API request failed: {e}")
            return None