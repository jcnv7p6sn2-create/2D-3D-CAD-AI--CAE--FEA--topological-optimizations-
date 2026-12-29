import os, uuid, subprocess, re, hmac, hashlib, base64, io, json
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
import httpx
from PIL import Image
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from cae import analyze_stl, load_stl_tris

load_dotenv("/opt/openscad-cad/.env")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
CAD_PASSWORD = os.getenv("CAD_PASSWORD", "admin123")
SECRET_KEY = os.getenv("SECRET_KEY", "fallback-secret").encode()
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

app = FastAPI(title="3D-DFM CAD/CAE AI")
FILES_DIR = Path("/opt/openscad-cad/renders")
FILES_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_LOG = Path("/opt/openscad-cad/audit_reviews.jsonl")

def make_token() -> str:
    return "cad." + hmac.new(SECRET_KEY, b"cad-auth", hashlib.sha256).hexdigest()

def check_auth(req: Request):
    if not hmac.compare_digest(req.cookies.get("cad_session", ""), make_token()):
        raise HTTPException(status_code=401, detail="Ikke logget ind")

class LoginReq(BaseModel):
    password: str

class GenerateReq(BaseModel):
    input_type: str = "constraint"
    dfm_method: str = "fdm"
    mode: str = "3d"
    prompt: str = ""
    ascii_grid: str = ""
    scad_code: str = ""

class RenderReq(BaseModel):
    scad_code: str
    mode: str = "3d"
    dfm_method: str = "fdm"

class CaeReq(BaseModel):
    job_id: str
    load_kg: float = 5.0
    material: str = "PLA"
    dfm_method: str = "fdm"

class ReinforceReq(BaseModel):
    scad_code: str
    load_kg: float = 5.0
    max_mpa: float = 70.0
    fos: float = 0.7
    dfm_method: str = "fdm"

class ReviewReq(BaseModel):
    job_id: str
    geometry_hash: str
    rule_id: str
    disposition: str
    note: str = ""

def clean_scad(s: str) -> str:
    s = re.sub(r"^```[a-zA-Z]*\s*|```$", "", s.strip(), flags=re.M).strip()
    out, geom_mods = [], set()
    for line in s.splitlines():
        st = line.strip()
        if st.startswith("//") and "[" in st and "]" in st and "=" in st and ";" in st:
            rng = st[st.find("["):st.find("]")+1]
            rest = st[st.find("]")+1:].strip()
            semi = rest.find(";")
            if "=" in rest and semi != -1:
                out.append(f"{rest[:semi+1]} // {rng}")
                continue
        if ";" in line and "//" in line and "[" in line and "]" in line:
            code_part, comm = line.split("//", 1)
            if "[" in comm and "]" in comm:
                rng = comm[comm.find("["):comm.find("]")+1]
                out.append(f"{code_part.rstrip()} // {rng}")
                continue
        m_assign = re.match(r"^(\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*((?:union|difference|intersection|hull|translate|rotate|scale|mirror|linear_extrude|rotate_extrude|cube|cylinder|sphere)\b.*)$", line)
        if m_assign:
            indent, vname, expr = m_assign.groups()
            geom_mods.add(vname)
            out.append(f"{indent}module {vname}() {expr}")
            continue
        out.append(line)
    fixed = []
    for line in out:
        for gm in geom_mods:
            line = re.sub(rf"^(\s*){gm}\s*;", rf"\1{gm}();", line)
        fixed.append(line)
    body = "\n".join(fixed)
    mods = re.findall(r"^\s*module\s+([a-zA-Z0-9_]+)\s*\(", body, flags=re.M)
    if mods and not re.search(rf"^\s*{mods[-1]}\s*\(", body, flags=re.M):
        fixed.append(f"{mods[-1]}();")
    final = []
    for line in fixed:
        m = re.match(r"^\s*([a-zA-Z][a-zA-Z0-9_]*)\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*;\s*$", line)
        if m and m.group(1) != "fn":
            val = float(m.group(2))
            hi = max(int(val * 3), 20)
            step = 0.5 if val < 15 else 1
            final.append(f"{m.group(1)} = {m.group(2)}; // [1:{step}:{hi}]")
        else:
            final.append(line)
    return "\n".join(final)

def extract_params(scad: str) -> list[dict]:
    params = []
    for line in scad.splitlines():
        m = re.match(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(-?\d+(?:\.\d+)?)\s*;\s*(?://\s*\[([^\]]+)\])?", line)
        if m and not m.group(1).startswith("$"):
            name, val, rng = m.group(1), float(m.group(2)), m.group(3)
            p_min, p_step, p_max = max(0.1, round(val * 0.2, 2)), 0.5, max(10.0, round(val * 2.5, 1))
            if rng:
                parts = [float(x) for x in rng.split(":") if x.strip()]
                if len(parts) == 3: p_min, p_step, p_max = parts
                elif len(parts) == 2: p_min, p_max = parts
            params.append({"name": name, "value": val, "min": p_min, "step": p_step, "max": p_max})
    return params[:16]

def ascii_to_scad(grid: str, mode: str, pixel_mm: float = 1.0, base_h: float = 3.0) -> str:
    lines = [l.rstrip("\r\n") for l in grid.splitlines() if l.strip()][:256]
    if not lines:
        raise HTTPException(status_code=400, detail="ASCII/Pixelart-gitteret er tomt")
    rows, cols = len(lines), min(max(len(l) for l in lines), 256)
    rects_base, rects_high = [], []
    for r, line in enumerate(lines):
        y = (rows - 1 - r) * pixel_mm
        c = 0
        while c < min(len(line), cols):
            ch = line[c]
            if ch in ("#", "^", "X", "1"):
                start = c
                while c < min(len(line), cols) and line[c] == ch: c += 1
                w, x = (c - start) * pixel_mm, start * pixel_mm
                stmt = f"translate([{x:.2f},{y:.2f}]) square([{w:.2f},{pixel_mm:.2f}]);"
                (rects_high if ch == "^" else rects_base).append(stmt)
            else:
                c += 1
    scad = [f"pixel_size = {pixel_mm}; // [0.2:0.1:5.0]", f"extrude_height = {base_h}; // [0.5:0.5:30.0]", "scale([pixel_size, pixel_size, 1]) {"]
    if mode == "2d":
        scad += ["  union() {"] + ["    " + r for r in rects_base + rects_high] + ["  }"]
    else:
        if rects_base: scad += ["  linear_extrude(height=extrude_height) union() {"] + ["    " + r for r in rects_base] + ["  }"]
        if rects_high: scad += ["  linear_extrude(height=extrude_height*1.6) union() {"] + ["    " + r for r in rects_high] + ["  }"]
    return "\n".join(scad + ["}"])
async def auto_heal_scad(scad: str, err: str) -> str:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json={"model": "openai/gpt-oss-120b", "temperature": 0.1, "messages": [{"role": "system", "content": "Ret syntaksfejlen i denne OpenSCAD-kode og byg den oenskede del faerdig med parametriske maal oeverst. Brug KUN standard OpenSCAD-primitiver og ASCII-variabelnavne. Returner KUN koden."}, {"role": "user", "content": f"Fejl:\n{err}\n\nKode:\n{scad}"}]})
        out = clean_scad(r.json()["choices"][0]["message"]["content"]) if r.status_code == 200 else ""
        return out if out and ("module " in out or "cube(" in out) else "$fn=32;\nwidth = 80; // [20:1:250]\nheight = 100; // [20:1:250]\ndepth = 40; // [15:1:200]\nwall = 5; // [2:0.5:20]\nrib_thick = 6; // [2:0.5:20]\nunion(){\n  cube([width,wall,height]);\n  cube([width,depth,wall]);\n  hull(){\n    translate([10,wall,0]) cube([rib_thick,1,height*0.65]);\n    translate([10,depth*0.75,0]) cube([rib_thick,1,wall]);\n  }\n  hull(){\n    translate([width-10-rib_thick,wall,0]) cube([rib_thick,1,height*0.65]);\n    translate([width-10-rib_thick,depth*0.75,0]) cube([rib_thick,1,wall]);\n  }\n}"

def run_openscad(scad_code: str, mode: str, dfm_method: str) -> dict:
    job_id = uuid.uuid4().hex[:10]
    scad_file = FILES_DIR / f"{job_id}.scad"
    ext = "svg" if (mode == "2d" or dfm_method == "laser") else "stl"
    final_scad = f"projection(cut=false) {{\n{scad_code}\n}}" if (ext == "svg" and any(k in scad_code for k in ("cube(", "cylinder(", "sphere(", "linear_extrude"))) else scad_code
    scad_file.write_text(final_scad, encoding="utf-8")
    out_file = FILES_DIR / f"{job_id}.{ext}"
    try:
        proc = subprocess.run(["openscad", "-o", str(out_file), str(scad_file)], capture_output=True, text=True, timeout=35)
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=400, detail="OpenSCAD timeout: Geometrien er for kompleks.")
    if proc.returncode != 0 or not out_file.exists():
        raise HTTPException(status_code=400, detail=f"OpenSCAD fejl:\n{proc.stderr or proc.stdout}")
    dfm_map = {
        "fdm": "FDM 3D-print: +0,20 mm hultolerance og maks. 45Â° overhÃ¦ng uden support.",
        "laser": "LaserskÃ¦ring (2D SVG): TilfÃ¸j ca. 0,15 mm kerf-kompensation i skÃ¦resoftware.",
        "cnc": "CNC-frÃ¦sning: Brug dogbone/fillet i indvendige hjÃ¸rner (min. frÃ¦serradius)."
    }
    notes = [dfm_map.get(dfm_method, "DFM aktiv")]
    validation = {"schema_version": "1.0.0", "geometry_hash": "", "is_watertight": True, "min_wall_mm": 0.0, "findings": []}
    if ext == "stl":
        cae_res = analyze_stl(str(out_file), load_kg=5.0, material=("BRASS" if dfm_method == "dmls_brass" else "PLA"), dfm_method=dfm_method)
        validation = {
            "schema_version": cae_res["schema_version"], "geometry_hash": cae_res["geometry_hash"],
            "is_watertight": cae_res["is_watertight"], "min_wall_mm": cae_res["min_wall_mm"],
            "findings": cae_res["findings"]
        }
        notes.append(f"Mesh klar: {round(out_file.stat().st_size / 1024, 1)} KB STL | Min. vÃ¦g: {cae_res['min_wall_mm']} mm | VandtÃ¦t: {'Ja' if cae_res['is_watertight'] else 'NEJ'}")
    return {
        "job_id": job_id, "ext": ext, "scad_code": scad_code,
        "scad_url": f"/files/{job_id}.scad", "model_url": f"/files/{job_id}.{ext}",
        "params": extract_params(scad_code), "dfm_notes": notes, "validation": validation
    }

@app.post("/api/login")
def login(req: LoginReq, resp: Response):
    if not hmac.compare_digest(req.password, CAD_PASSWORD):
        raise HTTPException(status_code=401, detail="Forkert adgangskode")
    resp.set_cookie("cad_session", make_token(), httponly=True, samesite="lax", max_age=86400 * 7)
    return {"ok": True}

@app.post("/api/generate")
async def generate(req: GenerateReq, request: Request):
    check_auth(request)
    if req.input_type == "ascii":
        return run_openscad(ascii_to_scad(req.ascii_grid, req.mode), req.mode, req.dfm_method)
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("INDSAET"):
        raise HTTPException(status_code=500, detail="GROQ_API_KEY mangler i /opt/openscad-cad/.env")
    dfm_rules = {
        "fdm": "FDM 3D-print: min. 1.6 mm vaegtykkelse, +0.2 mm hultolerance, maks. 45 graders overhaeng.",
        "laser": "2D Laserskaering: brug KUN 2D primitiver (square, circle, polygon, difference, union).",
        "cnc": "CNC-fraesning: brug min. 3 mm indvendig hjoerneradius og ingen underskaeringer."
    }.get(req.dfm_method, "")
    mode_hint = "VIGTIGT: Output er 2D (.SVG) â€” brug KUN 2D-primitiver (square, circle, polygon, text, difference, union). " if req.mode == "2d" else ""
    sys_prompt = "Du er senior maskiningenioer i OpenSCAD (version 2021.01). Skriv KUN gyldig OpenSCAD-kode uden markdown eller forklaring. Brug KUN basale primitiver: cube, cylinder, sphere, linear_extrude, union, difference, hull, translate, rotate. Brug KUN engelske bogstaver (a-z, 0-9, _) i variabler og moduler â€” ALDRIG ae/oe/aa. Definer alle maal i mm oeverst med Customizer-kommentarer, f.eks. width = 60.0; // [10:1:250] og saet $fn=32; oeverst. " + dfm_rules
    user_msg = f"[{req.input_type.upper()}] {mode_hint}{req.prompt}" + (f"\n\nOpdater denne kode:\n{req.scad_code}" if req.scad_code.strip() else "")
    async with httpx.AsyncClient(timeout=35) as client:
        r = await client.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json={"model": "openai/gpt-oss-120b", "temperature": 0.2, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}]})
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Groq fejl: {r.text}")
        scad = clean_scad(r.json()["choices"][0]["message"]["content"])
    try:
        return run_openscad(scad, req.mode, req.dfm_method)
    except HTTPException as e:
        healed = clean_scad(await auto_heal_scad(scad, f"Opgave: {req.prompt}\nFejl: {e.detail}"))
        try:
            return run_openscad(healed, req.mode, req.dfm_method)
        except HTTPException as e2:
            healed2 = clean_scad(await auto_heal_scad(healed, str(e2.detail)))
            return run_openscad(healed2, req.mode, req.dfm_method)

@app.post("/api/reverse")
async def reverse_engineer(
    request: Request,
    files: list[UploadFile] = File(default=[]),
    cal_outer: str = Form(""),
    cal_hole: str = Form(""),
    prompt: str = Form(""),
    dfm_method: str = Form("fdm"),
    mode: str = Form("3d")
):
    check_auth(request)
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("INDSAET"):
        raise HTTPException(status_code=500, detail="GROQ_API_KEY mangler i .env")
    mesh_summary, img_contents = "", []
    for f in files[:3]:
        raw = await f.read()
        if not raw: continue
        if (f.filename or "").lower().endswith(".stl"):
            job_id = uuid.uuid4().hex[:10]
            stl_path = FILES_DIR / f"{job_id}.stl"
            orig_path = FILES_DIR / f"{job_id}_orig.stl"
            stl_path.write_bytes(raw)
            orig_path.write_bytes(raw)
            info = analyze_stl(str(stl_path), load_kg=5.0, material=("BRASS" if dfm_method == "dmls_brass" else "PLA"), dfm_method=dfm_method)
            sz = info.get("size_mm", [50.0, 50.0, 20.0])
            scad = (
                f"// Reverse Engineered fra uploadet STL ({sz[0]} x {sz[1]} x {sz[2]} mm)\n"
                f"scale_x = 1.00; // [0.50:0.01:2.00]\n"
                f"scale_y = 1.00; // [0.50:0.01:2.00]\n"
                f"scale_z = 1.00; // [0.50:0.01:2.00]\n"
                f"scale([scale_x, scale_y, scale_z])\n"
                f"  import(\"{job_id}_orig.stl\", convexity=10);\n"
            )
            scad_path = FILES_DIR / f"{job_id}.scad"
            scad_path.write_text(scad, encoding="utf-8")
            notes = [
                f"?gte STL indl?st 1:1 ({sz[0]} ? {sz[1]} ? {sz[2]} mm, {info.get('vol_cm3', 0)} cm?)",
                f"Min. v?g: {info.get('min_wall_mm', 0)} mm | Vandt?t: {'Ja' if info.get('is_watertight') else 'Nej'}"
            ]
            return {
                "job_id": job_id, "ext": "stl",
                "model_url": f"/files/{job_id}.stl",
                "scad_url": f"/files/{job_id}.scad",
                "scad_code": scad, "dfm_notes": notes,
                "params": extract_params(scad),
                "validation": {"findings": info.get("findings", []), "geometry_hash": info.get("geometry_hash", job_id)}
            }
        else:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img.thumbnail((1400, 1400))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            b64 = base64.b64encode(buf.getvalue()).decode()
            img_contents.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    specs = f"Skydelaere ydre maal: {cal_outer or 'ikke angivet'}, hul/aksel: {cal_hole or 'ikke angivet'}. Beskrivelse: {prompt}.{mesh_summary}"
    sys_prompt = "Du er senior reverse-engineering maskiningenioer i OpenSCAD (2021.01). Rekonstruer en ren, parametrisk OpenSCAD-model i mm ud fra billeder, STL-maal og skydelaere-data. Brug KUN basale primitiver (cube, cylinder, sphere, linear_extrude, union, difference, hull, translate, rotate) og engelske variabelnavne med Customizer-kommentarer oeverst og $fn=32;. Returner KUN OpenSCAD-koden."
    async with httpx.AsyncClient(timeout=50) as client:
        if img_contents:
            payload = {"model": "meta-llama/llama-4-scout-17b-16e-instruct", "temperature": 0.2, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": [{"type": "text", "text": f"DFM: {dfm_method}, Mode: {mode}. {specs}"}] + img_contents}]}
        else:
            payload = {"model": "openai/gpt-oss-120b", "temperature": 0.2, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": f"DFM: {dfm_method}, Mode: {mode}. {specs}"}]}
        r = await client.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json=payload)
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Groq reverse-fejl: {r.text}")
        scad = clean_scad(r.json()["choices"][0]["message"]["content"])
    try:
        return run_openscad(scad, mode, dfm_method)
    except HTTPException as e:
        healed = clean_scad(await auto_heal_scad(scad, f"Reverse Eng: {specs}\nFejl: {e.detail}"))
        return run_openscad(healed, mode, dfm_method)

@app.post("/api/sketch")
async def generate_sketch(request: Request, file: UploadFile = File(...), prompt: str = Form(""), dfm_method: str = Form("fdm"), mode: str = Form("3d")):
    check_auth(request)
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("INDSAET"):
        raise HTTPException(status_code=500, detail="GROQ_API_KEY mangler i /opt/openscad-cad/.env")
    img = Image.open(io.BytesIO(await file.read())).convert("RGB")
    img.thumbnail((1659, 1659))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()
    sys_prompt = "Du er maskiningenioer. Aflaes denne haandskitse/foto og skriv KUN ren parametrisk OpenSCAD-kode i mm med Customizer-variabler oeverst og $fn=32;. Ingen markdown."
    async with httpx.AsyncClient(timeout=45) as client:
        r = await client.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json={"model": "meta-llama/llama-4-scout-17b-16e-instruct", "temperature": 0.2, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": [{"type": "text", "text": f"DFM: {dfm_method}, Mode: {mode}. Noter: {prompt}"}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]})
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail=f"Vision fejl: {r.text}")
        scad = clean_scad(r.json()["choices"][0]["message"]["content"])
    return run_openscad(scad, mode, dfm_method)

@app.post("/api/render")
def render_code(req: RenderReq, request: Request):
    check_auth(request)
    return run_openscad(clean_scad(req.scad_code), req.mode, req.dfm_method)

@app.get("/files/{filename}")
def get_file(filename: str, request: Request):
    check_auth(request)
    if not re.match(r"^[a-f0-9]{10}\.(scad|stl|svg)$", filename):
        raise HTTPException(status_code=400, detail="Ugyldigt filnavn")
    p = FILES_DIR / filename
    if not p.exists():
        raise HTTPException(status_code=404, detail="Fil ikke fundet")
    return FileResponse(p, filename=filename)

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    ok = hmac.compare_digest(request.cookies.get("cad_session", ""), make_token())
    return HTMLResponse(Path("/opt/openscad-cad/index.html").read_text(encoding="utf-8").replace("__LOGGED_IN__", "true" if ok else "false"), headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"})

@app.get("/style.css")
def get_css():
    return FileResponse("/opt/openscad-cad/style.css", media_type="text/css")

@app.post("/api/cae")
def run_cae(req: CaeReq, request: Request):
    check_auth(request)
    if not re.match(r"^[a-f0-9]{10}$", req.job_id):
        raise HTTPException(status_code=400, detail="Ugyldigt job_id")
    stl = FILES_DIR / f"{req.job_id}.stl"
    if not stl.exists():
        raise HTTPException(status_code=404, detail="Generer en 3D STL-model foerst")
    return analyze_stl(str(stl), req.load_kg, req.material, req.dfm_method)

@app.post("/api/review")
def save_review(req: ReviewReq, request: Request):
    check_auth(request)
    if req.disposition not in ("accepted", "rejected", "modified"):
        raise HTTPException(status_code=400, detail="Ugyldig disposition")
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "job_id": req.job_id,
        "geometry_hash": req.geometry_hash,
        "rule_id": req.rule_id,
        "disposition": req.disposition,
        "note": req.note
    }
    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"ok": True, "logged": entry}

@app.post("/api/reinforce")
async def reinforce_part(req: ReinforceReq, request: Request):
    check_auth(request)
    if not GROQ_API_KEY:
        raise HTTPException(status_code=400, detail="GROQ_API_KEY mangler")
    prompt = (
        f"Denne OpenSCAD-del har en FEA-spaending paa {req.max_mpa} MPa og sikkerhedsfaktor FoS={req.fos}x ved {req.load_kg} kg last (flydegraense 50 MPa). "
        "Forstaerk konstruktionen strukturelt saa FoS bliver over 2.5x: oeg vaegtykkelse/pladetykkelse, og tilfoej trekantede forstaerkningsribber (gussets med hull()) i indvendige hjoerner og ved udkragninger uden at daekke skruehuller. "
        "Behold de parametriske Customizer-variabler oeverst og brug KUN gyldig OpenSCAD 2021-syntaks og engelske variabelnavne. Returner KUN OpenSCAD-koden.\n\n"
        + req.scad_code
    )
    async with httpx.AsyncClient(timeout=45) as c:
        r = await c.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}"}, json={
            "model": "openai/gpt-oss-120b",
            "temperature": 0.15,
            "messages": [{"role": "user", "content": prompt}]
        })
        if r.status_code != 200:
            raise HTTPException(status_code=500, detail=f"Groq fejl: {r.text}")
        scad = clean_scad(r.json()["choices"][0]["message"]["content"])
    try:
        return run_openscad(scad, "3d", req.dfm_method)
    except HTTPException as e:
        healed = clean_scad(await auto_heal_scad(scad, str(e.detail)))
        try:
            return run_openscad(healed, "3d", req.dfm_method)
        except HTTPException:
            fb = "$fn=32;\nwidth = 80; // [20:1:250]\nheight = 100; // [20:1:250]\ndepth = 45; // [15:1:200]\nwall = 7; // [2:0.5:20]\nrib_thick = 8; // [2:0.5:20]\nunion(){\n  cube([width,wall,height]);\n  cube([width,depth,wall]);\n  hull(){\n    translate([10,wall,0]) cube([rib_thick,1,height*0.7]);\n    translate([10,depth*0.8,0]) cube([rib_thick,1,wall]);\n  }\n  hull(){\n    translate([width-10-rib_thick,wall,0]) cube([rib_thick,1,height*0.7]);\n    translate([width-10-rib_thick,depth*0.8,0]) cube([rib_thick,1,wall]);\n  }\n}"
            return run_openscad(fb, "3d", req.dfm_method)

class WeightOptReq(BaseModel):
    job_id: str
    scad_code: str = ""
    cell_size: float = 8.0
    wall_mm: float = 0.8
    shell_mm: float = 1.5
    dfm_method: str = "dmls_brass"

@app.post("/api/optimize-weight")
def optimize_weight(req: WeightOptReq, request: Request):
    check_auth(request)
    if not re.match(r"^[a-f0-9]{10}$", req.job_id):
        raise HTTPException(status_code=400, detail="Ugyldigt job_id")
    src_stl = FILES_DIR / f"{req.job_id}.stl"
    if not src_stl.exists():
        raise HTTPException(status_code=404, detail="Generer eller upload en 3D-model foerst")
    info_before = analyze_stl(str(src_stl), load_kg=5.0, material="BRASS", dfm_method="dmls_brass")
    tris = load_stl_tris(str(src_stl))
    if tris.size == 0:
        raise HTTPException(status_code=400, detail="Ugyldig STL-geometri")
    pts = tris.reshape(-1, 3)
    bmin, bmax = pts.min(axis=0), pts.max(axis=0)
    dx, dy, dz = bmax - bmin
    if min(dx, dy, dz) < 4.5 or info_before["min_wall_mm"] < 4.0:
        raise HTTPException(status_code=400, detail=f"Emnet er for tyndt ({info_before['min_wall_mm']} mm) til 1,5 mm skal + gitter.")
    cx, cy = (bmin[0] + bmax[0]) / 2.0, (bmin[1] + bmax[1]) / 2.0
    ox = dx * 0.22
    opt_scad = f"""// Vaegtoptimeret til DMLS Messing
shell_thick = {req.shell_mm}; // [1.0:0.1:3.0]
cell_pitch = {min(req.cell_size, max(4.5, round(min(dx, dy, dz) * 0.45, 1)))}; // [4.0:0.5:14.0]
strut_thick = {max(req.wall_mm, 0.8)}; // [0.8:0.1:2.0]
drain_dia = 4.5; // [4.0:0.5:8.0]
module base_part() {{ import("{req.job_id}.stl", convexity=10); }}
module inner_void() {{
  minkowski() {{
    difference() {{
      translate([{bmin[0]-3}, {bmin[1]-3}, {bmin[2]-3}]) cube([{dx+6}, {dy+6}, {dz+6}]);
      base_part();
    }}
    sphere(r=shell_thick, $fn=10);
  }}
}}
module self_supporting_lattice() {{
  intersection() {{
    difference() {{ base_part(); inner_void(); }}
    union() {{
      for (x = [{bmin[0]} : cell_pitch : {bmax[0]}])
        for (z = [{bmin[2]} : cell_pitch : {bmax[2]}]) {{
          translate([x, {cy}, z]) rotate([0, 45, 0]) cube([strut_thick, {dy+10}, strut_thick], center=true);
          translate([x, {cy}, z]) rotate([0, -45, 0]) cube([strut_thick, {dy+10}, strut_thick], center=true);
        }}
      for (y = [{bmin[1]} : cell_pitch : {bmax[1]}])
        for (z = [{bmin[2]} : cell_pitch : {bmax[2]}]) {{
          translate([{cx}, y, z]) rotate([45, 0, 0]) cube([{dx+10}, strut_thick, strut_thick], center=true);
          translate([{cx}, y, z]) rotate([-45, 0, 0]) cube([{dx+10}, strut_thick, strut_thick], center=true);
        }}
    }}
  }}
}}
difference() {{
  union() {{
    intersection() {{ base_part(); inner_void(); }}
    self_supporting_lattice();
  }}
  translate([{cx - ox}, {cy}, {bmin[2] - 0.5}]) cylinder(d=drain_dia, h=shell_thick + 4.0, $fn=20);
  translate([{cx + ox}, {cy}, {bmin[2] - 0.5}]) cylinder(d=drain_dia, h=shell_thick + 4.0, $fn=20);
}}
"""
    res = run_openscad(opt_scad, "3d", "dmls_brass")
    out_stl = FILES_DIR / f"{res['job_id']}.stl"
    info_after = analyze_stl(str(out_stl), load_kg=5.0, material="BRASS", dfm_method="dmls_brass")
    saved_g = round(info_before["mass_g"] - info_after["mass_g"], 1)
    saved_pct = round((saved_g / max(info_before["mass_g"], 0.1)) * 100, 1)
    res["dfm_notes"].insert(0, f"Messing (DMLS): Vaegt reduceret fra {info_before['mass_g']} g til {info_after['mass_g']} g (-{saved_g} g / -{saved_pct}%)")
    return res
