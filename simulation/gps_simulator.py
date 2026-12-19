"""Standalone fleet simulator (no CARLA needed). Posts clearly labelled DEMO_SIM positions through the SAME
endpoint a real GPS device would use: POST /api/v1/fleet/location/batch with header X-Device-Key.

    python gps_simulator.py --api http://192.168.1.30:8000/api/v1 --key dev-fleet-key --vehicles FG-C01,FG-C02 --interval 3
"""
import argparse
import math
import time
from datetime import datetime, timezone

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    ap.add_argument("--key", default="dev-fleet-key")
    ap.add_argument("--vehicles", default="FG-C01,FG-C02,FG-C03,FG-S01")
    ap.add_argument("--lat", type=float, default=13.0850)
    ap.add_argument("--lng", type=float, default=80.2101)
    ap.add_argument("--interval", type=float, default=3.0)
    a = ap.parse_args()
    codes = [c.strip() for c in a.vehicles.split(",") if c.strip()]
    t0 = time.time()
    while True:
        t = time.time() - t0
        locs = []
        for k, code in enumerate(codes):
            ang = t / 60 * 2 * math.pi + k * 1.3  # one loop per minute, offset per vehicle
            r = 0.004 + 0.001 * k
            locs.append({"vehicle_code": code, "lat": a.lat + r * math.sin(ang), "lng": a.lng + r * math.cos(ang),
                         "speed_kmh": 18.0, "heading_deg": (math.degrees(ang) + 90) % 360, "source": "DEMO_SIM",
                         "recorded_at": datetime.now(timezone.utc).isoformat()})
        try:
            r = httpx.post(f"{a.api}/fleet/location/batch", json={"locations": locs}, headers={"X-Device-Key": a.key}, timeout=5)
            print(datetime.now().strftime("%H:%M:%S"), r.status_code, r.json())
        except httpx.HTTPError as e:
            print("API unreachable:", e)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
