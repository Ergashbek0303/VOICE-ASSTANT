import asyncio
import json
from pydub import AudioSegment

class PlaybackManager:
    def __init__(self, socket_service, conversation_id):
        self.socket_service = socket_service
        self.conversation_id = conversation_id

    async def play_audio(self, file_path: str, text: str = ""):
        """
        Sends 'playing' status, waits for audio duration, then sends 'ready'.
        """
        try:
            # get audio duration in seconds
            audio = AudioSegment.from_file(file_path)
            duration = len(audio) / 1000.0  # ms → sec
        except Exception as e:
            print(f"Error reading audio {file_path}: {e}")
            duration = 5  # fallback

        # Send playing status
        await self.socket_service.send_json("playback_status", {
            "conversation_id": self.conversation_id,
            "status": "playing",
            "duration": duration,
            "text": text,
        })
        print(f"[{self.conversation_id}] PLAYING {file_path} ({duration:.2f}s)")

        # Wait for simulated playback
        await asyncio.sleep(duration)

        # Send ready status
        await self.socket_service.send_json("playback_status", {
            "conversation_id": self.conversation_id,
            "status": "ready"
        })
        print(f"[{self.conversation_id}] READY after {duration:.2f}s")
