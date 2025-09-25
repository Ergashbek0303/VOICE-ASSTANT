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

# Setup logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class AudioFileProcessor:
    def __init__(self,
                 api_endpoint,
                 silence_threshold=500,
                 short_silence_duration=0.5,
                 long_silence_duration=3.0,
                 min_chunk_duration=2.0,
                 chunk_duration=0.1):

        self.silence_threshold = silence_threshold
        self.short_silence_duration = short_silence_duration
        self.long_silence_duration = long_silence_duration
        self.min_chunk_duration = min_chunk_duration
        self.chunk_duration = chunk_duration
        self.api_endpoint = api_endpoint

        self.api_queue = queue.Queue()
        self.sample_rate = None
        self.channels = None
        self.audio_data = None

        self.session_id = None

    def load_audio_file(self, file_path):
        try:
            with wave.open(file_path, 'rb') as wf:
                self.sample_rate = wf.getframerate()
                self.channels = wf.getnchannels()
                frames = wf.readframes(wf.getnframes())

            if self.channels == 1:
                self.audio_data = np.frombuffer(frames, dtype=np.int16)
            else:
                stereo_data = np.frombuffer(frames, dtype=np.int16)
                self.audio_data = stereo_data.reshape(-1, self.channels).mean(axis=1).astype(np.int16)

            logger.info(f"Loaded audio file: {file_path}")
            logger.info(f"Sample rate: {self.sample_rate} Hz, Duration: {len(self.audio_data)/self.sample_rate:.2f} seconds")
            return True

        except Exception as e:
            logger.error(f"Error loading audio file {file_path}: {e}")
            return False

    def is_silent(self, audio_chunk):
        energy = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
        return energy < self.silence_threshold

    def save_audio_chunk(self, audio_data):
        temp_file = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        with wave.open(temp_file.name, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_data.tobytes())
        return temp_file.name

    def send_to_api(self, audio_file_path):
        # Make sure we have a session ID before sending
        if not self.session_id:
            logger.error("Cannot send chunk, session_id is missing.")
            return

        try:
            with open(audio_file_path, 'rb') as f:
                # 'files' for the audio file, 'data' for other form fields like the ID
                files = {'file': (os.path.basename(audio_file_path), f, 'audio/wav')}
                data = {'conversation_id': self.session_id}
                
                response = requests.post(
                    self.api_endpoint,
                    files=files,
                    # data=data, # Add the session ID here
                    timeout=30
                )

                if response.status_code == 200:
                    result = response.json()
                    logger.info(f"API Response: {result}")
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
        # This URL points to your endpoint that generates a session ID
        url = self.api_endpoint.replace("/recodring_chunk", "/wakeup")
        try:
            # Make a POST request to get the session ID from the API
            response = requests.post(url, timeout=10)

            if response.status_code == 200:
                # Parse the JSON response from the server
                data = response.json()
                # Extract the ID from the "conversation_id" key
                self.session_id = data.get("conversation_id")

                if self.session_id:
                    # Log the received ID, which will print it to the terminal
                    logger.info(f"🚀 Received session ID from API: {self.session_id}")
                else:
                    logger.error(f"API Error: 'conversation_id' not found in response. Full response: {data}")

            else:
                logger.error(f"Wakeup POST failed: {response.status_code} - {response.text}")

        except Exception as e:
            logger.error(f"Failed to send wakeup POST or get session ID: {e}")

    def notify_silence(self):
        if not self.session_id:
            return
        url = self.api_endpoint.replace("/recodring_chunk", "/silence") # Note the typo here too
        try:
            # Send the ID using the consistent key "conversation_id"
            payload = {"conversation_id": self.session_id}
            response = requests.post(url, json=payload)
            if response.status_code == 200:
                logger.info(f"🛑 Silence notified for session ID: {self.session_id}")
            else:
                logger.error(f"Silence POST failed: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Failed to send silence POST: {e}")

    def api_worker(self):
        while True:
            try:
                audio_chunk = self.api_queue.get(timeout=1)
                if audio_chunk is None:
                    break
                temp_file = self.save_audio_chunk(audio_chunk)
                self.send_to_api(temp_file)
                self.api_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"API worker error: {e}")

    def process_audio_file(self, file_path):
        if not self.load_audio_file(file_path):
            return

        api_thread = threading.Thread(target=self.api_worker, daemon=True)
        api_thread.start()

        chunk_samples = int(self.sample_rate * self.chunk_duration)
        min_frames_for_chunk = int(self.sample_rate * self.min_chunk_duration / chunk_samples)

        current_recording = []
        frames_since_last_send = 0
        last_sound_time = 0

        total_samples = len(self.audio_data)
        position = 0
        recording = True

        logger.info(f"Starting audio file processing...")

        self.notify_wakeup()  # <-- Notify /wakeup here

        while position < total_samples:
            end_pos = min(position + chunk_samples, total_samples)
            audio_chunk = self.audio_data[position:end_pos]
            current_time = position / self.sample_rate

            if recording:
                current_recording.extend(audio_chunk)
                frames_since_last_send += 1

                if self.is_silent(audio_chunk):
                    silence_duration = current_time - last_sound_time

                    if (silence_duration >= self.short_silence_duration and
                            frames_since_last_send >= min_frames_for_chunk):

                        logger.info(f"Short silence at {current_time:.2f}s, sending chunk to API...")
                        audio_array = np.array(current_recording, dtype=np.int16)
                        self.api_queue.put(audio_array.copy())

                        current_recording = []
                        frames_since_last_send = 0

                    elif silence_duration >= self.long_silence_duration:
                        logger.info(f"Long silence at {current_time:.2f}s, ending recording...")
                        if current_recording:
                            audio_array = np.array(current_recording, dtype=np.int16)
                            self.api_queue.put(audio_array.copy())
                        current_recording = []
                        frames_since_last_send = 0
                        # recording = False

                else:
                    last_sound_time = current_time

            position += chunk_samples
            time.sleep(0.01)

        if current_recording:
            logger.info("End of file reached, sending final chunk...")
            audio_array = np.array(current_recording, dtype=np.int16)
            self.api_queue.put(audio_array.copy())

        self.api_queue.join()
        self.api_queue.put(None)

        self.notify_silence()  # <-- Notify /silence here

        logger.info("Finished processing audio file.")

    def batch_process_files(self, audio_directory):
        audio_dir = Path(audio_directory)
        audio_extensions = {'.wav'}
        audio_files = [f for f in audio_dir.glob('*') if f.suffix.lower() in audio_extensions]

        if not audio_files:
            logger.error(f"No audio files found in {audio_directory}")
            return

        logger.info(f"Found {len(audio_files)} audio files to process")

        for i, audio_file in enumerate(audio_files, 1):
            logger.info(f"\n--- Processing file {i}/{len(audio_files)}: {audio_file.name} ---")
            self.process_audio_file(str(audio_file))


def main():
    config = {
        'api_endpoint': 'http://10.10.110.197:8024/recordings/recording_chunk',
        'silence_threshold': 500,
        'short_silence_duration': 0.7,
        'long_silence_duration': 1.5,
        'min_chunk_duration': 0.5,
        'chunk_duration': 0.3
    }

    logger.info("Audio Processor (Wake Word Detection DISABLED)")
    processor = AudioFileProcessor(**config)

    # audio_path = input("Enter path to audio file (or directory for batch processing): ").strip()
    audio_path = "output.wav"
    if os.path.isfile(audio_path):
        processor.process_audio_file(audio_path)
    elif os.path.isdir(audio_path):
        processor.batch_process_files(audio_path)
    else:
        logger.error(f"File or directory not found: {audio_path}")


if __name__ == "__main__":
    main()