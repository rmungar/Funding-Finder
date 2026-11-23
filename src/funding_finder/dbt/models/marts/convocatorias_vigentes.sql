{# Convocatorias disponibles hoy, con sectores y beneficiarios agregados.
   Es la tabla sobre la que se hará el filtrado duro + RAG. #}
with sectores as (
    select
        numero_convocatoria,
        count(*)                                  as n_sectores,
        list(distinct sector_codigo)              as sectores_codigos,
        list(distinct sector_descripcion)         as sectores_descripciones
    from {{ ref('stg_convocatorias_sectores') }}
    group by 1
),
beneficiarios as (
    select
        numero_convocatoria,
        list(distinct beneficiario_descripcion)   as beneficiarios
    from {{ ref('stg_convocatorias_beneficiarios') }}
    group by 1
)

select
    c.*,
    coalesce(s.n_sectores, 0)                     as n_sectores,
    s.sectores_codigos,
    s.sectores_descripciones,
    b.beneficiarios
from {{ ref('stg_convocatorias') }} c
left join sectores s       using (numero_convocatoria)
left join beneficiarios b  using (numero_convocatoria)
where c.disponible
