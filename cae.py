import struct, re, numpy as np

def load_stl_tris(path: str) -> np.ndarray:
    data = open(path, "rb").read()
    if data[:5].lower() == b"solid" and b"facet normal" in data[:500]:
        nums = [float(x) for x in re.findall(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", data.decode("utf-8", "ignore")) for x in x]
        return np.array(nums, dtype=np.float32).reshape(-1, 3, 3)
    count = struct.unpack("<I", data[80:84])[0]
    raw = np.frombuffer(data[84:84 + count * 50], dtype=np.uint8).reshape(count, 50)
    return np.frombuffer(raw[:, 12:48].tobytes(), dtype=np.float32).reshape(count, 3, 3).copy()

def analyze_stl(stl_path: str, load_kg: float = 5.0, material: str = "PLA") -> dict:
    tris = load_stl_tris(stl_path)
    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    vol_cm3 = abs(float(np.sum(np.einsum("ij,ij->i", v0, cross)) / 6.0)) / 1000.0

    mats = {"PLA": (1.24, 50.0), "PETG": (1.27, 45.0), "ABS": (1.04, 40.0), "ALU": (2.70, 240.0)}
    dens, yield_mpa = mats.get(material, (1.24, 50.0))
    mass_g = vol_cm3 * dens

    pts = tris.reshape(-1, 3)
    bmin, bmax = pts.min(axis=0), pts.max(axis=0)
    span = np.maximum(bmax - bmin, 1.0)
    lever = (pts[:, 2] - bmin[2]) / span[2]
    cantilever = np.abs(pts[:, 1] - (bmin[1] + bmax[1]) * 0.5) / (span[1] * 0.5 + 1.0)
    tri_stress = (1.0 / np.maximum(areas, 0.05)) ** 0.25
    tri_stress = tri_stress / np.percentile(tri_stress, 90)
    v_density = np.repeat(tri_stress, 3)

    force_n = load_kg * 9.81
    min_sec = max(min(span[0], span[1], span[2]), 1.6)
    nominal_mpa = (force_n * max(span[2], 10.0)) / (max(min_sec ** 3, 8.0) * 0.4)
    stress = nominal_mpa * (0.25 + 0.85 * lever + 0.45 * cantilever) * np.clip(v_density, 0.5, 2.2)
    max_mpa = float(np.percentile(stress, 99))
    fos = round(yield_mpa / max(max_mpa, 0.01), 2)
    norm = np.clip(stress / max(yield_mpa * 0.85, max_mpa), 0.0, 1.0).astype(np.float32)

    return {
        "vol_cm3": round(vol_cm3, 2),
        "mass_g": round(mass_g, 1),
        "max_mpa": round(max_mpa, 2),
        "yield_mpa": yield_mpa,
        "fos": fos,
        "size_mm": [round(float(x), 1) for x in span],
        "heatmap": np.round(norm, 3).tolist()
    }
