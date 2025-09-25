import requests
import aiohttp
import aiofiles
import asyncio
from typing import List
import os
from typing import Optional, Dict, Any
from settings import STT_API_URL

from datetime import date, datetime


class STTService:
    _instances = {}

    def __new__(cls, conversation_id: str, stt_api_url: str = STT_API_URL):
        if conversation_id in cls._instances:
            return cls._instances[conversation_id]
        instance = super(STTService, cls).__new__(cls)
        cls._instances[conversation_id] = instance
        return instance

    def __init__(self, conversation_id : str, stt_api_url: str = STT_API_URL):
        # Only initialize if not already initialized for this instance
        if hasattr(self, "_initialized") and self._initialized:
            return
        self.transcribe_endpoint = f"{stt_api_url}"
        self.conversation_id = conversation_id
        self.tasks = {}
        self.results = {}
        self._initialized = True
        print(f"STTService new instance: {conversation_id}")


    
    async def transcribe_audio_back(
        self, 
        audio_file_path: str, 
        chunk_id: int,  
        language: str = "uz",
        timeout: int = 30
    ) -> Optional[Dict[str, Any]]:

        start_at = datetime.now()
        if not os.path.exists(audio_file_path):
            raise FileNotFoundError(f"Audio file not found: {audio_file_path}")

        headers = {
            'accept': 'application/json'
        }

        params = {
            'language': language
        }

        try:
            # Read the file asynchronously
            async with aiofiles.open(audio_file_path, 'rb') as audio_file:
                audio_bytes = await audio_file.read()

            data = aiohttp.FormData()
            data.add_field(
                'file',
                audio_bytes,
                filename=os.path.basename(audio_file_path),
                content_type='audio/mpeg'
            )

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.transcribe_endpoint,
                    headers=headers,
                    data=data,
                    params=params,
                    timeout=timeout
                ) as response:
                    response.raise_for_status()
                    result =  await response.json()
                    end_at = datetime.now()
                    processing_time = (end_at - start_at).total_seconds()
                    result["processing_time"] = processing_time
                    result["chunk_id"] = chunk_id

                    self.tasks.pop(chunk_id)
                    self.results[chunk_id] = result

                
        except Exception as e:
            print(f"STT API request failed: {e}")
            return None
    
    async def transcribe_audio(
        self, 
        audio_file_path: str, 
        chunk_id: int,
        language: str = "uz",
        timeout: int = 30
    ) -> Optional[Dict[str, Any]]:
        print("Transcribing audio in background", audio_file_path)
        self.tasks[chunk_id] = asyncio.create_task(self.transcribe_audio_back(audio_file_path, chunk_id, language, timeout))
        return "Processing..."

    async def await_and_get_all_results(self) -> List[Dict[str, Any]]:
        await asyncio.gather(*self.tasks.values())

        print("Conversaton chunks done: ", self.results)
        conversation_text = " ".join(
            [self.results[k].get("result", "").replace("musiqa", "") for k in sorted(self.results.keys())]
        )

        print(f"conversation_text {self.conversation_id}: {conversation_text}")
        self.results = {}
        self.tasks = {}
        return conversation_text

    def transcribe_audio_bytes(
        self, 
        audio_bytes: bytes, 
        filename: str = "audio.mp3",
        language: str = "uz",
        timeout: int = 30
    ) -> Optional[Dict[str, Any]]:
        """
        Transcribe audio from bytes using the STT API
        
        Args:
            audio_bytes: Audio data as bytes
            filename: Filename for the audio data
            language: Language code for transcription (default: 'uz' for Uzbek)
            timeout: Request timeout in seconds
            
        Returns:
            Dict containing transcription result or None if failed
            
        Raises:
            requests.RequestException: If API request fails
        """
        
        # Prepare headers
        headers = {
            'accept': 'application/json'
        }
        
        # Prepare files for multipart form data
        files = {
            'file': (
                filename,
                audio_bytes,
                'audio/mpeg'
            )
        }
        
        # Prepare parameters
        params = {
            'language': language
        }
        
        try:
            # Make the request
            response = requests.post(
                self.transcribe_endpoint,
                headers=headers,
                files=files,
                params=params,
                timeout=timeout
            )
            
            # Check if request was successful
            response.raise_for_status()
            
            # Return the JSON response
            return response.json()
            
        except requests.exceptions.RequestException as e:
            print(f"STT API request failed: {e}")
            return None


# Convenience function for quick transcription
def transcribe_audio_file(audio_file_path: str, language: str = "uz") -> Optional[str]:
    """
    Convenience function to transcribe an audio file and return just the text
    
    Args:
        audio_file_path: Path to the audio file
        language: Language code for transcription
        
    Returns:
        Transcribed text or None if failed
    """
    stt_service = STTService()
    result = stt_service.transcribe_audio(audio_file_path, language)
    
    if result:
        # Assuming the API returns a dict with 'text' key
        # Adjust this based on the actual API response structure
        return result.get('text', str(result))
    
    return None