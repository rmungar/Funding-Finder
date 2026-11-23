# Instrucciones de ejecución

## Requisitos

- Windows con PowerShell
- Python 3.11 o 3.12
- Acceso a Internet para consultar las API públicas

## Preparar el entorno virtual

Desde la carpeta `AI-Agents-For-Founders-Challenge`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Activa `.venv` cada vez que abras una terminal nueva. La activación también
permite que los scripts encuentren el comando `dbt`.

## Configuración

Los valores predeterminados guardan cada fuente en su propio archivo DuckDB:

- BDNS: `data/bdns.duckdb`
- EU Funding & Tenders: `data/eu_funding.duckdb`

Para cambiar las rutas, añade estas variables a `.env`:

```dotenv
BDNS_DUCKDB_PATH=data/bdns.duckdb
EU_FUNDING_DUCKDB_PATH=data/eu_funding.duckdb
BDNS_DBT_DIR=src/funding_finder/dbt
```

La clave pública de la API europea usa `SEDIA` por defecto; no hace falta
configurar credenciales para estas consultas.

## Ejecutar la ingesta BDNS

```powershell
python run_weekly.py
```

El script carga BDNS en `data/bdns.duckdb` y ejecuta los modelos dbt de BDNS.
Opciones disponibles:

```powershell
python run_weekly.py --max-items 20
python run_weekly.py --initial-date 2025-01-01 --max-items 20
python run_weekly.py --skip-dbt
python run_weekly.py -v
```

`--max-items` sirve para hacer una prueba limitada. `--initial-date` establece
la fecha inicial para la primera carga; las ejecuciones posteriores usan el
estado guardado por dlt. `--skip-dbt` carga los datos sin transformar.

## Ejecutar la ingesta EU Funding & Tenders

```powershell
python run_eu_weekly.py
```

El script carga los resultados en `data/eu_funding.duckdb` y ejecuta solo el
modelo dbt y las pruebas de fuente de EU. Opciones disponibles:

```powershell
python run_eu_weekly.py --max-items 20
python run_eu_weekly.py --max-items 20 --page-size 10
python run_eu_weekly.py --skip-dbt
```

Las búsquedas a la API europea son de solo lectura. dlt consolida los resultados
únicamente en el DuckDB local.

## Datos resultantes

- BDNS se almacena en el esquema `raw_bdns`; sus modelos dbt son exclusivos de
  `run_weekly.py`.
- EU Funding & Tenders se almacena en `raw_eu_funding.opportunities`; el modelo
  `staging.stg_eu_opportunities` se construye con `run_eu_weekly.py`.
- Cada script usa su propio archivo DuckDB y no procesa los modelos de la otra
  fuente.
