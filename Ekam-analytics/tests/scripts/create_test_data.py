import pandas as pd
import numpy as np
import uuid
import os
from datetime import datetime, timedelta

os.makedirs('tests/fixtures', exist_ok=True)

# 1. Small Clean Dataset
df_clean = pd.DataFrame({
    'id': range(1, 101),
    'date': [datetime.today() - timedelta(days=x) for x in range(100)],
    'category': np.random.choice(['A', 'B', 'C'], 100),
    'numeric_val': np.random.normal(50, 10, 100),
    'is_active': np.random.choice([True, False], 100)
})
df_clean.to_csv('tests/fixtures/small_clean.csv', index=False)

# 2. Noisy Dataset (Missing values, Outliers, Mixed types)
df_noisy = pd.DataFrame({
    'id': range(1, 101),
    'age': np.random.randint(18, 90, 100).astype(float),
    'income': np.random.normal(50000, 15000, 100),
    'status': np.random.choice(['Online', 'Offline', 'Away', np.nan], 100)
})
# Inject missing values
df_noisy.loc[5:15, 'age'] = np.nan
# Inject outliers
df_noisy.loc[20:25, 'income'] = 999999999
# Inject mixed types (Python objects) represented as strings in CSV
df_noisy.loc[30:35, 'age'] = 'Unknown'
df_noisy.to_csv('tests/fixtures/noisy.csv', index=False)

# 3. Imbalanced & Constant Dataset
df_imbalanced = pd.DataFrame({
    'id': range(1, 1001),
    'target_class': np.random.choice(['Majority', 'Minority'], 1000, p=[0.99, 0.01]),
    'constant_col': ['Always Same'] * 1000,
    'near_constant': np.random.choice(['A', 'B'], 1000, p=[0.999, 0.001])
})
df_imbalanced.to_csv('tests/fixtures/imbalanced.csv', index=False)

# 4. High Cardinality
df_high_card = pd.DataFrame({
    'uuid': [str(uuid.uuid4()) for _ in range(5000)],
    'user_name': [f"User_{i}" for i in range(5000)],
    'value': np.random.rand(5000)
})
df_high_card.to_csv('tests/fixtures/high_cardinality.csv', index=False)

# 5. Time Series
dates = pd.date_range(start='2020-01-01', periods=500, freq='D')
trend = np.linspace(10, 50, 500)
seasonality = np.sin(np.arange(500) * (2 * np.pi / 30)) * 5
noise = np.random.normal(0, 2, 500)
df_ts = pd.DataFrame({
    'date': dates,
    'sales': trend + seasonality + noise,
    'store': 'Store_A'
})
df_ts.to_csv('tests/fixtures/time_series.csv', index=False)

# 6. Malformed CSV (pipe separated, missing headers, etc.)
with open('tests/fixtures/malformed_pipe.csv', 'w') as f:
    f.write("col1|col2|col3\n")
    f.write("A|100|true\n")
    f.write("B|200|false\n")
    # Missing column
    f.write("C|300\n")
    # Extra column
    f.write("D|400|true|extra\n")

# 7. Empty File
with open('tests/fixtures/empty.csv', 'w') as f:
    pass

# 8. Large file (Wait, creating a 1 million row file might take a few seconds)
# We will create it if needed, but let's stick to 200,000 for now to be safe and test chunking.
# 50MB is the threshold, let's make it just big enough
# Each numeric column is ~8 bytes, 10 columns = 80 bytes. 200,000 * 80 = 16MB. 
# Let's make it 600,000 rows to ensure it hits 50MB+ (the chunking threshold is 50,000,000 bytes)
# Actually, the large file is better tested via UI to see chunking. Let's do a 600k row one.
df_large = pd.DataFrame({
    'id': range(1, 600001),
    'val1': np.random.rand(600000),
    'val2': np.random.rand(600000),
    'cat1': np.random.choice(['A', 'B', 'C', 'D'], 600000),
    'cat2': np.random.choice(['X', 'Y', 'Z'], 600000),
    'text': ['Sample text ' + str(i) for i in range(600000)]
})
df_large.to_csv('tests/fixtures/large.csv', index=False)

print("All test datasets generated in tests/fixtures/")
