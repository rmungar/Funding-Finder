{# Canonical opportunity table: one row per opportunity from every source.
   This is the only table the repository and the agent read.  Source-specific
   fields stay in the staging models; ``raw_json`` keeps the evidence needed
   for traceability and for the criteria extraction step. #}
{% set stale_days = var('stale_after_days', 30) %}

with bdns_sectores as (
    select
        numero_convocatoria,
        list(distinct nullif(sector_descripcion, '')) as sectors
    from {{ ref('stg_convocatorias_sectores') }}
    where nullif(sector_descripcion, '') is not null
    group by 1
),

bdns_beneficiarios as (
    select
        numero_convocatoria,
        list(distinct nullif(beneficiario_descripcion, '')) as beneficiaries
    from {{ ref('stg_convocatorias_beneficiarios') }}
    where nullif(beneficiario_descripcion, '') is not null
    group by 1
),

bdns as (
    select
        'bdns:' || cast(c.numero_convocatoria as varchar) as opportunity_id,
        'bdns' as source,
        cast(c.numero_convocatoria as varchar) as source_id,
        coalesce(nullif(c.descripcion, ''), c.numero_convocatoria) as title,
        coalesce(c.organization, '') as organization,
        c.descripcion as description,
        c.finalidad as summary,
        c.url_ficha as url,
        c.country,
        c.geography,
        coalesce(nullif(c.tipo_convocatoria, ''), 'subvención') as opportunity_type,
        c.status,
        c.is_open,
        c.is_upcoming,
        c.is_permanent,
        c.fecha_recepcion as published_at,
        c.fecha_inicio_solicitud as opens_at,
        c.fecha_fin_solicitud as deadline,
        case
            when c.presupuesto_total is null then null
            else cast(c.presupuesto_total as varchar)
        end as amount_text,
        'EUR' as currency,
        coalesce(s.sectors, cast([] as varchar[])) as sectors,
        coalesce(b.beneficiaries, cast([] as varchar[])) as beneficiaries,
        cast([] as varchar[]) as documents,
        c.language,
        c.last_seen_at,
        c.ingested_at,
        c.is_stale,
        cast(json_object(
            'finalidad', c.finalidad,
            'bases_reguladoras', c.bases_reguladoras,
            'url_bases_reguladoras', c.url_bases_reguladoras,
            'texto_inicio', c.texto_inicio,
            'texto_fin', c.texto_fin,
            'sede_electronica', c.sede_electronica
        ) as varchar) as raw_json
    from {{ ref('stg_convocatorias') }} c
    left join bdns_sectores s using (numero_convocatoria)
    left join bdns_beneficiarios b using (numero_convocatoria)
),

eu as (
    select
        'eu:' || opportunity_id as opportunity_id,
        'eu' as source,
        opportunity_id as source_id,
        coalesce(nullif(title, ''), opportunity_id) as title,
        'Comisión Europea' as organization,
        description,
        summary,
        url,
        country,
        geography,
        opportunity_type,
        opportunity_status as status,
        is_open,
        is_upcoming,
        is_permanent,
        opens_at as published_at,
        opens_at,
        deadline,
        cast(null as varchar) as amount_text,
        'EUR' as currency,
        cast([] as varchar[]) as sectors,
        cast([] as varchar[]) as beneficiaries,
        cast([] as varchar[]) as documents,
        language,
        last_seen_at,
        ingested_at,
        is_stale,
        cast(source_result_json as varchar) as raw_json
    from {{ ref('stg_eu_opportunities') }}
),

fr as (
    select
        'fr:' || source_id as opportunity_id,
        'fr' as source,
        source_id,
        coalesce(nullif(title, ''), source_id) as title,
        coalesce(organization, '') as organization,
        description,
        left(coalesce(beneficiaries_text, ''), 500) as summary,
        url,
        country,
        geography,
        opportunity_type,
        opportunity_status as status,
        is_open,
        is_upcoming,
        is_permanent,
        published_at,
        cast(null as date) as opens_at,
        deadline,
        amount_text,
        'EUR' as currency,
        coalesce(sectors, cast([] as varchar[])) as sectors,
        coalesce(beneficiaries, cast([] as varchar[])) as beneficiaries,
        cast([] as varchar[]) as documents,
        language,
        last_seen_at,
        ingested_at,
        is_stale,
        cast(json_object(
            'aid_benef', beneficiaries_text,
            'aid_conditions', conditions_text,
            'aid_operations_el', eligible_operations,
            'complements_sources', complements_sources,
            'complements_formulaires', complements_formulaires,
            'complements_reglements', complements_reglements
        ) as varchar) as raw_json
    from {{ ref('stg_fr_aides') }}
)

select * from bdns
union all
select * from eu
union all
select * from fr
