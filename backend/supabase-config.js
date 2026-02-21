const { createClient } = require('@supabase/supabase-js');
require('dotenv').config();

// Supabase client configuration
const supabaseUrl = process.env.SUPABASE_URL;
const supabaseKey = process.env.SUPABASE_SERVICE_KEY || process.env.SUPABASE_ANON_KEY;

if (!supabaseUrl || !supabaseKey) {
  console.error('ERROR: Missing Supabase credentials in .env file');
  console.error('Please set SUPABASE_URL and SUPABASE_SERVICE_KEY or SUPABASE_ANON_KEY');
  process.exit(1);
}

// Create Supabase client
const supabase = createClient(supabaseUrl, supabaseKey, {
  auth: {
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: false
  }
});

// Database initialization SQL
const initSQL = `
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Users table (optional if using Supabase Auth)
CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  name TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Complaints table
CREATE TABLE IF NOT EXISTS complaints (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  text TEXT NOT NULL,
  category TEXT NOT NULL,
  final_category TEXT,
  severity TEXT NOT NULL,
  priority_flag TEXT,
  confidence REAL,
  confidence_category REAL,
  confidence_severity REAL,
  location TEXT,
  coordinates JSONB,
  zone TEXT,
  train_no TEXT,
  timestamp TIMESTAMPTZ DEFAULT NOW(),
  ai_analysis JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Add indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_complaints_user_id ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_timestamp ON complaints(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_severity ON complaints(severity);
CREATE INDEX IF NOT EXISTS idx_complaints_category ON complaints(category);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- Row Level Security (RLS) Policies
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;

-- Users can read their own data
CREATE POLICY IF NOT EXISTS "Users can read own data" ON users
  FOR SELECT USING (auth.uid()::text = id::text);

-- Users can read only their own complaints
CREATE POLICY IF NOT EXISTS "Users can read own complaints" ON complaints
  FOR SELECT USING (auth.uid()::text = user_id::text);

-- Users can insert their own complaints
CREATE POLICY IF NOT EXISTS "Users can insert own complaints" ON complaints
  FOR INSERT WITH CHECK (auth.uid()::text = user_id::text);

-- Users can update their own complaints
CREATE POLICY IF NOT EXISTS "Users can update own complaints" ON complaints
  FOR UPDATE USING (auth.uid()::text = user_id::text);

-- Users can delete their own complaints
CREATE POLICY IF NOT EXISTS "Users can delete own complaints" ON complaints
  FOR DELETE USING (auth.uid()::text = user_id::text);
`;

async function initializeDatabase() {
  console.log('Initializing Supabase database schema...');
  console.log('Please run the SQL in initSQL manually in your Supabase SQL Editor');
  console.log('Or use the Supabase CLI: supabase db push');
}

module.exports = {
  supabase,
  initializeDatabase,
  initSQL
};
