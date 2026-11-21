import duckdb

bdns = duckdb.connect(r"data\bdns.duckdb", read_only=True)

eu_funding = duckdb.connect(r"data/eu_funding.duckdb", read_only=True)

print(bdns.sql("""
    select count(*) total,
           count(fecha_fin_solicitud) con_fecha_fin,
           count(abierto) con_abierto,
           count(*) filter (where disponible) disponibles
    from staging.stg_convocatorias"""))

print(bdns.sql("""
    select numero_convocatoria, fecha_recepcion, abierto,
           fecha_inicio_solicitud, fecha_fin_solicitud, disponible
    from staging.stg_convocatorias limit 10"""))

print(bdns.sql("""
    select column_name from information_schema.columns
    where table_schema = 'raw_c' and table_name = 'convocatorias'
    order by 1""").fetchall())

print(bdns.sql("""
    select abierto, estado_plazo, count(*) n
    from staging.stg_convocatorias group by all order by n desc"""))

print(bdns.sql("""
    select numero_convocatoria, se_publica_diario_oficial, left(text_inicio, 120) t_ini, left(text_fin, 120) t_fin
    from raw_bdns.convocatorias where fecha_fin_solicitud is null limit 8"""))

print(eu_funding.sql("""
    select count(*) total,
           count(deadline_date) con_fecha_fin,
           count(start_date) con_fecha_inicio,
           count(*) filter (where title is not null) con_titulo
    from raw_eu_funding.opportunities"""))

print(eu_funding.sql("""
    select reference, title, call_identifier, type, status,
           start_date, deadline_date, url
    from raw_eu_funding.opportunities
    order by deadline_date nulls last
    limit 10"""))

print(eu_funding.sql("""
    select type, status, count(*) n
    from raw_eu_funding.opportunities
    group by all
    order by n desc"""))

print(eu_funding.sql("""
    select count(*) con_fecha_fin_futura
    from raw_eu_funding.opportunities
    where deadline_date >= current_timestamp"""))

print(eu_funding.sql("""
    select column_name
    from information_schema.columns
    where table_schema = 'raw_eu_funding'
      and table_name = 'opportunities'
    order by 1""").fetchall())


def show(sql, rows=1000):
    bdns.sql(sql).show(max_rows=rows, max_width=250, max_col_width=80)

show("select abierto, estado_plazo, count(*) n from staging.stg_convocatorias group by all order by n desc")    

bdns.sql("select * from staging.stg_convocatorias").write_csv("out.csv")
eu_funding.sql("select * from raw_eu_funding.opportunities").write_csv("out_eu.csv")