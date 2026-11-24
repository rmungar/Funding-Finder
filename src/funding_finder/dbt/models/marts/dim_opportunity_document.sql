{# Placeholder for phase C (PDF / bases reguladoras ingestion).
   Kept as an explicit empty model so the schema and the repository contract
   are ready, without pretending that documents have been extracted. #}
select
    cast(null as varchar)   as opportunity_id,
    cast(null as varchar)   as source,
    cast(null as varchar)   as document_type,
    cast(null as varchar)   as document_url,
    cast(null as varchar)   as title,
    cast(null as varchar)   as content,
    cast(null as timestamp) as fetched_at
where false
