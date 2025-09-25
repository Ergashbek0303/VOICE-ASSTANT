import wave
import numpy as np
import threading
import queue
import time
import requests
import tempfile
import os
import logging
from pathlib import Path
import uuid
import pyaudio
import signal
import sys

# Setup logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class RealTimeAudioProcessor:
    def __init__(self,
                 api_endpoint,
                 wake_word="hey assistant",  # Simple wake word detection
                 silence_threshold=500,
                 short_silence_duration=0.7,
                 long_silence_duration=3.0,
                 min_chunk_duration=1.5,
                 chunk_duration=0.1,
                 sample_rate=16000,
                 channels=1,
                 chunk_size=1024):

        self.api_endpoint = api_endpoint
        self.wake_word = wake_word.lower()
        self.silence_threshold = silence_threshold
        self.short_silence_duration = short_silence_duration
        self.long_silence_duration = long_silence_duration
        self.min_chunk_duration = min_chunk_duration
        self.chunk_duration = chunk_duration
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size

        # Audio processing
        self.audio = None
        self.stream = None
        self.api_queue = queue.Queue()
        self.audio_buffer = queue.Queue()
        
        # State management
        self.session_id = None
        self.is_recording = False
        self.is_listening_for_wake = True
        self.should_stop = False
        self.current_recording = []
        self.frames_since_last_send = 0
        self.last_sound_time = 0
        self.wake_buffer = []
        self.wake_buffer_duration = 3.0  # Keep 3 seconds of audio for wake word detection
        self.wake_buffer_size = int(self.sample_rate * self.wake_buffer_duration / self.chunk_size)

        # Threading
        self.api_thread = None
        self.processing_thread = None

    def setup_audio(self):
        """Initialize PyAudio"""
        try:
            self.audio = pyaudio.PyAudio()
            self.stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=self.chunk_size,
                stream_callback=self.audio_callback
            )
            logger.info(f"Audio setup complete - Sample rate: {self.sample_rate}Hz, Channels: {self.channels}")
            return True
        except Exception as e:
            logger.error(f"Failed to setup audio: {e}")
            return False

    def audio_callback(self, in_data, frame_count, time_info, status):
        """PyAudio callback - runs in separate thread"""
        if not self.should_stop:
            audio_chunk = np.frombuffer(in_data, dtype=np.int16)
            self.audio_buffer.put(audio_chunk)
        return (None, pyaudio.paContinue)

    def is_silent(self, audio_chunk):
        """Check if audio chunk is silent"""
        if len(audio_chunk) == 0:
            return True
        energy = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
        return energy < self.silence_threshold

    def detect_wake_word(self, audio_data):
        """Simple wake word detection based on energy patterns"""
        # This is a very basic implementation
        # For production, use a proper wake word detection library like Porcupine
        energy = np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))
        
        # Simple heuristic: if we detect sustained speech-like energy
        if energy > self.silence_threshold * 2:  # Higher threshold for wake detection
            return True
        return False

    def save_audio_chunk(self, audio_data):
        """Save audio chunk to temporary WAV file"""
        temp_file = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        try:
            with wave.open(temp_file.name, 'wb') as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(self.sample_rate)
                wf.writeframes(audio_data.tobytes())
            return temp_file.name
        except Exception as e:
            logger.error(f"Error saving audio chunk: {e}")
            return None

    def send_to_api(self, audio_file_path):
        """Send audio chunk to API"""
        if not self.session_id:
            logger.error("Cannot send chunk, session_id is missing.")
            return

        try:
            with open(audio_file_path, 'rb') as f:
                files = {'file': (os.path.basename(audio_file_path), f, 'audio/wav')}
                data = {'conversation_id': self.session_id}
                
                response = requests.post(
                    self.api_endpoint,
                    files=files,
                    data=data,
                    timeout=10  # Reduced timeout for faster response
                )

                if response.status_code == 200:
                    result = response.json()
                    logger.info(f"✅ Chunk sent successfully")
                    return result
                else:
                    logger.error(f"API Error: {response.status_code} - {response.text}")

        except Exception as e:
            logger.error(f"Error sending to API: {e}")
        finally:
            try:
                os.unlink(audio_file_path)
            except:
                pass

    def notify_wakeup(self):
        """Notify API of wake word detection"""
        url = self.api_endpoint.replace("/recodring_chunk", "/wakeup")
        try:
            response = requests.post(url, timeout=5)

            if response.status_code == 200:
                data = response.json()
                self.session_id = data.get("conversation_id")

                if self.session_id:
                    logger.info(f"🚀 Wake word detected! Session ID: {self.session_id}")
                    return True
                else:
                    logger.error(f"API Error: 'conversation_id' not found in response")
                    return False
            else:
                logger.error(f"Wakeup POST failed: {response.status_code} - {response.text}")
                return False

        except Exception as e:
            logger.error(f"Failed to send wakeup POST: {e}")
            return False

    def notify_silence(self):
        """Notify API of silence detection"""
        if not self.session_id:
            return
        
        url = self.api_endpoint.replace("/recodring_chunk", "/silence")
        try:
            payload = {"conversation_id": self.session_id}
            response = requests.post(url, json=payload, timeout=5)
            if response.status_code == 200:
                result = response.json()
                logger.info(f"🛑 Conversation ended. Session ID: {self.session_id}")
                logger.info(f"📋 Silence API Response: {result}")
            else:
                logger.error(f"Silence POST failed: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Failed to send silence POST: {e}")

    def api_worker(self):
        """Worker thread to handle API requests"""
        logger.info("API worker started")
        while not self.should_stop:
            try:
                audio_chunk = self.api_queue.get(timeout=1)
                if audio_chunk is None:
                    break
                
                temp_file = self.save_audio_chunk(audio_chunk)
                if temp_file:
                    self.send_to_api(temp_file)
                self.api_queue.task_done()
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"API worker error: {e}")

    def audio_processor(self):
        """Main audio processing thread"""
        logger.info("Audio processor started")
        min_frames_for_chunk = int(self.sample_rate * self.min_chunk_duration / self.chunk_size)
        
        while not self.should_stop:
            try:
                audio_chunk = self.audio_buffer.get(timeout=1)
                current_time = time.time()
                
                if self.is_listening_for_wake:
                    # Add to wake buffer
                    self.wake_buffer.append(audio_chunk)
                    if len(self.wake_buffer) > self.wake_buffer_size:
                        self.wake_buffer.pop(0)
                    
                    # Check for wake word
                    if len(self.wake_buffer) > 10:  # Need some audio to analyze
                        recent_audio = np.concatenate(self.wake_buffer[-10:])  # Last 10 chunks
                        if self.detect_wake_word(recent_audio):
                            if self.notify_wakeup():
                                self.is_listening_for_wake = False
                                self.is_recording = True
                                self.current_recording = []
                                self.frames_since_last_send = 0
                                self.last_sound_time = current_time
                                logger.info("🎤 Started recording...")
                
                elif self.is_recording:
                    # Add to current recording
                    self.current_recording.extend(audio_chunk)
                    self.frames_since_last_send += 1
                    
                    if self.is_silent(audio_chunk):
                        silence_duration = current_time - self.last_sound_time
                        
                        # Short silence - send chunk but continue recording
                        if (silence_duration >= self.short_silence_duration and
                                self.frames_since_last_send >= min_frames_for_chunk):
                            
                            logger.info(f"📤 Sending chunk after {silence_duration:.1f}s silence...")
                            audio_array = np.array(self.current_recording, dtype=np.int16)
                            self.api_queue.put(audio_array.copy())
                            
                            self.current_recording = []
                            self.frames_since_last_send = 0
                        
                        # Long silence - end recording
                        elif silence_duration >= self.long_silence_duration:
                            logger.info(f"⏹️  Long silence detected, ending recording...")
                            
                            # Send final chunk if exists
                            if self.current_recording:
                                audio_array = np.array(self.current_recording, dtype=np.int16)
                                self.api_queue.put(audio_array.copy())
                            
                            # Wait for API queue to finish
                            self.api_queue.join()
                            
                            # Notify silence
                            self.notify_silence()
                            
                            # Reset state
                            self.is_recording = False
                            self.is_listening_for_wake = True
                            self.current_recording = []
                            self.frames_since_last_send = 0
                            self.session_id = None
                            logger.info("👂 Listening for wake word...")
                    
                    else:
                        self.last_sound_time = current_time
                        
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Audio processor error: {e}")

    def start(self):
        """Start the real-time audio processor"""
        if not self.setup_audio():
            return False

        # Start threads
        self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
        self.processing_thread = threading.Thread(target=self.audio_processor, daemon=True)
        
        self.api_thread.start()
        self.processing_thread.start()
        self.stream.start_stream()
        
        logger.info("👂 Listening for wake word... (Press Ctrl+C to stop)")
        return True

    def stop(self):
        """Stop the processor"""
        logger.info("Stopping audio processor...")
        self.should_stop = True
        
        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
        
        if self.audio:
            self.audio.terminate()
        
        # Send final chunk if recording
        if self.is_recording and self.current_recording:
            audio_array = np.array(self.current_recording, dtype=np.int16)
            self.api_queue.put(audio_array.copy())
        
        # Clean up queues
        self.api_queue.put(None)  # Signal API worker to stop
        
        # Wait for threads
        if self.api_thread and self.api_thread.is_alive():
            self.api_thread.join(timeout=2)
        
        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join(timeout=2)
        
        # Final silence notification if we were recording
        if self.session_id:
            self.notify_silence()
        
        logger.info("Audio processor stopped")

    def signal_handler(self, signum, frame):
        """Handle Ctrl+C gracefully"""
        logger.info("Received interrupt signal...")
        self.stop()
        sys.exit(0)


def main():
    config = {
        'api_endpoint': 'http://10.10.110.197:8024/recordings/recodring_chunk',
        'wake_word': 'hey siri',
        'silence_threshold': 500,
        'short_silence_duration': 0.7,
        'long_silence_duration': 3.0,
        'min_chunk_duration': 1.5,
        'chunk_duration': 0.1,
        'sample_rate': 16000,
        'channels': 1,
        'chunk_size': 1024
    }

    logger.info("🎯 Real-Time Audio Processor with Wake Word Detection")
    logger.info("=" * 50)
    
    processor = RealTimeAudioProcessor(**config)
    
    # Setup signal handler for graceful shutdown
    signal.signal(signal.SIGINT, processor.signal_handler)
    
    if processor.start():
        try:
            # Keep main thread alive
            while not processor.should_stop:
                time.sleep(0.1)
        except KeyboardInterrupt:
            processor.stop()
    else:
        logger.error("Failed to start audio processor")


if __name__ == "__main__":
    main()