"""CARLA -> FirstGear 360 bridge (run on Machine 1 next to the CARLA server).

CARLA is a SIMULATOR: it produces simulated coordinates, never real GPS. Every point is sent with
source=CARLA_SIM so the dashboard labels it as simulated.

How coordinates are produced: CARLA maps carry an OpenDRIVE geo-reference. `world.get_map().transform_to_geolocation()`
converts an actor's x/y/z to lat/lng around that reference. Town maps are not real Chennai streets, so we
re-anchor the simulated track at the school depot (SCHOOL_LAT/LNG) using the offset from the map origin, so it
shows up near the depot on the Leaflet map.

    pip install carla==0.9.15 httpx        # carla wheel version must match the server
    ./CarlaUE4.sh -quality-level=Low        # or CarlaUE4.exe on Windows
    python carla_bridge.py --api http://192.168.1.30:8000/api/v1 --key <FLEET_INGEST_KEY> --map FG-C01:1,FG-C02:2
"""
import argparse
import random
import time
from datetime import datetime, timezone

import httpx

try:
    import carla  # type: ignore
except ImportError:  # pragma: no cover
    raise SystemExit("The CARLA Python API is not installed. pip install carla==<your server version>")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    ap.add_argument("--key", default="dev-fleet-key")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=2000)
    ap.add_argument("--map", default="FG-C01:1,FG-C02:2,FG-C03:3", help="FirstGear vehicle code : number of the spawned CARLA car")
    ap.add_argument("--depot-lat", type=float, default=13.0850)
    ap.add_argument("--depot-lng", type=float, default=80.2101)
    ap.add_argument("--interval", type=float, default=2.0)
    a = ap.parse_args()

    client = carla.Client(a.host, a.port)
    client.set_timeout(10.0)
    world = client.get_world()
    cmap = world.get_map()
    origin = cmap.transform_to_geolocation(carla.Location(0, 0, 0))
    bp = random.choice(world.get_blueprint_library().filter("vehicle.*"))
    spawns = cmap.get_spawn_points()
    pairs = [p.split(":") for p in a.map.split(",")]
    actors = {}
    for code, n in pairs:
        v = world.try_spawn_actor(bp, spawns[int(n) % len(spawns)])
        if v:
            v.set_autopilot(True)
            actors[code] = v
    print(f"Spawned {len(actors)} simulated vehicles: {list(actors)}")
    try:
        while True:
            locs = []
            for code, v in actors.items():
                g = cmap.transform_to_geolocation(v.get_location())
                vel = v.get_velocity()
                speed = 3.6 * (vel.x ** 2 + vel.y ** 2 + vel.z ** 2) ** 0.5
                locs.append({"vehicle_code": code, "lat": a.depot_lat + (g.latitude - origin.latitude),
                             "lng": a.depot_lng + (g.longitude - origin.longitude), "speed_kmh": round(speed, 1),
                             "heading_deg": v.get_transform().rotation.yaw % 360, "source": "CARLA_SIM",
                             "recorded_at": datetime.now(timezone.utc).isoformat()})
            r = httpx.post(f"{a.api}/fleet/location/batch", json={"locations": locs}, headers={"X-Device-Key": a.key}, timeout=5)
            print(datetime.now().strftime("%H:%M:%S"), r.status_code)
            time.sleep(a.interval)
    finally:
        for v in actors.values():
            v.destroy()


if __name__ == "__main__":
    main()
