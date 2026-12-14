# Instrucciones de ejecución — ingesta de datos

Guía rápida en español para cargar convocatorias en local. La referencia
canónica, con el pipeline del agente y el RAG, es
[`docs/documentation/SETUP.md`](docs/documentation/SETUP.md).

> **Última revisión:** 12 de diciembre de 2026. Las versiones anteriores
> mencionaban `run_eu_weekly.py` y una base de datos por fuente; ambos ya no
> existen. Ahora hay un único script (`run_weekly.py`) y un único DuckDB.

## Requisitos

- Python 3.11 o superior (probado en 3.12 y 3.14).
- Git.
- Acceso a Internet para consultar las APIs públicas.
- No hacen falta credenciales: BDNS, EU Funding & Tenders y las ayudas
  francesas se consultan con endpoints públicos.

## Preparar el entorno virtual

Linux / macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Activa `.venv` cada vez que abras una terminal nueva. La activación también
permite que los scripts encuentren el comando `dbt`.

## Configuración

Todo se guarda en **un único archivo DuckDB** (`data/funding.duckdb` por
defecto). Las rutas y ventanas de carga se pueden cambiar en `.env`:

```dotenv
# Rutas (opcionales)
FUNDING_DUCKDB_PATH=data/funding.duckdb
FUNDING_DBT_DIR=src/dbt
DLT_PIPELINES_DIR=.dlt_pipelines

# Ventana de la primera carga (por defecto: últimos 3 meses)
FUNDING_INITIAL_DATE=2025-01-01
BDNS_INITIAL_DATE=2025-01-01
EU_INITIAL_DATE=2025-01-01
FR_INITIAL_DATE=2025-01-01

# Límites opcionales
INGESTION_MAX_ITEMS=100
INGESTION_RATE_LIMIT=9
```

Todos los valores tienen un default en [`src/config.py`](src/config.py).

## Ejecutar la ingesta

```bash
python run_weekly.py
```

El script carga las tres fuentes (`bdns`, `eu`, `fr`), ejecuta los modelos dbt y
escribe un manifiesto de la ejecución. Opciones:

```bash
python run_weekly.py --sources eu,fr          # solo dos fuentes
python run_weekly.py --max-items 20           # prueba limitada
python run_weekly.py --initial-date 2025-01-01
python run_weekly.py --page-size 50
python run_weekly.py --skip-dbt               # carga en crudo, sin transformar
python run_weekly.py -v                       # log detallado
```

Códigos de salida:

| Código | Significado |
|---:|---|
| `0` | Todo correcto. |
| `3` | Ingesta parcial: alguna fuente falló, pero el mart se construyó con las demás. |
| `1` | No se pudo ingestar ninguna fuente. |
| `2` | La ingesta terminó, pero dbt falló (o no llegó a ejecutarse). |

`--max-items` se queda con los registros más recientes de cada fuente y sirve
para validar el flujo sin esperar la carga completa. `--initial-date` solo
afecta a la primera carga; las siguientes usan el estado de dlt.

## Datos resultantes

- `raw_bdns`: convocatorias del BDNS (España).
- `raw_eu_funding.opportunities`: EU Funding & Tenders.
- `raw_fr_aides`: ayudas francesas.
- `marts.dim_opportunity`: tabla canónica que consumen el RAG y el agente.
- `data/ingestion_runs/latest.json`: manifiesto con estado por fuente, resultado
  de dbt y un pequeño informe de calidad.

Las búsquedas a las APIs son de solo lectura. dlt consolida los resultados
únicamente en el DuckDB local. `data/` está ignorado por git.

## Después de la ingesta

Reconstruye el índice RAG para que el agente vea las convocatorias nuevas:

```bash
python -m src.rag.cli ingest --rebuild
python -m src.rag.cli stats
```

Y ejecuta el agente en modo RAG:

```bash
RAG_AGENT_ENABLED=1 python -m agent.cli run --profile profile.json --pause
```

En PowerShell:

```powershell
$env:RAG_AGENT_ENABLED = "1"
python -m agent.cli run --profile profile.json --pause
```

El detalle de la capa RAG está en [`docs/rag.md`](docs/rag.md).
