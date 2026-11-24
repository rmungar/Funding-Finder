# Instrucciones de ejecución

Alcance actual: **A + B**.

- **A**: endurecer los conectores y la ingesta (errores por fuente, frescura,
  estados, ventana temporal, manifiesto de ejecución).
- **B**: modelo canónico + DuckDB real integrada en el agente (una sola base,
  `data/funding.duckdb`, y modo demo separado).

La fase **C** (descarga y lectura de PDFs / bases reguladoras) **no** está
incluida todavía. El modelo `marts.dim_opportunity_document` existe vacío para
dejar preparado el contrato.

## 1. Requisitos

- Windows con PowerShell (los comandos también funcionan en macOS/Linux).
- Python 3.11 o superior. Probado con Python 3.14.9.
- Acceso a Internet para las APIs y el CSV públicos.
- `dbt` disponible en el PATH (lo instala `dbt-duckdb`).

## 2. Preparar el entorno

Desde la carpeta del proyecto:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Activa `.venv` en cada terminal nueva.

## 3. Configuración

Todo se guarda en **una única base DuckDB**: `data/funding.duckdb`.

Variables principales (todas opcionales):

```dotenv
# Base de datos y dbt
FUNDING_DUCKDB_PATH=data/funding.duckdb
FUNDING_DBT_DIR=src/funding_finder/dbt

# Ventana de la primera carga
# BDNS: 6 meses por defecto (cada convocatoria pide un detalle)
# BDNS_INITIAL_DATE=2026-05-23
# Francia: 24 meses por defecto (un único CSV)
# FR_INITIAL_DATE=2024-11-23

# Frescura: filas no vistas en N días se ocultan al agente
FUNDING_STALE_AFTER_DAYS=30

# Número máximo de oportunidades que devuelve el agente
FUNDING_AGENT_RESULT_LIMIT=25

# BDNS
BDNS_BASE_URL=https://www.infosubvenciones.es/bdnstrans/api
INGESTION_RATE_LIMIT=5

# EU Funding & Tenders
EU_FUNDING_API_KEY=SEDIA
EU_INCLUDE_TENDERS=false
EU_STATUSES=31094501,31094502

# Datos de Francia (mirror open data de data.gouv.fr)
FR_AIDES_BASE_URL=http://data.cquest.org/dge_aides_entreprises

# Modo demo por defecto en la interfaz (false = datos reales)
FUNDING_FINDER_DEMO_MODE=false
```

`BDNS_DUCKDB_PATH` y `BDNS_DBT_DIR` se siguen aceptando como compatibilidad,
pero lo nuevo usa `FUNDING_DUCKDB_PATH` y `FUNDING_DBT_DIR`.

## 4. Ingesta manual

El proyecto no tiene planificador: la ingesta se lanza a mano.

```powershell
# Todas las fuentes (BDNS 6 meses + EU actual + Francia 24 meses)
python run_weekly.py

# Primera validación: 100 elementos por fuente
python run_weekly.py --max-items 100

# Solo algunas fuentes
python run_weekly.py --sources eu,fr
python run_weekly.py --sources bdns

# Cargar datos sin ejecutar dbt
python run_weekly.py --skip-dbt

# Ver el detalle del proceso
python run_weekly.py -v
```

Opciones:

| Opción | Efecto |
|---|---|
| `--sources all\|bdns,eu,fr` | Fuentes a cargar. Por defecto `all`. |
| `--max-items N` | Límite por fuente (pruebas). En BDNS no avanza el cursor de backfill: la siguiente ejecución sin límite vuelve a recorrer la ventana completa. |
| `--initial-date YYYY-MM-DD` | Inicio de la primera carga para BDNS y Francia. Por defecto: BDNS 6 meses, Francia 24 meses. |
| `--page-size N` | Tamaño de página de las APIs (por defecto 100). |
| `--skip-dbt` | Solo carga cruda, sin transformar. |
| `-v` | Log detallado. |

`run_eu_weekly.py` sigue existiendo como envoltorio de `run_weekly.py
--sources eu`.

### Qué ocurre en cada ejecución

1. dlt carga cada fuente en su esquema crudo de la misma base:
   - `raw_bdns` (España)
   - `raw_eu_funding` (UE, solo grants/calls; sin licitaciones)
   - `raw_fr_aides` (Francia)
2. Si una fuente falla, las demás continúan.
3. dbt construye staging, marts, pruebas y snapshots.
4. Se escribe un manifiesto en `data/ingestion_runs/latest.json` y una copia
   con fecha. Incluye estado por fuente, duración, error, resultado de dbt y
   recuento por fuente/estado.

Si una fuente no ha cargado nunca (por ejemplo, BDNS bloqueado por la red), el
runner crea **tablas crudas vacías** para esa fuente y aun así construye el mart
canónico con las fuentes que sí funcionaron. El manifiesto sigue marcando la
fuente como `failed` y el código de salida es `1`.

### Códigos de salida

| Código | Significado |
|---|---|
| `0` | Todo correcto. |
| `1` | Alguna fuente falló (el resto puede haber cargado). |
| `2` | La ingesta fue bien pero dbt falló. |

## 5. Fuentes y límites acordados

| Fuente | Cobertura | Notas |
|---|---|---|
| BDNS / infosubvenciones.es | España | Todas las administraciones (C/A/L/O). API pública. |
| EU Funding & Tenders | Unión Europea | Solo grants y calls. Licitaciones excluidas. |
| Base des aides aux entreprises | Francia | Mirror open data de data.gouv.fr (`data.cquest.org`). Incluye ayudas permanentes sin plazo (`date_fin = 0000-00-00`). |

- Ventana de la primera carga:
  - **BDNS:** 6 meses por defecto. Cada convocatoria necesita una petición de
    detalle; 24 meses son ~140.000 convocatorias y ~8 horas a 5 req/s. Para
    cargar 24 meses: `python run_weekly.py --sources bdns --initial-date 2024-11-23`.
  - **Francia:** 24 meses por defecto (un único CSV).
  - **EU:** filtro por estado (abiertas y próximas), sin ventana de fechas.
- Las ayudas francesas sin fecha de fin se tratan como **permanentes/abiertas**.
- No se ingieren `concesiones` (datos personales; no son necesarias).
- No se descargan PDFs ni bases reguladoras (fase C).

### BDNS bloqueado

En algunas redes el portal devuelve HTTP 200 con una página HTML
`Página Rechazada / Acceso Denegado` en lugar de JSON. En ese caso:

- la ejecución sigue con EU y Francia;
- el manifiesto registra `bdns: failed` con el motivo;
- el agente funciona con las fuentes disponibles.

Prueba desde otra red, con VPN corporativa desactivada, o ejecuta la ingesta
BDNS en una máquina con acceso al portal.

## 6. Modelo canónico

La tabla que leen el agente y la interfaz es:

```
marts.dim_opportunity
```

Una fila por oportunidad, con `opportunity_id` (`bdns:…`, `eu:…`, `fr:…`),
`source`, `title`, `organization`, `country`, `status`, `deadline`,
`is_permanent`, `sectors`, `beneficiaries`, `raw_json` y campos de frescura
(`last_seen_at`, `ingested_at`, `is_stale`).

Estados canónicos: `open`, `upcoming`, `closed`, `unknown`.

Otros objetos dbt:

- `staging.stg_convocatorias`, `stg_eu_opportunities`, `stg_fr_aides`
- `marts.convocatorias_vigentes` (compatibilidad BDNS)
- `marts.dim_opportunity_document` (vacío; fase C)
- `snapshots.dim_opportunity_snapshot` (histórico SCD2)

## 7. Agente e interfaz

```powershell
streamlit run app.py
```

- Por defecto lee **datos reales** de `marts.dim_opportunity`.
- La casilla **Use synthetic demo data** activa el modo demo: no necesita base
  de datos y etiqueta cada oportunidad como sintética.
- El filtro de país es obligatorio: un perfil de España ve convocatorias
  españolas y de la UE; uno de Francia ve francesas y de la UE.
- Los términos del perfil solo ordenan los resultados; no ocultan oportunidades
  débiles.
- Las filas `is_stale = true` se ocultan salvo que se pidan explícitamente.

Si no existe la base o el mart, la app muestra un error que indica ejecutar
`python run_weekly.py` o activar el modo demo.

## 8. Pruebas

```powershell
# Pruebas unitarias (helpers, repositorio, pipeline real/demo)
python -m unittest discover -s tests

# Prueba de humo del flujo completo (sin Streamlit, sin base de datos)
python scripts/smoke_test.py
```

Las pruebas cubren:

- parseo de fechas y estados BDNS/EU/Francia;
- creación del repositorio y filtros por país, estado y frescura;
- ranking por palabras clave;
- extracción real desde DuckDB y modo demo;
- checkpoint humano y exportación del informe.

## 9. Validación realizada

### Carga real con ventana de 6 meses (23/11/2026)

Ejecución `python run_weekly.py -v` sobre `data/funding.duckdb`, con BDNS desde
`2026-05-23` (el conector añade 7 días de solape, por eso el registro más
antiguo es del 16/05/2026):

| Fuente | Filas crudas | Abiertos | Próximos | Cerrados |
|---|---|---|---|---|
| BDNS | 36.727 | 2.251 | 0 | 34.476 |
| EU | 1.102 | 259 | 242 | 601 |
| Francia | 2.305 | 2.272 | 0 | 33 |

- BDNS tardó **~2 h 8 min**: 36.727 convocatorias con una petición de detalle
  cada una a 5 req/s.
- EU leyó 1.197 resultados y dlt los fusionó en **1.102 referencias únicas**
  (la API repite referencias entre páginas).
- Francia incluye ayudas permanentes sin plazo (`deadline = NULL`,
  `is_permanent = true`).
- dbt: 50 operaciones correctas (modelos, pruebas y snapshots).
- Manifiesto: `data/ingestion_runs/latest.json`.

Para repetir la carga completa:

```powershell
python run_weekly.py -v
```

### Prueba inicial de 100 elementos

Con `--max-items 100` (base `data/funding.duckdb`):

| Fuente | Registros | Abiertos | Próximos | Cerrados |
|---|---|---|---|---|
| BDNS | 100 | 3 | 0 | 97 |
| EU | 100 | 48 | 25 | 27 |
| Francia | 100 | 98 | 0 | 2 |

- En esa muestra, los 97 cerrados de BDNS son en su mayoría concesiones
  directas y convenios (`abierto = false`), no convocatorias competitivas. La
  muestra son las más recientes por fecha de recepción, no el total.
- dbt: 50 operaciones correctas.
- El agente devolvió resultados reales para perfiles de Valencia (España) y
  Lyon (Francia).

La primera ejecución del 22/11 encontró BDNS bloqueado por la red; al día
siguiente la API respondió con normalidad. Por eso el runner tolera el fallo y
sigue con las demás fuentes.

## 10. Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `No existe la base de datos …` | Ejecuta `python run_weekly.py` o usa el modo demo. |
| `marts.dim_opportunity not built` | Revisa el manifiesto; probablemente dbt falló. |
| BDNS devuelve HTML | Red bloqueada; usa otra red o continúa con EU/FR. |
| `dbt` no se encuentra | Activa `.venv` o instala `dbt-duckdb`. |
| Faltan columnas en staging | dlt omite columnas vacías; `safe_col` las cubre con NULL. |
