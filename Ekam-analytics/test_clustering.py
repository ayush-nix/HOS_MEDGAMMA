from storage.db import get_dataset, update_dataset
import pandas as pd
from processing.clustering import generate_clusters

dataset_id = '557bb007ceb6'
ds = get_dataset(dataset_id)
df = pd.read_parquet(ds['parquet_path'])
schema = ds.get('schema_json', {})

# Directly test the function 
out = generate_clusters(df, schema)
print("Keys in output:", out.keys())
print("Has scatter_plot:", 'scatter_plot' in out)

# Clear the cache
s = ds.get('stats_json', {})
s.pop('segments', None)
update_dataset(dataset_id, stats_json=s)
print("Cache cleared.")
