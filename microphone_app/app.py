from datetime import timedelta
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
import pyaudio
import signal
import sys
import speech_recognition as sr
from datetime import date, datetime
import socketio
import threading

# Setup logging
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class RealTimeAudioProcessor:
    def __init__(self,
                 api_endpoint,
                 wake_word="hey siri",
                 silence_threshold=500,
                 short_silence_duration=0.9,
                 long_silence_duration=2.6,
                 min_chunk_duration=1.5,
                 chunk_duration=0.2,
                 sample_rate=44100,
                 channels=1,
                 chunk_size=1024):

        self.playback_delay = 5
        self.wait_until_playback = datetime.now() + timedelta(seconds=10)
        self.waiting_for_playback = False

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
        self.start_socketio_listener("http://localhost:8024")

        # Audio processing
        self.audio = None
        self.stream = None
        self.api_queue = queue.Queue()
        self.audio_buffer = queue.Queue()

        # State
        self.session_id = None
        self.is_recording = False
        self.is_listening_for_wake = True
        self.should_stop = False
        self.current_recording = []
        self.frames_since_last_send = 0
        self.last_sound_time = 0
        self.add_forced_wakeup = False
        # Buffer for wake word
        self.wake_buffer = []
        self.wake_buffer_size = int(
            self.sample_rate / self.chunk_size)  # ~1 sec

        # Threading
        self.api_thread = None
        self.processing_thread = None

        # Speech recognition
        self.recognizer = sr.Recognizer()

    def setup_audio(self):
        """Initialize PyAudio"""
        try:
            self.audio = pyaudio.PyAudio()
            self.stream = self.audio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                # input_device_index=4,
                frames_per_buffer=self.chunk_size,
                stream_callback=self.audio_callback
            )
            print(
                f"Audio setup complete - {self.sample_rate}Hz, {self.channels} channel(s)")
            return True
        except Exception as e:
            logger.error(f"Failed to setup audio: {e}")
            return False

    def audio_callback(self, in_data, frame_count, time_info, status):
        """PyAudio callback"""
        if not self.should_stop:
            audio_chunk = np.frombuffer(in_data, dtype=np.int16)
            self.audio_buffer.put(audio_chunk)
        return (None, pyaudio.paContinue)

    def is_silent(self, audio_chunk):
        """Check if chunk is silence"""
        if len(audio_chunk) == 0:
            return True
        energy = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
        return energy < self.silence_threshold

        # ---------- NEW: Wake word detection ----------

    def detect_wake_word(self, audio_data: np.ndarray):
        """Check if wake word is spoken using SpeechRecognition"""
        try:
            if len(audio_data) < self.sample_rate:  # less than 1 sec
                return False
            start_at = datetime.now()
            # Convert numpy array → bytes
            audio_bytes = audio_data.astype(np.int16).tobytes()

            # Calculate audio duration in seconds
            num_samples = len(audio_data)
            duration_sec = num_samples / self.sample_rate

            # Wrap for recognizer
            audio_sr = sr.AudioData(audio_bytes, self.sample_rate, 2)

            # Run recognition in Uzbek
            text = self.recognizer.recognize_google(
                audio_sr, language="uz-UZ").lower()
            print(f"Text: {text}")
            end_at = datetime.now()
            processing_time = (end_at - start_at).total_seconds()
            print(
                f"🗣️ Heard: {text}, processing time: {processing_time}, audio duration: {duration_sec:.2f} seconds")

            if self.wake_word in text:
                print("🚀 Wake word detected!")
                return True
        except sr.UnknownValueError:
            logger.debug("🤷 Speech not understood")
            return False
        except sr.RequestError as e:
            logger.error(f"Speech Recognition API error: {e}")
            return False
        except Exception as e:
            logger.error(f"Error detecting wake word: {e}")
            return False
        return False

    def save_audio_chunk(self, audio_data):
        """Save audio chunk to temporary WAV"""
        temp_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        with wave.open(temp_file.name, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_data.tobytes())
        return temp_file.name

    def send_to_api(self, audio_file_path):
        """Send audio to API"""
        try:
            with open(audio_file_path, "rb") as f:
                files = {"file": (os.path.basename(
                    audio_file_path), f, "audio/wav")}
                response = requests.post(
                    self.api_endpoint, files=files,  timeout=10)
                if response.status_code == 200:
                    print("✅ Recording chunk sent successfully")
                else:
                    logger.error(
                        f"Recording chunk API error: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Error sending to API: {e}")
        finally:
            try:
                os.unlink(audio_file_path)
            except:
                pass

    def notify_wakeup(self):
        """Notify API wake word"""
        url = self.api_endpoint.replace("/recording_chunk", "/wakeup")
        try:
            r = requests.post(url, timeout=5)
            if r.status_code == 200:
                data = r.json()
                print(f"🚀 Wakeup success")
                return True
        except Exception as e:
            logger.error(f"Wakeup failed: {e}")
        return False

    # Integrate with socketio and listen for a specific event in the background.
    # When a "set_duration" event is received, update self.current_duration.

    # To start the socketio listener process, call this method with the socketio server URL:
    # Example: self.start_socketio_listener("http://localhost:5000")

    def start_socketio_listener(self, sio_url):
        if hasattr(self, "sio") and self.sio.connected:
            # Already connected, do not start again
            return
        """Start a background thread to listen for duration events via socketio."""

        self.sio = socketio.Client()

        @self.sio.event
        def connect():
            print("🔌 SocketIO connected")

        @self.sio.event
        def disconnect():
            print("🔌 SocketIO disconnected")

        @self.sio.on("playback_duration")
        def on_set_duration(data):
            try:
                duration = float(data.get("duration"))

                self.waiting_for_playback = True
                self.add_forced_wakeup = False
                self.waiting_for_first_call = True
                self.wait_until_playback = datetime.now() + timedelta(seconds=duration)
                self.is_recording = False

                print("wait_until_playback", self.wait_until_playback,
                      datetime.now(), "duration", duration)
            except Exception as e:
                logger.error(
                    f"Invalid duration received via socketio: {data} ({e})")

        def _run():
            try:
                self.sio.connect(sio_url)
                self.sio.wait()
            except Exception as e:
                logger.error(f"SocketIO connection error: {e}")

        t = threading.Thread(target=_run, daemon=True)
        t.start()

    def notify_silence(self):
        """Notify API silence"""
        print(f"🛑 Notifying API silence")
        url = self.api_endpoint.replace("/recording_chunk", "/silence")
        try:
            r = requests.post(url)
            if r.status_code == 200:
                print(f"🛑 Conversation ended: {self.session_id}")
        except Exception as e:
            logger.error(f"Silence notify failed: {r.status_code} - {e}")

    def api_worker(self):
        """Send chunks to API"""
        while not self.should_stop:
            try:
                audio_chunk = self.api_queue.get(timeout=1)
                if audio_chunk is None:
                    break
                print("add_forced_wakeup", self.add_forced_wakeup)
                temp_file = self.save_audio_chunk(audio_chunk)
                if self.add_forced_wakeup:
                    self.add_forced_wakeup = False
                    self.notify_wakeup()
                self.send_to_api(temp_file)
                self.api_queue.task_done()
            except queue.Empty:
                continue

    def audio_processor(self):
        """Main loop"""
        print("Audio processor started")
        min_frames_for_chunk = int(
            self.sample_rate * self.min_chunk_duration / self.chunk_size)

        while not self.should_stop:
            try:
                audio_chunk = self.audio_buffer.get(timeout=1)
                now = time.time()

                if self.waiting_for_playback:
                    diff = (datetime.now() -
                            self.wait_until_playback).total_seconds()

                    if diff >= 0:
                        if self.waiting_for_first_call == True and self.is_recording == False:
                            if diff > 0 and diff < self.playback_delay:
                                print(
                                    "Waiting for continue recording first call", diff)
                                self.add_forced_wakeup = True
                                self.waiting_for_playback = False
                                self.waiting_for_first_call = False

                                self.is_listening_for_wake = False
                                self.is_recording = True
                                self.current_recording = []
                                self.frames_since_last_send = 0
                                self.last_sound_time = now
                                print("🎤 Started recording continue...",
                                      datetime.now())

                        elif diff >= self.playback_delay:

                            print("Waiting for playback done",
                                  diff, datetime.now())
                            if self.waiting_for_first_call:
                                self.is_recording = False

                            self.add_forced_wakeup = False
                            self.waiting_for_playback = False
                            self.is_listening_for_wake = True
                            self.waiting_for_first_call = False

                elif self.is_listening_for_wake:
                    self.wake_buffer.append(audio_chunk)
                    # print("🎙️ mic level:", np.mean(np.abs(audio_chunk)))
                    self.wake_buffer.append(audio_chunk)
                    # Collect ~2 sec worth of audio before checking
                    if len(self.wake_buffer) >= self.wake_buffer_size * 2:
                        recent_audio = np.concatenate(self.wake_buffer, axis=0)
                        self.wake_buffer = []
                        if self.detect_wake_word(recent_audio):
                            if self.notify_wakeup():
                                self.is_listening_for_wake = False
                                self.is_recording = True
                                self.current_recording = []
                                self.frames_since_last_send = 0
                                self.last_sound_time = now
                                print("🎤 Started recording...")

                elif self.is_recording:
                    self.current_recording.extend(audio_chunk)
                    self.frames_since_last_send += 1

                    if self.is_silent(audio_chunk):
                        silence_dur = now - self.last_sound_time
                        if silence_dur >= self.short_silence_duration and self.frames_since_last_send >= min_frames_for_chunk:

                            print(
                                f"📤 Sending chunk after {silence_dur:.1f}s silence...")
                            arr = np.array(
                                self.current_recording, dtype=np.int16)
                            self.api_queue.put(arr.copy())
                            self.current_recording = []
                            self.frames_since_last_send = 0

                        elif silence_dur >= self.long_silence_duration:
                            print("⏹️ Long silence, ending recording...")
                            if self.current_recording:
                                arr = np.array(
                                    self.current_recording, dtype=np.int16)
                                self.api_queue.put(arr.copy())

                            if self.waiting_for_playback == True:
                                diff = (datetime.now() -
                                        self.wait_until_playback).total_seconds()
                                if diff >= 0:
                                    self.add_forced_wakeup = False
                                    self.waiting_for_playback = False

                            self.api_queue.join()
                            self.notify_silence()
                            self.is_recording = False
                            self.is_listening_for_wake = True
                            self.current_recording = []
                            self.frames_since_last_send = 0
                            self.session_id = None
                            print("👂 Back to wake word listening")
                    else:
                        self.last_sound_time = now

            except queue.Empty:
                continue

    def start(self):
        """Start processing"""
        if not self.setup_audio():
            return False
        self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
        self.processing_thread = threading.Thread(
            target=self.audio_processor, daemon=True)
        self.api_thread.start()
        self.processing_thread.start()
        self.stream.start_stream()
        print("Stream active:", self.stream.is_active())
        print("👂 Listening for wake words  ......... . .........")
        return True

    def stop(self):
        self.should_stop = True
        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
        if self.audio:
            self.audio.terminate()
        self.api_queue.put(None)
        print("Stopped")


def main():
    config = {
        # "api_endpoint": "http://192.168.233.56:8024/recordings/recording_chunk",
        "api_endpoint": "http://192.168.233.54:8024/recordings/recording_chunk",
        "wake_word": "salom"
    }
    processor = RealTimeAudioProcessor(**config)
    signal.signal(signal.SIGINT, lambda s, f: processor.stop())
    if processor.start():
        while not processor.should_stop:
            time.sleep(0.1)


if __name__ == "__main__":
    main()
