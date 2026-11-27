# Car OBD Health Diagnostics

A lightweight, **read-only** OBD-II live diagnostics dashboard built with Python and vanilla HTML/JS. Connects to any standard **ELM327** Bluetooth, USB, or serial adapter and serves a real-time web dashboard on `http://127.0.0.1:8765`.

> **Safety:** Strictly **read-only** — this tool never clears fault codes (Mode `04`) or writes settings to your car's ECU.

---

## Web Interface Screenshots

### Live Engine Gauges, Consumption, Fuel Trims & Health Checks
![Live Engine Dashboard](screenshots/dashboard-live.png)

### Supported ECU PIDs & Raw ELM327 Traffic Console
![Supported PIDs and Raw Console](screenshots/dashboard-pids-console.png)

*(Screenshots shown with sample telemetry data.)*

---

## Beginner's Guide: How to Start from Scratch

Follow these steps if you are setting this up for the first time.

### 1. What You Need
- **A vehicle with an OBD-II port** (standard 16-pin connector, usually located under the dashboard near the driver's knees or steering column).
- **An ELM327 OBD-II adapter** (Bluetooth or USB).
  - *Tip:* **ELM327 v1.5** adapters are generally more reliable across car brands than cheap v2.1 clones.
- **A laptop/PC** running Windows, Linux, or macOS.
- **Python 3.8 or newer** ([python.org/downloads](https://www.python.org/downloads/)).
  - *Windows users:* During installation, make sure to check **"Add python.exe to PATH"**.

Verify Python is installed by opening PowerShell / Terminal and running:
```bash
python --version
```

---

### 2. Download This Project

#### Option A: Using Git (recommended)
```bash
git clone https://github.com/smit000007/CAR-OBD-HEALTH-DIAGNOSTICS.git
cd CAR-OBD-HEALTH-DIAGNOSTICS
```

#### Option B: Download ZIP (no Git needed)
1. Click the green **`<> Code`** button at the top of this GitHub page.
2. Click **Download ZIP**.
3. Extract the ZIP folder and open PowerShell / Terminal inside the extracted `CAR-OBD-HEALTH-DIAGNOSTICS` folder.

---

### 3. Install Dependencies

It is good practice to use a virtual environment (`venv`), though installing directly also works.

#### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

#### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

*(Quick alternative without a virtual environment: `pip install -r requirements.txt`)*

---

### 4. Connect the ELM327 Adapter to Your Car & Computer

1. **Plug the ELM327 adapter** firmly into your car's OBD-II port.
2. **Turn the car ignition ON** (or start the engine — starting the engine gives live RPM, fuel trims, charging voltage, and consumption data).
3. **Pair or connect the adapter to your computer:**

#### Windows (Bluetooth ELM327)
1. Open **Settings → Bluetooth & devices → Add device → Bluetooth**.
2. Select your adapter (often named `OBDII`, `OBD2`, or `ELM327`) and pair it (common PINs are `1234` or `0000`).
3. Open **Control Panel → Devices and Printers** (or **More Bluetooth settings** in Windows Settings) → **COM Ports** tab.
4. Note the **Outgoing** COM port number (for example, `COM11`). Use the **Outgoing** port, not the Incoming one.

#### Linux (Bluetooth ELM327)
Pair the adapter using your Bluetooth manager or `bluetoothctl`, then bind an RFCOMM serial device:
```bash
sudo rfcomm bind 0 <ADAPTER-MAC-ADDRESS>
```
This creates `/dev/rfcomm0`.

#### USB ELM327 (Windows / macOS / Linux)
Plug the USB adapter in and check Device Manager (`COMx` on Windows) or `/dev/ttyUSB*` / `/dev/cu.*` on Linux/macOS — or let the script auto-detect it.

---

### 5. Run the Dashboard

Run the script from the project folder:

```bash
# Auto-detect the OBD-II adapter
python car_obd_diagnostics.py
```

Or specify your port explicitly (recommended on Windows Bluetooth):

```bash
# Windows Bluetooth outgoing COM port example
python car_obd_diagnostics.py --port COM11

# Linux RFCOMM example
python car_obd_diagnostics.py --port /dev/rfcomm0

# Example for a 1200 cc CNG car (used for consumption estimation if the car has no MAF sensor)
python car_obd_diagnostics.py --port COM11 --fuel cng --cc 1200
```

Your default browser will automatically open **`http://127.0.0.1:8765`**. If it does not open automatically, copy and paste that URL into any browser.

Press **`Ctrl + C`** in the terminal when you are done to stop the server.

---

## Understanding the Web Dashboard

- **Top Status Bar:** Shows connection status (`Car Connected`), serial port & OBD protocol, VIN, ELM327 version & battery voltage, polling speed (`PID/s`), and a **Petrol / Diesel / CNG** fuel selector.
- **Live Engine:** Displays gauges for all supported sensors (RPM, speed, coolant temp, oil temp, engine load, throttle position, MAP, intake air temp, timing advance, ECU voltage, MAF, fuel rate, fuel rail pressure, equivalence ratio, barometric pressure, and fuel level).
- **Consumption (Estimated):** Instant and trip-average economy (`km/L` for petrol/diesel, `km/kg` for CNG), trip distance, fuel used, and a **Reset trip** button.
- **Fuel Trims:** Real-time Short-Term (STFT) and Long-Term (LTFT) fuel trim bars (Bank 1 & Bank 2 when supported) plus a ~2-minute warm-engine chart. Values within **±5%** are normal; persistent values beyond **±10%** suggest a lean/rich mixture or fuel-delivery issue.
- **Car OBD Health Diagnostics (Live Rules):** Automated plain-English checks (`OK`, `WATCH`, `ACT`, `INFO`) for coolant overheating, fuel-trim health, warm-engine open-loop status, high idle MAP/RPM, charging voltage, and trouble codes.
- **Trouble Codes:** Lists stored DTCs (Mode `03`), pending DTCs (Mode `07`), and freeze-frame data (Mode `02`) when a stored code is present.
- **Every PID the ECU Supports:** Searchable table of every Mode `01`/`09` PID reported by your car with live values.
- **Raw Adapter Traffic & Read-Only Console:** Live ELM327 serial write/read log plus a manual command box restricted to read-only OBD services (`01`, `02`, `03`, `07`, `09`, `0A`, `22`).

---

## Session Logs (CSV)

Every session automatically writes timestamped readings to the `logs/` folder:
```text
logs/obd_YYYYMMDD_HHMMSS.csv
```
Columns: `time, fuel_mode, pid_name, value, unit`.

---

## CLI Options

| Flag | Default | Description |
| --- | --- | --- |
| `--port` | *(auto)* | Serial/Bluetooth port (e.g., `COM11` or `/dev/rfcomm0`) |
| `--baud` | *(auto)* | Serial baud rate |
| `--http` | `8765` | Local web dashboard port (`http://127.0.0.1:<port>`) |
| `--fuel` | `petrol` | Initial fuel mode: `petrol`, `diesel`, or `cng` |
| `--cc` | `1500` | Engine displacement in cc (used for speed-density estimation when MAF is absent) |
| `--ve` | `0.85` | Volumetric efficiency estimate (used when MAF is absent) |

---

## Troubleshooting

- **"Adapter not talking to the ECU"**: Make sure the car's ignition is **ON** (dashboard lights on) or the engine is running. Check that the adapter is pushed all the way into the OBD-II port.
- **Connection fails on Windows Bluetooth**: Verify you passed the **Outgoing** COM port (not Incoming) via `--port COMx`, and close any other OBD app that might be holding the serial port open.
- **`pip` or `python` not recognized**: Re-run the Python installer and check **"Add python.exe to PATH"**, or try `py -m pip install -r requirements.txt` and `py car_obd_diagnostics.py`.
- **No data in Consumption or Fuel Trims**: Some older or specific vehicles do not expose `MAF`, `FUEL_RATE`, or `INTAKE_PRESSURE`. Check the **Every PID the ECU supports** table to see which sensors your car's ECU reports.
