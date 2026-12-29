import struct, re, hashlib
import numpy as np

SCHEMA_VERSION = "1.0.0"

def load_stl_tris(path: str) -> np.ndarray:
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 84:
        return np.zeros((0, 3, 3), dtype=np.float32)
    if data[:5].lower() == b"solid" and b"facet normal" in data[:500]:
        nums = [float(x) for m in re.findall(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", data.decode("utf-8", "ignore")) for x in m]
        return np.array(nums, dtype=np.float32).reshape(-1, 3, 3) if nums else np.zeros((0, 3, 3), dtype=np.float32)
    count = struct.unpack("<I", data[80:84])[0]
    if len(data) < 84 + count * 50 or count == 0:
        return np.zeros((0, 3, 3), dtype=np.float32)
    raw = np.frombuffer(data[84:84 + count * 50], dtype=np.uint8).reshape(count, 50)
    return np.frombuffer(raw[:, 12:48].tobytes(), dtype=np.float32).reshape(count, 3, 3).copy()

def _make_finding(rule_id: str, category: str, severity: str, title: str, evidence: str, value: float, limit: float, units: str, affected: str) -> dict:
    return {
        "rule_id": rule_id,
        "category": category,
        "severity": severity,
        "title": title,
        "evidence": evidence,
        "value": round(float(value), 4),
        "limit": round(float(limit), 4),
        "units": units,
        "confidence": 1.0,
        "affected_entities": affected,
        "review_status": "potential_defect_requires_engineering_review"
    }

def check_topology_and_dfm(tris: np.ndarray, dfm_method: str = "fdm", units: str = "mm") -> dict:
    findings = []
    if tris.size == 0 or len(tris) < 4:
        findings.append(_make_finding(
            "GEOM-002", "geometry_topology", "critical",
            "Empty or degenerate CAD mesh",
            f"Mesh contains only {len(tris)} triangles (minimum 4 required).",
            float(len(tris)), 4.0, "triangles", "solid_body_0"
        ))
        return {"is_watertight": False, "is_manifold": False, "volume_mm3": 0.0, "min_wall_mm": 0.0, "findings": findings}

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    signed_vol = float(np.sum(np.einsum("ij,ij->i", v0, cross)) / 6.0)
    vol_mm3 = abs(signed_vol)

    zero_tris = int(np.sum(areas < 1e-6))
    if vol_mm3 <= 0.01 or zero_tris > 0:
        findings.append(_make_finding(
            "GEOM-002", "geometry_topology", "critical",
            "Zero-volume solid or degenerate faces",
            f"Volume={vol_mm3:.4f} {units}^3; zero-area triangles={zero_tris}.",
            vol_mm3, 0.01, f"{units}^3", f"triangles({zero_tris})"
        ))

    if signed_vol < -0.01:
        findings.append(_make_finding(
            "GEOM-003", "geometry_topology", "warning",
            "Inverted surface normals detected",
            f"Signed volume is negative ({signed_vol:.2f} {units}^3).",
            signed_vol, 0.0, f"{units}^3", "mesh_normals"
        ))

    q_tris = np.round(tris, 4)
    edges = np.concatenate([q_tris[:, [0, 1]], q_tris[:, [1, 2]], q_tris[:, [2, 0]]], axis=0)
    undirected = np.sort(edges, axis=1).reshape(-1, 6)
    _, counts = np.unique(undirected, axis=0, return_counts=True)
    open_edges = int(np.sum(counts == 1))
    non_manifold_edges = int(np.sum(counts > 2))
    is_watertight = (open_edges == 0 and non_manifold_edges == 0)
    if not is_watertight:
        findings.append(_make_finding(
            "GEOM-001", "geometry_topology", "critical",
            "Non-watertight shell or non-manifold edges",
            f"Open edges={open_edges}, non-manifold edges={non_manifold_edges}.",
            float(open_edges + non_manifold_edges), 0.0, "edges", f"open={open_edges},non_manifold={non_manifold_edges}"
        ))

    pts = tris.reshape(-1, 3)
    span = pts.max(axis=0) - pts.min(axis=0)
    min_dim, max_dim = float(np.min(span)), float(np.max(span))
    if min_dim < 0.4:
        findings.append(_make_finding(
            "DFM-DIM-001", "manufacturing", "critical",
            "Feature below minimum manufacturable dimension",
            f"Minimum dimension is {min_dim:.2f} {units} (below 0.40 {units}).",
            min_dim, 0.4, units, "bounding_box_min_axis"
        ))
    if max_dim > 250.0:
        findings.append(_make_finding(
            "DFM-DIM-002", "manufacturing", "warning",
            "Part exceeds standard 250 mm build envelope",
            f"Maximum dimension is {max_dim:.1f} {units} (exceeds 250.0 {units}).",
            max_dim, 250.0, units, "bounding_box_max_axis"
        ))

    wall_limits = {"fdm": 1.2, "cnc": 1.0, "injection": 0.8, "dmls_brass": 0.8}
    min_req_wall = wall_limits.get(dfm_method.lower(), 1.2)
    norms = cross / np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), 1e-9)
    centroids = (v0 + v1 + v2) / 3.0
    step = max(1, len(centroids) // 160)
    min_wall = float(min_dim)
    for orig, ray_d in zip(centroids[::step], -norms[::step]):
        denom = np.einsum("ij,j->i", norms, ray_d)
        valid = denom < -0.5
        if not np.any(valid):
            continue
        t_hit = np.einsum("ij,ij->i", v0[valid] - orig, norms[valid]) / denom[valid]
        mask = (t_hit > 0.05) & (t_hit < min_wall)
        hits = t_hit[mask]
        if hits.size > 0:
            p_hit = orig + hits[:, None] * ray_d
            tv0, tv1, tv2, tn = v0[valid][mask], v1[valid][mask], v2[valid][mask], norms[valid][mask]
            inside = (
                (np.einsum("ij,ij->i", np.cross(tv1 - tv0, p_hit - tv0), tn) >= -1e-4) &
                (np.einsum("ij,ij->i", np.cross(tv2 - tv1, p_hit - tv1), tn) >= -1e-4) &
                (np.einsum("ij,ij->i", np.cross(tv0 - tv2, p_hit - tv2), tn) >= -1e-4)
            )
            if np.any(inside):
                min_wall = min(min_wall, float(np.min(hits[inside])))

    if min_wall < min_req_wall:
        findings.append(_make_finding(
            "DFM-WALL-001", "manufacturing", "critical" if min_wall < 0.8 else "warning",
            f"Thin wall detected for {dfm_method.upper()}",
            f"Minimum wall={min_wall:.2f} {units} (limit >= {min_req_wall:.2f} {units}).",
            min_wall, min_req_wall, units, "thin_wall_region"
        ))

    return {
        "is_watertight": is_watertight,
        "is_manifold": non_manifold_edges == 0,
        "volume_mm3": round(vol_mm3, 2),
        "min_wall_mm": round(min_wall, 2),
        "findings": findings
    }

def analyze_stl(stl_path: str, load_kg: float = 5.0, material: str = "PLA", dfm_method: str = "fdm") -> dict:
    tris = load_stl_tris(stl_path)
    geom_hash = hashlib.sha256(tris.tobytes()).hexdigest()[:16]
    topo = check_topology_and_dfm(tris, dfm_method=dfm_method, units="mm")
    findings = list(topo["findings"])

    if tris.size == 0:
        return {
            "schema_version": SCHEMA_VERSION, "geometry_hash": geom_hash, "units": "mm",
            "vol_cm3": 0.0, "mass_g": 0.0, "max_mpa": 0.0, "yield_mpa": 50.0,
            "fos": 0.0, "size_mm": [0.0, 0.0, 0.0], "min_wall_mm": 0.0,
            "is_watertight": False, "findings": findings, "heatmap": []
        }

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    vol_cm3 = topo["volume_mm3"] / 1000.0

    mats = {"PLA": (1.24, 50.0), "PETG": (1.27, 45.0), "ABS": (1.04, 40.0), "ALU": (2.70, 240.0), "BRASS": (8.50, 200.0)}
    dens, yield_mpa = mats.get(material.upper(), (1.24, 50.0))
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

    if fos < 1.0:
        findings.append(_make_finding(
            "CAE-FOS-001", "structural_safety", "critical" if fos < 1.2 else "warning",
            "Factor of Safety below target threshold",
            f"Peak stress {max_mpa:.1f} MPa vs {yield_mpa:.1f} MPa ({material}) at {load_kg} kg -> FoS={fos}x.",
            fos, 1.0, "FoS", "high_stress_zone"
        ))

    return {
        "schema_version": SCHEMA_VERSION,
        "geometry_hash": geom_hash,
        "units": "mm",
        "vol_cm3": round(vol_cm3, 2),
        "mass_g": round(mass_g, 1),
        "max_mpa": round(max_mpa, 2),
        "yield_mpa": yield_mpa,
        "fos": fos,
        "size_mm": [round(float(x), 1) for x in span],
        "min_wall_mm": topo["min_wall_mm"],
        "is_watertight": topo["is_watertight"],
        "findings": findings,
        "heatmap": np.round(norm, 3).tolist()
    }
