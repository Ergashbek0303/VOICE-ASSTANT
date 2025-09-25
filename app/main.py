import socketio
import asyncio
import base64
import json
import time
import uvicorn

from typing import Dict, Any, List, Optional
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from models import AudioData, ClientMessage, ClientInfo, ServerStatus
from router.recordings_router import router as recordings_router
from services.socketio_service import SocketService

# Create a Socket.IO server
sio = socketio.AsyncServer(cors_allowed_origins="*", async_mode="asgi")

# Create FastAPI app
app = FastAPI(
    title="Cyber Bot Backend API",
    description="FastAPI backend with Socket.IO integration for cyber bot",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize SocketService and connect it to SocketIO
socket_service = SocketService()
socket_service.set_socketio_server(sio)

# SocketIO event handlers
@sio.event
async def connect(sid, environ, auth):
    """Handle client connection"""
    print(f"Client {sid} connected")
    socket_service.connect_client(sid, {"connected_at": time.time()})
    await sio.emit("connection_ack", {"message": "Connected successfully", "client_id": sid}, room=sid)

@sio.event
async def disconnect(sid):
    """Handle client disconnection"""
    print(f"Client {sid} disconnected")
    socket_service.disconnect_client(sid)

@sio.event
async def message(sid, data):
    """Handle incoming messages from clients"""
    print(f"Message from {sid}: {data}")
    # Echo back the message
    await sio.emit("message_response", {"echo": data, "from_server": True}, room=sid)

@sio.event
async def audio_data(sid, data):
    """Handle incoming audio data from clients"""
    print(f"Audio data received from {sid}")
    # Process audio data here if needed
    await sio.emit("audio_received", {"status": "success", "client_id": sid}, room=sid)

@sio.event
async def join_room(sid, data):
    """Handle client joining a room"""
    room_name = data.get("room", "default")
    socket_service.join_room(sid, room_name)
    await sio.emit("room_joined", {"room": room_name, "client_id": sid}, room=sid)
    print(f"Client {sid} joined room {room_name}")

@sio.event
async def leave_room(sid, data):
    """Handle client leaving a room"""
    room_name = data.get("room", "default")
    socket_service.leave_room(sid, room_name)
    await sio.emit("room_left", {"room": room_name, "client_id": sid}, room=sid)
    print(f"Client {sid} left room {room_name}")

@sio.event
async def get_status(sid, data):
    """Handle status requests from clients"""
    connected_clients = socket_service.get_connected_clients()
    client_info = socket_service.get_client_info(sid)
    
    status_data = {
        "total_clients": len(connected_clients),
        "client_info": client_info,
        "server_time": time.time()
    }
    await sio.emit("status_response", status_data, room=sid)

@sio.event
async def tts_request(sid, data):
    """Handle TTS requests from clients"""
    print(f"TTS request from {sid}: {data}")
    # Here you would integrate with your TTS service
    # For now, just echo back
    await socket_service.send_tts_result({
        "text": data.get("text", ""),
        "status": "processing",
        "client_id": sid
    }, to_clients=[sid])

# Create SocketIO app
socket_app = socketio.ASGIApp(sio, app)

app.include_router(recordings_router)

if __name__ == "__main__":
    print("Starting FastAPI server with Socket.IO integration...")
    print("API Documentation: http://localhost:8024/docs")
    print("Socket.IO endpoint: http://localhost:8024/socket.io/")
    uvicorn.run(socket_app, host="0.0.0.0", port=8024)