import os
from dotenv import load_dotenv

load_dotenv()

STT_API_URL = os.getenv("STT_API_URL")
LLM_API_URL = os.getenv("LLM_API_URL")
TTS_API_URL = os.getenv("TTS_API_URL")
TTS_PASS = os.getenv("TTS_PASS")