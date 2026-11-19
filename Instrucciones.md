# INSTRUCCIONES PARA LA INGESTA CON LA API DE BDNS

### Todo está ejecutado desde la raiz del proyecto

### 1. Crear un entorno virtual con PIP :
```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\activate
```

### 2. Instalar dependencias:
```powershell
pip install -r requirements.txt
```

### 3. Ejecutar por primera vez
*Ejemplo*

```powershell
python .\src\funding_finder\extraction\BDNS_API.py --duckdb data\convocatorias.duckdb convocatorias  --descripcion "digitalización" --desde 01/10/2026 --hasta 14/11/2026 
```


*Breakdown de la ejecución*
```powershell

--duckdb data\convocatorias.duckdb # Dice al script que use duckdb para almacenar, Hay que darle la ruta donde queremos que guarde el archivo .duckdb, así como su nombre.

"convocatorias" # Endpoint al que va a atacar la petición. El resto de endpoints están más arriba en este documento.

--descripcion "digitalización" # Busca el concepto que pongamos aquí.

--desde # Fecha inicial (de publicación)

--hasta # Fecha tope (de publicación)

```
*Para ver el resto de parámetros que podemos usar ir a **\src\funding_finder\extraction\BDNS_API.py** Línea **543**.*

Esto va a generar un archivo `.duckdb` con los resultados de la petición.

### 4. Visualizar los datos
*Ejemplo*

```powershell
duckdb convocatorias.duckdb
```
```duckdb
convocatorias D .tables
 ──────────────────── convocatorias ──────────────────── 
 ──────────────────────── main ───────────────────────── 
┌──────────────────────────────┐┌───────────────────────┐
│       v_convocatorias        ││        records        │
│                              ││                       │
│ _fetched_at        timestamp ││ _endpoint   varchar   │
│ codigoInvente      varchar   ││ _key        varchar   │
│ descripcion        varchar   ││ _fetched_at timestamp │
│ descripcionLeng    varchar   ││ data        json      │
│ fechaRecepcion     varchar   ││                       │
│ id                 varchar   ││        12 rows        │
│ mrr                varchar   │└───────────────────────┘
│ nivel1             varchar   │
│ nivel2             varchar   │
│ nivel3             varchar   │
│ numeroConvocatoria varchar   │
└──────────────────────────────┘
```
```duckdb
convocatorias D SELECT * FROM v_convocatorias;

┌─────────────────────────┬───────────────┬─────────────────────────┬─────────────────────────┬────────────────┬─────────┬─────────┬────────────┬─────────────────────────┬─────────────────────────┬────────────────────┐
│       _fetched_at       │ codigoInvente │       descripcion       │     descripcionLeng     │ fechaRecepcion │   id    │   mrr   │   nivel1   │         nivel2          │         nivel3          │ numeroConvocatoria │
│        timestamp        │    varchar    │         varchar         │         varchar         │    varchar     │ varchar │ varchar │  varchar   │         varchar         │         varchar         │      varchar       │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención a la Cámara  │ NULL                    │ 2026-11-12     │ 1143272 │ false   │ LOCAL      │ DIPUTACIÓN PROV. DE ALI │ DIPUTACIÓN PROVINCIAL D │ 941711             │
│ 292                     │               │ Oficial de Comercio, In │                         │                │         │         │            │ CANTE                   │ E ALACANT/ALICANTE      │                    │
│                         │               │ dustria y Navegación d… │                         │                │         │         │            │                         │                         │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención a las cámara │ Subvenció a les cambres │ 2026-11-12     │ 1143144 │ false   │ AUTONOMICA │ ILLES BALEARS           │ DIRECCIÓN GENERAL DE IN │ 941583             │
│ 292                     │               │ s de comercio por reali │  de comerç per realitza │                │         │         │            │                         │ VESTIGACIÓN, INNOVACIÓN │                    │
│                         │               │ zación de actuaciones … │ ció d'actuacions en ma… │                │         │         │            │                         │  Y TRANSFORMACIÓN DIGI… │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Resolución de 10/11/202 │ NULL                    │ 2026-11-11     │ 1143039 │ false   │ AUTONOMICA │ CASTILLA-LA MANCHA      │ DIRECCIÓN GENERAL DE EM │ 941478             │
│ 292                     │               │ 6, por la que se aprueb │                         │                │         │         │            │                         │ PRESAS                  │                    │
│                         │               │ a la convocatoria de l… │                         │                │         │         │            │                         │                         │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención nominativa a │ Subvención nominativa a │ 2026-11-10     │ 1142780 │ false   │ AUTONOMICA │ ILLES BALEARS           │ DIRECCIÓN GENERAL DE IN │ 941219             │
│ 292                     │               │  las cámaras de comerci │  las cámaras de comerci │                │         │         │            │                         │ VESTIGACIÓN, INNOVACIÓN │                    │
│                         │               │ o por realización de a… │ o por realización de a… │                │         │         │            │                         │  Y TRANSFORMACIÓN DIGI… │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención nominativa a │ Subvención nominativa a │ 2026-11-10     │ 1142779 │ false   │ AUTONOMICA │ ILLES BALEARS           │ DIRECCIÓN GENERAL DE IN │ 941218             │
│ 292                     │               │  las cámaras de comerci │  las cámaras de comerci │                │         │         │            │                         │ VESTIGACIÓN, INNOVACIÓN │                    │
│                         │               │ o por realización de a… │ o por realización de a… │                │         │         │            │                         │  Y TRANSFORMACIÓN DIGI… │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Digitalización y catalo │ NULL                    │ 2026-11-10     │ 1142674 │ false   │ LOCAL      │ DIPUTACIÓN PROV. DE CÁD │ DIPUTACIÓN PROVINCIAL D │ 941113             │
│ 292                     │               │ gación de los fondos do │                         │                │         │         │            │ IZ                      │ E CÁDIZ                 │                    │
│                         │               │ cumentales de la Funda… │                         │                │         │         │            │                         │                         │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Orden de 29 de octubre  │ NULL                    │ 2026-10-30     │ 1140507 │ false   │ AUTONOMICA │ CASTILLA Y LEÓN         │ CONSEJERÍA DE DESREGULA │ 938946             │
│ 292                     │               │ de 2026, C. de Desregul │                         │                │         │         │            │                         │ CIÓN, FAMILIA Y AYUDAS  │                    │
│                         │               │ ación, Familia y Ayuda… │                         │                │         │         │            │                         │ SOCIALES                │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ RESOLUCIÓN DE LA CONSEL │ RESOLUCIÓ DE LA CONSELL │ 2026-10-29     │ 1140217 │ false   │ AUTONOMICA │ COMUNITAT VALENCIANA    │ SECRETARÍA AUTONÓMICA D │ 938656             │
│ 292                     │               │ LERA DE JUST, TRANS Y P │ ERA DE JUST, TRANS I PA │                │         │         │            │                         │ E JUSTICIA Y AUTOGOBIER │                    │
│                         │               │ ART, DE CONCESIÓN Y GE… │ RT, DE CONCESSIÓ I GES… │                │         │         │            │                         │ NO                      │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ INV00003739   │ Resolución de 26 de oct │ NULL                    │ 2026-10-26     │ 1139398 │ false   │ AUTONOMICA │ CASTILLA Y LEÓN         │ INSTITUTO PARA LA COMPE │ 937837             │
│ 292                     │               │ ubre de 2026 de la Pres │                         │                │         │         │            │                         │ TITIVIDAD EMPRESARIAL D │                    │
│                         │               │ idencia del ICECYL por… │                         │                │         │         │            │                         │ E CASTILLA Y LEÓN       │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención directa Aten │ Subvenció directa Atene │ 2026-10-23     │ 1138983 │ false   │ LOCAL      │ DIPUTACIÓN PROV. DE VAL │ DIPUTACIÓN PROVINCIAL D │ 937422             │
│ 292                     │               │ eo Mercantil para finan │ u Mercantil per a finan │                │         │         │            │ ENCIA                   │ E VALENCIA              │                    │
│                         │               │ ciar gastos catalogaci… │ çar despeses catalogac… │                │         │         │            │                         │                         │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Subvención para actuaci │ Subvenció per a actuaci │ 2026-10-16     │ 1137238 │ false   │ LOCAL      │ LLUCMAJOR               │ AYUNTAMIENTO DE LLUCMAJ │ 935677             │
│ 292                     │               │ ones dirigidas a la mod │ ons dirigides a la mode │                │         │         │            │                         │ OR                      │                    │
│                         │               │ ernización, innovación… │ rnització, innovació i… │                │         │         │            │                         │                         │                    │
├─────────────────────────┼───────────────┼─────────────────────────┼─────────────────────────┼────────────────┼─────────┼─────────┼────────────┼─────────────────────────┼─────────────────────────┼────────────────────┤
│ 2026-11-19 15:28:09.047 │ NULL          │ Convenio de colaboració │ NULL                    │ 2026-10-06     │ 1135352 │ false   │ LOCAL      │ ELCHE/ELX               │ AYUNTAMIENTO DE ELCHE/E │ 933791             │
│ 292                     │               │ n del Ayuntamiento de E │                         │                │         │         │            │                         │ LX                      │                    │
│                         │               │ lche con AEC en activi… │                         │                │         │         │            │                         │                         │                    │
└─────────────────────────┴───────────────┴─────────────────────────┴─────────────────────────┴────────────────┴─────────┴─────────┴────────────┴─────────────────────────┴─────────────────────────┴────────────────────┘
```

*Para salir: **.exit***