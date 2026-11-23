{# Una fila por (convocatoria, tipo de beneficiario). #}
{% set child = source('bdns', 'convocatorias__tipos_beneficiarios') %}

with hijos as (
    select
        _dlt_parent_id,
        {{ safe_col(child, 'codigo') }}       as beneficiario_codigo,
        {{ safe_col(child, 'descripcion') }}  as beneficiario_descripcion
    from {{ child }}
),
padres as (
    select _dlt_id, cast(numero_convocatoria as varchar) as numero_convocatoria
    from {{ source('bdns', 'convocatorias') }}
)

select p.numero_convocatoria, h.beneficiario_codigo, h.beneficiario_descripcion
from hijos h
join padres p on h._dlt_parent_id = p._dlt_id
