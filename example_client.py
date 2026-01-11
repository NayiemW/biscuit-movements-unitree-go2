#!/usr/bin/env python3
"""
Example client for Unitree Go2 velocity control.

Demonstrates how to send velocity commands to the robot.

Usage:
    python3 example_client.py --robot-ip 192.168.1.100
    python3 example_client.py --robot-ip 192.168.1.100 --demo
"""
import argparse
import socket
import json
import time


class Go2Client:
    """Simple client for Go2 velocity control."""

    def __init__(self, robot_ip: str, port: int = 9999):
        self.robot_addr = (robot_ip, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(1.0)

    def move(self, vx: float = 0.0, vy: float = 0.0, vyaw: float = 0.0):
        """Send velocity command."""
        cmd = {"vx": vx, "vy": vy, "vyaw": vyaw}
        self.sock.sendto(json.dumps(cmd).encode(), self.robot_addr)

    def stop(self):
        """Stop the robot."""
        cmd = {"cmd": "stop"}
        self.sock.sendto(json.dumps(cmd).encode(), self.robot_addr)

    def ping(self) -> bool:
        """Ping the robot, return True if responsive."""
        try:
            cmd = {"cmd": "ping"}
            self.sock.sendto(json.dumps(cmd).encode(), self.robot_addr)
            data, _ = self.sock.recvfrom(1024)
            response = json.loads(data.decode())
            return response.get("cmd") == "pong"
        except socket.timeout:
            return False

    def trick(self, api_id: int, params: str = ""):
        """Execute a trick/gesture."""
        cmd = {"sport_cmd": api_id, "params": params}
        self.sock.sendto(json.dumps(cmd).encode(), self.robot_addr)

    def move_for(self, vx: float, vy: float, vyaw: float, duration: float, hz: int = 50):
        """Move for a duration with continuous commands."""
        iterations = int(duration * hz)
        period = 1.0 / hz

        for _ in range(iterations):
            self.move(vx, vy, vyaw)
            time.sleep(period)

        self.stop()


def demo(client: Go2Client):
    """Run a demo sequence."""
    print("Running demo sequence...")

    # Check connection
    print("Pinging robot...")
    if not client.ping():
        print("Robot not responding!")
        return

    print("Robot connected!")

    # Move forward
    print("Moving forward for 2 seconds...")
    client.move_for(vx=0.3, vy=0, vyaw=0, duration=2.0)
    time.sleep(0.5)

    # Move backward
    print("Moving backward for 2 seconds...")
    client.move_for(vx=-0.3, vy=0, vyaw=0, duration=2.0)
    time.sleep(0.5)

    # Rotate
    print("Rotating for 2 seconds...")
    client.move_for(vx=0, vy=0, vyaw=0.5, duration=2.0)
    time.sleep(0.5)

    # Strafe
    print("Strafing left for 1 second...")
    client.move_for(vx=0, vy=0.3, vyaw=0, duration=1.0)

    print("Demo complete!")


def interactive(client: Go2Client):
    """Interactive control mode."""
    print("\nInteractive mode:")
    print("  w/s - forward/backward")
    print("  a/d - strafe left/right")
    print("  q/e - rotate left/right")
    print("  space - stop")
    print("  p - ping")
    print("  x - exit")
    print()

    try:
        import termios
        import tty

        old_settings = termios.tcgetattr(0)
        tty.setraw(0)

        running = True
        while running:
            char = sys.stdin.read(1)

            if char == 'w':
                client.move(vx=0.3, vy=0, vyaw=0)
            elif char == 's':
                client.move(vx=-0.3, vy=0, vyaw=0)
            elif char == 'a':
                client.move(vx=0, vy=0.3, vyaw=0)
            elif char == 'd':
                client.move(vx=0, vy=-0.3, vyaw=0)
            elif char == 'q':
                client.move(vx=0, vy=0, vyaw=0.5)
            elif char == 'e':
                client.move(vx=0, vy=0, vyaw=-0.5)
            elif char == ' ':
                client.stop()
            elif char == 'p':
                print("Ping: ", "OK" if client.ping() else "FAIL")
            elif char == 'x' or char == '\x03':  # x or Ctrl+C
                running = False

        termios.tcsetattr(0, termios.TCSADRAIN, old_settings)

    except ImportError:
        print("Interactive mode requires Unix terminal.")
        print("Use --demo flag instead.")


def main():
    parser = argparse.ArgumentParser(description="Go2 velocity control client")
    parser.add_argument("--robot-ip", required=True, help="Robot IP address")
    parser.add_argument("--port", type=int, default=9999, help="Robot port (default: 9999)")
    parser.add_argument("--demo", action="store_true", help="Run demo sequence")
    parser.add_argument("--interactive", action="store_true", help="Interactive keyboard control")
    parser.add_argument("--ping", action="store_true", help="Just ping the robot")

    args = parser.parse_args()

    client = Go2Client(args.robot_ip, args.port)

    if args.ping:
        result = client.ping()
        print(f"Ping: {'OK' if result else 'FAIL'}")

    elif args.demo:
        demo(client)

    elif args.interactive:
        import sys
        interactive(client)

    else:
        # Default: simple test
        print(f"Testing connection to {args.robot_ip}:{args.port}")
        if client.ping():
            print("Connection OK!")
            print("\nMoving forward briefly...")
            client.move_for(vx=0.2, vy=0, vyaw=0, duration=1.0)
            print("Done!")
        else:
            print("Robot not responding. Check IP and ensure services are running.")


if __name__ == "__main__":
    main()
