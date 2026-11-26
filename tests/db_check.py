import duckdb


funding = duckdb.connect(r"data/funding.duckdb", read_only=True)

funding.sql("select * from marts.dim_opportunity").write_csv("out.csv")