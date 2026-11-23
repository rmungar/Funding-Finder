{# Una fila por convocatoria, con tipos limpios y `disponible` calculado.
   Los nombres de columna son los que dlt deriva del JSON (camelCase -> snake_case,
   objetos anidados con "__"). Si un campo no existe, safe_col devuelve NULL. #}
{% set src = source('bdns', 'convocatorias') %}

with base as (
    select
        {{ safe_col(src, 'numero_convocatoria') }}                   as numero_convocatoria,
        {{ safe_col(src, 'descripcion') }}                           as descripcion,
        {{ safe_col(src, 'descripcion_leng') }}                      as descripcion_leng,
        {{ parse_fecha(safe_col(src, 'fecha_recepcion')) }}          as fecha_recepcion,
        {{ parse_fecha(safe_col(src, 'fecha_inicio_solicitud')) }}   as fecha_inicio_solicitud,
        {{ parse_fecha(safe_col(src, 'fecha_fin_solicitud')) }}      as fecha_fin_solicitud,
        {{ safe_col(src, 'abierto', 'boolean') }}                    as abierto,
        {{ safe_col(src, 'organo__nivel1') }}                        as organo_nivel1,
        {{ safe_col(src, 'organo__nivel2') }}                        as organo_nivel2,
        {{ safe_col(src, 'organo__nivel3') }}                        as organo_nivel3,
        {{ safe_col(src, 'tipo_convocatoria') }}                     as tipo_convocatoria,
        coalesce(
            {{ safe_col(src, 'presupuesto_total', 'double') }},
            {{ safe_col(src, 'presupuesto_total__v_double', 'double') }}
        ) as presupuesto_total,
        {{ safe_col(src, 'descripcion_finalidad') }}                 as finalidad,
        {{ safe_col(src, 'descripcion_bases_reguladoras') }}         as bases_reguladoras,
        {{ safe_col(src, 'url_bases_reguladoras') }}                 as url_bases_reguladoras,
        {{ safe_col(src, 'sede_electronica') }}                      as sede_electronica,
        {{ safe_col(src, 'text_inicio') }}                           as texto_inicio,
        {{ safe_col(src, 'text_fin') }}                              as texto_fin,
        _dlt_id,
        _dlt_load_id
    from {{ src }}
)

select
    *,
    'https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/' || numero_convocatoria
        as url_ficha,
    -- Disponible = plazo no vencido. Si la API dice abierto=false manda la API.
    case
    when fecha_fin_solicitud is not null then
        case when fecha_fin_solicitud < current_date then 'cerrada'
             when fecha_inicio_solicitud > current_date then 'proxima'
             else 'abierta' end
    when fecha_recepcion >= current_date - 90 then 'sin_plazo'
    else 'cerrada'
    end as estado_plazo,
    -- "disponible" = todo lo que no esté cerrado (incluye próximas y sin plazo publicado)
    (case
        when fecha_fin_solicitud is not null then fecha_fin_solicitud >= current_date
        else fecha_recepcion >= current_date - 90
    end) as disponible
from base
