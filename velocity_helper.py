#!/usr/bin/env python3
"""
Velocity Helper - SportClient bridge for Unitree Go2

Listens on UDP port 9998, forwards velocity commands to SportClient.
Must run from /unitree/module/pet_go directory.

Usage:
    python3 velocity_helper.py

As systemd service:
    systemctl start velocity-helper
"""
import sys
sys.path.insert(0, "/unitree/module/pet_go")

import json
import time
import socket
import threading

from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from unitree_sdk2py.go2.sport.sport_client import SportClient

UDP_PORT = 9998
CONTROL_HZ = 50
DEADMAN_TIMEOUT_MS = 250


class VelocityHelper:
    """Bridges UDP commands to SportClient."""

    def __init__(self, port: int = UDP_PORT):
        self.port = port
        self.sport_client = None
        self.sock = None

        self.vx = 0.0
        self.vy = 0.0
        self.vyaw = 0.0
        self.last_cmd_time = 0.0

        self.running = False
        self.lock = threading.Lock()

    def start(self):
        """Initialize and start the helper."""
        # Initialize SportClient
        print("[VELOCITY] Initializing SportClient...")
        ChannelFactoryInitialize(0, 'eth0')
        self.sport_client = SportClient()
        self.sport_client.SetTimeout(10.0)
        self.sport_client.Init()
        print("[VELOCITY] SportClient ready")

        # Create UDP socket
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))
        self.sock.settimeout(0.01)

        self.running = True

        # Start receive thread
        recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        recv_thread.start()

        print(f"[VELOCITY] Listening on UDP {self.port}")

        # Control loop
        try:
            self._control_loop()
        except KeyboardInterrupt:
            print("\n[VELOCITY] Shutting down...")
            self.stop()

    def stop(self):
        """Stop the helper."""
        self.running = False
        if self.sport_client:
            self.sport_client.StopMove()
        if self.sock:
            self.sock.close()
        print("[VELOCITY] Stopped")

    def _recv_loop(self):
        """Receive UDP packets."""
        while self.running:
            try:
                data, addr = self.sock.recvfrom(1024)
                self._handle_packet(data)
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[VELOCITY] Recv error: {e}")

    def _handle_packet(self, data: bytes):
        """Handle incoming packet."""
        try:
            msg = json.loads(data.decode('utf-8'))

            with self.lock:
                if "vx" in msg or "vy" in msg or "vyaw" in msg:
                    self.vx = float(msg.get("vx", 0.0))
                    self.vy = float(msg.get("vy", 0.0))
                    self.vyaw = float(msg.get("vyaw", 0.0))
                    self.last_cmd_time = time.time()

                elif msg.get("cmd") == "stop":
                    self.sport_client.StopMove()
                    self.vx = 0.0
                    self.vy = 0.0
                    self.vyaw = 0.0

        except json.JSONDecodeError:
            pass
        except Exception as e:
            print(f"[VELOCITY] Handle error: {e}")

    def _control_loop(self):
        """50Hz control loop."""
        period = 1.0 / CONTROL_HZ

        while self.running:
            loop_start = time.time()

            with self.lock:
                now = time.time()
                elapsed_ms = (now - self.last_cmd_time) * 1000

                # Deadman timeout
                if elapsed_ms < DEADMAN_TIMEOUT_MS:
                    self.sport_client.Move(self.vx, self.vy, self.vyaw)
                elif self.vx != 0 or self.vy != 0 or self.vyaw != 0:
                    self.sport_client.StopMove()
                    self.vx = 0.0
                    self.vy = 0.0
                    self.vyaw = 0.0

            # Maintain loop rate
            elapsed = time.time() - loop_start
            sleep_time = period - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)


def main():
    helper = VelocityHelper()
    helper.start()


if __name__ == "__main__":
    main()
