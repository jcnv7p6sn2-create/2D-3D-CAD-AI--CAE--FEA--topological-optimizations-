# 3D-DFM CAD/CAE AI

Et web-baseret parametrisk CAD-, CAE- og Design for Manufacturing (DFM)-værksted til hurtig 3D-modellering, reverse engineering, strukturel FEA-forstærkning og vægtoptimering til lasersintring i metal (DMLS).

## Hovedfunktioner

• Multi-modal CAD-generering: Opret parametriske 3D-modeller (.STL) og 2D-skærefiler (.SVG) ud fra tekstbeskrivelser, målfastlægning (Mating), skydelære-mål, håndskitser/fotos eller Pixel/ASCII-gitter.
• Reverse Engineering (.STL & Foto): Indlæs eksisterende .STL-filer 1:1 med automatisk opmåling af dimensioner, volumen, godstykkelse og topologi.
• Level-A Deterministisk Geometri- & DFM-validering:
	• Automatisk kontrol af vandtæthed (GEOM-001), degenererede trekanter (GEOM-002), normalretning (GEOM-003), byggemål (DFM-DIM-001/002) og minimum godstykkelse (DFM-WALL-001).
	• Understøtter procesregler for FDM 3D-print, Laserskæring (2D), CNC-fræsning og DMLS Messing (Lasersintring).
	• Sporbar audit-logning af ingeniørgodkendelser (/api/review) med SHA-256 geometri-hash.
• CAE Spændingsanalyse (FEA) & Auto-forstærkning: Beregner spænding (MPa) og sikkerhedsfaktor (FoS) under last og tilføjer automatisk forstærkningsribber (gussets) og øget godstykkelse ved FoS < 2.5.
• Vægtoptimering til DMLS Messing (3D Gyroid-gitter):
	• Bevarer en solid 1,5 mm yderskal og udfylder større sammenhængende indre rum (styret af volumenprocent-slider) med en selvbærende 3D Gyroid-gitterstruktur (>= 0,8 mm vægtykkelse).
	• Borer automatisk Ø 4,5 mm drænhuller i bunden af hvert gitterrum til udtømning af løst metalpulver.
	• Eksporterer farvekodet .STL (messing yderskal, SolidWorks-blå hulrumsvægge og smaragdgrønt gitter).
• Interaktivt SolidWorks-inspireret 3D-værksted: Understøtter Trackball-kamera, 3D-mus (WebHID), PBR-metalbelysning samt realtids tværsnit langs X-, Y- og Z-plan (0–100%).

## Teknisk Arkitektur

• Backend: Python, FastAPI, NumPy, Pillow, OpenSCAD CLI.
• Frontend: Vanilla HTML5/CSS3, Three.js (STLLoader, TrackballControls, lokal clipping).
• Valideringsramme: Bygget efter struktureret Level-A/B/C valideringsplan med deterministiske regel-tjek og obligatorisk menneskelig ingeniørgennemgang (human-in-the-loop).

Installation og Kørsel

1. Krav på server: Python 3.10+, openscad CLI installeret i PATH samt numpy, fastapi, uvicorn, httpx, pillow og python-dotenv.
2. Konfiguration: Opret .env i rodmappen med GROQ_API_KEY, CAD_PASSWORD og SECRET_KEY.
3. Start server:
   ```bash
   uvicorn main:app --host 127.0.0.1 --port 8080
   ```


Lavet med Google Gemini og kører på Google Ubuntu Cloud