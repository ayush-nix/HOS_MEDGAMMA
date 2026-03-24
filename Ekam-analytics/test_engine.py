import sys
sys.path.append('.')
import glob
from processing.data_engine import execute_pandas_query

def main():
    files = glob.glob('data/parquet/*.parquet')
    if not files:
        print("No parquet files found to test.")
        return
        
    analysis_data = {'parquet_path': files[0]}
    
    q1 = "What is the average examination score of students who study more than 5 hours AND have stress level below 5?"
    print(f"Testing Query: {q1}")
    res1 = execute_pandas_query(q1, analysis_data)
    print(f"ENGINE RESULT: {res1}\n")
    
if __name__ == '__main__':
    main()
