{# Usa el nombre de esquema tal cual (staging, marts, snapshots), sin prefijo "main_". #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}


{# Convierte texto/fecha/timestamp en DATE. Acepta 'YYYY-MM-DD...' y 'dd/mm/yyyy'. #}
{% macro parse_fecha(expr) -%}
    coalesce(
        cast(try_strptime(substr(cast({{ expr }} as varchar), 1, 10), '%Y-%m-%d') as date),
        cast(try_strptime(substr(cast({{ expr }} as varchar), 1, 10), '%d/%m/%Y') as date)
    )
{%- endmacro %}


{# Devuelve la columna (con alias snake_case) o NULL tipado si dlt aún no la ha creado.
   Así el staging no se rompe si la API no devuelve algún campo. #}
{% macro safe_col(relation, name, sql_type='varchar') -%}
    {%- if execute -%}
        {%- set cols = adapter.get_columns_in_relation(relation) | map(attribute='name') | map('lower') | list -%}
        {%- if name | lower in cols -%}
            cast("{{ name }}" as {{ sql_type }})
        {%- else -%}
            cast(null as {{ sql_type }})
        {%- endif -%}
    {%- else -%}
        cast(null as {{ sql_type }})
    {%- endif -%}
{%- endmacro %}
