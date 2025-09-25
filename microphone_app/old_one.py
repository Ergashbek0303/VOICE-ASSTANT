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
import cv2
import mediapipe as mp

# Setup logging
logging.basicConfig(level=logging.DEBUG,
                    format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class GazeDetector:
    def __init__(self, simple_mode=False):
        self.simple_mode = simple_mode
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

    def detect_face_and_gaze(self, frame):
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb_frame)

        if results.multi_face_landmarks:
            if self.simple_mode:
                return True, "face_detected_simple"
            return True, "face_detected"

        return False, "no_face_detected"


class RealTimeAudioProcessor:
    def __init__(self,
                 api_endpoint,
                 microphone_id="mic_1",
                 silence_threshold=500,
                 short_silence_duration=0.9,
                 long_silence_duration=2.6,
                 min_chunk_duration=1.5,
                 chunk_duration=0.2,
                 sample_rate=16000,
                 channels=1,
                 chunk_size=1024,
                 gaze_detection_interval=0.1,
                 gaze_confirmation_time=1.0):

        self.api_endpoint = api_endpoint
        self.microphone_id = microphone_id
        self.silence_threshold = silence_threshold
        self.short_silence_duration = short_silence_duration
        self.long_silence_duration = long_silence_duration
        self.min_chunk_duration = min_chunk_duration
        self.chunk_duration = chunk_duration
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        self.gaze_detection_interval = gaze_detection_interval
        self.gaze_confirmation_time = gaze_confirmation_time

        # Audio processing
        self.audio = None
        self.stream = None
        self.api_queue = queue.Queue()
        self.audio_buffer = queue.Queue()

        # Video processing
        self.camera = None
        self.gaze_detector = GazeDetector(simple_mode=True)
        self.video_thread = None

        # State
        self.session_id = None
        self.session_active = False   # NEW flag for controlling API sending
        self.is_recording = False
        self.is_listening_for_gaze = True
        self.should_stop = False
        self.current_recording = []
        self.frames_since_last_send = 0
        self.last_sound_time = 0

        # Gaze tracking state
        self.looking_at_screen_start_time = None
        self.last_gaze_check_time = 0

        # Threads
        self.api_thread = None
        self.processing_thread = None

    def setup_audio(self):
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
            logger.info(f"Audio setup complete - {self.sample_rate}Hz, {self.channels} channel(s)")
            return True
        except Exception as e:
            logger.error(f"Failed to setup audio: {e}")
            return False

    def setup_camera(self):
        try:
            logger.info("📹 Trying to open camera...")
            self.camera = cv2.VideoCapture(0)
            if not self.camera.isOpened():
                self.camera = cv2.VideoCapture(1)
            if not self.camera.isOpened():
                return False
            return True
        except Exception as e:
            logger.error(f"❌ Failed to setup camera: {e}")
            return False

    def audio_callback(self, in_data, frame_count, time_info, status):
        if not self.should_stop:
            audio_chunk = np.frombuffer(in_data, dtype=np.int16)
            self.audio_buffer.put(audio_chunk)
        return (None, pyaudio.paContinue)

    def is_silent(self, audio_chunk):
        if len(audio_chunk) == 0:
            return True
        energy = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
        return energy < self.silence_threshold

    def gaze_monitor(self):
        logger.info("Gaze monitor started")
        while not self.should_stop:
            try:
                current_time = time.time()
                if current_time - self.last_gaze_check_time >= self.gaze_detection_interval:
                    ret, frame = self.camera.read()
                    if ret:
                        looking, status = self.gaze_detector.detect_face_and_gaze(frame)
                        if self.is_listening_for_gaze and looking:
                            if self.looking_at_screen_start_time is None:
                                self.looking_at_screen_start_time = current_time
                            elif current_time - self.looking_at_screen_start_time >= self.gaze_confirmation_time:
                                if self.notify_wakeup():
                                    self.is_listening_for_gaze = False
                                    self.is_recording = True
                                    self.current_recording = []
                                    self.frames_since_last_send = 0
                                    self.last_sound_time = current_time
                                    self.looking_at_screen_start_time = None
                    self.last_gaze_check_time = current_time
                time.sleep(0.01)
            except Exception as e:
                logger.error(f"Gaze monitoring error: {e}")
                time.sleep(0.1)

    def save_audio_chunk(self, audio_data):
        temp_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        with wave.open(temp_file.name, "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_data.tobytes())
        return temp_file.name

    def send_to_api(self, audio_file_path):
        if not (self.session_id and self.session_active):
            logger.warning("Session not active, skipping chunk")
            return
        try:
            with open(audio_file_path, "rb") as f:
                files = {"file": (os.path.basename(audio_file_path), f, "audio/wav")}
                data = {
                    "conversation_id": self.session_id,
                    "microphone_id": self.microphone_id
                }
                response = requests.post(self.api_endpoint, files=files, data=data, timeout=10)
                if response.status_code == 200:
                    logger.info("✅ Chunk sent successfully")
                else:
                    logger.error(f"API error: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Error sending to API: {e}")
        finally:
            try:
                os.unlink(audio_file_path)
            except:
                pass

    def notify_wakeup(self):
        url = self.api_endpoint.replace("/recording_chunk", "/wakeup")
        try:
            payload = {"microphone_id": self.microphone_id}
            r = requests.post(url, json=payload, timeout=5)
            if r.status_code == 200:
                data = r.json()
                self.session_id = data.get("conversation_id")
                self.session_active = True
                logger.info(f"🚀 Gaze activation success, session: {self.session_id}")
                return True
            else:
                logger.warning(f"Wakeup failed: {r.status_code} - {r.text}")
                self.session_active = False
                return False
        except Exception as e:
            logger.error(f"Gaze activation failed: {e}")
            self.session_active = False
            return False

    def notify_silence(self):
        if not (self.session_id and self.session_active):
            logger.debug("Session not active, skipping silence notify")
            return
        url = self.api_endpoint.replace("/recording_chunk", "/silence")
        try:
            payload = {
                "conversation_id": self.session_id,
                "microphone_id": self.microphone_id
            }
            r = requests.post(url, json=payload, timeout=5)
            if r.status_code == 200:
                logger.info(f"🛑 Conversation ended: {self.session_id}")
                self.session_active = False
                self.session_id = None
            else:
                logger.warning(f"Silence notify failed: {r.status_code} - {r.text}")
        except Exception as e:
            logger.error(f"Silence notify failed: {e}")

    def api_worker(self):
        while not self.should_stop:
            try:
                audio_chunk = self.api_queue.get(timeout=1)
                if audio_chunk is None:
                    break
                temp_file = self.save_audio_chunk(audio_chunk)
                self.send_to_api(temp_file)
                self.api_queue.task_done()
            except queue.Empty:
                continue

    def audio_processor(self):
        logger.info("Audio processor started")
        min_frames_for_chunk = int(self.sample_rate * self.min_chunk_duration / self.chunk_size)
        while not self.should_stop:
            try:
                audio_chunk = self.audio_buffer.get(timeout=1)
                now = time.time()
                if self.is_recording:
                    self.current_recording.extend(audio_chunk)
                    self.frames_since_last_send += 1
                    if self.is_silent(audio_chunk):
                        silence_dur = now - self.last_sound_time
                        if silence_dur >= self.short_silence_duration and self.frames_since_last_send >= min_frames_for_chunk:
                            arr = np.array(self.current_recording, dtype=np.int16)
                            self.api_queue.put(arr.copy())
                            self.current_recording = []
                            self.frames_since_last_send = 0
                        elif silence_dur >= self.long_silence_duration:
                            if self.current_recording:
                                arr = np.array(self.current_recording, dtype=np.int16)
                                self.api_queue.put(arr.copy())
                            self.api_queue.join()
                            self.notify_silence()
                            self.is_recording = False
                            self.is_listening_for_gaze = True
                            self.current_recording = []
                            self.frames_since_last_send = 0
                            logger.info("👁️ Back to gaze detection")
                    else:
                        self.last_sound_time = now
            except queue.Empty:
                continue

    def start(self):
        if not self.setup_audio():
            return False
        if not self.setup_camera():
            return False
        self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
        self.processing_thread = threading.Thread(target=self.audio_processor, daemon=True)
        self.video_thread = threading.Thread(target=self.gaze_monitor, daemon=True)
        self.api_thread.start()
        self.processing_thread.start()
        self.video_thread.start()
        self.stream.start_stream()
        logger.info("🎯 SYSTEM READY")
        return True

    def stop(self):
        self.should_stop = True
        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
        if self.audio:
            self.audio.terminate()
        if self.camera:
            self.camera.release()
        self.api_queue.put(None)
        logger.info("Stopped")


def main():
    config = {
        "api_endpoint": "http://10.10.110.197:8024/recordings/recording_chunk",
        "microphone_id": "mic_1",
        "gaze_confirmation_time": 1.5,
        "gaze_detection_interval": 0.1
    }
    processor = RealTimeAudioProcessor(**config)

    def signal_handler(sig, frame):
        processor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    if processor.start():
        try:
            while not processor.should_stop:
                time.sleep(0.1)
        except KeyboardInterrupt:
            processor.stop()

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
