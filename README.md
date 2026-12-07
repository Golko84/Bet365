# EuroStats Pro — Motor de Estadísticas y Picks de Fútbol Europeo

Repositorio automatizado para `Golko84/Bet365`.

## Estructura
- `scripts/01_ingest_history.py`: Descarga histórica masiva de ligas europeas (Top 5 + Países Bajos, Bélgica, Escocia, Portugal, Turquía, Grecia).
- `scripts/02_daily_update.py`: Sincronización diaria de ligas nórdicas/centro-europeas (Dinamarca, Suiza, Austria, Noruega, Suecia), ClubElo diario y calendario ESPN.
- `scripts/03_quant_engine.py`: Modelo cuantitativo Poisson + Elo para calcular probabilidades y seleccionar picks diarios.
- `scripts/04_qa_validator.py`: Validador de integridad de datos.
- `docs/index.html`: Aplicación web móvil lista para publicar con GitHub Pages.
- `.github/workflows/daily_etl.yml`: Robot automático diario (05:00 CET).
