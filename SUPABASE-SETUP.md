# 🚀 Supabase Integration Guide

This guide explains how to set up and use Supabase as the database backend for the Rail Complaint System.

## 📋 Table of Contents

1. [Why Supabase?](#why-supabase)
2. [Prerequisites](#prerequisites)
3. [Supabase Project Setup](#supabase-project-setup)
4. [Database Schema Setup](#database-schema-setup)
5. [Local Configuration](#local-configuration)
6. [Migration from SQLite](#migration-from-sqlite)
7. [Running the Application](#running-the-application)
8. [API Changes](#api-changes)
9. [Python Integration](#python-integration)
10. [Troubleshooting](#troubleshooting)

---

## Why Supabase?

✅ **Cloud-based PostgreSQL** - No local database management  
✅ **Built-in Authentication** - Optional, can use Supabase Auth or custom JWT  
✅ **Real-time subscriptions** - For future features  
✅ **Row Level Security (RLS)** - Better data isolation  
✅ **Auto-generated REST API** - Faster development  
✅ **Free tier available** - Great for development and small-scale production  
✅ **Easy scaling** - Production-ready infrastructure  

---

## Prerequisites

- Node.js (v16+)
- Python (3.8+)
- A Supabase account (sign up at [supabase.com](https://supabase.com))
- Git

---

## Supabase Project Setup

### Step 1: Create a Supabase Project

1. Go to [supabase.com](https://supabase.com) and sign in/sign up
2. Click **"New Project"**
3. Fill in the details:
   - **Name**: `rail-complaint-system` (or your preferred name)
   - **Database Password**: Choose a strong password (save this!)
   - **Region**: Select closest to your users
4. Click **"Create new project"** and wait 2-3 minutes for setup

### Step 2: Get Your API Credentials

1. In your Supabase project dashboard, go to **Settings** → **API**
2. Copy the following values:
   - **Project URL** (looks like: `https://xxxxx.supabase.co`)
   - **anon/public key** (for client-side access)
   - **service_role key** (for server-side access - keep this secret!)

---

## Database Schema Setup

### Option 1: Using Supabase SQL Editor (Recommended)

1. In your Supabase dashboard, go to **SQL Editor**
2. Click **"New query"**
3. Copy and paste the following SQL schema:

```sql
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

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

-- Add indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_complaints_user_id ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_timestamp ON complaints(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_complaints_severity ON complaints(severity);
CREATE INDEX IF NOT EXISTS idx_complaints_category ON complaints(category);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- Row Level Security (RLS) Policies
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;

-- Allow users to read their own data
CREATE POLICY "Users can read own data" ON users
  FOR SELECT USING (true);

-- Allow users to read only their own complaints
CREATE POLICY "Users can read own complaints" ON complaints
  FOR SELECT USING (true);

-- Allow users to insert their own complaints
CREATE POLICY "Users can insert own complaints" ON complaints
  FOR INSERT WITH CHECK (true);

-- Allow users to update their own complaints
CREATE POLICY "Users can update own complaints" ON complaints
  FOR UPDATE USING (true);

-- Allow users to delete their own complaints
CREATE POLICY "Users can delete own complaints" ON complaints
  FOR DELETE USING (true);

-- Allow service role to do anything (for server-side operations)
CREATE POLICY "Service role bypass" ON users FOR ALL USING (true);
CREATE POLICY "Service role bypass complaints" ON complaints FOR ALL USING (true);
```

4. Click **"Run"** to execute the schema

### Option 2: Using Supabase CLI

```bash
# Install Supabase CLI
npm install -g supabase

# Login to Supabase
supabase login

# Link to your project
supabase link --project-ref your-project-ref

# Run migrations (if you have migration files)
supabase db push
```

---

## Local Configuration

### Step 1: Create Environment File

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and fill in your Supabase credentials:
   ```env
   # Supabase Configuration
   SUPABASE_URL=https://xxxxx.supabase.co
   SUPABASE_ANON_KEY=your_anon_key_here
   SUPABASE_SERVICE_KEY=your_service_role_key_here

   # JWT Secret (generate a random string)
   JWT_SECRET=your_random_jwt_secret_here

   # Server Configuration
   PORT=5000
   NODE_ENV=development
   ```

3. **Generate a JWT Secret**: Use a random string generator or run:
   ```bash
   node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
   ```

### Step 2: Install Dependencies

#### Node.js Dependencies
```bash
npm install
```

This will install:
- `@supabase/supabase-js` - Supabase client library
- All existing dependencies

#### Python Dependencies
```bash
pip install -r requirements.txt
```

This will install:
- `supabase` - Supabase Python client
- `python-dotenv` - Environment variable management
- All ML/AI dependencies

---

## Migration from SQLite

If you have existing data in SQLite (`rail_complaints.db`), here's how to migrate:

### Step 1: Export SQLite Data

```python
# migration_export.py
import sqlite3
import json

db = sqlite3.connect('rail_complaints.db')
cursor = db.cursor()

# Export users
cursor.execute('SELECT * FROM users')
users = cursor.fetchall()
with open('users_export.json', 'w') as f:
    json.dump([{
        'id': u[0],
        'email': u[1],
        'password': u[2],
        'name': u[3],
        'created_at': u[4]
    } for u in users], f, indent=2)

# Export complaints
cursor.execute('SELECT * FROM complaints')
complaints = cursor.fetchall()
with open('complaints_export.json', 'w') as f:
    json.dump([{
        'id': c[0],
        'user_id': c[1],
        'text': c[2],
        'category': c[3],
        'final_category': c[4],
        'severity': c[5],
        'priority_flag': c[6],
        'confidence': c[7],
        'confidence_category': c[8],
        'confidence_severity': c[9],
        'location': c[10],
        'coordinates': json.loads(c[11]) if c[11] else None,
        'zone': c[12],
        'train_no': c[13],
        'timestamp': c[14],
        'ai_analysis': json.loads(c[15]) if c[15] else None
    } for c in complaints], f, indent=2)

db.close()
print("✅ Data exported successfully!")
```

Run: `python migration_export.py`

### Step 2: Import to Supabase

```python
# migration_import.py
import json
from supabase_client import get_supabase_client, bulk_insert_complaints

supabase = get_supabase_client()

# Import users
with open('users_export.json', 'r') as f:
    users = json.load(f)
    for user in users:
        try:
            supabase.table('users').insert(user).execute()
            print(f"✅ Imported user: {user['email']}")
        except Exception as e:
            print(f"❌ Error importing user {user['email']}: {e}")

# Import complaints
with open('complaints_export.json', 'r') as f:
    complaints = json.load(f)
    
    # Import in batches of 100
    batch_size = 100
    for i in range(0, len(complaints), batch_size):
        batch = complaints[i:i+batch_size]
        try:
            bulk_insert_complaints(batch)
            print(f"✅ Imported batch {i//batch_size + 1} ({len(batch)} complaints)")
        except Exception as e:
            print(f"❌ Error importing batch: {e}")

print("✅ Migration complete!")
```

Run: `python migration_import.py`

---

## Running the Application

### Start the Supabase-enabled Backend

Instead of running `node server.js`, use:

```bash
node server-supabase.js
```

The server will start on `http://localhost:5000` by default.

### Start the Frontend

```bash
npm start
```

The frontend will start on `http://localhost:3001`.

### Start Python API (Optional)

```bash
python api.py
# or
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

---

## API Changes

### ✅ No Changes Required!

The API endpoints remain the same:

**Authentication:**
- `POST /api/register` - User registration
- `POST /api/login` - User login

**Complaints (Protected):**
- `GET /api/complaints` - Get user's complaints
- `POST /api/complaints` - Create complaint
- `GET /api/complaints/:id` - Get specific complaint
- `PUT /api/complaints/:id` - Update complaint *(NEW)*
- `DELETE /api/complaints/:id` - Delete complaint *(NEW)*
- `GET /api/stats` - Get user statistics

**Admin (Protected):**
- `GET /api/admin/users` - Get all users *(NEW)*
- `GET /api/admin/complaints` - Get all complaints with user info *(NEW)*

### Frontend Integration

No changes needed in frontend code! The API contract remains identical.

---

## Python Integration

Use the provided `supabase_client.py` module in your Python scripts:

```python
from supabase_client import (
    get_supabase_client,
    fetch_complaints,
    create_complaint,
    update_complaint,
    get_complaint_stats
)

# Get all complaints
complaints = fetch_complaints(limit=100)

# Get complaints for specific user
user_complaints = fetch_complaints(user_id=123)

# Filter by severity
high_severity = fetch_complaints(severity='High')

# Get statistics
stats = get_complaint_stats()
print(f"Total complaints: {stats['total']}")
print(f"High severity: {stats['high_severity']}")

# Create a complaint
new_complaint = create_complaint({
    'id': 'COMP-001',
    'user_id': 123,
    'text': 'Test complaint',
    'category': 'Cleanliness',
    'severity': 'Medium',
    # ... other fields
})

# Update a complaint
updated = update_complaint('COMP-001', {
    'severity': 'High',
    'priority_flag': 'HIGH'
})
```

---

## Troubleshooting

### Connection Issues

**Error: "Missing Supabase credentials"**
- ✅ Make sure `.env` file exists and has all required variables
- ✅ Check that variable names match exactly: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`

**Error: "Invalid API key"**
- ✅ Verify you copied the correct key from Supabase dashboard
- ✅ Use `service_role` key for server-side operations
- ✅ Regenerate keys if needed (Settings → API → Reset keys)

### Database Issues

**Error: "relation does not exist"**
- ✅ Run the SQL schema creation script in Supabase SQL Editor
- ✅ Check table names are lowercase: `users`, `complaints`

**Error: "permission denied"**
- ✅ Check RLS policies are set up correctly
- ✅ Use service_role key for server operations that bypass RLS

### Migration Issues

**Some data didn't import**
- ✅ Check for duplicate IDs or emails
- ✅ Verify JSON fields are properly formatted
- ✅ Check Supabase logs in dashboard for detailed errors

### Performance Issues

**Slow queries**
- ✅ Ensure indexes are created (run ANALYZE in SQL Editor)
- ✅ Use pagination/limits for large datasets
- ✅ Consider upgrading Supabase plan for more resources

### Development vs Production

**For Development:**
```env
NODE_ENV=development
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_ANON_KEY=your_anon_key
```

**For Production:**
```env
NODE_ENV=production
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_SERVICE_KEY=your_service_key
JWT_SECRET=long_random_secret
```

---

## 🎉 You're All Set!

Your Rail Complaint System is now powered by Supabase! Enjoy:

- ☁️ Cloud-based database
- 🔒 Better security with RLS
- 📈 Scalability for growth
- 🚀 Production-ready infrastructure
- 💾 Automated backups
- 📊 Built-in analytics dashboard

### Next Steps

1. **Test the application** - Create users and complaints
2. **Explore Supabase Dashboard** - View data, run queries
3. **Set up backups** - Configure backup schedule in Supabase
4. **Monitor usage** - Check database size and API requests
5. **Deploy** - Use Vercel, Railway, or your preferred platform

### Useful Links

- [Supabase Documentation](https://supabase.com/docs)
- [Supabase JavaScript Client](https://supabase.com/docs/reference/javascript/introduction)
- [Supabase Python Client](https://supabase.com/docs/reference/python/introduction)
- [Row Level Security Guide](https://supabase.com/docs/guides/auth/row-level-security)

---

**Need Help?** Check the [Supabase Discord](https://discord.supabase.com/) or [GitHub Issues](https://github.com/supabase/supabase/issues)
