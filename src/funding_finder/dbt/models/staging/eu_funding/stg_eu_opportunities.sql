{# EU grants/calls normalised for the canonical opportunity model.
   The API status codes are:
     31094501 = forthcoming, 31094502 = open, 31094503 = closed.
   A deadline in the past always wins over a stale API status.

   dlt drops columns that are NULL in every row of a load, so optional fields
   go through safe_col to keep the model stable across runs. #}
{% set src = source('eu_funding', 'opportunities') %}
{% set stale_days = var('stale_after_days', 30) %}

with base as (
    select
        reference as opportunity_id,
        {{ safe_col(src, 'title') }}                     as title,
        {{ safe_col(src, 'description') }}               as description,
        {{ safe_col(src, 'summary') }}                   as summary,
        {{ safe_col(src, 'url') }}                       as url,
        {{ safe_col(src, 'language') }}                  as language,
        {{ safe_col(src, 'type') }}                      as type,
        {{ safe_col(src, 'status') }}                    as status,
        {{ safe_col(src, 'call_identifier') }}           as call_identifier,
        {{ safe_col(src, 'programme_period') }}          as programme_period,
        {{ safe_col(src, 'framework_programme') }}       as framework_programme,
        {{ safe_col(src, 'start_date') }}                as start_date,
        {{ safe_col(src, 'end_date') }}                  as end_date,
        {{ safe_col(src, 'deadline_date') }}             as deadline_date,
        {{ safe_col(src, 'checksum') }}                  as checksum,
        {{ safe_col(src, 'metadata_json') }}             as metadata_json,
        {{ safe_col(src, 'source_result_json') }}        as source_result_json,
        {{ safe_col(src, 'ingested_at', 'timestamp') }}  as ingested_at,
        {{ safe_col(src, 'last_seen_at', 'timestamp') }} as last_seen_at
    from {{ src }}
),

calculated as (
    select
        *,
        coalesce(last_seen_at, ingested_at) as seen_at,
        try_cast(deadline_date as timestamptz)::date as deadline,
        try_cast(start_date as timestamptz)::date as opens_at,
        case
            when try_cast(deadline_date as timestamptz) < current_timestamp then 'closed'
            when status = '31094502' then 'open'
            when status = '31094501' then 'upcoming'
            when status = '31094503' then 'closed'
            else 'unknown'
        end as derived_status
    from base
)

select
    opportunity_id,
    title,
    description,
    summary,
    url,
    language,
    type,
    status,
    call_identifier,
    programme_period,
    framework_programme,
    start_date,
    end_date,
    deadline_date,
    checksum,
    metadata_json,
    source_result_json,
    ingested_at,
    seen_at as last_seen_at,
    deadline,
    opens_at,
    derived_status as opportunity_status,
    'EU' as country,
    ['Unión Europea'] as geography,
    'grant' as opportunity_type,
    false as is_permanent,
    (derived_status = 'open') as is_open,
    (derived_status = 'upcoming') as is_upcoming,
    (
        seen_at is null
        or seen_at < current_timestamp - interval '{{ stale_days }} days'
    ) as is_stale
from calculated
