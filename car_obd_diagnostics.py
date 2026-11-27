#!/usr/bin/env python3
"""Car OBD Health Diagnostics — live OBD-II dashboard (READ-ONLY: never clears codes or writes to the ECU).

  pip install obd
  python car_obd_diagnostics.py                       # auto-detect the adapter
  python car_obd_diagnostics.py --port COM11          # Windows: the Bluetooth *outgoing* COM port
  python car_obd_diagnostics.py --port /dev/rfcomm0   # Linux: after  sudo rfcomm bind 0 <ADAPTER-MAC>
Then open http://127.0.0.1:8765  (ignition ON, engine running).
"""
import argparse, collections, csv, json, logging, os, re, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import obd

ap = argparse.ArgumentParser(description="Car OBD Health Diagnostics")
ap.add_argument("--port")
ap.add_argument("--baud", type=int)
ap.add_argument("--http", type=int, default=8765)
ap.add_argument("--fuel", choices=["petrol", "diesel", "cng"], default="petrol", help="initial fuel mode")
ap.add_argument("--cc", type=float, default=1500, help="engine displacement in cc, used only if the car has no MAF")
ap.add_argument("--ve", type=float, default=0.85, help="volumetric efficiency guess, used only if the car has no MAF")
args = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
FUEL_MODES = ("petrol", "diesel", "cng")
S = dict(status="starting", port="", protocol="", elm=None, volt=None, vin=None, supported=[], values={}, dtc=[],
         pending=[], freeze={}, fuel=args.fuel, trip=dict(km=0.0, kg=0.0, s=0.0), inst=None, rate=0, err=None)
RAW = collections.deque(maxlen=400)   # every byte written to / read from the adapter
LOCK = threading.Lock()               # the serial port is single-user
STATE_LOCK = threading.Lock()         # protects S and RAW snapshots for HTTP polling
CONN = None
FAST = ("RPM SPEED COOLANT_TEMP ENGINE_LOAD THROTTLE_POS SHORT_FUEL_TRIM_1 LONG_FUEL_TRIM_1 SHORT_FUEL_TRIM_2 "
        "LONG_FUEL_TRIM_2 INTAKE_PRESSURE INTAKE_TEMP MAF FUEL_RATE TIMING_ADVANCE COMMANDED_EQUIV_RATIO "
        "FUEL_STATUS O2_B1S1 O2_B1S2 O2_S1_WR_VOLTAGE CONTROL_MODULE_VOLTAGE OIL_TEMP FUEL_LEVEL "
        "FUEL_RAIL_PRESSURE_DIRECT").split()


class Cap(logging.Handler):           # "interceptor": python-obd logs each raw write:/read: line at DEBUG
    def emit(self, r):
        with STATE_LOCK: RAW.append([round(time.time(), 2), r.getMessage()])


obd.logger.setLevel(logging.DEBUG)
obd.logger.addHandler(Cap())

os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
LOGF = open(os.path.join(HERE, "logs", time.strftime("obd_%Y%m%d_%H%M%S.csv")), "w", newline="")
W = csv.writer(LOGF); W.writerow(["time", "fuel_mode", "pid_name", "value", "unit"])


def plain(v, d=0):
    """Convert python-obd response values into JSON-serializable primitives."""
    if hasattr(v, "magnitude"):
        try: u = format(v.units, "~")
        except Exception: u = str(v.units)
        return {"v": round(float(v.magnitude), 3), "u": u}
    if v is None or isinstance(v, (str, int, float, bool)): return v
    if isinstance(v, (list, tuple, set)): return [plain(x, d + 1) for x in v]
    if d < 3 and hasattr(v, "__dict__"):
        return {k: plain(x, d + 1) for k, x in vars(v).items() if isinstance(k, str) and not k.startswith("_")}
    return str(v)


def ser(v):
    p = plain(v)
    return p if isinstance(p, dict) and "v" in p and "u" in p else {"v": p}


def q(c, cmd, force=False):
    with LOCK:
        try: return c.query(cmd, force=force)
        except Exception as e:
            with STATE_LOCK: RAW.append([round(time.time(), 2), "ERR %s" % e])
            return None


def val(r): return None if r is None or r.is_null() else r.value


def raw(c, hexcmd):
    with LOCK:
        try: return c.interface.send_and_parse(hexcmd.encode())
        except Exception as e:
            with STATE_LOCK: RAW.append([round(time.time(), 2), "ERR %s" % e])
            return []


def read_dtcs(c):
    dtc = [list(x) for x in (val(q(c, obd.commands.GET_DTC)) or [])]
    pending = [list(x) for x in (val(q(c, obd.commands.GET_CURRENT_DTC)) or [])]
    with STATE_LOCK:
        S["dtc"] = dtc; S["pending"] = pending
        need_freeze = bool(dtc and not S["freeze"])
    if need_freeze:   # freeze-frame (mode 02) only makes sense when a code is stored
        fz = {}
        for x in vars(obd.commands).values():
            if isinstance(x, obd.OBDCommand) and x.command[:2] == b"02" and len(x.command) > 2:
                v = val(q(c, x, force=True))
                if v is not None: fz[x.name] = ser(v)
        if fz:
            with STATE_LOCK: S["freeze"].update(fz)


def econ(v):
    """Estimate instantaneous fuel mass flow (g/s) and economy (km/kg)."""
    g = lambda k: (v.get(k) or {}).get("v")
    sp, rpm = g("SPEED"), g("RPM")
    if not isinstance(sp, (int, float)) or not isinstance(rpm, (int, float)): return None
    fuel = S["fuel"]
    fr = g("FUEL_RATE")
    if isinstance(fr, (int, float)) and fuel in ("petrol", "diesel"):
        dens = 0.835 if fuel == "diesel" else 0.745
        gs = fr * dens * 1000.0 / 3600.0
    else:
        air = g("MAF")                                        # g/s
        if not isinstance(air, (int, float)):                 # speed-density estimate from MAP + IAT
            p, t = g("INTAKE_PRESSURE"), g("INTAKE_TEMP")
            if not isinstance(p, (int, float)) or not isinstance(t, (int, float)): return None
            air = args.ve * args.cc / 1e6 * rpm / 120 * (p * 1000 / (287 * (t + 273.15))) * 1000
        phi = g("COMMANDED_EQUIV_RATIO") or 1.0
        afr = {"cng": 17.2, "diesel": 14.5, "petrol": 14.7}[fuel]
        gs = air * phi / afr
    return {"gs": round(gs, 3), "sp": sp, "kmkg": round(sp / (gs * 3.6), 1) if gs > 0.05 else None}


def session():
    global CONN
    with STATE_LOCK: S["status"] = "connecting"
    c = obd.OBD(args.port, args.baud, fast=False, timeout=1, check_voltage=False)
    with STATE_LOCK: S.update(status=str(c.status()), port=c.port_name(), protocol=c.protocol_name())
    if not c.is_connected():
        with STATE_LOCK: S["err"] = "Adapter not talking to the ECU: ignition ON? correct COM port? Retrying..."
        c.close(); time.sleep(3); return
    CONN = c
    with STATE_LOCK: S["err"] = None
    try:
        elm = val(q(c, obd.commands.ELM_VERSION))
        s = "".join(chr(b) for m in raw(c, "0902") for b in m.data if 48 <= b <= 57 or 65 <= b <= 90)
        vin = s[-17:] if len(s) >= 17 else None
        supported = sorted([[x.name, x.desc, x.command.decode()] for x in c.supported_commands
                            if len(x.command) > 2 and x.command[:2] in (b"01", b"09")], key=lambda r: r[2])
        with STATE_LOCK: S.update(elm=elm, vin=vin, supported=supported)
        polled = [x for x in c.supported_commands if x.command[:2] == b"01" and len(x.command) > 2 and not x.name.startswith("PIDS_")]
        fast = [x for x in polled if x.name in FAST]
        slow = [x for x in polled if x.name not in FAST]
        i = n = 0; last = time.time(); tdtc = 0
        while c.is_connected():
            t = time.time()
            if t - tdtc > 30: read_dtcs(c); tdtc = time.time()
            batch = fast + [slow[(i + j) % len(slow)] for j in range(min(2, len(slow)))]; i += 2
            for x in batch:
                r = q(c, x)
                if r is None or r.is_null(): continue
                d = ser(r.value); now_x = time.time()
                with STATE_LOCK:
                    S["values"][x.name] = dict(d, desc=x.desc, t=now_x)
                    fuel_mode = S["fuel"]
                W.writerow([time.strftime("%H:%M:%S"), fuel_mode, x.name,
                            d["v"] if not isinstance(d["v"], (dict, list)) else json.dumps(d["v"], default=str), d.get("u", "")])
            LOGF.flush(); n += 1
            if n % 5 == 0:
                vv = val(q(c, obd.commands.ELM_VOLTAGE))
                with STATE_LOCK: S["volt"] = ser(vv) if vv is not None else None
            now = time.time(); dt = min(now - last, 2); last = now
            with STATE_LOCK:
                e = econ(S["values"])
                if e:
                    S["inst"] = e; T = S["trip"]
                    T["km"] += e["sp"] * dt / 3600; T["kg"] += e["gs"] * dt / 1000; T["s"] += dt
                S["rate"] = round(len(batch) / max(now - t, 0.01), 1)
        with STATE_LOCK: S["status"] = "disconnected, retrying"
    finally:
        CONN = None; c.close()


def run():
    while True:
        try: session()
        except Exception as e:
            with STATE_LOCK: S["err"] = repr(e)
            time.sleep(3)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); a = parse_qs(u.query)
        if u.path == "/": return self.reply(open(os.path.join(HERE, "dashboard.html"), "rb").read(), "text/html; charset=utf-8")
        if u.path == "/api/state":
            with STATE_LOCK:
                snap = dict(S, values=dict(S["values"]), trip=dict(S["trip"]), freeze=dict(S["freeze"]),
                            dtc=list(S["dtc"]), pending=list(S["pending"]), supported=list(S["supported"]),
                            raw=list(RAW)[-150:], now=time.time())
            return self.reply(snap)
        if u.path == "/api/reset":
            with STATE_LOCK: S["trip"].update(km=0.0, kg=0.0, s=0.0)
            return self.reply({"ok": 1})
        if u.path == "/api/fuel":
            m = a.get("m", [""])[0]
            if m in FUEL_MODES:
                with STATE_LOCK: S["fuel"] = m
            return self.reply({"ok": 1})
        if u.path == "/api/send":       # read-only service whitelist: 01 02 03 07 09 0A 22 (no 04 clear / no writes)
            cmd = a.get("cmd", [""])[0].strip().upper()
            if not CONN or not re.fullmatch(r"(01|02|03|07|09|0A|22)[0-9A-F]{0,8}", cmd): return self.reply({"error": "not allowed / not connected"})
            return self.reply([{"raw": m.raw(), "data": m.data.hex(" ")} for m in raw(CONN, cmd)])
        self.send_error(404)


if __name__ == "__main__":
    threading.Thread(target=run, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", args.http), H)   # localhost only
    print("Car OBD Health Diagnostics: http://127.0.0.1:%d   (Ctrl+C to stop)" % args.http)
    try: webbrowser.open("http://127.0.0.1:%d" % args.http)
    except Exception: pass
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
