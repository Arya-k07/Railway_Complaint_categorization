"""
Supabase Database Utility for Python Scripts
=============================================
Provides helper functions to interact with Supabase database
for complaint analytics and ML pipeline integration.

Usage:
    from supabase_client import get_supabase_client, fetch_complaints
    
    supabase = get_supabase_client()
    complaints = fetch_complaints(user_id=123)
"""

import os
from typing import List, Dict, Optional, Any
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def get_supabase_client() -> Client:
    """
    Initialize and return Supabase client.
    
    Returns:
        Supabase client instance
        
    Raises:
        ValueError: If Supabase credentials are not set
    """
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_SERVICE_KEY') or os.getenv('SUPABASE_ANON_KEY')
    
    if not supabase_url or not supabase_key:
        raise ValueError(
            "Missing Supabase credentials. "
            "Please set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env file"
        )
    
    return create_client(supabase_url, supabase_key)


def fetch_complaints(
    user_id: Optional[int] = None,
    limit: Optional[int] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Fetch complaints from Supabase with optional filters.
    
    Args:
        user_id: Filter by user ID
        limit: Maximum number of results
        severity: Filter by severity level
        category: Filter by category
        
    Returns:
        List of complaint dictionaries
    """
    supabase = get_supabase_client()
    
    query = supabase.table('complaints').select('*')
    
    if user_id:
        query = query.eq('user_id', user_id)
    if severity:
        query = query.eq('severity', severity)
    if category:
        query = query.eq('category', category)
    if limit:
        query = query.limit(limit)
    
    query = query.order('timestamp', desc=True)
    
    response = query.execute()
    return response.data


def fetch_complaint_by_id(complaint_id: str) -> Optional[Dict[str, Any]]:
    """
    Fetch a single complaint by ID.
    
    Args:
        complaint_id: The complaint ID
        
    Returns:
        Complaint dictionary or None if not found
    """
    supabase = get_supabase_client()
    
    response = supabase.table('complaints')\
        .select('*')\
        .eq('id', complaint_id)\
        .execute()
    
    return response.data[0] if response.data else None


def create_complaint(complaint_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Insert a new complaint into Supabase.
    
    Args:
        complaint_data: Dictionary containing complaint fields
        
    Returns:
        Created complaint dictionary
    """
    supabase = get_supabase_client()
    
    response = supabase.table('complaints')\
        .insert(complaint_data)\
        .execute()
    
    return response.data[0] if response.data else None


def update_complaint(complaint_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update an existing complaint.
    
    Args:
        complaint_id: The complaint ID
        updates: Dictionary of fields to update
        
    Returns:
        Updated complaint dictionary
    """
    supabase = get_supabase_client()
    
    response = supabase.table('complaints')\
        .update(updates)\
        .eq('id', complaint_id)\
        .execute()
    
    return response.data[0] if response.data else None


def fetch_users() -> List[Dict[str, Any]]:
    """
    Fetch all users from Supabase.
    
    Returns:
        List of user dictionaries
    """
    supabase = get_supabase_client()
    
    response = supabase.table('users')\
        .select('id, email, name, created_at')\
        .execute()
    
    return response.data


def get_complaint_stats(user_id: Optional[int] = None) -> Dict[str, int]:
    """
    Get complaint statistics.
    
    Args:
        user_id: Optional user ID to filter by
        
    Returns:
        Dictionary with complaint statistics
    """
    complaints = fetch_complaints(user_id=user_id)
    
    stats = {
        'total': len(complaints),
        'high_severity': sum(1 for c in complaints if c.get('severity') == 'High'),
        'medium_severity': sum(1 for c in complaints if c.get('severity') == 'Medium'),
        'low_severity': sum(1 for c in complaints if c.get('severity') == 'Low'),
    }
    
    # Count by category
    categories = {}
    for complaint in complaints:
        cat = complaint.get('category', 'Unknown')
        categories[cat] = categories.get(cat, 0) + 1
    
    stats['by_category'] = categories
    
    return stats


def bulk_insert_complaints(complaints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Insert multiple complaints at once.
    
    Args:
        complaints: List of complaint dictionaries
        
    Returns:
        List of created complaint dictionaries
    """
    supabase = get_supabase_client()
    
    response = supabase.table('complaints')\
        .insert(complaints)\
        .execute()
    
    return response.data


# Example usage
if __name__ == "__main__":
    # Test connection
    try:
        client = get_supabase_client()
        print("✅ Successfully connected to Supabase")
        
        # Fetch some complaints
        complaints = fetch_complaints(limit=5)
        print(f"📊 Found {len(complaints)} complaints")
        
        # Get stats
        stats = get_complaint_stats()
        print(f"📈 Stats: {stats}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
