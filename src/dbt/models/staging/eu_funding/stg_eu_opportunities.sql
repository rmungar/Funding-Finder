select
    reference as opportunity_id,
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
    deadline_date,
    checksum,
    metadata_json,
    source_result_json,
    ingested_at
from {{ source('eu_funding', 'opportunities') }}
