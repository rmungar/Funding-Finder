{# Histórico (SCD2) de cada convocatoria: cuándo cambió plazo, importe, estado o texto.
   El raw se actualiza con merge (solo último estado); aquí queda la traza.
   `disponible` está en check_cols para registrar también el momento en que vence el plazo. #}
{% snapshot convocatorias_snapshot %}

{{
    config(
        target_schema='snapshots',
        unique_key='numero_convocatoria',
        strategy='check',
        check_cols=['descripcion', 'fecha_inicio_solicitud', 'fecha_fin_solicitud',
                    'abierto', 'presupuesto_total', 'disponible']
    )
}}

select * from {{ ref('stg_convocatorias') }}

{% endsnapshot %}
