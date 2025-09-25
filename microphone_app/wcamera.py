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

# Import the eye contact detector
from eye.eye_contact_detector import EyeContactDetector

# Setup logging
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class RealTimeAudioWithEyeContact:
    def __init__(self,
                 api_endpoint,
                 wakeup_api_endpoint,
                 silence_api_endpoint,
                 silence_threshold=500,
                 short_silence_duration=0.9,
                 long_silence_duration=2.6,
                 min_chunk_duration=1.5,
                 chunk_duration=0.2,
                 sample_rate=16000,
                 channels=1,
                 chunk_size=1024):

        self.api_endpoint = api_endpoint
        self.wakeup_api_endpoint = wakeup_api_endpoint
        self.silence_api_endpoint = silence_api_endpoint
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

        # State
        self.session_id = None
        self.is_recording = False
        self.is_listening_for_eye_contact = True
        self.should_stop = False
        
        # Changed: Use separate buffers for current recording and pending chunk
        self.current_chunk = []  # Current chunk being built
        self.pending_audio = []  # Audio waiting to be sent
        
        self.frames_since_last_send = 0
        self.last_sound_time = 0
        self.silence_start_time = 0  # Track when silence started
        self.wakeup_success = False
        self.wakeup_sent = False
        self.last_wakeup_attempt = 0

        # Eye contact detection
        self.detector = EyeContactDetector()
        self.face_detected = False
        self.eye_contact_detected = False
        self.last_eye_contact_time = 0

        # Threading
        self.api_thread = None
        self.processing_thread = None
        self.eye_contact_thread = None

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
            logger.info(
                f"🎤 Audio setup complete - {self.sample_rate}Hz, {self.channels} channel(s)")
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
        if not self.session_id:
            logger.error("No session_id, skipping send")
            return
        try:
            with open(audio_file_path, "rb") as f:
                files = {"file": (os.path.basename(
                    audio_file_path), f, "audio/wav")}
                data = {"conversation_id": self.session_id}
                response = requests.post(
                    self.api_endpoint, files=files, data=data, timeout=10)
                if response.status_code == 200:
                    logger.info("✅ Chunk sent successfully")
                else:
                    logger.error(
                        f"API error: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Error sending to API: {e}")
        finally:
            try:
                os.unlink(audio_file_path)
            except:
                pass

    def notify_wakeup(self):
        """Notify API wakeup (eye contact detected)"""
        if self.wakeup_sent:
            return self.wakeup_success

        now = time.time()
        if now - self.last_wakeup_attempt < 2.0:
            return self.wakeup_success

        self.last_wakeup_attempt = now

        try:
            response = requests.post(self.wakeup_api_endpoint, timeout=5)
            if response.status_code == 200:
                data = response.json()
                self.session_id = data.get("conversation_id")
                logger.info(f"🔊 Wakeup success, session: {self.session_id}")
                self.wakeup_success = True
                self.wakeup_sent = True
                return True
            else:
                logger.error(
                    f"Wakeup API error: {response.status_code} - {response.text}")
                self.wakeup_success = False
                return False
        except Exception as e:
            logger.error(f"Wakeup failed: {e}")
            self.wakeup_success = False
            return False

    def notify_silence(self):
        """Notify API silence"""
        if not self.session_id:
            return
        try:
            payload = {"conversation_id": self.session_id}
            response = requests.post(
                self.silence_api_endpoint, json=payload, timeout=5)
            if response.status_code == 200:
                logger.info(f"🔇 Conversation ended: {self.session_id}")
            else:
                logger.error(
                    f"Silence API error: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"Silence notify failed: {e}")
        finally:
            # Reset wakeup flags for next session
            self.wakeup_sent = False
            self.wakeup_success = False
            self.last_wakeup_attempt = 0

    def eye_contact_detector(self):
        """Eye contact detection thread"""
        logger.info("👀 Starting eye contact detector...")

        while not self.should_stop:
            try:
                image, eye_contact = self.detector.detect_eye_contact()
                self.detector.eye_contact = eye_contact

                face_was_detected = image is not None

                if face_was_detected != self.face_detected:
                    self.face_detected = face_was_detected
                    if self.face_detected:
                        logger.info("👤 Face detected")
                    else:
                        logger.info("👤 No face detected")

                if eye_contact != self.eye_contact_detected:
                    self.eye_contact_detected = eye_contact
                    if self.eye_contact_detected:
                        logger.info("👁️ Eye contact detected")
                        self.last_eye_contact_time = time.time()
                    else:
                        logger.info("❌ No eye contact")

                if image is not None:
                    status_color = (0, 255, 0) if eye_contact else (0, 0, 255)
                    status_text = "👁️ EYE CONTACT" if eye_contact else "❌ NO EYE CONTACT"
                    cv2.putText(image, status_text, (20, 500),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.2, status_color, 3)

                    recording_status = "🎤 RECORDING" if self.is_recording else "🔇 NOT RECORDING"
                    recording_color = (0, 255, 0) if self.is_recording else (0, 0, 255)
                    cv2.putText(image, recording_status, (20, 550),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.0, recording_color, 2)

                    wakeup_status = "✅ WAKEUP OK" if self.wakeup_success else "❌ WAKEUP FAILED"
                    wakeup_color = (0, 255, 0) if self.wakeup_success else (0, 0, 255)
                    cv2.putText(image, wakeup_status, (20, 600),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, wakeup_color, 2)

                    system_status = "🟢 SYSTEM ACTIVE" if not self.should_stop else "🔴 SYSTEM STOPPING"
                    cv2.putText(image, system_status, (20, 650),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

                    cv2.imshow('Eye Contact Detection - Audio Recording System', image)

                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        logger.info("🛑 Quit key pressed, stopping system...")
                        self.should_stop = True
                        break

                time.sleep(0.033)  # ~30 FPS
            except Exception as e:
                logger.error(f"Eye contact detection error: {e}")
                time.sleep(0.1)

        cv2.destroyAllWindows()

    def api_worker(self):
        """Send chunks to API in parallel"""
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

    def send_pending_chunk(self):
        """Send the pending audio chunk to API and continue recording"""
        if self.pending_audio:
            # Convert to numpy array and send to API queue
            arr = np.array(self.pending_audio, dtype=np.int16)
            self.api_queue.put(arr.copy())
            logger.info(f"📤 Sending chunk with {len(self.pending_audio)} frames")
            
            # Clear pending audio but keep current_chunk for continuous recording
            self.pending_audio = []
            self.frames_since_last_send = 0

    def audio_processor(self):
        """Main audio processing loop with parallel chunk sending"""
        logger.info("🎧 Audio processor started")
        min_frames_for_chunk = int(self.sample_rate * self.min_chunk_duration / self.chunk_size)

        while not self.should_stop:
            try:
                audio_chunk = self.audio_buffer.get(timeout=1)
                now = time.time()

                # Debug: check mic activity
                rms = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
                logger.debug(f"🔊 RMS energy: {rms:.2f}")

                if self.is_listening_for_eye_contact:
                    # Check for eye contact to trigger wakeup
                    if (self.face_detected and 
                        self.eye_contact_detected and 
                        not self.wakeup_success):
                        logger.info("👁️ Eye contact detected - sending wakeup notification")
                        if self.notify_wakeup():
                            self.is_listening_for_eye_contact = False
                            self.is_recording = True
                            self.current_chunk = []
                            self.pending_audio = []
                            self.frames_since_last_send = 0
                            self.last_sound_time = now
                            self.silence_start_time = 0
                            logger.info("🎤 Started recording...")

                elif self.is_recording:
                    # Check if we should stop recording due to no eye contact
                    if not self.face_detected or not self.eye_contact_detected:
                        time_since_eye_contact = now - self.last_eye_contact_time
                        if time_since_eye_contact > self.long_silence_duration:
                            logger.info("👁️ No eye contact for too long, ending recording...")
                            
                            # Send any remaining audio
                            if self.current_chunk:
                                self.pending_audio.extend(self.current_chunk)
                            if self.pending_audio:
                                self.send_pending_chunk()
                            
                            # Wait for API queue to finish and notify silence
                            self.api_queue.join()
                            self.notify_silence()
                            
                            # Reset state
                            self.reset_recording_state()
                            logger.info("👀 Back to eye contact listening")
                        continue

                    # Continue recording - add audio to current chunk
                    self.current_chunk.extend(audio_chunk)
                    self.frames_since_last_send += 1

                    is_silent_chunk = self.is_silent(audio_chunk)
                    
                    if is_silent_chunk:
                        # Track silence duration
                        if self.silence_start_time == 0:
                            self.silence_start_time = now
                        
                        silence_duration = now - self.silence_start_time
                        
                        # Send chunk after short silence if we have enough audio
                        if (silence_duration >= self.short_silence_duration and 
                            self.frames_since_last_send >= min_frames_for_chunk):
                            
                            # Move current chunk to pending and start new chunk
                            self.pending_audio.extend(self.current_chunk)
                            self.send_pending_chunk()
                            
                            # Start new chunk - don't clear current_chunk, keep recording
                            self.current_chunk = []
                            self.silence_start_time = 0
                            
                        # End recording after long silence
                        elif silence_duration >= self.long_silence_duration:
                            logger.info("⏸️ Long silence, ending recording...")
                            
                            # Send any remaining audio
                            if self.current_chunk:
                                self.pending_audio.extend(self.current_chunk)
                            if self.pending_audio:
                                self.send_pending_chunk()
                            
                            # Wait for API queue and notify silence
                            self.api_queue.join()
                            self.notify_silence()
                            
                            # Reset state
                            self.reset_recording_state()
                            logger.info("👀 Back to eye contact listening")
                    else:
                        # Sound detected - reset silence tracking
                        self.silence_start_time = 0
                        self.last_sound_time = now

            except queue.Empty:
                continue

    def reset_recording_state(self):
        """Reset all recording-related state"""
        self.is_recording = False
        self.is_listening_for_eye_contact = True
        self.current_chunk = []
        self.pending_audio = []
        self.frames_since_last_send = 0
        self.silence_start_time = 0
        self.session_id = None
        self.wakeup_success = False
        self.wakeup_sent = False
        self.last_wakeup_attempt = 0

    def start(self):
        """Start processing"""
        if not self.setup_audio():
            return False

        # Start threads
        self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
        self.processing_thread = threading.Thread(target=self.audio_processor, daemon=True)
        self.eye_contact_thread = threading.Thread(target=self.eye_contact_detector, daemon=True)

        self.api_thread.start()
        self.processing_thread.start()
        self.eye_contact_thread.start()

        if self.stream:
            self.stream.start_stream()
        logger.info("👀 Listening for eye contact...")
        return True

    def stop(self):
        self.should_stop = True
        if self.stream:
            self.stream.stop_stream()
            self.stream.close()
        if self.audio:
            self.audio.terminate()
        self.api_queue.put(None)
        cv2.destroyAllWindows()
        logger.info("📻 System stopped")


def main():
    processor = RealTimeAudioWithEyeContact(
        api_endpoint="http://10.10.110.197:8024/recordings/recording_chunk",
        wakeup_api_endpoint="http://10.10.110.197:8024/recordings/wakeup",
        silence_api_endpoint="http://10.10.110.197:8024/recordings/silence"
    )
    signal.signal(signal.SIGINT, lambda s, f: processor.stop())
    if processor.start():
        while not processor.should_stop:
            time.sleep(0.1)


if __name__ == "__main__":
    main()