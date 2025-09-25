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
        
        # Eye landmarks indices for MediaPipe face mesh
        self.LEFT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
        self.RIGHT_EYE = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
        
        # Iris landmarks
        self.LEFT_IRIS = [474, 475, 476, 477]
        self.RIGHT_IRIS = [469, 470, 471, 472]

    def get_eye_aspect_ratio(self, eye_landmarks):
        """Calculate eye aspect ratio to detect if eyes are open"""
        # Vertical eye landmarks
        A = np.linalg.norm(eye_landmarks[1] - eye_landmarks[5])
        B = np.linalg.norm(eye_landmarks[2] - eye_landmarks[4])
        # Horizontal eye landmark
        C = np.linalg.norm(eye_landmarks[0] - eye_landmarks[3])
        
        ear = (A + B) / (2.0 * C)
        return ear

    def get_gaze_direction(self, landmarks, image_shape):
        """Simplified gaze direction using face orientation"""
        try:
            h, w = image_shape[:2]
            
            # Get key face landmarks for head pose estimation
            # Using more reliable landmark indices from MediaPipe face mesh
            nose_tip = landmarks[1]  # Nose tip
            left_eye_inner = landmarks[133]  # Left eye inner corner  
            right_eye_inner = landmarks[362]  # Right eye inner corner
            left_eye_outer = landmarks[33]   # Left eye outer corner
            right_eye_outer = landmarks[263] # Right eye outer corner
            
            # Convert normalized coordinates to pixels
            nose_x, nose_y = int(nose_tip.x * w), int(nose_tip.y * h)
            left_eye_inner_x, left_eye_inner_y = int(left_eye_inner.x * w), int(left_eye_inner.y * h)
            right_eye_inner_x, right_eye_inner_y = int(right_eye_inner.x * w), int(right_eye_inner.y * h)
            left_eye_outer_x, left_eye_outer_y = int(left_eye_outer.x * w), int(left_eye_outer.y * h)
            right_eye_outer_x, right_eye_outer_y = int(right_eye_outer.x * w), int(right_eye_outer.y * h)
            
            # Calculate eye centers
            left_eye_center_x = (left_eye_inner_x + left_eye_outer_x) // 2
            left_eye_center_y = (left_eye_inner_y + left_eye_outer_y) // 2
            right_eye_center_x = (right_eye_inner_x + right_eye_outer_x) // 2
            right_eye_center_y = (right_eye_inner_y + right_eye_outer_y) // 2
            
            # Calculate face center
            face_center_x = (left_eye_center_x + right_eye_center_x) // 2
            face_center_y = (left_eye_center_y + right_eye_center_y) // 2
            
            # Calculate if nose is roughly centered (indicating forward gaze)
            nose_deviation_x = abs(nose_x - face_center_x)
            nose_deviation_y = abs(nose_y - face_center_y)
            
            # Eye distance for scale reference
            eye_distance = abs(right_eye_center_x - left_eye_center_x)
            
            # More lenient thresholds for better detection
            horizontal_threshold = eye_distance * 0.4  # 40% of eye distance (was 25%)
            vertical_threshold = eye_distance * 0.5    # 50% of eye distance (was 30%)
            
            # Check if face is roughly frontal
            is_frontal = (nose_deviation_x < horizontal_threshold and 
                         nose_deviation_y < vertical_threshold)
            
            # More lenient eye tilt check
            eye_tilt = abs(left_eye_center_y - right_eye_center_y)
            max_tilt = eye_distance * 0.25  # 25% of eye distance (was 15%)
            eyes_level = eye_tilt < max_tilt
            
            # More lenient face size check
            min_eye_distance = 20  # pixels (was 30)
            max_eye_distance = 300  # pixels (was 200)
            face_size_ok = min_eye_distance < eye_distance < max_eye_distance
            
            # Debug logging
            logger.debug(f"Eye distance: {eye_distance:.1f}, Nose deviation: ({nose_deviation_x:.1f}, {nose_deviation_y:.1f})")
            logger.debug(f"Eye tilt: {eye_tilt:.1f}, Thresholds: H={horizontal_threshold:.1f}, V={vertical_threshold:.1f}, Tilt={max_tilt:.1f}")
            logger.debug(f"Checks: Frontal={is_frontal}, Level={eyes_level}, Size={face_size_ok}")
            
            if is_frontal and eyes_level and face_size_ok:
                return True, "looking_at_screen"
            else:
                # Provide more specific feedback
                if not face_size_ok:
                    return False, "face_too_far_or_close"
                elif not is_frontal:
                    return False, "not_facing_forward"
                elif not eyes_level:
                    return False, "head_tilted"
                else:
                    return False, "looking_away"
                
        except Exception as e:
            logger.debug(f"Gaze calculation error: {e}")
            return False, "calculation_error"

    def detect_face_and_gaze(self, frame):
        """Detect if user is looking at screen"""
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb_frame)
        
        if results.multi_face_landmarks:
            for face_landmarks in results.multi_face_landmarks:
                # In simple mode, just detect if face is present
                if self.simple_mode:
                    logger.debug("✅ Face detected (simple mode)")
                    return True, "face_detected_simple"
                
                # Try the detailed gaze detection first
                looking_at_screen, status = self.get_gaze_direction(face_landmarks.landmark, frame.shape)
                
                # If detailed detection fails, use simple face detection as fallback
                if status == "calculation_error":
                    logger.debug("🔄 Using simple face detection fallback")
                    return True, "face_detected_simple"
                
                # Add debug logging
                if status == "looking_at_screen":
                    logger.debug("✅ Face detected and looking at screen")
                elif status == "looking_away":
                    logger.debug("👁️ Face detected but looking away")
                else:
                    logger.debug(f"🔍 Face detected, status: {status}")
                return looking_at_screen, status
        
        logger.debug("❌ No face detected")
        return False, "no_face_detected"


class RealTimeAudioProcessor:
    def __init__(self,
                 api_endpoint,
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
        self.gaze_detector = GazeDetector(simple_mode=True)  # Use simple mode by default
        self.video_thread = None

        # State
        self.session_id = None
        self.is_recording = False
        self.is_listening_for_gaze = True
        self.should_stop = False
        self.current_recording = []
        self.frames_since_last_send = 0
        self.last_sound_time = 0
        
        # Gaze tracking state
        self.looking_at_screen_start_time = None
        self.last_gaze_check_time = 0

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
            logger.info(f"Audio setup complete - {self.sample_rate}Hz, {self.channels} channel(s)")
            return True
        except Exception as e:
            logger.error(f"Failed to setup audio: {e}")
            return False

    def setup_camera(self):
        """Initialize camera"""
        try:
            logger.info("📹 Trying to open camera...")
            self.camera = cv2.VideoCapture(0)
            
            if not self.camera.isOpened():
                logger.error("❌ Failed to open camera at index 0, trying index 1...")
                self.camera = cv2.VideoCapture(1)
                
            if not self.camera.isOpened():
                logger.error("❌ Failed to open any camera")
                return False
            
            # Set camera properties for better performance
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.camera.set(cv2.CAP_PROP_FPS, 30)
            
            # Test camera by reading a frame
            ret, test_frame = self.camera.read()
            if ret and test_frame is not None:
                logger.info(f"📹 Camera test successful - Frame shape: {test_frame.shape}")
            else:
                logger.error("❌ Camera test failed - cannot read frames")
                return False
            
            logger.info("✅ Camera setup complete")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to setup camera: {e}")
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

    def add_visual_feedback(self, frame, looking_at_screen, status, current_time):
        """Add visual feedback to the camera frame"""
        h, w = frame.shape[:2]
        
        # Status text
        if self.is_recording:
            status_text = "🎤 RECORDING"
            color = (0, 255, 0)  # Green
        elif self.is_listening_for_gaze:
            if looking_at_screen:
                if self.looking_at_screen_start_time:
                    elapsed = current_time - self.looking_at_screen_start_time
                    remaining = self.gaze_confirmation_time - elapsed
                    status_text = f"👁️ Looking at screen ({remaining:.1f}s)"
                    color = (0, 255, 255)  # Yellow
                else:
                    status_text = "👁️ Looking at screen"
                    color = (0, 255, 255)  # Yellow
            else:
                status_text = f"👁️ {status.replace('_', ' ').title()}"
                color = (0, 0, 255)  # Red
        else:
            status_text = "⏸️ Waiting"
            color = (128, 128, 128)  # Gray
        
        # Add status text to frame
        cv2.putText(frame, status_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        
        # Add progress bar for gaze confirmation
        if self.is_listening_for_gaze and looking_at_screen and self.looking_at_screen_start_time:
            elapsed = current_time - self.looking_at_screen_start_time
            progress = min(elapsed / self.gaze_confirmation_time, 1.0)
            
            # Progress bar background
            bar_width = 200
            bar_height = 20
            bar_x = 10
            bar_y = 60
            
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_width, bar_y + bar_height), (50, 50, 50), -1)
            
            # Progress bar fill
            fill_width = int(bar_width * progress)
            cv2.rectangle(frame, (bar_x, bar_y), (bar_x + fill_width, bar_y + bar_height), (0, 255, 255), -1)
            
            # Progress text
            progress_text = f"{progress*100:.0f}%"
            cv2.putText(frame, progress_text, (bar_x + bar_width + 10, bar_y + 15), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Add instructions
        instructions = "Look at the screen to start recording"
        cv2.putText(frame, instructions, (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    def gaze_monitor(self):
        """Monitor gaze direction"""
        logger.info("Gaze monitor started")
        
        while not self.should_stop:
            try:
                current_time = time.time()
                
                # Check gaze at specified intervals
                if current_time - self.last_gaze_check_time >= self.gaze_detection_interval:
                    ret, frame = self.camera.read()
                    
                    if ret:
                        looking_at_screen, status = self.gaze_detector.detect_face_and_gaze(frame)
                        
                        # Add visual feedback to the frame
                        self.add_visual_feedback(frame, looking_at_screen, status, current_time)
                        
                        if self.is_listening_for_gaze:
                            if looking_at_screen:
                                if self.looking_at_screen_start_time is None:
                                    self.looking_at_screen_start_time = current_time
                                    logger.info("👁️ User looking at screen...")
                                
                                # Check if user has been looking for confirmation time
                                elif current_time - self.looking_at_screen_start_time >= self.gaze_confirmation_time:
                                    logger.info("🎯 Gaze confirmed, starting recording!")
                                    if self.notify_wakeup():
                                        self.is_listening_for_gaze = False
                                        self.is_recording = True
                                        self.current_recording = []
                                        self.frames_since_last_send = 0
                                        self.last_sound_time = current_time
                                        self.looking_at_screen_start_time = None
                                        logger.info("🎤 Started recording...")
                            else:
                                self.looking_at_screen_start_time = None
                                logger.debug(f"👁️ Status: {status}")
                        
                        # Display the frame
                        cv2.imshow('Gaze Detection', frame)
                        cv2.waitKey(1)
                    
                    self.last_gaze_check_time = current_time
                
                time.sleep(0.01)  # Small sleep to prevent excessive CPU usage
                
            except Exception as e:
                logger.error(f"Gaze monitoring error: {e}")
                time.sleep(0.1)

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
                files = {"file": (os.path.basename(audio_file_path), f, "audio/wav")}
                data = {"conversation_id": self.session_id}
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
        """Notify API gaze activation"""
        url = self.api_endpoint.replace("/recording_chunk", "/wakeup")
        try:
            r = requests.post(url, timeout=5)
            if r.status_code == 200:
                data = r.json()
                self.session_id = data.get("conversation_id")
                logger.info(f"🚀 Gaze activation success, session: {self.session_id}")
                return True
        except Exception as e:
            logger.error(f"Gaze activation failed: {e}")
        return False

    def notify_silence(self):
        """Notify API silence"""
        if not self.session_id:
            return
        url = self.api_endpoint.replace("/recording_chunk", "/silence")
        try:
            payload = {"conversation_id": self.session_id}
            r = requests.post(url, json=payload, timeout=5)
            if r.status_code == 200:
                logger.info(f"🛑 Conversation ended: {self.session_id}")
        except Exception as e:
            logger.error(f"Silence notify failed: {e}")

    def api_worker(self):
        """Send chunks to API"""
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
        """Main audio processing loop"""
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
                            logger.info(f"📤 Sending chunk after {silence_dur:.1f}s silence...")
                            arr = np.array(self.current_recording, dtype=np.int16)
                            self.api_queue.put(arr.copy())
                            self.current_recording = []
                            self.frames_since_last_send = 0
                        elif silence_dur >= self.long_silence_duration:
                            logger.info("⏹️ Long silence, ending recording...")
                            if self.current_recording:
                                arr = np.array(self.current_recording, dtype=np.int16)
                                self.api_queue.put(arr.copy())
                            self.api_queue.join()
                            self.notify_silence()
                            self.is_recording = False
                            self.is_listening_for_gaze = True
                            self.current_recording = []
                            self.frames_since_last_send = 0
                            self.session_id = None
                            logger.info("👁️ Back to gaze detection")
                    else:
                        self.last_sound_time = now

            except queue.Empty:
                continue

    def start(self):
        """Start processing"""
        logger.info("🔧 Setting up audio...")
        if not self.setup_audio():
            logger.error("❌ Audio setup failed!")
            return False
        logger.info("✅ Audio setup successful")
        
        logger.info("📹 Setting up camera...")
        if not self.setup_camera():
            logger.error("❌ Camera setup failed!")
            return False
        logger.info("✅ Camera setup successful")
        
        logger.info("🚀 Starting threads...")
        self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
        self.processing_thread = threading.Thread(target=self.audio_processor, daemon=True)
        self.video_thread = threading.Thread(target=self.gaze_monitor, daemon=True)
        
        self.api_thread.start()
        self.processing_thread.start()
        self.video_thread.start()
        
        self.stream.start_stream()
        logger.info("🎯 SYSTEM READY - Monitoring for user gaze at screen...")
        logger.info(f"⏱️  Need to look at screen for {self.gaze_confirmation_time}s to start recording")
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
        "api_endpoint": "http://192.168.233.56:8024/recordings/recording_chunk",
        "gaze_confirmation_time": 1.5,  # Seconds to confirm user is looking at screen
        "gaze_detection_interval": 0.1  # How often to check gaze (seconds)
    }
    processor = RealTimeAudioProcessor(**config)
    
    def signal_handler(sig, frame):
        logger.info("Shutting down...")
        processor.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    if processor.start():
        try:
            while not processor.should_stop:
                time.sleep(0.1)
        except KeyboardInterrupt:
            processor.stop()
    
    # Cleanup
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()