{# Una fila por convocatoria, con tipos limpios y `disponible` calculado.
   Los nombres de columna son los que dlt deriva del JSON (camelCase -> snake_case,
   objetos anidados con "__"). Si un campo no existe, safe_col devuelve NULL.

   Reglas de estado:
   - `abierto` de la API manda cuando está presente (true/false).
   - Si no hay flag, se usan las fechas de solicitud.
   - `ingested_at` marca la última vez que la fila se refrescó; las filas que
     llevan más de `stale_after_days` sin verse se marcan `is_stale` y no se
     ofrecen al agente. #}
{% set src = source('bdns', 'convocatorias') %}
{% set stale_days = var('stale_after_days', 30) %}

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
        {{ safe_col(src, 'ingested_at', 'timestamp') }}              as ingested_at,
        _dlt_id,
        _dlt_load_id
    from {{ src }}
),

calculated as (
    select
        *,
        case
            when abierto is false then 'closed'
            when abierto is true then 'open'
            when fecha_fin_solicitud is not null
                 and fecha_fin_solicitud < current_date then 'closed'
            when fecha_inicio_solicitud is not null
                 and fecha_inicio_solicitud > current_date then 'upcoming'
            when fecha_fin_solicitud is not null then 'open'
            when fecha_recepcion >= current_date - interval '90 days' then 'open'
            else 'closed'
        end as status,
        coalesce(
            ingested_at,
            try_cast(_dlt_load_id as timestamp)
        ) as last_seen_at
    from base
)

select
    *,
    'https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/' || numero_convocatoria
        as url_ficha,
    coalesce(nullif(organo_nivel1, ''), nullif(organo_nivel2, ''),
             nullif(organo_nivel3, '')) as organization,
    'ES' as country,
    ['España'] as geography,
    'es' as language,
    false as is_permanent,
    (status = 'open') as is_open,
    (status = 'upcoming') as is_upcoming,
    (
        last_seen_at is null
        or last_seen_at < current_timestamp - interval '{{ stale_days }} days'
    ) as is_stale,
    case
        when status = 'closed' then 'cerrada'
        when status = 'upcoming' then 'proxima'
        when status = 'open' and fecha_fin_solicitud is null then 'sin_plazo'
        else 'abierta'
    end as estado_plazo,
    -- "disponible" = abierta o próxima y con datos frescos.
    (
        status in ('open', 'upcoming')
        and last_seen_at is not null
        and last_seen_at >= current_timestamp - interval '{{ stale_days }} days'
    ) as disponible
from calculated
