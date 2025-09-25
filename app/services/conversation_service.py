from models import ConversationModel, ConversationChunkModel
from datetime import datetime
from uuid import uuid4
import os
import aiofiles
from datetime import timedelta
from services.stt_service import STTService
from services.llm_service import ChatLLMService
from services.tts_service import TTSService
from services.socketio_service import SocketService
from logging import getLogger
import json
import asyncio

logger = getLogger(__name__)




class ConversationService:
    _instances = {}

    def __new__(cls, conversation_id: str, *args, **kwargs):
        if conversation_id not in cls._instances:
            instance = super(ConversationService, cls).__new__(cls)
            cls._instances[conversation_id] = instance
        return cls._instances[conversation_id]
    
    def __init__(self, conversation_id: str, base_dir: str = None, microphone_id: str = None, *args, **kwargs):
        if hasattr(self, "_initialized") and self._initialized:
            return
        self.conversation_id = conversation_id
        self.microphone_id = microphone_id
        self._initialized = True
        self.base_dir = base_dir
        self.parts = []
        self.current_part_index = -1
        self.last_processed_at = datetime.now()
        self.ui_ready = asyncio.Event()  
    

    def get_conversation_id(self):
        return self.conversation_id

    def get_conversation(self):
        return self.conversation

    def set_last_processed_at(self):
        self.last_processed_at = datetime.now()

    def adjust_last_processed_at(self, delta: float ):
        self.last_processed_at = datetime.now() + timedelta(seconds=delta)
    
    def get_last_processed_at(self):
        return self.last_processed_at

    async def add_file(self, file_content: bytes):
        is_new_part = self.current_part_index == len(self.parts)
        print(f"add_file conversation_id: {self.conversation_id}, {self.current_part_index}")
        
        if is_new_part:
            new_part_id = self.conversation_id + f"_part_{len(self.parts)}"
            chunk_base_dir = os.path.join(self.base_dir, new_part_id)
            
            new_part = ConversationChunkModel(
                id=new_part_id, 
                conversation_id=self.conversation_id, 
                chunk_number=0, 
                stt_result=None, 
                base_dir=chunk_base_dir, 
                tasks=dict(), 
                results=dict()
            )

            self.parts.append(new_part)

        else :
            new_part_id = self.parts[-1].id
            chunk_base_dir = self.parts[-1].base_dir

            current_part = self.parts[-1]

            current_part.chunk_number += 1

        
        current_conv = self.parts[-1]

        if not os.path.exists(current_conv.base_dir):
            os.makedirs(current_conv.base_dir, exist_ok=True)

        current_chunk_path = os.path.join(current_conv.base_dir, f"chunk_{current_conv.chunk_number}.wav")

        async with aiofiles.open(current_chunk_path, "wb") as buffer:
            await buffer.write(file_content)

        print(f"Transcribing chunk {current_conv.id}")
        part_id = current_conv.id
        print("Transcribing chunk ID: ", part_id)
        stt_service = STTService(part_id)
        await stt_service.transcribe_audio(current_chunk_path, current_conv.chunk_number)

        return current_conv.id

    


    # async def silence(self):
    #     if len(self.parts) == 0:
    #         return

    #     self.adjust_last_processed_at(10)

    #     last_part = self.parts[-1]
    #     print(f"silence conversation_id: {self.conversation_id}, {last_part.id}")
    #     stt_service = STTService(last_part.id)
    #     llm_service = ChatLLMService(self.conversation_id)
    #     tts_service = TTSService(last_part.id)

    #     socket_service = SocketService(self.microphone_id)
        
    #     stt_result = await stt_service.await_and_get_all_results()
        
    #     llm_result = await llm_service.chat(stt_result)
    #     tts_result = await tts_service.tts(llm_result)
    #     print(" ------------------- tts result: ------------------", type(tts_result))
        
    #     if tts_result is not None :
    #         print("PLAYBACK RESULT")
    #         tts_file = last_part.id + "_answer.mp3"
    #         with open(tts_file, "w") as f:
    #             json.dump(tts_result, f)
    #         duration = tts_result.get("duration", 5)
    #         self.adjust_last_processed_at(duration)
    #         tts_result["text"] = llm_result
    #         tts_result["microphone_id"] = self.microphone_id
    #         await socket_service.send_json("tts_result", tts_result)
    #         await socket_service.send_json("playback_duration", {"duration" : duration})
    #         self.adjust_last_processed_at(duration)



    # async def silence(self):
    #     if len(self.parts) == 0:
    #         return

    #     self.adjust_last_processed_at(10)

    #     last_part = self.parts[-1]
    #     print(f"silence conversation_id: {self.conversation_id}, {last_part.id}")
    #     stt_service = STTService(last_part.id)
    #     llm_service = ChatLLMService(self.conversation_id)
    #     tts_service = TTSService(last_part.id)

    #     socket_service = SocketService(self.microphone_id)
        
    #     stt_result = await stt_service.await_and_get_all_results()
    #     llm_result=True
    #     async for token in llm_service.stream_chat(stt_result):
    #         print("LLM TOKEN:", token)
    #         tts_result = await tts_service.tts(token)
    #         await socket_service.send_json("tts_result", tts_result)
    #         llm_result = llm_service.stream_chat(stt_result)
    #         print("LLM RESULT: ", llm_result)
    #         tts_result = await tts_service.tts(llm_result)
    #         print(" ------------------- tts result: ------------------", type(tts_result))
            
    #         if tts_result is not None :
    #             print("PLAYBACK RESULT")
    #             tts_file = last_part.id + "_answer.mp3"
    #             with open(tts_file, "w") as f:
    #                 json.dump(tts_result, f)
    #             duration = tts_result.get("duration", 5)
    #             self.adjust_last_processed_at(duration)
    #             tts_result["text"] = llm_result
    #             tts_result["microphone_id"] = self.microphone_id
    #             await socket_service.send_json("tts_result", tts_result)
    #             await socket_service.send_json("playback_duration", {"duration" : duration})
    #             self.adjust_last_processed_at(duration)





    async def silence(self):
            if len(self.parts) == 0:
                return

            self.adjust_last_processed_at(10)
            last_part = self.parts[-1]

            print(f"silence conversation_id: {self.conversation_id}, {last_part.id}")
            stt_service = STTService(last_part.id)
            llm_service = ChatLLMService(self.conversation_id)
            tts_service = TTSService(last_part.id)
            socket_service = SocketService(self.microphone_id)

            stt_result = await stt_service.await_and_get_all_results()

            async for token in llm_service.stream_chat(stt_result):
                print("LLM TOKEN:", token)

                tts_result = await tts_service.tts(token)
                if not tts_result:
                    continue

                # enrich
                tts_result["text"] = token
                tts_result["microphone_id"] = self.microphone_id
                tts_file = last_part.id + "_answer.mp3"
                with open(tts_file, "w") as f:
                    json.dump(tts_result, f)

                # WAIT until UI says it's ready
                print("⏸ Waiting for UI to be ready...")
                await self.ui_ready.wait()
                self.ui_ready.clear()   # reset until UI says ready again

                print("▶️ Sending audio to UI...")
                await socket_service.send_json("tts_result", tts_result)
                await socket_service.send_json("playback_duration", {
                    "duration": tts_result.get("duration", 5)
                })

    async def handle_ui_status(self, data: dict):
        """Called when UI sends status update."""
        status = data.get("status")
        if status == "ready":
            print("✅ UI is ready for next audio")
            self.ui_ready.set()
        elif status == "playing":
            print("🎵 UI is playing audio")

