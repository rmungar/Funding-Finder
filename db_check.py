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