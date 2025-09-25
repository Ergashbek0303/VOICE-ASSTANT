# import wave
# import numpy as np
# import threading
# import queue
# import time
# import requests
# import tempfile
# import os
# import logging
# from pathlib import Path
# import pyaudio
# import signal
# import sys
# import speech_recognition as sr
# from datetime import datetime

# # Setup logging
# logging.basicConfig(level=logging.INFO,
#                     format="%(asctime)s - %(levelname)s - %(message)s")
# logger = logging.getLogger(__name__)


# class RealTimeAudioProcessor:
#     def __init__(self,
#                  api_endpoint,
#                  wake_word="hey siri",
#                  silence_threshold=500,
#                  short_silence_duration=0.9,
#                  long_silence_duration=2.6,
#                  min_chunk_duration=1.5,
#                  chunk_duration=0.2,
#                  sample_rate=48000,
#                  channels=1,
#                  chunk_size=1024):

#         self.api_endpoint = api_endpoint
#         self.wake_word = wake_word.lower()
#         self.silence_threshold = silence_threshold
#         self.short_silence_duration = short_silence_duration
#         self.long_silence_duration = long_silence_duration
#         self.min_chunk_duration = min_chunk_duration
#         self.chunk_duration = chunk_duration
#         self.sample_rate = sample_rate
#         self.channels = channels
#         self.chunk_size = chunk_size

#         # Audio processing
#         self.audio = None
#         self.stream = None
#         self.api_queue = queue.Queue()
#         self.audio_buffer = queue.Queue()

#         # State
#         self.session_id = None
#         self.is_recording = False
#         self.is_listening_for_wake = True
#         self.should_stop = False
#         self.current_recording = []
#         self.frames_since_last_send = 0
#         self.last_sound_time = 0

#         # Buffer for wake word
#         self.wake_buffer = []
#         self.wake_buffer_size = int(self.sample_rate / self.chunk_size)  # ~1 sec

#         # Threading
#         self.api_thread = None
#         self.processing_thread = None

#         # Speech recognition
#         self.recognizer = sr.Recognizer()

#     def setup_audio(self):
#         """Initialize PyAudio"""
#         try:
#             self.audio = pyaudio.PyAudio()
#             self.stream = self.audio.open(
#                 format=pyaudio.paInt16,
#                 channels=self.channels,
#                 rate=self.sample_rate,
#                 input=True,
#                 frames_per_buffer=self.chunk_size,
#                 stream_callback=self.audio_callback
#             )
#             print(f"Audio setup complete - {self.sample_rate}Hz, {self.channels} channel(s)")
#             return True
#         except Exception as e:
#             logger.error(f"Failed to setup audio: {e}")
#             return False

#     def audio_callback(self, in_data, frame_count, time_info, status):
#         """PyAudio callback"""
#         if not self.should_stop:
#             audio_chunk = np.frombuffer(in_data, dtype=np.int16)
#             self.audio_buffer.put(audio_chunk)
#         return (None, pyaudio.paContinue)

#     def is_silent(self, audio_chunk):
#         """Check if chunk is silence"""
#         if len(audio_chunk) == 0:
#             return True
#         energy = np.sqrt(np.mean(audio_chunk.astype(np.float64) ** 2))
#         print("is_silent", energy, self.silence_threshold)
#         return energy < self.silence_threshold



#         # ---------- NEW: Wake word detection ----------
#     def detect_wake_word(self, audio_data: np.ndarray):
#         """Check if wake word is spoken using SpeechRecognition"""
#         try:
#             if len(audio_data) < self.sample_rate:  # less than 1 sec
#                 return False
#             start_at = datetime.now()
#             # Convert numpy array → bytes
#             audio_bytes = audio_data.astype(np.int16).tobytes()

#             # Calculate audio duration in seconds
#             num_samples = len(audio_data)
#             duration_sec = num_samples / self.sample_rate
#             print(f"Audio duration log: {duration_sec:.2f} seconds, {start_at} ")

#             # Wrap for recognizer
#             audio_sr = sr.AudioData(audio_bytes, self.sample_rate, 2)

#             print(f"Audio sr: {type(audio_sr)}")
#             # Run recognition in Uzbek
#             text = self.recognizer.recognize_google(audio_sr, language="uz-UZ").lower()
#             print(f"Text: {text}")
#             end_at = datetime.now()
#             processing_time = (end_at - start_at).total_seconds()
#             print(f"🗣️ Heard: {text}, processing time: {processing_time}, audio duration: {duration_sec:.2f} seconds")

#             if self.wake_word in text:
#                 print("🚀 Wake word detected!")
#                 return True
#         except sr.UnknownValueError:
#             logger.debug("🤷 Speech not understood")
#             return False
#         except sr.RequestError as e:
#             logger.error(f"Speech Recognition API error: {e}")
#             return False
#         except Exception as e:
#             logger.error(f"Error detecting wake word: {e}")
#             return False
#         return False




#     def save_audio_chunk(self, audio_data):
#         """Save audio chunk to temporary WAV"""
#         temp_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
#         with wave.open(temp_file.name, "wb") as wf:
#             wf.setnchannels(self.channels)
#             wf.setsampwidth(2)
#             wf.setframerate(self.sample_rate)
#             wf.writeframes(audio_data.tobytes())
#         return temp_file.name

#     def send_to_api(self, audio_file_path):
#         """Send audio to API"""
#         try:
#             with open(audio_file_path, "rb") as f:
#                 files = {"file": (os.path.basename(audio_file_path), f, "audio/wav")}
#                 response = requests.post(self.api_endpoint, files=files,  timeout=10)
#                 if response.status_code == 200:
#                     print("✅ Recording chunk sent successfully")
#                 else:
#                     logger.error(f"Recording chunk API error: {response.status_code} - {response.text}")
#         except Exception as e:
#             logger.error(f"Error sending to API: {e}")
#         finally:
#             try:
#                 os.unlink(audio_file_path)
#             except:
#                 pass

#     def notify_wakeup(self):
#         """Notify API wake word"""
#         url = self.api_endpoint.replace("/recording_chunk", "/wakeup")
#         try:
#             r = requests.post(url, timeout=5)
#             if r.status_code == 200:
#                 data = r.json()
#                 print(f"🚀 Wakeup success")
#                 return True
#         except Exception as e:
#             logger.error(f"Wakeup failed: {e}")
#         return False

#     def notify_silence(self):
#         """Notify API silence"""
#         print(f"🛑 Notifying API silence")
#         url = self.api_endpoint.replace("/recording_chunk", "/silence")
#         try:
#             r = requests.post(url)
#             if r.status_code == 200:
#                 print(f"🛑 Conversation ended: {self.session_id}")
#         except Exception as e:
#             logger.error(f"Silence notify failed: {r.status_code} - {e}")

#     def api_worker(self):
#         """Send chunks to API"""
#         while not self.should_stop:
#             try:
#                 audio_chunk = self.api_queue.get(timeout=1)
#                 if audio_chunk is None:
#                     break
#                 temp_file = self.save_audio_chunk(audio_chunk)
#                 self.send_to_api(temp_file)
#                 self.api_queue.task_done()
#             except queue.Empty:
#                 continue

#     def audio_processor(self):
#         """Main loop"""
#         print("Audio processor started")
#         min_frames_for_chunk = int(self.sample_rate * self.min_chunk_duration / self.chunk_size)

#         while not self.should_stop:
#             try:
#                 audio_chunk = self.audio_buffer.get(timeout=1)
#                 now = time.time()

#                 if self.is_listening_for_wake:
#                     self.wake_buffer.append(audio_chunk)
#                     # Collect ~2 sec worth of audio before checking
#                     if len(self.wake_buffer) >= self.wake_buffer_size * 2:
#                         recent_audio = np.concatenate(self.wake_buffer, axis=0)
#                         self.wake_buffer = []
#                         if self.detect_wake_word(recent_audio):
#                             print("Wake word detected checking with request")
#                             if self.notify_wakeup():
#                                 self.is_listening_for_wake = False
#                                 self.is_recording = True
#                                 self.current_recording = []
#                                 self.frames_since_last_send = 0
#                                 self.last_sound_time = now
#                                 print("🎤 Started recording...")

#                 elif self.is_recording:
#                     self.current_recording.extend(audio_chunk)
#                     self.frames_since_last_send += 1
#                     slince_dur = now - self.last_sound_time
#                     print("slince_dur", slince_dur, self.short_silence_duration)
#                     if slince_dur >= self.short_silence_duration :
#                         if self.is_silent(audio_chunk):
#                             silence_dur = now - self.last_sound_time
#                             if silence_dur >= self.short_silence_duration and self.frames_since_last_send >= min_frames_for_chunk:
#                                 print(f"📤 Sending chunk after {silence_dur:.1f}s silence...")
#                                 arr = np.array(self.current_recording, dtype=np.int16)
#                                 self.api_queue.put(arr.copy())
#                                 self.current_recording = []
#                                 self.frames_since_last_send = 0
#                             elif silence_dur >= self.long_silence_duration:
#                                 print("⏹️ Long silence, ending recording...")
#                                 if self.current_recording:
#                                     arr = np.array(self.current_recording, dtype=np.int16)
#                                     self.api_queue.put(arr.copy())
#                                 self.api_queue.join()
#                                 self.notify_silence()
#                                 self.is_recording = False
#                                 self.is_listening_for_wake = True
#                                 self.current_recording = []
#                                 self.frames_since_last_send = 0
#                                 self.session_id = None
#                                 print("👂 Back to wake word listening")
#                     else:
#                         self.last_sound_time = now

#             except queue.Empty:
#                 continue

#     def start(self):
#         """Start processing"""
#         if not self.setup_audio():
#             return False
#         self.api_thread = threading.Thread(target=self.api_worker, daemon=True)
#         self.processing_thread = threading.Thread(target=self.audio_processor, daemon=True)
#         self.api_thread.start()
#         self.processing_thread.start()
#         self.stream.start_stream()
#         print("👂 Listening for wake words  ......... . .........")
#         return True

#     def stop(self):
#         self.should_stop = True
#         if self.stream:
#             self.stream.stop_stream()
#             self.stream.close()
#         if self.audio:
#             self.audio.terminate()
#         self.api_queue.put(None)
#         print("Stopped")


# def main():
#     config = {
#         "api_endpoint": "http://192.168.233.54:8024/recordings/recording_chunk",
#         "wake_word": "salom"
#     }
#     processor = RealTimeAudioProcessor(**config)
#     signal.signal(signal.SIGINT, lambda s, f: processor.stop())
#     if processor.start():
#         while not processor.should_stop:
#             time.sleep(0.1)


# if __name__ == "__main__":
#     main()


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
import subprocess
import re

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
                 sample_rate=48000,
                 channels=2,
                 chunk_size=1024,
                 target_device_name="rockchip_4-mic_Microphone"):

        self.playback_delay = 5
        self.wait_until_playback = datetime.now() + timedelta(seconds=10)
        self.waiting_for_playback = False
        self.target_device_name = target_device_name
        self.target_device_index = None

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

    def list_pulseaudio_devices(self):
        """List PulseAudio devices using pactl command"""
        try:
            result = subprocess.run(['pactl', 'list', 'sources', 'short'], 
                                  capture_output=True, text=True)
            print("PulseAudio Input Devices:")
            print(result.stdout)
            
            # Parse the output to find our device
            lines = result.stdout.strip().split('\n')
            for line in lines:
                if self.target_device_name.lower() in line.lower():
                    print(f"✅ Found target device in PulseAudio: {line}")
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        return parts[0]  # Return the device index in PulseAudio
            return None
        except Exception as e:
            logger.error(f"Error listing PulseAudio devices: {e}")
            return None

    def find_target_device(self):
        """Find and return the index of the target microphone device"""
        try:
            self.audio = pyaudio.PyAudio()
            
            print("Searching for available audio devices...")
            # First, try to find the device by partial name match
            target_indices = []
            
            for i in range(self.audio.get_device_count()):
                device_info = self.audio.get_device_info_by_index(i)
                device_name = device_info['name']
                max_input_channels = device_info['maxInputChannels']
                
                print(f"Device {i}: {device_name} (Input channels: {max_input_channels})")
                
                # Look for partial matches (more flexible)
                if (max_input_channels > 0 and 
                    any(keyword in device_name.lower() for keyword in 
                        ['rockchip', '4-mic', 'microphone', 'usb'])):
                    target_indices.append((i, device_name))
            
            # If we found potential matches
            if target_indices:
                print("Potential target devices found:")
                for idx, name in target_indices:
                    print(f"  {idx}: {name}")
                
                # Prefer devices with more input channels
                best_idx = max(target_indices, key=lambda x: self.audio.get_device_info_by_index(x[0])['maxInputChannels'])[0]
                device_info = self.audio.get_device_info_by_index(best_idx)
                print(f"✅ Selected device {best_idx}: {device_info['name']}")
                return best_idx
            
            # If no specific device found, use pulse or default
            print("No specific USB device found, checking PulseAudio devices...")
            for i in range(self.audio.get_device_count()):
                device_info = self.audio.get_device_info_by_index(i)
                if (device_info['maxInputChannels'] > 0 and 
                    any(name in device_info['name'].lower() for name in ['pulse', 'default'])):
                    print(f"🔧 Using fallback device {i}: {device_info['name']}")
                    return i
            
            # Last resort: any input device
            for i in range(self.audio.get_device_count()):
                device_info = self.audio.get_device_info_by_index(i)
                if device_info['maxInputChannels'] > 0:
                    print(f"⚠️  Using any available input device {i}: {device_info['name']}")
                    return i
            
            print("❌ No input devices found at all!")
            return None
            
        except Exception as e:
            logger.error(f"Error searching for devices: {e}")
            return None

    def test_audio_device(self, device_index):
        """Test if we can actually read from the device"""
        try:
            test_audio = pyaudio.PyAudio()
            
            # Try to open the device with a test stream
            stream = test_audio.open(
                format=pyaudio.paInt16,
                channels=1,  # Start with mono for testing
                rate=16000,  # Lower sample rate for testing
                input=True,
                input_device_index=device_index,
                frames_per_buffer=512
            )
            
            # Try to read a small chunk
            stream.start_stream()
            data = stream.read(512)
            stream.stop_stream()
            stream.close()
            test_audio.terminate()
            
            # If we got here without error, the device works
            print(f"✅ Device {device_index} test successful")
            return True
            
        except Exception as e:
            print(f"❌ Device {device_index} test failed: {e}")
            return False

    def setup_audio(self):
        """Initialize PyAudio with the target device"""
        try:
            # Find the target device first
            self.target_device_index = self.find_target_device()
            
            if self.target_device_index is None:
                logger.error("No input devices found!")
                return False
            
            device_info = self.audio.get_device_info_by_index(self.target_device_index)
            print(f"🔧 Configuring device: {device_info['name']}")
            
            # Adjust settings based on device capabilities
            device_sample_rate = int(device_info.get('defaultSampleRate', self.sample_rate))
            if device_sample_rate != self.sample_rate:
                print(f"⚠️  Adjusting sample rate from {self.sample_rate} to device's {device_sample_rate}")
                self.sample_rate = device_sample_rate
            
            # Use the device's maximum input channels, but cap at 2 for compatibility
            device_channels = min(device_info['maxInputChannels'], 2)
            if device_channels != self.channels:
                print(f"⚠️  Adjusting channels from {self.channels} to device's {device_channels}")
                self.channels = device_channels
            
            # Test the device first
            if not self.test_audio_device(self.target_device_index):
                print("❌ Device test failed, trying default device...")
                # Fall back to default device (index=None)
                self.target_device_index = None
            
            # Open the stream
            if self.target_device_index is not None:
                self.stream = self.audio.open(
                    format=pyaudio.paInt16,
                    channels=self.channels,
                    rate=self.sample_rate,
                    input=True,
                    input_device_index=self.target_device_index,
                    frames_per_buffer=self.chunk_size,
                    stream_callback=self.audio_callback
                )
            else:
                # Use default device
                self.stream = self.audio.open(
                    format=pyaudio.paInt16,
                    channels=self.channels,
                    rate=self.sample_rate,
                    input=True,
                    frames_per_buffer=self.chunk_size,
                    stream_callback=self.audio_callback
                )
            
            print(f"✅ Audio setup complete")
            print(f"   Sample rate: {self.sample_rate}Hz")
            print(f"   Channels: {self.channels}")
            if self.target_device_index is not None:
                print(f"   Device index: {self.target_device_index}")
                print(f"   Device name: {device_info['name']}")
            else:
                print(f"   Using default device")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to setup audio: {e}")
            if self.audio:
                self.audio.terminate()
                self.audio = None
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

    def start_socketio_listener(self, sio_url):
        if hasattr(self, "sio") and self.sio.connected:
            return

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
                logger.error(f"Invalid duration received via socketio: {data} ({e})")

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
        "api_endpoint": "http://192.168.233.54:8024/recordings/recording_chunk",
        "wake_word": "salom",
        "target_device_name": "rockchip_4-mic_Microphone",  # Simplified name
        "sample_rate": 48000,
        "channels": 2
    }
    processor = RealTimeAudioProcessor(**config)
    signal.signal(signal.SIGINT, lambda s, f: processor.stop())
    if processor.start():
        while not processor.should_stop:
            time.sleep(0.1)


if __name__ == "__main__":
    main()