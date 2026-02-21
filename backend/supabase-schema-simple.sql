-- ============================================================
-- SUPABASE DATABASE SCHEMA - SIMPLIFIED
-- Rail Complaint System
-- ============================================================
-- This version is simplified to avoid common errors
-- Run this in your Supabase SQL Editor
-- ============================================================

-- Step 1: Create Users table
CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  name TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Step 2: Create Complaints table
CREATE TABLE IF NOT EXISTS complaints (
  id TEXT PRIMARY KEY,
  user_id BIGINT NOT NULL,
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

-- Step 3: Add foreign key constraint
ALTER TABLE complaints 
DROP CONSTRAINT IF EXISTS complaints_user_id_fkey;

ALTER TABLE complaints 
ADD CONSTRAINT complaints_user_id_fkey 
FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

-- Step 4: Create Indexes
CREATE INDEX IF NOT EXISTS idx_complaints_user_id ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_timestamp ON complaints(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_severity ON complaints(severity);
CREATE INDEX IF NOT EXISTS idx_complaints_category ON complaints(category);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- Step 5: Enable Row Level Security
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;

-- Step 6: Drop old policies if they exist
DROP POLICY IF EXISTS "Service role bypass users" ON users;
DROP POLICY IF EXISTS "Service role bypass complaints" ON complaints;
DROP POLICY IF EXISTS "Allow all for service role users" ON users;
DROP POLICY IF EXISTS "Allow all for service role complaints" ON complaints;

-- Step 7: Create permissive policies
-- These allow full access when using service_role key
CREATE POLICY "Allow all for service role users" 
ON users 
FOR ALL 
USING (true) 
WITH CHECK (true);

CREATE POLICY "Allow all for service role complaints" 
ON complaints 
FOR ALL 
USING (true) 
WITH CHECK (true);

-- ============================================================
-- VERIFICATION
-- ============================================================

-- Check tables exist
SELECT 'Tables created:' as status;
SELECT tablename FROM pg_tables 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check indexes
SELECT 'Indexes created:' as status;
SELECT indexname FROM pg_indexes 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check RLS is enabled
SELECT 'RLS enabled:' as status;
SELECT tablename, rowsecurity 
FROM pg_tables 
WHERE schemaname = 'public' 
  AND tablename IN ('users', 'complaints');

-- Check relationships
SELECT 'Foreign keys:' as status;
SELECT conname, conrelid::regclass, confrelid::regclass
FROM pg_constraint
WHERE contype = 'f'
  AND conrelid IN ('users'::regclass, 'complaints'::regclass);

-- ============================================================
-- SUCCESS!
-- ============================================================
SELECT '✅ Schema setup complete!' as status;
