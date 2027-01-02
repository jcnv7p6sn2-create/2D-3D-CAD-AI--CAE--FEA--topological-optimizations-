# 3D-DFM CAD/CAE/CAM AI Workbench (Level A-I)

> **Live Værksted (HTTPS/SSL):** [https://3dcadai.chickenkiller.com/](https://3dcadai.chickenkiller.com/) *(Level A-I CAD/CAE/CAM AI Workbench)*

Velkommen til **3D-DFM CAD/CAE/CAM AI Workbench** – et komplet, browserbaseret ingeniør- og produktionsværksted, der kombinerer generativ AI, parametrisk 3D/2D CAD (OpenSCAD), deterministisk geometri- og DFM-validering, FEA-spændingsanalyse, DMLS-gitteroptimering og CAM-klargøring til værkstedet.

Platformen er bygget til at være **hurtig, sporbar og produktionssikker**: AI'en hjælper med at tegne og forfine emner på få sekunder, mens deterministiske matematiske regler (NumPy) altid kontrollerer vandtæthed, godstykkelse, sikkerhedsfaktor og sikkerhed mod fejl.

---

## Hvad kan værkstedet? (De 9 ingeniørniveauer: Level A - Level I)

Systemet er opbygget i ni sammenhængende lag, der følger et mekanisk emne fra første idé til færdig produktionspakke:

### Level A – Deterministisk Geometri- & DFM-validering (`cae.py`)
Før et emne kan bruges til noget som helst, kontrollerer systemet selve 3D-geometrien matematisk:
* **Topologi og vandtæthed:** Tjekker at modellen er en lukket, vandtæt skal (`GEOM-001`), ikke har tomme eller flade trekanter (`GEOM-002`) og har korrekte overfladenormaler (`GEOM-003`).
* **Processpecifik DFM (Design for Manufacturing):** Kontrollerer automatisk minimum godstykkelse (`DFM-WALL-001`) og byggevolumen (`DFM-DIM-001/002`) tilpasset den valgte fremstillingsmetode:
  * **FDM 3D-print** (min. `1,2 mm` væg, `45°` overhængsgrænse)
  * **2D Laserskæring** (eksport til `.SVG` med kerf-vejledning)
  * **CNC-fræsning** (min. `1,0 mm` væg og indvendig fræserradius)
  * **DMLS Messing** (min. `0,8 mm` væg til direkte metallisk lasersintring)

### Level B – Syntetiske Benchmarks & Regressionstest (`test_level_b.py`)
For at sikre at beregningsmotoren altid regner rigtigt, indeholder systemet **5 indbyggede syntetiske testcases (`LB-01` til `LB-05`)**, som tester:
1. Vandtæt massiv messingklods (skal bestå med `0` kritiske fejl og præcis masse).
2. Åben skal med manglende side (skal fange `GEOM-001`).
3. Omvendte overfladenormaler (skal fange `GEOM-003`).
4. For tynd væg i DMLS Messing (`0,5 mm < 0,8 mm`, skal fange `DFM-WALL-001`).
5. Høj belastning på slankt emne (skal fange kritisk sikkerhedsfaktor `CAE-FOS-001`).

### Level C – Produktionscertifikat & Sporbarhed (Audit Trail)
Når emnet er analyseret og godkendt, kan ingeniøren udskrive et **1-sides A4 PDF-produktionscertifikat** direkte fra browseren:
* Indeholder et live 3D-screenshot af emnet, nøjagtige ydre mål (`mm`), volumen (`cm³`), vægt (`g`), sikkerhedsfaktor (`FoS`), SHA-256 geometri-hash og digital signatur.
* Alle godkendelser og afvisninger logges løbende i `audit_reviews.jsonl`, så hver ændring kan spores tilbage til den nøjagtige geometri-hash.

### Level D – Runtime Watchdog, PLC Interlocks & Multi-Provider AI Router (`main.py`)
Under motorhjelmen overvåger systemet sig selv i realtid:
* **IEC 61131-3 Ladder Debug Console:** Viser live driftstatus (`RUN [OK]`) for API, OpenSCAD CLI, mesh-lås og fri diskplads.
* **Multi-Provider AI Router med Connection Pooling:** Genbruger HTTPS-forbindelser (`HTTP_CLIENT`) for minimal svartid og skifter automatisk mellem **Google Gemini**, **Groq Cloud (5-modellers kæde)** og **OpenRouter Free**, hvis en udbyder er optaget.
* **Geometrisk samling og detaljering:** Samler svævende dele deterministisk med NumPy (enten kant-til-kant `0,0 mm` eller med **Gyldent Snit Overlap `φ = 1,618 mm`**) og tilbyder AI-forfining (*Enhanced CAD AI* og *Ultra Detail*).

### Level E – Manufacturing, CAM & Værkstedseksport
Gør 3D-modellen klar til selve produktionsgulvet:
* **6-vejs Auto-Orientering (`/api/level-e-orient`):** Roterer emnet i alle 6 ortogonale retninger (`+Z, -Z, +X, -X, +Y, -Y`) og vælger automatisk den byggevinkel, der giver færrest overhæng (`> 45°`), lavest Z-højde og størst kontaktflade mod byggepladen.
* **DKK Lommeregner (`/api/level-e-quote`):** Beregner materialeforbrug i gram, maskintid i minutter og estimeret stykpris i **DKK** for både FDM (PLA/PETG), CNC (Aluminium 6061) og DMLS (Messing).
* **1-kliks `.zip` Produktionspakke (`/api/level-e-package/{job_id}`):** Samler den færdige `.stl`, parametriske `.scad`, Level-C certifikat, Level-E JSON-manifest og en læsbar `README_VAERKSTED.txt` i én samlet `.zip`-fil.

### Level F – Metrics, Release-Gate & Adversarial Security Suite
Systemets øverste kvalitets- og sikkerhedskontrol (`GET /api/level-f-audit`):
* **Release-Gate KPI'er:** Beregner automatisk **Severe-Defect Recall (krav ≥ 95 %)**, **Precision (krav ≥ 90 %)**, **F1-score** og **False Positives pr. valid model (krav ≤ 0,5)** via en fuld Confusion Matrix (`TP, TN, FP, FN`).
* **Adversarial & Prompt-Injection Sikkerhedstests:** Tester automatisk at korrupte/afkortede STL-filer afvises sikkert (`ADV-01`), at ekstremt tynde vægge på `0,05 mm` blokeres (`ADV-02`), og at skjult prompt injection i OpenSCAD-kommentarer eller filnavne neutraliseres (`ADV-03`).

### Level G – Side-om-Side Model- & DFM-Sammenligning
* **Visuel & Teknisk Sammenligning:** Sammenlign to iterationer eller DFM-varianter direkte op mod hinanden med nøgletal for volumen, vægt, overhæng og sikkerhedsfaktor (`FoS`).

### Level H – Automatisk Spor A/B Demo & Agentisk Browsing (`llms.txt` / `ard.json`)
* **1-kliks Spor A/B Live-Demo:** Indlæser automatisk reference-geometri (`2x4.stl`) og demonstrerer fuldt workflow på tværs af parametrisk CAD og reverse engineering.
* **Agentic Browsing & SEO (Lighthouse 100/100):** Eksponerer maskinlæsbar dokumentation via `/llms.txt` og `/.well-known/ard.json` (ARD v0.91).

### Level I – Interaktiv 3D-Skydelære, 2D SVG-Arbejdstegning & Mobil CAD-UI
* **3D Punkt-til-Punkt Skydelære (mm):** Integreret Three.js raycaster med orange latch-tilstand til præcis udmåling af direkte afstand samt `ΔX`, `ΔY` og `ΔZ` mellem to valgte punkter direkte på 3D-emnet.
* **2D Ortogonal Arbejdstegning (`.SVG`):** Automatisk generering af målsatte `TOP (XY)`, `FRONT (XZ)` og `SIDE (YZ)` projektioner (`GET /api/level-i-2d-svg/{job_id}`) med ISO 2768-m toleranceblok til laserskærer, CNC og værkstedsmappe.
* **Responsiv Mobil CAD-Brugerflade (iOS/Android):** 1:1 uforvrænget Retina-viewport i både portræt og landscape, 1-finger touch-panning, sammenklappelig top-minibjælke (`▼ Værktøjer`), pop-in `☰ Featuretræ` og groft 10 mm CAD-gulvgitter.

---

## Sådan arbejder du i værkstedet (Trin for trin)

Brugerfladen er delt op i to hovedspor øverst til venstre:

### Spor A: Design et nyt emne fra bunden (AI / Skitse / Pixelart)
1. **Beskriv eller tegn:** Vælg **Mating**, **Skydelære**, **Skitse/Foto** (upload en håndskitse) eller **Pixel/ASCII**, og klik på **Generér CAD**.
2. **Tilpas mål:** Brug skyderne under *Parametriske Mål (mm)* i venstre panel til at ændre længde, bredde, højde eller hulstørrelse i realtid.
3. **Saml og forfin:** Klik på **Saml** eller **Gyldent Snit Overlap (φ)** hvis emnet har adskilte dele, eller brug **Enhanced CAD AI** / **Ultra detaljegrad** for blødere overgange.
4. **Klargør og eksportér:** Kør **Auto-Orienter (6-vejs)**, tjek prisen i **DKK Lommeregner**, og hent hele pakken med **Download .ZIP** eller **Level-C Rapport**.

### Spor B: Reverse Engineering & DMLS Messing-letvægtsoptimering
1. **Upload eksisterende fil:** Gå til fanen **Reverse Eng.** og upload en eksisterende `.stl`-fil (eller op til 3 fotos med skydelæremål).
2. **Luk hulrum (valgfrit):** Klik på **Fyld massiv (Solid)** hvis modellen har indvendige hulrum, du vil gøre massive før gitteroptimering.
3. **Optimer til DMLS Messing:** Klik på **Optimer for vægt (Messing)**. Systemet udhuler emnet med en `1,5 mm` yderskal, fylder kernen med et selvbærende **3D Gyroid-gitter (`≥ 0,8 mm`)** og tilføjer to `Ø 4,5 mm` drænhuller i bunden til metalpulver.
4. **Inspicér indvendigt:** Slå **Snit: Til** til i topbaren og træk i **Snitdybde (%)** langs X-, Y- eller Z-planet for at se gitterstrukturen indvendigt.

---

## Oversigt over API-endpoints

| Metode | Endpoint | Beskrivelse |
| :--- | :--- | :--- |
| `POST` | `/api/login` | Logger ind og udsteder sikker `HttpOnly` session-cookie |
| `POST` | `/api/generate` | Genererer parametrisk OpenSCAD + STL/SVG ud fra tekst eller ASCII-gitter |
| `POST` | `/api/reverse` | Indlæser eksisterende `.stl` 1:1 eller rekonstruerer CAD ud fra fotos/mål |
| `POST` | `/api/sketch` | Omsætter håndskitse eller foto til parametrisk OpenSCAD |
| `POST` | `/api/render` | Genberegner 3D/2D-geometri ved ændring af skydere eller OpenSCAD-kode |
| `POST` | `/api/cae` | Kører Level-A geometri-tjek og FEA-spændingsanalyse (`MPa` og `FoS`) |
| `POST` | `/api/reinforce` | Forstærker svage emner automatisk (`FoS > 1.0`) |
| `POST` | `/api/merge-floating` | Samler svævende STL-dele (`0,0 mm` eller `1,618 mm` gyldent snit) |
| `POST` | `/api/fill-solid` | Lukker indvendige hulrum i en STL massivt |
| `POST` | `/api/optimize-weight` | Genererer DMLS Messing 3D Gyroid-kerne med drænhuller |
| `GET` | `/api/level-b` | Kører de 5 syntetiske Level-B benchmarks |
| `POST` | `/api/level-c-report` | Opretter og gemmer Level-C produktionscertifikat (JSON + PDF) |
| `GET` | `/api/level-d` | Returnerer Level-D PLC Watchdog og systemstatus |
| `POST` | `/api/level-e-orient` | Finder den optimale byggevinkel blandt 6 ortogonale retninger |
| `POST` | `/api/level-e-quote` | Beregner maskintid, vægt og pris i DKK for FDM, CNC og DMLS |
| `GET` | `/api/level-e-package/{job_id}` | Downloader komplet `.zip` værkstedspakke |
| `GET` | `/api/level-f-audit` | Kører Level-F Release-Gate KPI'er og Adversarial Security Suite |
| `GET` | `/api/level-i-2d-svg/{job_id}` | Genererer ortogonal 2D teknisk `.SVG`-arbejdstegning (`XY / XZ / YZ`) |
| `GET` | `/api/benchmark-speed` | Måler svartider for OpenSCAD CLI, NumPy og AI-forbindelsespool |

---

## Teknisk stack & Drift

* **Backend:** Python 3, FastAPI, Uvicorn, NumPy, HTTPX (Connection Pool), Pillow, OpenSCAD CLI (`2021.01`).
* **Frontend:** HTML5, SolidWorks-inspireret CSS (`style.css`), Three.js (Trackball 3D, X/Y/Z tværsnit, FEA-heatmap), WebHID 3D-mus og jsPDF.
* **Drift & Overvågning:** Kører som Linux `systemd`-tjeneste (`openscad-cad.service`) bag Nginx reverse proxy.
* **Se seneste applikationslog på serveren:**
  ```bash
  sudo journalctl -u openscad-cad -n 25 --no-pager
  ```
