import duckdb

c = duckdb.connect(r"data\bdns.duckdb", read_only=True)

print(c.sql("""
    select count(*) total,
           count(fecha_fin_solicitud) con_fecha_fin,
           count(abierto) con_abierto,
           count(*) filter (where disponible) disponibles
    from staging.stg_convocatorias"""))

print(c.sql("""
    select numero_convocatoria, fecha_recepcion, abierto,
           fecha_inicio_solicitud, fecha_fin_solicitud, disponible
    from staging.stg_convocatorias limit 10"""))

print(c.sql("""
    select column_name from information_schema.columns
    where table_schema = 'raw_bdns' and table_name = 'convocatorias'
    order by 1""").fetchall())

print(c.sql("""
    select abierto, estado_plazo, count(*) n
    from staging.stg_convocatorias group by all order by n desc"""))

print(c.sql("""
    select numero_convocatoria, se_publica_diario_oficial, left(text_inicio, 120) t_ini, left(text_fin, 120) t_fin
    from raw_bdns.convocatorias where fecha_fin_solicitud is null limit 8"""))


def show(sql, rows=1000):
    c.sql(sql).show(max_rows=rows, max_width=250, max_col_width=80)

show("select abierto, estado_plazo, count(*) n from staging.stg_convocatorias group by all order by n desc")    