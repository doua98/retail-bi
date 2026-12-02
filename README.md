# retail-bi

Pipeline BI Online Retail : Bronze -> Silver -> Gold (étoile) -> SQLite -> tests.

## Lancer
    uv sync
    uv run python src/pipeline.py      # code de sortie 0 = OK, 1 = échec
    uv run pytest -q                   # tests seuls

`data/` est dans .gitignore : le premier lancement télécharge le jeu de données (UCI, CC BY 4.0).

## Structure
- `src/config.py` chemins et seuils · `src/etl.py` Bronze -> Silver
- `src/warehouse.py` étoile + SQLite · `src/pipeline.py` orchestration, journal, volumes
- `tests/` règles de qualité · `logs/pipeline.log` journal rotatif

## Planification (Windows)
    schtasks /Create /SC DAILY /ST 02:00 /TN "retail-bi-pipeline" /TR "cmd /c cd /d C:\chemin\retail-bi && uv run python src\pipeline.py"
