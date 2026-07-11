# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does

Python service that bridges MQTT (Home Assistant) to motorized window blinds controlled by an Arduino Mega via serial (pyfirmata2). Each blind has two relay-controlled pins (open/close) on the Arduino. The service runs in Docker on a home server.

## Running and deploying

**Run locally (requires Docker and a physical Arduino):**
```bash
docker build -t mqtt-blinds .
docker run --device=/dev/ttyACM0 mqtt-blinds
```

**Deploy to server** (pushes to GitHub, then pulls on the server mounted as `Z:\Mqtt\Blinds`):
```bat
deploy.bat
```

**Run directly:**
```bash
pip install -r requirements.txt
python3 main.py
```

## Architecture

### Entry point: `main.py`
- Initializes the Arduino (once, via `Blind.setupArduino()`), connects to the MQTT broker at `192.168.1.100:1883`, and subscribes to `cover/+/set`, `cover/+/set_position`, and `homeassistant/status`.
- Loads all blinds from `data/*.json` at startup; each JSON file's basename becomes the blind's name/identifier.
- On `homeassistant/status = online`, republishes all MQTT discovery configs and current states (so Home Assistant rediscovers devices after a restart).

### `blind.py` — `Blind` class
- `__board` and `__mutex` are **class-level** (shared across all instances) — only one Arduino is ever connected.
- The mutex serializes all `digital[pin].write()` calls since pyfirmata2 is not thread-safe.
- Each movement (`__move`) runs in a **thread named after the blind**. The `set()` method scans active threads by name to prevent issuing a second command while one is already running.
- Relay logic is **active-low**: writing `0` excites the relay (motor on), writing `1` deactivates it.
- Position is tracked purely by **timing**: `time` in each blind's JSON is the total travel duration in milliseconds for 0→100%. Steps are computed proportionally with `step_time = (time_ms - 200) / 100 / 1000` seconds per percent.
- `self.stop = True` is the interrupt flag; the movement loop checks it each step.
- After movement, final position is saved back to `data/<name>.json`.

### Per-blind state: `data/<name>.json`
```json
{"perc": "100", "pin_open": "49", "pin_close": "51", "time": "54000"}
```
- `perc`: current position (0=closed, 100=open), persisted as string.
- `pin_open` / `pin_close`: Arduino digital pin numbers for the two relays.
- `time`: full-travel time in milliseconds.

### MQTT discovery: `blind_config.json`
Template for Home Assistant MQTT cover discovery. The literal string `NAME` is replaced at runtime with each blind's name via `str.replace()`. Published to `homeassistant/cover/<name>/config`.

### MQTT topic map
| Direction | Topic | Payload |
|-----------|-------|---------|
| Subscribe | `cover/<name>/set` | `OPEN`, `CLOSE`, or `STOP` (mapped to 100, 0, -1) |
| Subscribe | `cover/<name>/set_position` | integer 0–100 |
| Subscribe | `homeassistant/status` | `online` triggers rediscovery |
| Publish | `cover/<name>/state` | `open`, `opening`, `closed`, `closing` |
| Publish | `cover/<name>/position` | integer 0–100 (published each step during movement) |
| Publish | `homeassistant/cover/<name>/config` | JSON discovery payload |

### Logging
Logs go to `file.log` (DEBUG+) and `file.err` (ERROR+) in the working directory. Console output is commented out in `main.py`.

## Key constraints
- The hardcoded MQTT broker IP (`192.168.1.100`) and data path (`/var/www/mqtt-blinds/`) are embedded in `main.py` and `blind.py` respectively — no config file or env vars for these.
- Adding a new blind requires only dropping a new `data/<name>.json` file; no code changes needed.
- Arduino pins 35–53 are all initialized to `True` (relay off) at startup regardless of how many blinds are configured.
