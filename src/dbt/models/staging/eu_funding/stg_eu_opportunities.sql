{# EU opportunities normalised for the canonical model.  ``safe_col`` keeps
   the staging build working when dlt omits a column that received no data in
   a small batch (e.g. ``description`` when only a few records are loaded). #}
{% set src = source('eu_funding', 'opportunities') %}

select
    {{ safe_col(src, 'reference') }}                  as opportunity_id,
    {{ safe_col(src, 'title') }}                      as title,
    {{ safe_col(src, 'description') }}                as description,
    {{ safe_col(src, 'summary') }}                    as summary,
    {{ safe_col(src, 'url') }}                        as url,
    {{ safe_col(src, 'language') }}                   as language,
    {{ safe_col(src, 'type') }}                       as type,
    {{ safe_col(src, 'status') }}                     as status,
    {{ safe_col(src, 'call_identifier') }}            as call_identifier,
    {{ safe_col(src, 'programme_period') }}           as programme_period,
    {{ safe_col(src, 'start_date', 'timestamp') }}    as start_date,
    {{ safe_col(src, 'deadline_date', 'timestamp') }} as deadline_date,
    {{ safe_col(src, 'checksum') }}                   as checksum,
    {{ safe_col(src, 'metadata_json') }}              as metadata_json,
    {{ safe_col(src, 'source_result_json') }}         as source_result_json,
    {{ safe_col(src, 'ingested_at', 'timestamp') }}   as ingested_at
from {{ src }}
