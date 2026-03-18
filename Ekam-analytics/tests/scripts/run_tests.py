import requests
import json
import os
import glob
import time

API_URL = "http://localhost:5000"

def test_upload(file_path):
    print(f"\\n--- Testing {os.path.basename(file_path)} ---")
    
    url = f"{API_URL}/api/upload"
    try:
        with open(file_path, 'rb') as f:
            files = {'file': (os.path.basename(file_path), f, 'text/csv')}
            response = requests.post(url, files=files)
            
        print(f"Status Code: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"Success: {data.get('success')}")
            print(f"File ID: {data.get('file_id')}")
            print(f"Rows: {data.get('rows')}, Cols: {data.get('cols')}")
            print(f"Warnings: {data.get('warnings')}")
            
            # Now let's test a few endpoints
            file_id = data.get('file_id')
            
            # Test Quality
            q_res = requests.get(f"{API_URL}/api/dataset/{file_id}/quality").json()
            print(f"Quality Score: {q_res.get('score')} ({q_res.get('letter_grade')})")
            
            # Test Intel Brief
            i_res = requests.get(f"{API_URL}/api/dataset/{file_id}/intel-brief").json()
            print("Intel Brief available:", 'brief' in i_res)
            
            # Test Forecasting if possible
            # Just test the ts_info endpoint to see if it detected a time series
            ts_res = requests.get(f"{API_URL}/api/dataset/{file_id}/ts_info").json()
            print("Time Series Detected:", ts_res.get('has_time_series', False))
            if ts_res.get('has_time_series'):
                print(f"Datetime col: {ts_res.get('datetime_col')}, Target col: {ts_res.get('target_cols', [])}")
                
        else:
            print(f"Error: {response.text}")
    except Exception as e:
        print(f"Exception during test: {str(e)}")


def main():
    fixtures = glob.glob('tests/fixtures/*.csv')
    for f in sorted(fixtures):
        test_upload(f)
        time.sleep(1)

if __name__ == "__main__":
    main()
