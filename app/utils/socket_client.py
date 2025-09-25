import socketio
import asyncio
import base64
import json
import time
import os
import wave
import numpy as np
from typing import Optional

class SocketIOClient:
    def __init__(self, server_url: str = "http://localhost:8000"):
        self.sio = socketio.AsyncClient(ssl_verify=False)
        self.server_url = server_url
        self.connected = False
        self.audio_chunk_index = 0
        
        # Setup event handlers
        self.setup_event_handlers()
    
    def setup_event_handlers(self):
        """Setup all event handlers for the client"""
        
        @self.sio.event
        async def connect():
            print("Connected to server!")
            self.connected = True
        
        @self.sio.event
        async def disconnect():
            print("Disconnected from server!")
            self.connected = False
        
        @self.sio.event
        async def server_message(data):
            print(f"Server message: {data}")
        
        @self.sio.event
        async def audio_acknowledgment(data):
            print(f"Audio acknowledgment: {data}")
        
        @self.sio.event
        async def broadcast_message(data):
            print(f"Broadcast message: {data}")
        
        @self.sio.event
        async def status_response(data):
            print(f"Status response: {data}")
        
        @self.sio.event
        async def server_update(data):
            print(f"Server update: {data}")
        
        @self.sio.event
        async def error(data):
            print(f"Error from server: {data}")
    
    async def connect_to_server(self):
        """Connect to the Socket.IO server"""
        try:
            await self.sio.connect(self.server_url)
            return True
        except Exception as e:
            print(f"Failed to connect to server: {e}")
            return False
    
    async def disconnect_from_server(self):
        """Disconnect from the server"""
        await self.sio.disconnect()
    
    async def send_message(self, message: str):
        """Send a text message to the server"""
        if not self.connected:
            print("Not connected to server!")
            return False
        
        try:
            await self.sio.emit('client_message', {
                'message': message,
                'timestamp': time.time(),
                'client_id': 'python_client'
            })
            print(f"Sent message: {message}")
            return True
        except Exception as e:
            print(f"Error sending message: {e}")
            return False
    
    async def send_audio_data(self, audio_data: bytes, audio_format: str = "wav"):
        """Send audio data to the server"""
        if not self.connected:
            print("Not connected to server!")
            return False
        
        try:
            # Encode audio data to base64
            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
            
            await self.sio.emit('audio_data', {
                'audio_data': audio_base64,
                'chunk_index': self.audio_chunk_index,
                'timestamp': time.time(),
                'format': audio_format,
                'size': len(audio_data)
            })
            
            print(f"Sent audio chunk {self.audio_chunk_index}, size: {len(audio_data)} bytes")
            self.audio_chunk_index += 1
            return True
            
        except Exception as e:
            print(f"Error sending audio data: {e}")
            return False
    
    async def request_status(self):
        """Request status from the server"""
        if not self.connected:
            print("Not connected to server!")
            return False
        
        try:
            await self.sio.emit('get_status', {})
            return True
        except Exception as e:
            print(f"Error requesting status: {e}")
            return False
    
    def generate_sample_audio(self, duration: float = 1.0, sample_rate: int = 44100) -> bytes:
        """Generate sample audio data (sine wave)"""
        # Generate a simple sine wave
        frequency = 440  # A4 note
        samples = int(duration * sample_rate)
        t = np.linspace(0, duration, samples, False)
        wave_data = np.sin(2 * np.pi * frequency * t)
        
        # Convert to 16-bit PCM
        wave_data = (wave_data * 32767).astype(np.int16)
        
        # Create WAV file in memory
        import io
        wav_buffer = io.BytesIO()
        
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)  # Mono
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(wave_data.tobytes())
        
        wav_buffer.seek(0)
        return wav_buffer.read()
    
    def load_audio_file(self, file_path: str) -> Optional[bytes]:
        """Load audio file and return as bytes"""
        try:
            if not os.path.exists(file_path):
                print(f"Audio file not found: {file_path}")
                return None
            
            with open(file_path, 'rb') as f:
                return f.read()
        except Exception as e:
            print(f"Error loading audio file: {e}")
            return None

async def main():
    """Main function to demonstrate the client"""
    client = SocketIOClient()
    
    # Connect to server
    if not await client.connect_to_server():
        return
    
    try:
        # Wait a moment for connection to establish
        await asyncio.sleep(1)
        
        # Send some messages
        await client.send_message("Hello from Python client!")
        await asyncio.sleep(1)
        
        await client.send_message("This is a test message")
        await asyncio.sleep(1)
        
        # Send sample audio data
        print("Generating sample audio...")
        sample_audio = client.generate_sample_audio(duration=2.0)
        await client.send_audio_data(sample_audio, "wav")
        await asyncio.sleep(1)
        
        # Send another audio chunk
        sample_audio2 = client.generate_sample_audio(duration=1.5, sample_rate=22050)
        await client.send_audio_data(sample_audio2, "wav")
        await asyncio.sleep(1)
        
        # Request status
        await client.request_status()
        await asyncio.sleep(1)
        
        # Send a few more messages
        await client.send_message("Sending multiple messages...")
        await asyncio.sleep(0.5)
        
        await client.send_message("Message 1")
        await asyncio.sleep(0.5)
        
        await client.send_message("Message 2")
        await asyncio.sleep(0.5)
        
        await client.send_message("Message 3")
        await asyncio.sleep(2)
        
        # Send final message
        await client.send_message("Goodbye from Python client!")
        await asyncio.sleep(2)
        
    except KeyboardInterrupt:
        print("Interrupted by user")
    except Exception as e:
        print(f"Error in main: {e}")
    finally:
        # Disconnect from server
        await client.disconnect_from_server()

if __name__ == "__main__":
    print("Starting Socket.IO client...")
    print("Make sure the server is running on http://localhost:8000")
    asyncio.run(main())
