import socket
import time
import os
import aiofiles
from services.socketio_service import SocketService
from services.stt_service import STTService
from services.llm_service import ChatLLMService
from services.tts_service import TTSService
import json
import asyncio

from datetime import date, datetime
from datetime import timedelta
from uuid import uuid4
from logging import getLogger

logger = getLogger(__name__)


class VoiceChatBot:
    _instance = None
    # _instances = {}
    recordings_base_dir = "recordings/"

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            if not os.path.exists(cls.recordings_base_dir):
                os.makedirs(cls.recordings_base_dir)
            cls._instance = super(VoiceChatBot, cls).__new__(cls)
        return cls._instance
    
    @classmethod
    def get_instance(cls):
        return cls._instance
    
    def __init__(self):
        self.id = str(uuid4())
        self.conversation_processing = False
        self.created_at = datetime.now()
        self.last_processed_at = None
        self.conversation_id = None
        self.last_chunk_id = 0
        self.stt_results = []

    def wakeup(self) :
        if self.conversation_processing == False and \
            (self.last_processed_at is not None and datetime.now() - self.last_processed_at > timedelta(seconds=5)  \
            or (self.last_processed_at is None )):
            print("last_processed_at: ", self.last_processed_at)
            print("Wakeup detected")
    
            self.last_chunk_id = 0
            self.last_processed_at = datetime.now()
            self.conversation_id = str(uuid4())
            self.recordings_dir = os.path.join(self.recordings_base_dir, self.conversation_id)
    
            os.makedirs(self.recordings_dir, exist_ok=True)
            return self.conversation_id
        return None
    

    async def on_speaking_end(self, x: float):
        print("Task created for speaking end", x, "seconds", str(datetime.now()))
        await asyncio.sleep(x)
        socket_service = SocketService()
        await socket_service.send_json("playback_done", {"conversation_id": self.conversation_id})
    
    async def silence(self) :
        self.last_silence_at = datetime.now()
        self.conversation_processing = False
        self.last_processed_at = datetime.now()
        print(f"Silence detected, conversation_id: {self.conversation_id}, total chunks: {self.last_chunk_id}")
        try:
            stt_service = STTService(self.conversation_id)
            llm_service = ChatLLMService(self.conversation_id)
            tts_service = TTSService(self.conversation_id)
            socket_service = SocketService()
            stt_result = await stt_service.await_and_get_all_results()
            llm_result = await llm_service.chat(stt_result)
            tts_result = await tts_service.tts(llm_result)
            print(f"tts_result: {type(tts_result)}")
            if isinstance(tts_result, dict):
                print("tts key: ", tts_result.keys())
            tts_result["text"] = llm_result
            duration = tts_result.get("duration", 10)
            print(f"tts_result_duration: {tts_result.get('duration', 10)}")
            await socket_service.send_json("tts_result", tts_result)
            await socket_service.send_json("playback_duration", {"duration": duration})
        except Exception as e:
            logger.error(f"Error in processing conversation: {e}")
            with open("utils/error_tts.json", "r") as f:
                tts_error_result = json.load(f)
                tts_error_result["text"] = "Iltimos savolingizni aniqroq qilib bering"
            
                await socket_service.send_json("tts_result", tts_error_result)
                duration = tts_error_result.get("duration", 10)
                await socket_service.send_json("playback_duration", {"duration": duration})


        return self.conversation_id

    async def add_file(self, file_content: bytes):
        """
        Save the uploaded file chunk to disk and transcribe it.
        Expects file_content as bytes.
        """
        self.last_processed_at = datetime.now()
        self.last_chunk_id += 1

        # Ensure recordings_dir exists
        if not hasattr(self, "recordings_dir") or not os.path.exists(self.recordings_dir):
            logger.error("recordings_dir does not exist, cannot save chunk.")
            return

        current_chunk_path = os.path.join(self.recordings_dir, f"chunk_{self.last_chunk_id}.wav")

        async with aiofiles.open(current_chunk_path, "wb") as buffer:
            await buffer.write(file_content)

        logger.info(f"Transcribing chunk {self.last_chunk_id}")
        chunk_id = self.last_chunk_id
        stt_service = STTService(self.conversation_id)
        await stt_service.transcribe_audio(current_chunk_path, chunk_id)

    async def stop_detection(self) :
        self.conversation_processing = False
        self.last_processed_at = datetime.now()
        
