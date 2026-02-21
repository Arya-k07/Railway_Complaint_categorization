-- ============================================================
-- SUPABASE DATABASE SCHEMA
-- Rail Complaint System
-- ============================================================
-- Run this script in your Supabase SQL Editor to set up tables,
-- indexes, and Row Level Security policies.
-- ============================================================

-- Enable UUID extension (optional, for future use)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- TABLES
-- ============================================================

-- Users table (for custom authentication)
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

-- ============================================================
-- INDEXES
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_complaints_user_id ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_timestamp ON complaints(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_severity ON complaints(severity);
CREATE INDEX IF NOT EXISTS idx_complaints_category ON complaints(category);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- ============================================================
-- ROW LEVEL SECURITY (RLS)
-- ============================================================

-- Drop existing policies if any (for idempotency)
DROP POLICY IF EXISTS "Service role bypass users" ON users;
DROP POLICY IF EXISTS "Service role bypass complaints" ON complaints;

-- Enable RLS on both tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;

-- Create policies allowing service role full access
-- (The server will use service_role key to bypass user-level restrictions)
-- These policies allow ALL operations (SELECT, INSERT, UPDATE, DELETE) for any authenticated request
CREATE POLICY "Service role bypass users" ON users
  FOR ALL 
  TO authenticated, anon
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Service role bypass complaints" ON complaints
  FOR ALL 
  TO authenticated, anon
  USING (true)
  WITH CHECK (true);

-- ============================================================
-- OPTIONAL: Sample Data
-- ============================================================
-- Uncomment to insert test data

/*
-- Test user
INSERT INTO users (email, password, name) VALUES 
  ('test@example.com', '$2a$10$abcdefghijklmnopqrstuvwxyz', 'Test User')
ON CONFLICT (email) DO NOTHING;

-- Test complaint
INSERT INTO complaints (
  id, user_id, text, category, severity, 
  confidence, location, timestamp
) VALUES (
  'COMP-TEST-001',
  (SELECT id FROM users WHERE email = 'test@example.com'),
  'Test complaint about train cleanliness',
  'Cleanliness',
  'Medium',
  0.85,
  'New Delhi Railway Station',
  NOW()
) ON CONFLICT (id) DO NOTHING;
*/

-- ============================================================
-- VERIFICATION QUERIES
-- ============================================================
-- Run these to verify the setup

-- Check tables exist
SELECT tablename FROM pg_tables 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check indexes
SELECT indexname FROM pg_indexes 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check RLS is enabled
SELECT tablename, rowsecurity 
FROM pg_tables 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check policies
SELECT tablename, policyname 
FROM pg_policies 
WHERE schemaname = 'public';

-- ============================================================
-- SUCCESS!
-- ============================================================
-- If all verification queries return results, you're all set!
-- Start your server with: npm run start
-- ============================================================
