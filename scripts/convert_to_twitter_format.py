import pandas as pd
import re
from datetime import datetime, timedelta
import random

# Set random seed for reproducibility
random.seed(42)

# Load the railway complaints dataset
print("Loading railway complaints dataset...")
# Try different encodings to handle special characters
try:
    df = pd.read_csv('../data/raw/train.csv', encoding='utf-8')
except UnicodeDecodeError:
    try:
        df = pd.read_csv('../data/raw/train.csv', encoding='latin-1')
    except:
        df = pd.read_csv('../data/raw/train.csv', encoding='cp1252')
print(f"Loaded {len(df)} records")

# Function to extract author_id from SentimentText
def extract_author_id(text):
    """
    Extract the first mentioned handle from text (e.g., @RailMinIndia → RailMinIndia)
    If no handle found, return 'Passenger'
    """
    if pd.isna(text):
        return "Passenger"
    
    # Find all @mentions using regex
    mentions = re.findall(r'@(\w+)', str(text))
    
    # Return first mention if found, otherwise 'Passenger'
    return mentions[0] if mentions else "Passenger"

# Function to generate random recent datetime
def generate_random_datetime():
    """
    Generate a random datetime within the last 3 months (recent)
    Format: YYYY-MM-DD HH:MM:SS
    """
    # Current date (February 20, 2026)
    end_date = datetime(2026, 2, 20)
    # 3 months ago
    start_date = end_date - timedelta(days=90)
    
    # Generate random datetime between start and end
    time_between = end_date - start_date
    random_days = random.randrange(time_between.days)
    random_seconds = random.randrange(24 * 60 * 60)
    
    random_date = start_date + timedelta(days=random_days, seconds=random_seconds)
    return random_date.strftime('%Y-%m-%d %H:%M:%S')

# Create the transformed dataset
print("\nTransforming data...")

# 1. tweet_id = Item ID
df['tweet_id'] = df['Item ID']

# 2. author_id = extract first mentioned handle from SentimentText
df['author_id'] = df['SentimentText'].apply(extract_author_id)

# 3. inbound = TRUE if complaint from passenger (Sentiment <= 4), otherwise FALSE
df['inbound'] = df['Sentiment'].apply(lambda x: True if x <= 4 else False)

# 4. created_at = generate random recent datetime
df['created_at'] = [generate_random_datetime() for _ in range(len(df))]

# 5. text = SentimentText
df['text'] = df['SentimentText']

# 6. response_tweet_id = sequential id + 100000
df['response_tweet_id'] = df['Item ID'] + 100000

# 7. in_response_to_tweet_id = original tweet_id if it's a reply, else empty
# For passenger complaints (inbound=True), this is empty as they initiate the conversation
# For responses (inbound=False), this references the original tweet
df['in_response_to_tweet_id'] = df.apply(
    lambda row: row['tweet_id'] if not row['inbound'] else '',
    axis=1
)

# Select only the required columns in the correct order
output_columns = [
    'tweet_id',
    'author_id',
    'inbound',
    'created_at',
    'text',
    'response_tweet_id',
    'in_response_to_tweet_id'
]

df_converted = df[output_columns].copy()

# Ensure no null values - fill any potential nulls
print("\nChecking for null values...")
null_counts = df_converted.isnull().sum()
print(f"Null values per column:\n{null_counts}")

# Fill any remaining nulls
df_converted['text'] = df_converted['text'].fillna('')
df_converted['author_id'] = df_converted['author_id'].fillna('Passenger')
df_converted['in_response_to_tweet_id'] = df_converted['in_response_to_tweet_id'].fillna('')

# Verify no nulls remain
print(f"\nNull values after cleaning: {df_converted.isnull().sum().sum()}")

# Save the converted dataset
output_file = '../data/output/train_converted.csv'
df_converted.to_csv(output_file, index=False)
print(f"\nConversion complete! Saved to {output_file}")

# Display sample of converted data
print("\nSample of converted data (first 5 rows):")
print(df_converted.head())

# Display statistics
print(f"\nDataset statistics:")
print(f"Total records: {len(df_converted)}")
print(f"Inbound (passenger) tweets: {df_converted['inbound'].sum()}")
print(f"Outbound (response) tweets: {(~df_converted['inbound']).sum()}")
print(f"Unique authors: {df_converted['author_id'].nunique()}")
