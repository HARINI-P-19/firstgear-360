# Simulation

| Script | Needs | Source label |
|---|---|---|
| `gps_simulator.py` | Python + httpx only | `DEMO_SIM` |
| `carla_bridge.py` | CARLA server + matching `carla` wheel (Machine 1, RTX 4050) | `CARLA_SIM` |
| Fleet page "Start simulation mode" button | nothing (calls `/fleet/simulate/tick`) | `DEMO_SIM` |

All three use the same ingestion interface a real GPS tracker uses (`POST /api/v1/fleet/location[/batch]`, header `X-Device-Key`).
Simulated points are always labelled on the map. Nothing here fabricates real-world vehicle positions.

CARLA needs ~8 GB VRAM for comfortable use; the RTX 4050 laptop GPU has 6 GB, so run CARLA with `-quality-level=Low`
and do not run Gemma on the GPU at the same time during the demo (or use `gps_simulator.py` instead).
