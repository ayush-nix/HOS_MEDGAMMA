import requests
import json

API_URL = "http://localhost:5000"

def test_forecast():
    # We know time_series.csv is file ID 58a694f16cef from previous logs,
    # but let's query the app to find it dynamically.
    res = requests.get(f"{API_URL}/api/datasets").json()
    ts_id = None
    for ds in res:
        if ds.get('original_name') == 'time_series.csv':
            ts_id = ds.get('id')
            break
            
    if not ts_id:
        print("Time series dataset not found!")
        return
        
    print(f"Testing forecast for dataset {ts_id}")
    
    # Run forecast
    payload = {
        "datetime_col": "date",
        "value_col": "sales",
        "periods": 30
    }
    f_res = requests.post(f"{API_URL}/api/dataset/{ts_id}/forecast", json=payload)
    print(f"Forecast Status: {f_res.status_code}")
    if f_res.status_code == 200:
        data = f_res.json()
        print(f"Forecast Success: {data.get('success')}")
        print(f"Best Model: {data.get('best_model')}")
        print(f"Metrics: {data.get('metrics')}")
    else:
        print(f"Error: {f_res.text}")

if __name__ == "__main__":
    test_forecast()
