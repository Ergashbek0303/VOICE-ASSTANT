import asyncio

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from typing import List
from services.voice_chat_bot_service import VoiceChatBot
from services.microphone_service import MicrophoneService
from datetime import datetime
from models import MicrophoneCreateRequest
from logging import getLogger
from services.voice_chatbot_service2 import VoicechatWrapperService
logger = getLogger(__name__)

router = APIRouter(
    prefix="/recordings",
    tags=["recordings"]
)

loop = asyncio.get_event_loop()

# voice_chat_bot = VoiceChatBot()

microphone_service = MicrophoneService()

microphone_id = "microphone_9"
@router.post("/initialize_microphone")
async def initialize_microphone(request: MicrophoneCreateRequest):
    return microphone_service.generate_microphone(request)

@router.get("/microphones")
async def get_microphones():
    return microphone_service.get_microphones()

@router.post("/wakeup")
async def wakeup(microphone_id: str = microphone_id):
    now = datetime.now()
    print(f"wakeup microphone_id: {microphone_id}, at: {now}")
    voice_chat_bot = VoicechatWrapperService(microphone_id=microphone_id)
    result = voice_chat_bot.wakeup()
    print(f"wakeup result: {result}")
    if result is not None:
        return JSONResponse(content={"conversation_id": result})
    else:
        return JSONResponse(content={"conversation_id": None}, status_code=400)


@router.post("/recording_chunk")
async def recodring_chunk(file: UploadFile = File(...)):
    now = datetime.now()
    # microphone_id = microphone_id
    print(f"recording_chunk microphone_id: {microphone_id}, at: {now}")

    voice_chat_bot = VoicechatWrapperService(microphone_id=microphone_id)
    try:
        file_content = await file.read()
    except ValueError as e:
        return JSONResponse(content={"error": f"Error reading file: {e}"}, status_code=400)

    if microphone_id is not None:
        print(f"File added, microphone_id: {microphone_id}")
        asyncio.create_task(voice_chat_bot.add_file(file_content))

        return JSONResponse(content={"message": "File added"})
    else:
        print(f"File add error, microphone_id: {microphone_id}")
        return JSONResponse(content={"message": "File added"}, status_code=400)


@router.post("/silence")
async def silence():
    now = datetime.now()
    print(f"Silence detected, microphone_id: {microphone_id}, at: {now}") 
    voice_chat_bot = VoicechatWrapperService(microphone_id=microphone_id)
    await voice_chat_bot.silence()
    return JSONResponse(content={"message": "Silence detected"})

