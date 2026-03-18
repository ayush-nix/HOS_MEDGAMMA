from storage.db import get_dataset, update_dataset
import pandas as pd
from processing.clustering import generate_clusters
import json
import traceback

try:
    dataset_id = '976a0c550e88'
    ds = get_dataset(dataset_id)
    df = pd.read_parquet(ds['parquet_path'])
    schema = ds.get('schema_json', {})

    print("Running generate_clusters...")
    out = generate_clusters(df, schema)
    print("Keys:", out.keys())
    print("Has scatter:", 'scatter_plot' in out)
    if 'scatter_plot' in out:
        print("X Label:", out['scatter_plot'].get('x_label'))
        print("Y Label:", out['scatter_plot'].get('y_label'))

    s = ds.get('stats_json', {})
    s.pop('segments', None)
    update_dataset(dataset_id, stats_json=s)
    print("DB cache cleared for standard student data.")
except Exception as e:
    traceback.print_exc()
