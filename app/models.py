from pydantic import BaseModel
from typing import Optional, List

class AudioData(BaseModel):
    audio_data: str
    chunk_index: int
    timestamp: Optional[float] = None
    format: Optional[str] = "wav"

class ClientMessage(BaseModel):
    message: str
    client_id: Optional[str] = None

class CommandRequest(BaseModel):
    command: str
    target_client: Optional[str] = None

class ClientInfo(BaseModel):
    client_id: str
    connected_at: float
    last_audio_time: Optional[float]
    message_count: int

class ServerStatus(BaseModel):
    server_time: float
    connected_clients: int
    total_clients: List[str]
    uptime: float

class MicrophoneCreateRequest(BaseModel):
    name : str



class Microphone(BaseModel) :
    id: str
    name: Optional[str] = None
    status: Optional[str] = None


class ConversationChunkModel(BaseModel) :
    id : str
    conversation_id : str
    chunk_number : int
    stt_result : Optional[str] = None
    base_dir : Optional[str] = None
    tasks : dict = {}
    results : dict = {}


class ConversationModel(BaseModel):
    id: str
    microphone_id: str
    created_at: float
    updated_at: float
    base_dir: Optional[str] = None
    parts : List[ConversationChunkModel]
