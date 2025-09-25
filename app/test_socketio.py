#!/usr/bin/env python3
"""
Test script for Socket.IO server and client
Run this to test the socketio implementation
"""

import asyncio
import subprocess
import time
import sys
import os

async def run_server():
    """Run the socket server"""
    print("Starting Socket.IO server...")
    try:
        # Run the server
        process = subprocess.Popen([
            sys.executable, "socket_server.py"
        ], cwd=os.path.dirname(os.path.abspath(__file__)))
        
        # Wait a moment for server to start
        await asyncio.sleep(3)
        return process
    except Exception as e:
        print(f"Error starting server: {e}")
        return None

async def run_client():
    """Run the socket client"""
    print("Starting Socket.IO client...")
    try:
        # Run the client
        process = subprocess.Popen([
            sys.executable, "socket_client.py"
        ], cwd=os.path.dirname(os.path.abspath(__file__)))
        
        # Wait for client to complete
        await asyncio.sleep(10)
        return process
    except Exception as e:
        print(f"Error starting client: {e}")
        return None

async def main():
    """Main test function"""
    print("=" * 50)
    print("Socket.IO Server and Client Test")
    print("=" * 50)
    
    server_process = None
    client_process = None
    
    try:
        # Start server
        server_process = await run_server()
        if not server_process:
            print("Failed to start server")
            return
        
        print("Server started successfully!")
        print("Server should be running on http://localhost:8080")
        print("-" * 30)
        
        # Start client
        client_process = await run_client()
        if not client_process:
            print("Failed to start client")
            return
        
        print("Client test completed!")
        print("-" * 30)
        
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
    except Exception as e:
        print(f"Error during test: {e}")
    finally:
        # Clean up processes
        if client_process:
            client_process.terminate()
            print("Client process terminated")
        
        if server_process:
            server_process.terminate()
            print("Server process terminated")
        
        print("Test completed!")

if __name__ == "__main__":
    print("Instructions:")
    print("1. Make sure you have all dependencies installed: pip install -r requirements.txt")
    print("2. Run this test script: python test_socketio.py")
    print("3. Or run server and client separately:")
    print("   - Terminal 1: python socket_server.py")
    print("   - Terminal 2: python socket_client.py")
    print("=" * 50)
    
    asyncio.run(main())
