# 🚗 ARC Digital Twin
### 2D Automotive CAN Security Simulator & Virtual ECU Laboratory

<p align="center">
  <strong>Explore. Simulate. Inspect. Secure.</strong>
</p>

<p align="center">
  A from-scratch automotive cybersecurity training environment featuring a 2D sedan digital twin, synthetic ECUs, Linux SocketCAN, live CAN monitoring, and controlled replay and injection demonstrations.
</p>


---

## 📌 Overview

**ARC Digital Twin** is a local automotive security simulation platform developed to make vehicle-network concepts easier to understand, experiment with, and demonstrate.

The project combines a visual 2D vehicle interface with a software-defined CAN network and synthetic Electronic Control Units (ECUs).

Users can interact with vehicle controls, observe corresponding CAN traffic, inspect captured frames, and perform bounded replay and injection experiments against simulated ECU behaviour.

The objective is to provide a practical environment for learning automotive communication, ECU interactions, CAN security weaknesses, and basic defensive mechanisms — without requiring a physical vehicle or CAN hardware.

> Built as an educational initiative under **ARC — AutoSec Research Collective**.

---

## ✨ Key Features

### 🚘 2D Vehicle Digital Twin
- Sedan-inspired side-profile vehicle interface.
- Interactive door hotspots.
- Lighting and brake feedback.
- Vehicle control dashboard with live telemetry.
- Basic longitudinal vehicle dynamics.

### 🎮 Vehicle Control System
Interact with the virtual vehicle through the dashboard:

| System | Available controls |
|---|---|
| Powertrain | Engine, accelerator, brake, gear |
| Steering | Steering input |
| Lighting | Headlights, high beam |
| Indicators | Left, right, hazard |
| Body | Doors, central locking |
| Windows | Four individual power-window positions |
| Other | Horn and climate control |

### 🔌 Virtual ECU Environment
- Synthetic ECU receiver.
- Defined CAN message identifiers.
- ECU command interpretation.
- Rolling sequence-counter teaching mechanism.
- Vulnerable and protected ECU profiles.

### 📡 CAN Network Monitoring
- Linux SocketCAN integration.
- Software CAN interface: `vcan0`.
- Live frame capture and monitoring.
- CAN identifier and payload inspection.
- Independent monitoring through `candump`.

### 🧪 CAN Security Demonstrations
- Captured-frame selection.
- Bounded CAN replay demonstrations.
- Controlled frame injection.
- Vulnerable versus protected ECU comparison.
- Event logging for observed ECU behaviour.

---

## 🏗️ System Architecture

The simulator is organised around four main components:

```text
                 ARC DIGITAL TWIN
                        |
             +----------+----------+
             |                     |
       Web Dashboard          Vehicle State
             |                     |
             +----------+----------+
                        |
                 CAN Controller
                        |
                  SocketCAN
                     vcan0
                        |
             +----------+----------+
             |          |          |
          Powertrain  Body ECU   Climate ECU
             |          |          |
             +----------+----------+
                        |
                  ECU Responses
                        |
               Vehicle State Update
                        |
                 Dashboard UI
```

**High-level workflow:**

1. A user interacts with a vehicle control.
2. The application generates a synthetic CAN control frame.
3. The frame is transmitted through SocketCAN `vcan0`.
4. The virtual ECU receiver processes the message.
5. ECU logic evaluates the command and its sequence counter.
6. The simulated vehicle state is updated.
7. The dashboard displays the resulting state and CAN activity.

---

## 🧰 Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Web framework | FastAPI |
| CAN communication | python-can |
| CAN interface | Linux SocketCAN |
| Virtual network | `vcan0` |
| Frontend | HTML, CSS, JavaScript |
| CAN observation | can-utils (`candump`) |

---

## ⚙️ Installation & Setup

### 1. Prerequisites

Recommended environment:

- Ubuntu, Kali Linux, or Debian.
- Python 3.10 or later.
- `pip` and Python virtual-environment support.
- `sudo` access to configure the virtual CAN interface.
- `can-utils` (optional, for independent CAN monitoring).

### 2. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/arc-digital-twin.git

cd arc-digital-twin
```

### 3. Configure execution permissions

```bash
chmod +x run.sh setup_vcan.sh
```

### 4. Start the simulator

```bash
./run.sh
```

The startup script installs the Python requirements, configures the virtual CAN interface, and launches the application.

### 5. Open the dashboard

Navigate to:

```text
http://127.0.0.1:8000
```

You should now be able to access the ARC Digital Twin dashboard.

---

## 📡 Independent CAN Monitoring

To observe CAN frames independently of the web interface, install `can-utils` if it is not already available.

**Ubuntu / Debian / Kali:**

```bash
sudo apt update
sudo apt install can-utils
```

Start a separate terminal and run:

```bash
candump -tz vcan0
```

This displays timestamped CAN traffic on the virtual interface.

To inspect the interface:

```bash
ip -details link show vcan0
```

---

## 📨 Synthetic CAN Message Architecture

The simulator uses standard 11-bit CAN identifiers with 8-byte payloads.

| CAN ID | Function | Description |
|---|---|---|
| `0x180` | Vehicle telemetry | Periodic monitoring data |
| `0x200` | Powertrain | Engine and vehicle control |
| `0x201` | Lighting | Headlights, indicators and horn |
| `0x202` | Body control | Central locking, doors and windows |
| `0x203` | Climate control | Climate-related commands |

### Message handling

The control identifiers (`0x200`–`0x203`) are used for synthetic actuator commands.

The telemetry identifier (`0x180`) is intended for monitoring.

The final byte of control frames contains a rolling lab sequence counter.

### Vulnerable and protected profiles

The simulator provides two teaching profiles:

**Vulnerable profile**
- Demonstrates command handling without the protected profile's freshness enforcement.
- Useful for observing the effect of repeated or replayed commands.

**Protected profile**
- Uses a simplified rolling sequence-counter check.
- Rejects stale or repeated counter values.
- Demonstrates how freshness validation can help mitigate basic replay scenarios.

> ⚠️ The sequence-counter mechanism is intentionally simplified. It is not cryptographic authentication, an OEM protocol, or a production-grade security control.

---

## 🧪 Security Lab

ARC Digital Twin provides a controlled environment for exploring CAN security concepts.

| Experiment | Learning objective |
|---|---|
| CAN traffic observation | Understand CAN frame structure and identifiers |
| Control-message inspection | Observe how vehicle controls map to CAN traffic |
| Replay demonstration | Understand the risks of accepting repeated commands |
| Controlled injection | Study how synthetic ECUs process injected frames |
| ECU profile comparison | Observe differences in vulnerable and protected handling |
| Event-log analysis | Correlate experiments with simulated vehicle behaviour |

All demonstrations are restricted to the application's synthetic CAN environment.

---

## 🛡️ Safety & Security Boundaries

This project is designed exclusively for an isolated software simulation environment.

The following restrictions apply:

- The application uses only the SocketCAN interface named `vcan0`.
- The web injection endpoint permits only synthetic actuator IDs `0x200`–`0x203`.
- Replay is limited to captured actuator frames.
- Replay repetition is capped at 20.
- Arbitrary CAN interface selection is not exposed.
- The project is not intended to communicate with physical vehicle networks.

**Never connect this application to a physical vehicle, OBD-II adapter, or physical CAN interface.**

### Important limitations

`vcan0` is a software CAN interface. It does not reproduce:

- Physical electrical signalling.
- Real-world CAN arbitration timing.
- Electrical faults or bus-off behaviour.
- Hardware-level timing constraints.
- Actual automotive ECU implementations.
- Real vehicle dynamics.

The vehicle model, signal definitions, and ECU logic are synthetic and intended for education and experimentation.

---

## 📂 Project Structure

```text
arc-digital-twin/
│
├── app.py
├── requirements.txt
├── run.sh
├── setup_vcan.sh
│
├── static/
│   ├── index.html
│   ├── style.css
│   └── app.js
│
├── .gitignore
└── README.md
```

| File | Purpose |
|---|---|
| `app.py` | Backend application, CAN communication and virtual ECU logic |
| `requirements.txt` | Python dependencies |
| `run.sh` | Application startup script |
| `setup_vcan.sh` | Virtual CAN interface setup |
| `index.html` | Dashboard structure |
| `style.css` | Dashboard and vehicle styling |
| `app.js` | Frontend interactions and telemetry |

---

## 🔍 Troubleshooting

**Issue: `vcan0` is not available**

Check whether the virtual CAN module is available:

```bash
sudo modprobe vcan
```

Then configure the interface:

```bash
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
```

If the interface already exists, do not add it again.

**Issue: Permission denied while starting the interface**

The virtual CAN setup requires appropriate privileges. Run the startup script normally and allow its setup step to request `sudo` privileges when needed.

**Issue: No CAN frames visible**

Check the interface state:

```bash
ip link show vcan0
```

Then monitor traffic:

```bash
candump -tz vcan0
```

Ensure the simulator is running and generating control or telemetry traffic.

---

## 🚀 Future Development

ARC Digital Twin is an evolving project. Potential development directions include:

- More realistic sedan geometry and vehicle animations.
- Improved vehicle physics and instrumentation.
- More detailed virtual ECU architecture.
- Expanded CAN signal definitions and decoding.
- DBC-based message interpretation.
- UDS diagnostic-session simulation.
- ECU access-control demonstrations.
- Enhanced replay-protection experiments.
- Automated scenario-based testing.
- Exportable CAN capture and experiment reports.
- More comprehensive automated tests.

Contributions and technical feedback are welcome.

---

## 🤝 Contributing

Contributions that improve the simulator's educational value, reliability, usability, and technical accuracy are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement and test your changes in an isolated environment.
4. Commit your changes with a descriptive message.
5. Open a pull request explaining the improvement.

Please preserve the project's software-only safety boundary and document changes to synthetic CAN signals or ECU behaviour.

---

## 👥 About ARC

**ARC — AutoSec Research Collective** is an automotive cybersecurity research community focused on connected-vehicle security, embedded systems, vehicle communication protocols, and practical security research.

ARC Digital Twin is part of the community's effort to make automotive cybersecurity concepts more accessible through hands-on, reproducible learning environments.

**Project:** ARC Digital Twin  
**Domain:** Automotive Cybersecurity  
**Category:** CAN Security / Digital Twin / Virtual ECU Simulation  
**Maintained by:** AutoSec Research Collective (ARC)

---

<p align="center">
  <strong>Built for learning. Designed for research. Focused on safer connected vehicles.</strong>
</p>

<p align="center">
  🚗 <strong>ARC — AutoSec Research Collective</strong>
</p>
