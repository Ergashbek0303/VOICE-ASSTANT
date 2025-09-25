#!/usr/bin/env python3
"""
Simple SocketIO client to test the integration
"""
import socketio
import asyncio
import time

# Create a SocketIO client
sio = socketio.AsyncClient()

@sio.event
async def connect():
    print("Connected to server!")
    # Test sending a message
    await sio.emit('message', {'test': 'Hello from client'})
    # Test joining a room
    await sio.emit('join_room', {'room': 'test_room'})
    # Test TTS request
    await sio.emit('tts_request', {'text': 'Hello, this is a test'})
    # Test status request
    await sio.emit('get_status', {})

@sio.event
async def disconnect():
    print("Disconnected from server!")

@sio.event
async def connection_ack(data):
    print(f"Connection acknowledged: {data}")

@sio.event
async def message_response(data):
    print(f"Message response: {data}")

@sio.event
async def room_joined(data):
    print(f"Room joined: {data}")

@sio.event
async def tts_result(data):
    print(f"TTS result: {data}")

@sio.event
async def status_response(data):
    print(f"Status response: {data}")

@sio.event
async def audio_received(data):
    print(f"Audio received: {data}")

async def main():
    try:
        await sio.connect('http://localhost:8024')
        # Wait a bit for responses
        await asyncio.sleep(2)
        await sio.disconnect()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
