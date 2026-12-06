import pybaseball
pybaseball.cache.enable()
df = pybaseball.statcast(start_dt='2025-07-01', end_dt='2025-07-07')
df.to_csv('sample.csv', index=False)
print(df.shape, df.columns.tolist())