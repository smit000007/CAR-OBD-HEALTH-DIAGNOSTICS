# Car OBD Health Diagnostics

A lightweight, **read-only** OBD-II live diagnostics dashboard built with Python and vanilla HTML/JS. Connects to any standard ELM327 Bluetooth/serial adapter and serves a real-time web dashboard on localhost.

> **Safety:** Strictly read-only — never clears fault codes (`04`) or writes to the ECU.

## Features
- **Live Engine Gauges:** RPM, vehicle speed, coolant temp, oil temp, engine load, throttle position, MAP, intake air temp, timing advance, ECU voltage, MAF, fuel rate, rail pressure, equivalence ratio, barometric pressure, and fuel level (automatically shows PIDs supported by your car).
- **Fuel Trim Analysis:** Real-time Short-Term & Long-Term fuel trim bars (Bank 1 & Bank 2 when supported) plus a live ~2-minute warm-engine trim chart.
- **Automated Health Checks:** Live diagnostic rules for coolant overheating, lean/rich fuel trims, trim hunting, open-loop while warm, high idle MAP/RPM, charging voltage, and stored/pending DTCs.
- **Multi-Fuel Support:** Switch between **Petrol**, **Diesel**, and **CNG** (`km/L` & `L/h` or `km/kg` & `kg/h`) with MAF, `FUEL_RATE`, or MAP+IAT speed-density consumption estimation.
- **Trouble Codes & Freeze Frame:** Reads stored DTCs (Mode `03`), pending DTCs (Mode `07`), and freeze-frame data (Mode `02`).
- **Raw Adapter Traffic & Read-Only Console:** Inspect live ELM327 serial traffic and send whitelisted read-only OBD requests (`01`, `02`, `03`, `07`, `09`, `0A`, `22`).
- **CSV Session Logging:** Automatically saves timestamped sensor logs to `logs/obd_YYYYMMDD_HHMMSS.csv`.

## Quick Start

```bash
pip install -r requirements.txt
python car_obd_diagnostics.py                 # auto-detect adapter
python car_obd_diagnostics.py --port COM11    # Windows Bluetooth outgoing COM port
```

Then open **http://127.0.0.1:8765** with ignition ON / engine running.

## CLI Options
- `--port` — Serial/Bluetooth port (e.g. `COM11` or `/dev/rfcomm0`)
- `--baud` — Serial baud rate (auto if omitted)
- `--http` — Local web server port (default: `8765`)
- `--fuel` — Initial fuel mode: `petrol`, `diesel`, or `cng` (default: `petrol`)
- `--cc` — Engine displacement in cc for speed-density estimation when MAF is absent (default: `1500`)
- `--ve` — Volumetric efficiency estimate when MAF is absent (default: `0.85`)
