# 3D-DFM CAD/CAE/CAM AI Workbench (Level A–E)

Et komplet browserbaseret ingeniør- og produktionsværksted til parametrisk 3D/2D CAD, Reverse Engineering, DFM-validering, FEA-spændingsanalyse, DMLS-gitteroptimering og CAM-klargøring.

---

## Arkitektur & Funktionsniveauer (Level A → Level E)

### Level-A: Deterministisk Geometri- & DFM-Validering (`cae.py`)
* **Topologi & Vandtæthed:** Kontrollerer lukkede skaller (`GEOM-001`), degenererede trekanter (`GEOM-002`) og normalretning (`GEOM-003`).
* **Processpecifik DFM:** Validerer godstykkelse (`DFM-WALL-001`) og byggevolumen (`DFM-DIM-001/002`) for **FDM 3D-print**, **2D Laserskæring (SVG)**, **CNC-fræsning** og **DMLS Messing**.

### Level-B: Syntetiske Benchmarks & Regressionstest (`test_level_b.py`)
* Indbygget benchmark-suite med **5 deterministiske testcases (`LB-01` til `LB-05`)**, som verificerer vandtæthed, åbne skaller, omvendte normaler, DMLS minimumsvæg (`0,8 mm`) og strukturel sikkerhedsfaktor (`FoS`).

### Level-C: Produktionscertifikat & Audit Trail
* **1-sides A4 PDF-certifikat:** Genererer live 3D-screenshot, dimensioner, volumen/masse, `FoS`, Level-A/B status og digital ingeniørsignatur.
* **Audit Log (`audit_reviews.jsonl`):** Sporbar logning af ingeniørens godkendelser knyttet til geometriens SHA-256 hash.

### Level-D: Runtime Watchdog, PLC Interlocks & Multi-Provider AI Router (`main.py`)
* **IEC 61131-3 Ladder Debug Console:** Realtidsovervågning af API, OpenSCAD CLI, mesh-lås og fri diskplads (`RUN [OK]`).
* **Multi-Provider AI Router + Connection Pooling:** Asynkron `HTTP_CLIENT` pool med automatisk fallback mellem **Google Gemini**, **Groq Cloud (5-modellers kæde)** og **OpenRouter Free**.
* **Geometrisk Samling & Detaljering:** Deterministisk NumPy-samling af svævende dele (`0,0 mm` kant-til-kant eller **Gyldent Snit Overlap `φ = 1,618 mm`**), *Enhanced CAD AI* og *Ultra Detail*.

### Level-E: Manufacturing, CAM & Værkstedseksport
* **6-vejs Auto-Orientering (`/api/level-e-orient`):** Evaluerer `±X, ±Y, ±Z` byggevinkler for mindst overhæng (`> 45°`), lavest Z-højde og størst kontaktflade mod byggepladen.
* **DKK Lommeregner (`/api/level-e-quote`):** Beregner materiale (gram), maskintid (minutter) og estimeret stykpris i **DKK** for FDM (PLA/PETG), CNC (Alu 6061) og DMLS (Messing).
* **1-kliks `.zip` Produktionspakke (`/api/level-e-package/{job_id}`):** Samler færdig `.stl`, parametrisk `.scad`, Level-C certifikat, Level-E manifest og værksteds-README i én `.zip`-fil.

---

## Teknisk Stack
* **Backend:** Python 3, FastAPI, Uvicorn, NumPy, HTTPX (Connection Pool), Pillow, OpenSCAD CLI (`2021.01`).
* **Frontend:** HTML5, SolidWorks-inspireret CSS, Three.js (Trackball 3D, X/Y/Z tværsnit, FEA-heatmap), WebHID 3D-mus og jsPDF.
* **Drift:** Linux `systemd` (`openscad-cad.service`) bag Nginx reverse proxy.
