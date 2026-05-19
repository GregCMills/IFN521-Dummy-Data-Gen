# Install dependencies as needed:
# pip install kagglehub[pandas-datasets]
import kagglehub
from kagglehub import KaggleDatasetAdapter
import pandas as pd

# Set the path to the file you'd like to load
file_path = "test_data/heart_rate.csv"

# Load the latest version
df = pd.read_csv(file_path)

print("First 5 records:", df.head())