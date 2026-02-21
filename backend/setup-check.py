#!/usr/bin/env python3
"""
Quick setup script for Supabase integration
Checks dependencies and configuration
"""

import os
import sys

def check_env_file():
    """Check if .env file exists and has required variables"""
    if not os.path.exists('.env'):
        print("❌ .env file not found!")
        print("📝 Creating .env from .env.example...")
        
        if os.path.exists('.env.example'):
            with open('.env.example', 'r') as src, open('.env', 'w') as dst:
                dst.write(src.read())
            print("✅ Created .env file")
            print("⚠️  Please edit .env and add your Supabase credentials")
            return False
        else:
            print("❌ .env.example not found!")
            return False
    
    # Check if variables are set
    from dotenv import load_dotenv
    load_dotenv()
    
    required_vars = ['SUPABASE_URL', 'SUPABASE_SERVICE_KEY', 'JWT_SECRET']
    missing = []
    
    for var in required_vars:
        value = os.getenv(var)
        if not value or value.startswith('your_'):
            missing.append(var)
    
    if missing:
        print(f"❌ Missing or incomplete environment variables: {', '.join(missing)}")
        print("⚠️  Please edit .env and add your actual Supabase credentials")
        return False
    
    print("✅ Environment variables configured")
    return True


def check_node_dependencies():
    """Check if Node.js dependencies are installed"""
    if not os.path.exists('node_modules'):
        print("❌ Node modules not installed")
        print("📦 Run: npm install")
        return False
    
    # Check for Supabase package
    if not os.path.exists('node_modules/@supabase'):
        print("❌ Supabase package not installed")
        print("📦 Run: npm install @supabase/supabase-js")
        return False
    
    print("✅ Node.js dependencies installed")
    return True


def check_python_dependencies():
    """Check if Python dependencies are installed"""
    try:
        import supabase
        print("✅ Python Supabase client installed")
        return True
    except ImportError:
        print("❌ Python Supabase client not installed")
        print("📦 Run: pip install -r requirements.txt")
        return False


def check_supabase_connection():
    """Test connection to Supabase"""
    try:
        from supabase_client import get_supabase_client
        client = get_supabase_client()
        print("✅ Successfully connected to Supabase")
        return True
    except Exception as e:
        print(f"❌ Failed to connect to Supabase: {e}")
        return False


def main():
    print("=" * 60)
    print("🚀 Supabase Integration Setup Check")
    print("=" * 60)
    print()
    
    checks = [
        ("Environment Configuration", check_env_file),
        ("Node.js Dependencies", check_node_dependencies),
        ("Python Dependencies", check_python_dependencies),
    ]
    
    all_passed = True
    
    for name, check_func in checks:
        print(f"\n📋 Checking {name}...")
        if not check_func():
            all_passed = False
    
    # Only test connection if basic checks pass
    if all_passed:
        print(f"\n📋 Checking Supabase Connection...")
        check_supabase_connection()
    
    print("\n" + "=" * 60)
    
    if all_passed:
        print("✅ All checks passed!")
        print("\n🎉 You're ready to start the server:")
        print("   npm run start       (Supabase backend)")
        print("   npm run start:sqlite (SQLite backend)")
    else:
        print("❌ Some checks failed. Please fix the issues above.")
        print("\n📚 For detailed setup instructions, see SUPABASE-SETUP.md")
        sys.exit(1)
    
    print("=" * 60)


if __name__ == "__main__":
    main()
