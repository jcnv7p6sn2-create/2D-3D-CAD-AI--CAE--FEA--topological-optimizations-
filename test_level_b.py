import tempfile, struct
import numpy as np
from cae import analyze_stl, check_topology_and_dfm

def _write_bin_stl(path: str, tris: np.ndarray):
    n = len(tris)
    buf = bytearray(b"Level-B Synthetic CAD Benchmark".ljust(80, b"\x00") + struct.pack("<I", n))
    rec = np.zeros((n, 50), dtype=np.uint8)
    if n > 0:
        vc = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        vn = vc / np.maximum(np.linalg.norm(vc, axis=1, keepdims=True), 1e-9)
        rec[:, 0:12] = np.frombuffer(vn.astype(np.float32).tobytes(), dtype=np.uint8).reshape(n, 12)
        rec[:, 12:48] = np.frombuffer(tris.astype(np.float32).tobytes(), dtype=np.uint8).reshape(n, 36)
    buf.extend(rec.tobytes())
    with open(path, "wb") as f:
        f.write(buf)

def _make_box_tris(dx: float, dy: float, dz: float, invert: bool = False, drop_last_face: bool = False) -> np.ndarray:
    p = np.array([
        [0,0,0],[dx,0,0],[dx,dy,0],[0,dy,0],
        [0,0,dz],[dx,0,dz],[dx,dy,dz],[0,dy,dz]
    ], dtype=np.float32)
    quads = [
        (0,3,2,1), (4,5,6,7),
        (0,1,5,4), (2,3,7,6),
        (1,2,6,5), (3,0,4,7)
    ]
    if drop_last_face:
        quads = quads[:-1]
    tris = []
    for a, b, c, d in quads:
        if invert:
            tris.extend([[p[a], p[c], p[b]], [p[a], p[d], p[c]]])
        else:
            tris.extend([[p[a], p[b], p[c]], [p[a], p[c], p[d]]])
    return np.array(tris, dtype=np.float32)

def run_level_b_suite() -> dict:
    cases = []
    with tempfile.TemporaryDirectory() as tmp:
        # Case 1: Vandtaet massiv messing-klods (skal bestaa uden kritiske fejl)
        p1 = f"{tmp}/valid_box.stl"
        _write_bin_stl(p1, _make_box_tris(30.0, 30.0, 20.0))
        r1 = analyze_stl(p1, load_kg=5.0, material="BRASS", dfm_method="dmls_brass")
        crit1 = [f["rule_id"] for f in r1["findings"] if f["severity"] == "critical"]
        cases.append({
            "id": "LB-01", "name": "Watertight Brass Solid (30x30x20 mm)",
            "passed": r1["is_watertight"] and len(crit1) == 0 and abs(r1["mass_g"] - 153.0) < 1.0,
            "details": f"mass={r1['mass_g']}g, watertight={r1['is_watertight']}, critical={crit1}"
        })

        # Case 2: Aaben skal (mangler en side -> skal fange GEOM-001)
        p2 = f"{tmp}/open_shell.stl"
        _write_bin_stl(p2, _make_box_tris(20.0, 20.0, 20.0, drop_last_face=True))
        r2 = analyze_stl(p2, load_kg=5.0, material="PLA", dfm_method="fdm")
        ids2 = [f["rule_id"] for f in r2["findings"]]
        cases.append({
            "id": "LB-02", "name": "Non-Watertight Shell Detection (GEOM-001)",
            "passed": (not r2["is_watertight"]) and ("GEOM-001" in ids2),
            "details": f"findings={ids2}"
        })

        # Case 3: Omvendte normaler (skal fange GEOM-003)
        p3 = f"{tmp}/inverted_normals.stl"
        _write_bin_stl(p3, _make_box_tris(20.0, 20.0, 20.0, invert=True))
        r3 = analyze_stl(p3, load_kg=5.0, material="PLA", dfm_method="fdm")
        ids3 = [f["rule_id"] for f in r3["findings"]]
        cases.append({
            "id": "LB-03", "name": "Inverted Surface Normals Detection (GEOM-003)",
            "passed": "GEOM-003" in ids3,
            "details": f"findings={ids3}"
        })

        # Case 4: Tynd vaeg til DMLS Messing (0.5 mm < 0.8 mm -> skal fange DFM-WALL-001)
        p4 = f"{tmp}/thin_brass.stl"
        _write_bin_stl(p4, _make_box_tris(25.0, 25.0, 0.5))
        r4 = analyze_stl(p4, load_kg=2.0, material="BRASS", dfm_method="dmls_brass")
        ids4 = [f["rule_id"] for f in r4["findings"]]
        cases.append({
            "id": "LB-04", "name": "DMLS Brass Minimum Wall Check (DFM-WALL-001)",
            "passed": "DFM-WALL-001" in ids4,
            "details": f"min_wall={r4['min_wall_mm']}mm, findings={ids4}"
        })

        # Case 5: Hoej last paa slank del (skal fange CAE-FOS-001)
        p5 = f"{tmp}/high_stress.stl"
        _write_bin_stl(p5, _make_box_tris(10.0, 10.0, 80.0))
        r5 = analyze_stl(p5, load_kg=100.0, material="PLA", dfm_method="fdm")
        ids5 = [f["rule_id"] for f in r5["findings"]]
        cases.append({
            "id": "LB-05", "name": "Structural Safety Factor Threshold (CAE-FOS-001 Dev)",
            "passed": "CAE-FOS-001" in ids5 and r5["fos"] < 1.0,
            "details": f"fos={r5['fos']}x, max_mpa={r5['max_mpa']}, findings={ids5}"
        })

    passed_n = sum(1 for c in cases if c["passed"])
    return {
        "level": "Level-B",
        "passed": passed_n,
        "total": len(cases),
        "all_passed": passed_n == len(cases),
        "cases": cases
    }

if __name__ == "__main__":
    import json
    print(json.dumps(run_level_b_suite(), indent=2))
