import asyncio
import time
from typing import Dict, Any, Optional, List

class SocketService:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(SocketService, cls).__new__(cls)
            cls._instance._init_internal()
        return cls._instance

    def _init_internal(self):
        self.connected_clients: Dict[str, Dict[str, Any]] = {}
        self.sio = None  # To be set externally if needed
        self.rooms: Dict[str, List[str]] = {}  # room_name -> list of client_ids

    def set_socketio_server(self, sio):
        """Set the socketio server instance for emitting events."""
        self.sio = sio

    def connect_client(self, sid: str, client_info: Optional[Dict[str, Any]] = None):
        """Register a new client connection."""
        self.connected_clients[sid] = client_info or {"connected_at": time.time()}

    def disconnect_client(self, sid: str):
        """Remove a client from the connected list and all rooms."""
        if sid in self.connected_clients:
            del self.connected_clients[sid]
        
        # Remove client from all rooms
        for room_name, clients in self.rooms.items():
            if sid in clients:
                clients.remove(sid)

    def get_connected_clients(self) -> List[str]:
        """Get list of all connected client IDs."""
        return list(self.connected_clients.keys())

    def get_client_info(self, sid: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific client."""
        return self.connected_clients.get(sid)

    def join_room(self, sid: str, room_name: str):
        """Add a client to a room."""
        if room_name not in self.rooms:
            self.rooms[room_name] = []
        if sid not in self.rooms[room_name]:
            self.rooms[room_name].append(sid)

    def leave_room(self, sid: str, room_name: str):
        """Remove a client from a room."""
        if room_name in self.rooms and sid in self.rooms[room_name]:
            self.rooms[room_name].remove(sid)

    def get_room_clients(self, room_name: str) -> List[str]:
        """Get list of client IDs in a specific room."""
        return self.rooms.get(room_name, [])

    async def send_json(
        self,
        event: str,
        data: Dict[str, Any],
        to_clients: Optional[List[str]] = None,
        to_room: Optional[str] = None
    ):
        """
        Send JSON data to clients.
        - If to_clients is provided, send to those specific clients
        - If to_room is provided, send to all clients in that room
        - If both are None, broadcast to all connected clients
        """
        if not self.sio:
            raise RuntimeError("SocketIO server not set in SocketService.")

        if to_room:
            # Send to all clients in the room
            await self.sio.emit(event, data, room=to_room)
        elif to_clients:
            # Send to selected clients
            for sid in to_clients:
                if sid in self.connected_clients:
                    await self.sio.emit(event, data, room=sid)
        else:
            # Broadcast to all connected clients
            await self.sio.emit(event, data)

    async def send_to_client(self, sid: str, event: str, data: Dict[str, Any]):
        """Send data to a specific client."""
        if not self.sio:
            raise RuntimeError("SocketIO server not set in SocketService.")
        print(f"Conencted clients count :{len(self.connect_client)}")
        if sid in self.connected_clients:
            print(f"Sending to {sid}")
            await self.sio.emit(event, data, room=sid)

    async def send_to_room(self, room_name: str, event: str, data: Dict[str, Any]):
        """Send data to all clients in a room."""
        if not self.sio:
            raise RuntimeError("SocketIO server not set in SocketService.")
        
        await self.sio.emit(event, data, room=room_name)

    async def broadcast(self, event: str, data: Dict[str, Any]):
        """Broadcast data to all connected clients."""
        if not self.sio:
            raise RuntimeError("SocketIO server not set in SocketService.")
        
        await self.sio.emit(event, data)

    async def send_tts_result(
        self,
        tts_data: Dict[str, Any],
        to_clients: Optional[List[str]] = None,
        to_room: Optional[str] = None
    ):
        """
        Convenience method to send TTS result to clients.
        """
        await self.send_json("tts_result", tts_data, to_clients=to_clients, to_room=to_room)

    async def send_audio_data(
        self,
        audio_data: Dict[str, Any],
        to_clients: Optional[List[str]] = None,
        to_room: Optional[str] = None
    ):
        """
        Convenience method to send audio data to clients.
        """
        await self.send_json("audio_data", audio_data, to_clients=to_clients, to_room=to_room)

    async def send_status_update(
        self,
        status: str,
        message: str,
        to_clients: Optional[List[str]] = None,
        to_room: Optional[str] = None
    ):
        """
        Send status updates to clients.
        """
        status_data = {
            "status": status,
            "message": message,
            "timestamp": time.time()
        }
        await self.send_json("status_update", status_data, to_clients=to_clients, to_room=to_room)
