{# SCD2 history of the canonical opportunities.  Freshness columns are left
   out of check_cols so a normal weekly re-ingest does not create a new version
   when nothing meaningful changed. #}
{% snapshot dim_opportunity_snapshot %}

{{
    config(
        target_schema='snapshots',
        unique_key='opportunity_id',
        strategy='check',
        check_cols=['title', 'organization', 'status', 'deadline', 'amount_text',
                    'is_open', 'is_upcoming', 'is_permanent']
    )
}}

select * from {{ ref('dim_opportunity') }}

{% endsnapshot %}
