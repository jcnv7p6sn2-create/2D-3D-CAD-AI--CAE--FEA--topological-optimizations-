import struct, tempfile, os
import numpy as np
from cae import analyze_stl

def write_binary_stl(path: str, tris: np.ndarray):
    with open(path, "wb") as f:
        f.write(b"LevelA Test STL".ljust(80, b"\0"))
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            n = np.cross(t[1] - t[0], t[2] - t[0])
            norm = np.linalg.norm(n)
            n = n / norm if norm > 0 else np.zeros(3)
            f.write(struct.pack("<3f", *n))
            for v in t:
                f.write(struct.pack("<3f", *v))
            f.write(struct.pack("<H", 0))

def make_box(dx: float, dy: float, dz: float, drop_last: bool = False) -> np.ndarray:
    v = np.array([[0, 0, 0], [dx, 0, 0], [dx, dy, 0], [0, dy, 0],
        [0, 0, dz], [dx, 0, dz], [dx, dy, dz], [0, dy, dz]
    ], dtype=np.float32)
    idx = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6),
        (1, 2, 6), (1, 6, 5), (3, 0, 4), (3, 4, 7)
    ]
    if drop_last:
        idx = idx[:-1]
    return np.array([[v[a], v[b], v[c]] for a, b, c in idx], dtype=np.float32)

def run_tests():
    with tempfile.TemporaryDirectory() as tmp:
        p1 = os.path.join(tmp, "valid.stl")
        write_binary_stl(p1, make_box(20, 20, 20))
        assert analyze_stl(p1, load_kg=2.0)["findings"] == []

        p2 = os.path.join(tmp, "open.stl")
        write_binary_stl(p2, make_box(20, 20, 20, drop_last=True))
        assert any(f["rule_id"] == "GEOM-001" for f in analyze_stl(p2)["findings"])

        p3 = os.path.join(tmp, "thin.stl")
        write_binary_stl(p3, make_box(30, 0.7, 30))
        assert any(f["rule_id"] == "DFM-WALL-001" for f in analyze_stl(p3)["findings"])

        p4 = os.path.join(tmp, "big.stl")
        write_binary_stl(p4, make_box(280, 20, 20))
        assert any(f["rule_id"] == "DFM-DIM-002" for f in analyze_stl(p4)["findings"])

        p5 = os.path.join(tmp, "empty.stl")
        write_binary_stl(p5, np.zeros((0, 3, 3), dtype=np.float32))
        assert any(f["rule_id"] == "GEOM-002" for f in analyze_stl(p5)["findings"])

    print("[PASS] Alle 5 Level A valideringstests bestaaet!")

if __name__ == "__main__":
    run_tests()
