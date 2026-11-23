{# Una fila por (convocatoria, sector). Unión con la tabla padre vía _dlt_parent_id.
   Cada tabla se aísla en un CTE para evitar columnas ambiguas (p. ej. `descripcion`). #}
{% set child = source('bdns', 'convocatorias__sectores') %}

with hijos as (
    select
        _dlt_parent_id,
        {{ safe_col(child, 'codigo') }}       as sector_codigo,
        {{ safe_col(child, 'descripcion') }}  as sector_descripcion
    from {{ child }}
),
padres as (
    select _dlt_id, cast(numero_convocatoria as varchar) as numero_convocatoria
    from {{ source('bdns', 'convocatorias') }}
)

select p.numero_convocatoria, h.sector_codigo, h.sector_descripcion
from hijos h
join padres p on h._dlt_parent_id = p._dlt_id
