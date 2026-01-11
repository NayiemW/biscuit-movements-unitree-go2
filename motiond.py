#!/usr/bin/env python3
"""
Motion Daemon - UDP receiver for Unitree Go2

Receives velocity commands on UDP port 9999, forwards to velocity_helper.
Also handles sport commands (tricks/gestures) via pub_control.

Protocol:
    Velocity:  {"vx": 0.3, "vy": 0.0, "vyaw": 0.2}
    Stop:      {"cmd": "stop"}
    Ping:      {"cmd": "ping"}  -> responds {"cmd": "pong", "ts": ...}
    Trick:     {"sport_cmd": 1016}  -> executes gesture

Usage:
    python3 motiond.py

As systemd service:
    systemctl start motiond
"""
import sys
import json
import time
import socket
import threading
from dataclasses import dataclass
from typing import Optional, Tuple

# Add Unitree SDK path
sys.path.insert(0, "/unitree/module/pet_go")

SDK_AVAILABLE = False
try:
    from util import pub_control
    SDK_AVAILABLE = True
except ImportError:
    print("[MOTIOND] SDK not available - tricks disabled")

# Configuration
UDP_PORT = 9999
HELPER_PORT = 9998
CONTROL_HZ = 50
DEADMAN_TIMEOUT_MS = 250
CONTROL_PERIOD = 1.0 / CONTROL_HZ


@dataclass
class MotionState:
    """Current motion state."""
    vx: float = 0.0
    vy: float = 0.0
    vyaw: float = 0.0
    last_cmd_time: float = 0.0
    mode: str = "idle"
    packets_received: int = 0
    packets_sent: int = 0


class MotionDaemon:
    """UDP motion daemon for Unitree Go2."""

    def __init__(self, port: int = UDP_PORT):
        self.port = port
        self.state = MotionState()
        self.lock = threading.Lock()
        self.running = False

        self.socket: Optional[socket.socket] = None
        self.helper_socket: Optional[socket.socket] = None
        self.helper_addr = ("127.0.0.1", HELPER_PORT)

    def start(self):
        """Start the daemon."""
        self.running = True

        # Socket for receiving commands
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(("0.0.0.0", self.port))
        self.socket.settimeout(0.01)

        # Socket for forwarding to velocity_helper
        self.helper_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        print(f"[MOTIOND] Listening on UDP {self.port}")
        print(f"[MOTIOND] Forwarding velocity to helper on {HELPER_PORT}")
        print(f"[MOTIOND] Control: {CONTROL_HZ}Hz, Deadman: {DEADMAN_TIMEOUT_MS}ms")

        # Start threads
        recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        ctrl_thread = threading.Thread(target=self._control_loop, daemon=True)
        recv_thread.start()
        ctrl_thread.start()

        print("[MOTIOND] Started")

        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n[MOTIOND] Shutting down...")
            self.stop()

    def stop(self):
        """Stop the daemon."""
        self.running = False
        self._send_stop()
        if self.socket:
            self.socket.close()
        if self.helper_socket:
            self.helper_socket.close()
        print("[MOTIOND] Stopped")

    def _recv_loop(self):
        """Receive UDP packets."""
        while self.running:
            try:
                data, addr = self.socket.recvfrom(1024)
                self._handle_packet(data, addr)
            except socket.timeout:
                continue
            except Exception as e:
                print(f"[MOTIOND] Recv error: {e}")

    def _handle_packet(self, data: bytes, addr: Tuple[str, int]):
        """Handle incoming packet."""
        try:
            msg = json.loads(data.decode('utf-8'))

            with self.lock:
                self.state.packets_received += 1
                now = time.time()

                # Ping/pong
                if msg.get("cmd") == "ping":
                    self._send_pong(addr)
                    return

                # Stop
                if msg.get("cmd") == "stop":
                    self._send_stop()
                    self.state.vx = 0.0
                    self.state.vy = 0.0
                    self.state.vyaw = 0.0
                    self.state.mode = "stopped"
                    self.state.last_cmd_time = now
                    return

                # Velocity command
                if "vx" in msg or "vy" in msg or "vyaw" in msg:
                    self.state.vx = float(msg.get("vx", 0.0))
                    self.state.vy = float(msg.get("vy", 0.0))
                    self.state.vyaw = float(msg.get("vyaw", msg.get("yaw", 0.0)))
                    self.state.last_cmd_time = now
                    self.state.mode = "moving"
                    return

                # Sport command (tricks)
                if "sport_cmd" in msg:
                    api_id = int(msg["sport_cmd"])
                    params = msg.get("params", "")
                    self._send_sport_cmd(api_id, params)
                    return

        except json.JSONDecodeError:
            pass
        except Exception as e:
            print(f"[MOTIOND] Handle error: {e}")

    def _send_pong(self, addr: Tuple[str, int]):
        """Send pong response."""
        try:
            response = json.dumps({
                "cmd": "pong",
                "ts": int(time.time() * 1000),
                "mode": self.state.mode,
            }).encode('utf-8')
            self.socket.sendto(response, addr)
        except Exception as e:
            print(f"[MOTIOND] Pong error: {e}")

    def _control_loop(self):
        """50Hz control loop."""
        last_log_time = 0

        while self.running:
            loop_start = time.time()

            with self.lock:
                now = time.time()
                elapsed_ms = (now - self.state.last_cmd_time) * 1000

                # Deadman check
                if self.state.mode == "moving" and elapsed_ms > DEADMAN_TIMEOUT_MS:
                    self._send_stop()
                    self.state.vx = 0.0
                    self.state.vy = 0.0
                    self.state.vyaw = 0.0
                    self.state.mode = "idle"

                # Send velocity
                elif self.state.mode == "moving":
                    self._send_velocity(self.state.vx, self.state.vy, self.state.vyaw)
                    self.state.packets_sent += 1

                # Status log
                if now - last_log_time > 10:
                    print(f"[STATUS] mode={self.state.mode} rx={self.state.packets_received} tx={self.state.packets_sent}")
                    last_log_time = now

            # Maintain loop rate
            elapsed = time.time() - loop_start
            sleep_time = CONTROL_PERIOD - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _send_velocity(self, vx: float, vy: float, vyaw: float):
        """Forward velocity to helper."""
        if not self.helper_socket:
            return

        try:
            packet = json.dumps({"vx": vx, "vy": vy, "vyaw": vyaw}).encode('utf-8')
            self.helper_socket.sendto(packet, self.helper_addr)
        except Exception as e:
            print(f"[MOTIOND] Velocity error: {e}")

    def _send_stop(self):
        """Send stop to helper."""
        if not self.helper_socket:
            return

        try:
            packet = json.dumps({"cmd": "stop"}).encode('utf-8')
            self.helper_socket.sendto(packet, self.helper_addr)
        except Exception as e:
            print(f"[MOTIOND] Stop error: {e}")

    def _send_sport_cmd(self, api_id: int, params: str = ""):
        """Send sport command (trick)."""
        if not SDK_AVAILABLE:
            print(f"[MOTIOND] SDK not available for sport_cmd {api_id}")
            return

        try:
            pub_control(api_id, params if params else "")
            print(f"[MOTIOND] Sport cmd {api_id}")
        except Exception as e:
            print(f"[MOTIOND] Sport cmd error: {e}")


def main():
    daemon = MotionDaemon()
    daemon.start()


if __name__ == "__main__":
    main()
