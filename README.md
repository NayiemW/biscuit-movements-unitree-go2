# Unitree Go2 Velocity Control

My implementation for programmatic velocity control on the Unitree Go2 robot. This uses `SportClient` from `unitree_sdk2py` which reliably moves the robot.

## Quick Start

The key to velocity control is using `SportClient` with the correct initialization:

```python
from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from unitree_sdk2py.go2.sport.sport_client import SportClient

# Must specify eth0 interface
ChannelFactoryInitialize(0, 'eth0')

client = SportClient()
client.SetTimeout(10.0)
client.Init()

# Move the robot
client.Move(0.3, 0.0, 0.0)  # vx, vy, vyaw
```

**Requirements:**
- Run from `/unitree/module/pet_go` directory
- Specify `eth0` network interface
- Run as a separate systemd service

## Architecture

I use a two-service setup:

```
Your App (UDP) ──▶ motiond.py (port 9999) ──▶ velocity_helper.py (port 9998) ──▶ SportClient ──▶ Robot
```

| Service | Port | Purpose |
|---------|------|---------|
| `motiond.py` | 9999 | Receives commands, handles protocol |
| `velocity_helper.py` | 9998 | Owns SportClient, sends velocity to robot |

Why two services? Running SportClient in a dedicated process avoids DDS domain conflicts with other Unitree services.

## Files

```
├── velocity_helper.py          # SportClient bridge
├── motiond.py                  # UDP command receiver
├── example_client.py           # Example usage
└── systemd/
    ├── velocity-helper.service
    └── motiond.service
```

## Installation

### 1. Copy to robot

```bash
scp velocity_helper.py motiond.py root@<robot_ip>:/opt/velocity-control/
scp systemd/*.service root@<robot_ip>:/etc/systemd/system/
```

### 2. Enable services

```bash
ssh root@<robot_ip>
systemctl daemon-reload
systemctl enable velocity-helper motiond
systemctl start velocity-helper motiond
```

### 3. Test

```bash
python3 example_client.py --robot-ip <robot_ip>
```

## Usage

### Send Velocity

```python
import socket
import json

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
robot = ("<robot_ip>", 9999)

# Move forward
sock.sendto(json.dumps({"vx": 0.3, "vy": 0.0, "vyaw": 0.0}).encode(), robot)

# Stop
sock.sendto(json.dumps({"cmd": "stop"}).encode(), robot)
```

### Command Format

| Command | Format |
|---------|--------|
| Velocity | `{"vx": 0.3, "vy": 0.0, "vyaw": 0.2}` |
| Stop | `{"cmd": "stop"}` |
| Ping | `{"cmd": "ping"}` |

### Control Loop

Send at ~50Hz for smooth control. The robot stops automatically if no command is received for 250ms (deadman timeout).

```python
import time

for i in range(100):  # 2 seconds
    sock.sendto(json.dumps({"vx": 0.3, "vy": 0, "vyaw": 0}).encode(), robot)
    time.sleep(0.02)

sock.sendto(json.dumps({"cmd": "stop"}).encode(), robot)
```

## My Setup

I run this as part of my home automation setup:

- **Server**: Home Assistant server handles the control logic and sends commands
- **Dev Machine**: Mac for development and deployment
- **Robot**: Unitree Go2 Pro on local network

The reason I built this: I wanted to sit at my desk, use an Xbox controller, and drive the robot around my property while watching the camera feed. I have WiFi hotspots covering my outdoor areas, so the robot stays connected to my server wherever it goes.

This setup lets me:
- Control the robot remotely without going outside
- Stream the camera feed to my desk
- Use a game controller over WiFi through the server
- Keep the robot connected across my property via multiple access points

The server is always-on with decent processing power, so routing commands through it made sense. But you can run everything directly on the robot or from any networked device.

Adapt this to your own setup - whether that's a Raspberry Pi, ROS integration, web control, or whatever works for you.

## Troubleshooting

**Robot doesn't move:**
- Check services: `systemctl status velocity-helper motiond`
- Check logs: `journalctl -u velocity-helper -f`
- Make sure robot is standing (not sitting)

**DDS errors:**
- Ensure velocity_helper runs from `/unitree/module/pet_go`
- Only one instance should be running
- Restart the service

**Test directly:**
```bash
# On robot
echo '{"vx": 0.3, "vy": 0, "vyaw": 0}' | nc -u 127.0.0.1 9998
```

## Technical Notes

- Go2 uses CycloneDDS internally on domain 0
- SportClient needs `eth0` interface (internal ethernet 192.168.123.x)
- Running as a dedicated service avoids domain conflicts

## License

MIT - Use freely.
