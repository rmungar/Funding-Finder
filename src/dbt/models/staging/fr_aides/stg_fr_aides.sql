{# French aids normalised for the canonical opportunity model.
   The raw row stores relationship ids as comma-separated strings; this model
   resolves them against the lookup tables and keeps only a short list of
   territory names (a commune-level aid can reference hundreds of communes).
   ``date_fin = 0000-00-00`` becomes NULL and means a permanent scheme. #}
{% set src = source('fr_aides', 'aides') %}
{% set stale_days = var('stale_after_days', 30) %}

with base as (
    select
        id_aid,
        {{ safe_col(src, 'aid_nom') }}                       as aid_nom,
        {{ safe_col(src, 'aid_objet') }}                     as aid_objet,
        {{ safe_col(src, 'aid_operations_el') }}             as aid_operations_el,
        {{ safe_col(src, 'aid_conditions') }}                as aid_conditions,
        {{ safe_col(src, 'aid_benef') }}                     as aid_benef,
        {{ safe_col(src, 'aid_montant') }}                   as aid_montant,
        {{ safe_col(src, 'couverture_geo') }}                as couverture_geo,
        {{ safe_col(src, 'id_domaine') }}                    as id_domaine,
        {{ parse_fecha(safe_col(src, 'date_fin')) }}         as date_fin,
        {{ parse_fecha(safe_col(src, 'aid_validation')) }}   as published_at,
        {{ safe_col(src, 'status') }}                        as source_status,
        {{ safe_col(src, 'financeurs') }}                    as financeurs,
        {{ safe_col(src, 'territoires') }}                   as territoires,
        {{ safe_col(src, 'natures') }}                       as natures,
        {{ safe_col(src, 'projets') }}                       as projets,
        {{ safe_col(src, 'profils') }}                       as profils,
        {{ safe_col(src, 'complements_sources') }}           as complements_sources,
        {{ safe_col(src, 'complements_formulaires') }}       as complements_formulaires,
        {{ safe_col(src, 'complements_reglements') }}        as complements_reglements,
        {{ safe_col(src, 'source_url') }}                    as source_url,
        {{ safe_col(src, 'ingested_at', 'timestamp') }}      as ingested_at
    from {{ src }}
),

financeurs as (
    select
        b.id_aid,
        list(distinct nullif(trim(f.org_nom), '')) as organizations
    from base b
    cross join unnest(string_split(coalesce(b.financeurs, ''), ',')) as x(id)
    join {{ source('fr_aides', 'financeurs') }} f
      on trim(x.id) = f.id_org
    where nullif(trim(f.org_nom), '') is not null
    group by 1
),

territoires as (
    select
        b.id_aid,
        list_slice(list(distinct nullif(trim(t.ter_libelle), '')), 1, 8) as geography
    from base b
    cross join unnest(string_split(coalesce(b.territoires, ''), ',')) as x(id)
    join {{ source('fr_aides', 'territoires') }} t
      on trim(x.id) = t.id_ter
    where nullif(trim(t.ter_libelle), '') is not null
      and coalesce(t.status, '1') = '1'
    group by 1
),

natures as (
    select
        b.id_aid,
        list(distinct nullif(trim(n.typ_libelle), '')) as natures
    from base b
    cross join unnest(string_split(coalesce(b.natures, ''), ',')) as x(id)
    join {{ source('fr_aides', 'natures') }} n
      on trim(x.id) = n.id_typ
    where nullif(trim(n.typ_libelle), '') is not null
    group by 1
),

projets as (
    select
        b.id_aid,
        list_slice(list(distinct nullif(trim(p.proj_libelle), '')), 1, 10) as projects
    from base b
    cross join unnest(string_split(coalesce(b.projets, ''), ',')) as x(id)
    join {{ source('fr_aides', 'projets') }} p
      on trim(x.id) = p.id_proj
    where nullif(trim(p.proj_libelle), '') is not null
    group by 1
),

profils as (
    select
        b.id_aid,
        list_slice(list(distinct nullif(trim(p.tut_libelle), '')), 1, 10) as profiles
    from base b
    cross join unnest(string_split(coalesce(b.profils, ''), ',')) as x(id)
    join {{ source('fr_aides', 'profils') }} p
      on trim(x.id) = p.id_tut
    where nullif(trim(p.tut_libelle), '') is not null
    group by 1
)

select
    b.id_aid                                   as source_id,
    b.aid_nom                                  as title,
    coalesce(f.organizations[1], '')           as organization,
    b.aid_objet                                as description,
    b.aid_conditions                           as conditions_text,
    b.aid_benef                                as beneficiaries_text,
    b.aid_montant                              as amount_text,
    b.aid_operations_el                        as eligible_operations,
    b.couverture_geo,
    b.id_domaine                               as domain,
    b.date_fin                                 as deadline,
    b.published_at,
    b.ingested_at,
    b.ingested_at                              as last_seen_at,
    b.source_url                               as url,
    b.complements_sources,
    b.complements_formulaires,
    b.complements_reglements,
    'FR'                                       as country,
    'fr'                                       as language,
    coalesce(t.geography, ['France'])          as geography,
    coalesce(n.natures[1], 'aide')             as opportunity_type,
    coalesce(pj.projects, [])                  as sectors,
    coalesce(pr.profiles, [])                  as beneficiaries,
    case
        when b.source_status is distinct from '1' then 'closed'
        when b.date_fin is null then 'open'
        when b.date_fin < current_date then 'closed'
        else 'open'
    end                                        as opportunity_status,
    (b.date_fin is null)                       as is_permanent,
    (
        b.source_status is not distinct from '1'
        and (b.date_fin is null or b.date_fin >= current_date)
    )                                          as is_open,
    false                                      as is_upcoming,
    (
        b.ingested_at is null
        or b.ingested_at < current_timestamp - interval '{{ stale_days }} days'
    )                                          as is_stale
from base b
left join financeurs f on b.id_aid = f.id_aid
left join territoires t on b.id_aid = t.id_aid
left join natures n on b.id_aid = n.id_aid
left join projets pj on b.id_aid = pj.id_aid
left join profils pr on b.id_aid = pr.id_aid
