import asyncio, json, time, threading
from collections import deque
from contextlib import asynccontextmanager
from typing import Any
import can
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Closed lab contract: only these synthetic standard CAN identifiers are handled.
LAB_IDS = {0x180, 0x200, 0x201, 0x202, 0x203}
ATTACK_IDS = {0x200, 0x201, 0x202, 0x203}
MAX_REPLAY_BATCH = 20

state = {
    "ignition": True, "engine": True, "gear": "P", "speed": 0.0, "rpm": 850,
    "throttle": 0, "brake": 0, "steer": 0, "headlights": False, "highbeam": False,
    "left": False, "right": False, "hazard": False, "horn": False,
    "locked": True, "doors": [False, False, False, False], "windows": [0, 0, 0, 0],
    "climate": True, "temperature": 22, "profile": "vulnerable",
    "bus": "vcan0", "bus_status": "offline", "accepted": 0, "rejected": 0,
    "tx_count": 0, "rx_count": 0, "last_event": "Waiting for vcan0"
}
frames = deque(maxlen=500)
events = deque(maxlen=200)
clients = set()
tx_bus = None
rx_bus = None
counter = 0
running = True
last_counter = {}
last_fingerprint = {}

def stamp():
    return time.time()

def emit_event(kind, message, detail=None):
    item = {"ts": stamp(), "kind": kind, "message": message, "detail": detail or ""}
    events.appendleft(item)
    state["last_event"] = message

def encode_frame(can_id: int, data: bytes, source="simulator"):
    global tx_bus
    if tx_bus is None:
        return False
    if can_id not in LAB_IDS or len(data) > 8:
        return False
    msg = can.Message(arbitration_id=can_id, data=data, is_extended_id=False)
    tx_bus.send(msg, timeout=0.05)
    state["tx_count"] += 1
    return True

def next_counter():
    global counter
    counter = (counter + 1) & 0xff
    return counter

def pack_control(can_id, payload):
    # Last byte is a rolling lab sequence counter. This is intentionally
    # synthetic and is not an OEM message format or cryptographic authenticator.
    data = list(payload[:7])
    while len(data) < 7:
        data.append(0)
    data.append(next_counter())
    encode_frame(can_id, bytes(data))

def decode_ecu(msg):
    can_id, data = msg.arbitration_id, bytes(msg.data)
    if can_id == 0x180:
        return  # telemetry is observed by the monitor, not consumed as an actuator command
    if can_id not in ATTACK_IDS or len(data) != 8:
        state["rejected"] += 1
        emit_event("reject", f"Rejected unsupported frame 0x{can_id:03X}")
        return
    fingerprint = (can_id, data)
    seq = data[7]
    if state["profile"] == "protected":
        previous = last_counter.get(can_id)
        if previous is not None and not (0 < ((seq - previous) & 0xff) < 128):
            state["rejected"] += 1
            emit_event("blocked", f"Protected ECU rejected stale/replayed 0x{can_id:03X}", data.hex(" ").upper())
            return
        last_counter[can_id] = seq
    state["accepted"] += 1
    if can_id == 0x200:
        state["throttle"] = min(100, data[0])
        state["brake"] = min(100, data[1])
        state["steer"] = max(-100, min(100, int.from_bytes(data[2:3], "big", signed=True)))
        state["gear"] = {0:"P",1:"R",2:"N",3:"D"}.get(data[3], state["gear"])
    elif can_id == 0x201:
        flags, signal = data[0], data[1]
        state["headlights"] = bool(flags & 1)
        state["highbeam"] = bool(flags & 2)
        state["hazard"] = bool(flags & 4)
        state["left"] = bool(signal & 1)
        state["right"] = bool(signal & 2)
        state["horn"] = bool(signal & 4)
    elif can_id == 0x202:
        state["locked"] = bool(data[0] & 1)
        mask = data[1]
        state["doors"] = [bool(mask & (1 << i)) for i in range(4)]
        state["windows"] = [min(100, data[2+i]) for i in range(4)]
    elif can_id == 0x203:
        state["climate"] = bool(data[0] & 1)
        state["temperature"] = max(16, min(30, data[1]))
    emit_event("accepted", f"ECU accepted frame 0x{can_id:03X}", data.hex(" ").upper())

async def receiver_loop():
    global rx_bus
    while running:
        if rx_bus is None:
            await asyncio.sleep(0.5)
            continue
        try:
            msg = await asyncio.to_thread(rx_bus.recv, 0.2)
            if msg is None:
                continue
            state["rx_count"] += 1
            item = {"ts": stamp(), "id": f"0x{msg.arbitration_id:03X}", "dlc": msg.dlc,
                    "data": bytes(msg.data).hex(" ").upper(), "source": "vcan0", "direction": "RX"}
            frames.appendleft(item)
            decode_ecu(msg)
        except Exception as exc:
            emit_event("error", f"CAN receive error: {exc}")
            await asyncio.sleep(0.5)

async def physics_loop():
    last = time.monotonic()
    telemetry_tick = 0
    while running:
        now = time.monotonic()
        dt = min(0.1, now-last)
        last = now
        if state["engine"] and state["gear"] == "D":
            accel = (state["throttle"] / 100) * 5.2 - (state["brake"] / 100) * 11.0 - 0.018 * state["speed"]
            state["speed"] = max(0.0, min(180.0, state["speed"] + accel * dt * 3.6))
        elif state["engine"] and state["gear"] == "R":
            accel = (state["throttle"] / 100) * 2.0 - (state["brake"] / 100) * 11.0 - 0.03 * state["speed"]
            state["speed"] = max(0.0, min(25.0, state["speed"] + accel * dt * 3.6))
        else:
            state["speed"] = max(0.0, state["speed"] - (state["brake"]/100*11 + 0.7) * dt * 3.6)
        target_rpm = 850 + state["throttle"] * 48 + state["speed"] * 18
        state["rpm"] += (target_rpm - state["rpm"]) * min(1, dt * 3)
        telemetry_tick += 1
        if telemetry_tick >= 5:
            telemetry_tick = 0
            speed = int(state["speed"] * 10)
            data = bytes([speed & 255, (speed >> 8) & 255, int(state["throttle"]), int(state["brake"]),
                          int(state["rpm"]/100) & 255, {"P":0,"R":1,"N":2,"D":3}[state["gear"]], 0, 0])
            encode_frame(0x180, data)
            frames.appendleft({"ts":stamp(),"id":"0x180","dlc":8,"data":data.hex(" ").upper(),"source":"vehicle","direction":"TX"})
        await asyncio.sleep(0.05)

@asynccontextmanager
async def lifespan(app):
    global tx_bus, rx_bus
    try:
        tx_bus = can.Bus(interface="socketcan", channel="vcan0")
        rx_bus = can.Bus(interface="socketcan", channel="vcan0")
        state["bus_status"] = "connected"
        emit_event("system", "Connected to isolated vcan0")
    except Exception as exc:
        state["bus_status"] = "offline"
        emit_event("warning", f"vcan0 unavailable: {exc}")
    tasks = [asyncio.create_task(receiver_loop()), asyncio.create_task(physics_loop())]
    yield
    global running
    running = False
    for task in tasks: task.cancel()
    if tx_bus: tx_bus.shutdown()
    if rx_bus: rx_bus.shutdown()

app = FastAPI(title="ARC Digital Twin CAN Lab", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def home():
    return FileResponse("static/index.html")

@app.get("/api/state")
async def get_state():
    return {"state":state, "frames":list(frames)[:80], "events":list(events)[:40]}

class Command(BaseModel):
    action: str
    value: Any = None

@app.post("/api/command")
async def command(cmd: Command):
    action, value = cmd.action, cmd.value
    if action == "drive":
        if not state["engine"]: raise HTTPException(409, "Start the engine first")
        state["throttle"] = max(0,min(100,int(value.get("throttle",0))))
        state["brake"] = max(0,min(100,int(value.get("brake",0))))
        state["steer"] = max(-100,min(100,int(value.get("steer",0))))
        pack_control(0x200,[state["throttle"],state["brake"],state["steer"] & 255,{"P":0,"R":1,"N":2,"D":3}[state["gear"]]])
    elif action == "gear":
        if value not in ("P","R","N","D"): raise HTTPException(400,"Invalid gear")
        state["gear"] = value
        pack_control(0x200,[state["throttle"],state["brake"],state["steer"] & 255,{"P":0,"R":1,"N":2,"D":3}[value]])
    elif action == "engine":
        state["engine"] = bool(value)
        if not value: state["throttle"] = 0
        emit_event("vehicle","Engine " + ("started" if value else "stopped"))
    elif action == "body":
        key = value["key"]; val = value["value"]
        if key in ("headlights","highbeam","left","right","hazard","horn"):
            state[key] = bool(val)
        flags = int(state["headlights"]) | (int(state["highbeam"])<<1) | (int(state["hazard"])<<2)
        signals = int(state["left"]) | (int(state["right"])<<1) | (int(state["horn"])<<2)
        pack_control(0x201,[flags,signals])
    elif action == "lock":
        state["locked"] = bool(value)
        pack_control(0x202,[int(state["locked"]),sum((1<<i) for i,d in enumerate(state["doors"]) if d),*state["windows"]])
    elif action == "door":
        i=int(value["index"]); state["doors"][i]=bool(value["open"])
        pack_control(0x202,[int(state["locked"]),sum((1<<j) for j,d in enumerate(state["doors"]) if d),*state["windows"]])
    elif action == "window":
        i=int(value["index"]); state["windows"][i]=max(0,min(100,int(value["position"])))
        pack_control(0x202,[int(state["locked"]),sum((1<<j) for j,d in enumerate(state["doors"]) if d),*state["windows"]])
    elif action == "climate":
        state["climate"]=bool(value["on"]); state["temperature"]=max(16,min(30,int(value["temperature"])))
        pack_control(0x203,[int(state["climate"]),state["temperature"]])
    elif action == "profile":
        if value not in ("vulnerable","protected"): raise HTTPException(400,"Invalid ECU profile")
        state["profile"]=value; last_counter.clear()
        emit_event("system",f"ECU profile changed to {value.upper()}")
    elif action == "reset":
        state.update({"gear":"P","speed":0.0,"throttle":0,"brake":0,"steer":0,"headlights":False,
          "highbeam":False,"left":False,"right":False,"hazard":False,"horn":False,"locked":True,
          "doors":[False]*4,"windows":[0]*4,"climate":True,"temperature":22})
        emit_event("system","Vehicle state reset")
    else:
        raise HTTPException(400,"Unknown action")
    return {"ok":True,"state":state}

class FrameInput(BaseModel):
    can_id: int = Field(ge=0,le=0x7ff)
    data: str

@app.post("/api/inject")
async def inject(frame: FrameInput):
    if frame.can_id not in ATTACK_IDS:
        raise HTTPException(403,"CAN ID is outside the synthetic lab allowlist")
    try: payload=bytes.fromhex(frame.data.replace(" ",""))
    except ValueError: raise HTTPException(400,"Payload must be hexadecimal")
    if len(payload)!=8: raise HTTPException(400,"This lab profile requires exactly 8 data bytes")
    if not encode_frame(frame.can_id,payload):
        raise HTTPException(503,"vcan0 is not connected")
    item={"ts":stamp(),"id":f"0x{frame.can_id:03X}","dlc":8,"data":payload.hex(" ").upper(),"source":"attack console","direction":"INJECT"}
    frames.appendleft(item)
    emit_event("attack",f"Injected lab frame 0x{frame.can_id:03X}",item["data"])
    return {"ok":True,"frame":item}

class ReplayInput(BaseModel):
    can_id: int = Field(ge=0,le=0x7ff)
    data: str
    repeat: int = Field(default=1,ge=1,le=20)

@app.post("/api/replay")
async def replay(req: ReplayInput):
    can_id=req.can_id
    if can_id not in ATTACK_IDS: raise HTTPException(403,"Only synthetic actuator frames can be replayed")
    try: payload=bytes.fromhex(req.data.replace(" ",""))
    except ValueError: raise HTTPException(400,"Invalid captured payload")
    if len(payload)!=8: raise HTTPException(400,"Captured lab frame must contain 8 bytes")
    if not any(int(f["id"],16)==can_id and f["data"]==payload.hex(" ").upper() for f in frames):
        raise HTTPException(404,"Frame is no longer present in the capture buffer")
    for n in range(req.repeat):
        if not encode_frame(can_id,payload): raise HTTPException(503,"vcan0 is not connected")
        item={"ts":stamp(),"id":f"0x{can_id:03X}","dlc":len(payload),"data":payload.hex(" ").upper(),"source":"replay console","direction":"REPLAY"}
        frames.appendleft(item)
        await asyncio.sleep(0.08)
    emit_event("attack",f"Replayed 0x{can_id:03X} × {req.repeat}",payload.hex(" ").upper())
    return {"ok":True,"replayed":req.repeat,"id":f"0x{can_id:03X}"}

@app.get("/api/frames")
async def get_frames():
    return list(frames)[:100]

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.send_json({"state":state,"frames":list(frames)[:60],"events":list(events)[:30]})
            await asyncio.sleep(0.2)
    except (WebSocketDisconnect, RuntimeError):
        clients.discard(ws)
