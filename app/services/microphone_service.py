from logging import getLogger
from models import Microphone, MicrophoneCreateRequest
from uuid import uuid4
logger = getLogger(__name__)


class MicrophoneService:
    _instances = {}

    def __new__(cls, *args, **kwargs):
        if not cls._instances:
            cls._instances = super(MicrophoneService, cls).__new__(cls)
        return cls._instances

    def __init__(self):
        self.microphones = []

    def get_microphones(self):
        return self.microphones

    def add_microphone(self, microphone: Microphone):
        self.microphones.append(microphone)

    def generate_microphone(self, request: MicrophoneCreateRequest):
        microphone = Microphone(
            id=str(uuid4()),
            name=request.name
        )
        
        self.add_microphone(microphone)
        return microphone