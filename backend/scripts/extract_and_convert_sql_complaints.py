"""
Railway Complaints Extraction and Conversion Tool

This script extracts railway-related complaints from a SQL dump file,
converts them to Twitter customer support format, and appends to existing dataset.

Author: Production-ready implementation
Date: February 20, 2026
"""

import pandas as pd
import re
import csv
from datetime import datetime, timedelta
import random
import os
import sys

# Set random seed for reproducibility
RANDOM_SEED = 42
random.seed(RANDOM_SEED)

# Railway-related keywords for filtering (case-insensitive)
RAILWAY_KEYWORDS = [
    'railway',
    'railways',
    'train',
    'platform',
    'coach',
    'pnr',
    'irctc',
    'railminindia',
    'railmadad'
]

# File paths (relative to scripts/ folder)
SQL_DUMP_FILE = '../data/raw/Complaints_Reports_Data.sql'
INTERMEDIATE_CSV = '../data/intermediate/railway_complaints.csv'
FINAL_OUTPUT_CSV = '../data/output/train_converted_merged.csv'


def compile_keyword_pattern():
    """
    Compile a case-insensitive regex pattern for railway keywords.
    
    Returns:
        re.Pattern: Compiled regex pattern for efficient matching
    """
    # Create alternation pattern: (railway|railways|train|...)
    pattern_string = '|'.join(map(re.escape, RAILWAY_KEYWORDS))
    return re.compile(pattern_string, re.IGNORECASE)


def extract_values_from_insert(line, keyword_pattern):
    """
    Extract complaint ID and text from SQL INSERT statements.
    Handles escaped quotes and NULL values.
    
    Args:
        line (str): SQL line containing INSERT statement
        keyword_pattern (re.Pattern): Compiled regex pattern for keywords
        
    Returns:
        list: List of tuples (complaint_id, complaint_text) for railway complaints
    """
    extracted = []
    
    # Match INSERT INTO statements with VALUES clause
    if not re.search(r'INSERT\s+INTO', line, re.IGNORECASE):
        return extracted
    
    # Find the VALUES portion
    values_match = re.search(r'VALUES\s+(.+)', line, re.IGNORECASE)
    if not values_match:
        return extracted
    
    values_portion = values_match.group(1)
    
    # Pattern to match individual records: (id,'text',...)
    # This handles escaped quotes (\') and multiple records
    # Pattern explanation:
    # \( - opening parenthesis
    # (\d+) - capture group 1: complaint ID (digits)
    # \s*,\s* - comma with optional whitespace
    # '((?:[^'\\]|\\.)*)' - capture group 2: text with escaped quotes handled
    # .*? - non-greedy match for remaining fields
    # \) - closing parenthesis
    record_pattern = r'\((\d+)\s*,\s*\'((?:[^\'\\]|\\.)*?)\'[^)]*?\)'
    
    for match in re.finditer(record_pattern, values_portion):
        complaint_id = match.group(1)
        complaint_text = match.group(2)
        
        # Skip NULL or empty values
        if not complaint_text or complaint_text.upper() == 'NULL':
            continue
        
        # Unescape quotes and other SQL escape sequences
        complaint_text = complaint_text.replace("\\'", "'")
        complaint_text = complaint_text.replace("\\\"", "\"")
        complaint_text = complaint_text.replace("\\\\", "\\")
        
        # Check if complaint contains railway keywords
        if keyword_pattern.search(complaint_text):
            extracted.append((complaint_id, complaint_text))
    
    return extracted


def extract_railway_complaints_from_sql(sql_file, output_csv):
    """
    Stream through SQL dump file and extract railway-related complaints.
    Uses line-by-line processing to handle large files efficiently.
    
    Args:
        sql_file (str): Path to SQL dump file
        output_csv (str): Path to output CSV file
        
    Returns:
        int: Number of railway complaints extracted
    """
    print(f"Starting extraction from {sql_file}...")
    print(f"Looking for keywords: {', '.join(RAILWAY_KEYWORDS)}")
    
    keyword_pattern = compile_keyword_pattern()
    complaint_count = 0
    line_count = 0
    
    try:
        # Open output CSV for writing
        with open(output_csv, 'w', newline='', encoding='utf-8') as csvfile:
            csv_writer = csv.writer(csvfile)
            # Write header
            csv_writer.writerow(['complaint_id', 'complaint_text'])
            
            # Stream through SQL file line by line
            # Try multiple encodings to handle different file formats
            encodings = ['utf-8', 'latin-1', 'cp1252']
            sql_handle = None
            
            for encoding in encodings:
                try:
                    sql_handle = open(sql_file, 'r', encoding=encoding)
                    break
                except (UnicodeDecodeError, FileNotFoundError):
                    if sql_handle:
                        sql_handle.close()
                    continue
            
            if sql_handle is None:
                raise FileNotFoundError(f"Could not open {sql_file} with any encoding")
            
            try:
                for line in sql_handle:
                    line_count += 1
                    
                    # Show progress every 1000 lines
                    if line_count % 1000 == 0:
                        print(f"Processed {line_count} lines, found {complaint_count} railway complaints...", end='\r')
                    
                    # Extract complaints from this line
                    complaints = extract_values_from_insert(line, keyword_pattern)
                    
                    # Write extracted complaints to CSV
                    for complaint_id, complaint_text in complaints:
                        csv_writer.writerow([complaint_id, complaint_text])
                        complaint_count += 1
                        
            finally:
                sql_handle.close()
        
        print(f"\n\nExtraction complete!")
        print(f"Total lines processed: {line_count}")
        print(f"Railway complaints found: {complaint_count}")
        print(f"Saved to: {output_csv}")
        
        return complaint_count
        
    except FileNotFoundError:
        print(f"ERROR: File {sql_file} not found!")
        raise
    except Exception as e:
        print(f"ERROR during extraction: {str(e)}")
        raise


def generate_random_datetime():
    """
    Generate a random datetime within the last 3 months (recent).
    Format: ISO 8601 (YYYY-MM-DD HH:MM:SS)
    
    Returns:
        str: Random datetime string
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


def generate_random_passenger_id():
    """
    Generate a random numeric ID for passenger (6-10 digits).
    
    Returns:
        str: Random passenger ID
    """
    return str(random.randint(100000, 9999999999))


def convert_to_twitter_format(input_csv):
    """
    Convert railway complaints CSV to Twitter customer support format.
    
    Args:
        input_csv (str): Path to railway_complaints.csv
        
    Returns:
        pd.DataFrame: Converted dataframe in Twitter format
    """
    print(f"\n{'='*60}")
    print("STEP 2: Converting to Twitter customer support format...")
    print(f"{'='*60}\n")
    
    # Load railway complaints
    try:
        df = pd.read_csv(input_csv, encoding='utf-8')
        print(f"Loaded {len(df)} railway complaints from {input_csv}")
    except FileNotFoundError:
        print(f"ERROR: {input_csv} not found!")
        raise
    except Exception as e:
        print(f"ERROR loading CSV: {str(e)}")
        raise
    
    # Check if dataframe is empty
    if df.empty:
        print("WARNING: No complaints to convert!")
        return pd.DataFrame()
    
    # Conversion process
    print("\nApplying conversion rules...")
    
    # 1. tweet_id = complaint_id
    df['tweet_id'] = df['complaint_id'].astype(int)
    
    # 2. author_id = generate random numeric ID for passenger
    df['author_id'] = [generate_random_passenger_id() for _ in range(len(df))]
    
    # 3. inbound = TRUE (since these are all complaints from passengers)
    df['inbound'] = True
    
    # 4. created_at = generate realistic random recent datetime
    df['created_at'] = [generate_random_datetime() for _ in range(len(df))]
    
    # 5. text = complaint_text
    df['text'] = df['complaint_text']
    
    # 6. response_tweet_id = tweet_id + 100000
    df['response_tweet_id'] = df['tweet_id'] + 100000
    
    # 7. in_response_to_tweet_id = NULL (empty string for CSV)
    df['in_response_to_tweet_id'] = ''
    
    # Select only required columns in correct order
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
    
    # Ensure no null values
    print("\nChecking for null values...")
    null_counts = df_converted.isnull().sum()
    if null_counts.sum() > 0:
        print(f"WARNING: Found null values:\n{null_counts[null_counts > 0]}")
        
        # Fill nulls
        df_converted['text'] = df_converted['text'].fillna('')
        df_converted['author_id'] = df_converted['author_id'].fillna('Passenger')
        df_converted['in_response_to_tweet_id'] = df_converted['in_response_to_tweet_id'].fillna('')
        print("Null values filled.")
    else:
        print("No null values found - data is clean!")
    
    print(f"\nConversion complete: {len(df_converted)} records ready")
    
    return df_converted


def append_to_existing_dataset(new_data_df, output_file):
    """
    Append new converted data to existing train_converted.csv.
    Handles case where file exists or doesn't exist.
    
    Args:
        new_data_df (pd.DataFrame): New data to append
        output_file (str): Path to output file
    """
    print(f"\n{'='*60}")
    print(f"Appending to {output_file}...")
    print(f"{'='*60}\n")
    
    if new_data_df.empty:
        print("No data to append!")
        return
    
    try:
        # Check if original train_converted.csv exists
        original_file = '../data/output/train_converted.csv'
        if os.path.exists(original_file):
            # Load existing data from original file
            existing_df = pd.read_csv(original_file, encoding='utf-8')
            print(f"Existing dataset has {len(existing_df)} records")
            
            # Get max tweet_id to avoid conflicts
            max_existing_id = existing_df['tweet_id'].max()
            print(f"Max existing tweet_id: {max_existing_id}")
            
            # Adjust new tweet_ids to avoid conflicts
            min_new_id = new_data_df['tweet_id'].min()
            print(f"Min new tweet_id: {min_new_id}")
            
            if min_new_id <= max_existing_id:
                print(f"Adjusting new tweet IDs to avoid conflicts...")
                id_offset = max_existing_id + 1 - min_new_id
                new_data_df['tweet_id'] = new_data_df['tweet_id'] + id_offset
                new_data_df['response_tweet_id'] = new_data_df['tweet_id'] + 100000
                print(f"Added offset of {id_offset} to new tweet IDs")
            
            # Combine datasets
            combined_df = pd.concat([existing_df, new_data_df], ignore_index=True)
            print(f"Combined dataset now has {len(combined_df)} records")
            
        else:
            print(f"{original_file} does not exist, using only new data...")
            combined_df = new_data_df
        
        # Save combined dataset to new file
        combined_df.to_csv(output_file, index=False, encoding='utf-8')
        print(f"\n✓ Successfully saved to {output_file}")
        
        # Display sample
        print(f"\nSample of appended data (last 5 rows):")
        print(combined_df.tail())
        
        # Display statistics
        print(f"\n{'='*60}")
        print("FINAL DATASET STATISTICS")
        print(f"{'='*60}")
        print(f"Total records: {len(combined_df)}")
        print(f"Inbound (passenger) tweets: {combined_df['inbound'].sum()}")
        print(f"Outbound (response) tweets: {(~combined_df['inbound']).sum()}")
        print(f"Unique authors: {combined_df['author_id'].nunique()}")
        print(f"Date range: {combined_df['created_at'].min()} to {combined_df['created_at'].max()}")
        
    except Exception as e:
        print(f"ERROR during append operation: {str(e)}")
        raise


def main():
    """
    Main execution function orchestrating the entire pipeline.
    """
    print("="*60)
    print("RAILWAY COMPLAINTS EXTRACTION & CONVERSION PIPELINE")
    print("="*60)
    print(f"Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Random seed: {RANDOM_SEED} (for reproducibility)\n")
    
    try:
        # STEP 1: Extract railway complaints from SQL dump
        print(f"{'='*60}")
        print("STEP 1: Extracting railway complaints from SQL dump...")
        print(f"{'='*60}\n")
        
        complaint_count = extract_railway_complaints_from_sql(
            SQL_DUMP_FILE, 
            INTERMEDIATE_CSV
        )
        
        if complaint_count == 0:
            print("\nWARNING: No railway complaints found in SQL dump!")
            print("Pipeline terminated.")
            return
        
        # STEP 2: Convert to Twitter format
        converted_df = convert_to_twitter_format(INTERMEDIATE_CSV)
        
        if converted_df.empty:
            print("\nWARNING: Conversion resulted in empty dataset!")
            print("Pipeline terminated.")
            return
        
        # STEP 3: Append to existing dataset
        append_to_existing_dataset(converted_df, FINAL_OUTPUT_CSV)
        
        # Success summary
        print(f"\n{'='*60}")
        print("✓ PIPELINE COMPLETED SUCCESSFULLY!")
        print(f"{'='*60}")
        print(f"End time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"\nOutput files created:")
        print(f"  - {INTERMEDIATE_CSV} (intermediate railway complaints)")
        print(f"  - {FINAL_OUTPUT_CSV} (final converted dataset)")
        
    except KeyboardInterrupt:
        print("\n\nPipeline interrupted by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n{'='*60}")
        print("✗ PIPELINE FAILED!")
        print(f"{'='*60}")
        print(f"Error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
