const express = require('express');
const cors = require('cors');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const { body, validationResult } = require('express-validator');
const { supabase, initializeDatabase } = require('./supabase-config');
require('dotenv').config();

const app = express();
const PORT = process.env.PORT || 5000;
const JWT_SECRET = process.env.JWT_SECRET || 'fallback-secret-key-for-development';

// Middleware
app.use(cors());
app.use(express.json());

// Initialize database schema (log instructions)
initializeDatabase();

// Middleware to verify JWT token
const authenticateToken = (req, res, next) => {
  const authHeader = req.headers['authorization'];
  const token = authHeader && authHeader.split(' ')[1];

  if (!token) {
    return res.status(401).json({ error: 'Access token required' });
  }

  jwt.verify(token, JWT_SECRET, (err, user) => {
    if (err) {
      return res.status(403).json({ error: 'Invalid token' });
    }
    req.user = user;
    next();
  });
};

// Validation middleware
const validateRequest = (req, res, next) => {
  const errors = validationResult(req);
  if (!errors.isEmpty()) {
    return res.status(400).json({ errors: errors.array() });
  }
  next();
};

// Health check
app.get('/', (req, res) => {
  res.json({ 
    status: 'ok', 
    message: 'Rail Complaint System API with Supabase',
    timestamp: new Date().toISOString()
  });
});

// ═══════════════════════════════════════════════════════════════
//  AUTHENTICATION ROUTES
// ═══════════════════════════════════════════════════════════════

// User Registration
app.post('/api/register', [
  body('email').isEmail().normalizeEmail(),
  body('password').isLength({ min: 6 }),
  body('name').notEmpty().trim()
], validateRequest, async (req, res) => {
  const { email, password, name } = req.body;

  try {
    // Check if user already exists
    const { data: existingUser, error: checkError } = await supabase
      .from('users')
      .select('id')
      .eq('email', email)
      .single();

    if (existingUser) {
      return res.status(400).json({ error: 'User already exists' });
    }

    // Hash password
    const hashedPassword = await bcrypt.hash(password, 10);

    // Create user in Supabase
    const { data: newUser, error: insertError } = await supabase
      .from('users')
      .insert([
        { email, password: hashedPassword, name }
      ])
      .select()
      .single();

    if (insertError) {
      console.error('Supabase insert error:', insertError);
      return res.status(500).json({ error: 'Error creating user' });
    }

    res.status(201).json({ 
      message: 'User created successfully',
      userId: newUser.id 
    });
  } catch (error) {
    console.error('Registration error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// User Login
app.post('/api/login', [
  body('email').isEmail().normalizeEmail(),
  body('password').notEmpty()
], validateRequest, async (req, res) => {
  const { email, password } = req.body;

  try {
    // Find user by email
    const { data: user, error: fetchError } = await supabase
      .from('users')
      .select('*')
      .eq('email', email)
      .single();

    if (fetchError || !user) {
      return res.status(401).json({ error: 'Invalid credentials' });
    }

    // Compare password
    const isPasswordValid = await bcrypt.compare(password, user.password);
    
    if (!isPasswordValid) {
      return res.status(401).json({ error: 'Invalid credentials' });
    }

    // Generate JWT token
    const token = jwt.sign(
      { userId: user.id, email: user.email, name: user.name },
      JWT_SECRET,
      { expiresIn: '24h' }
    );

    res.json({
      message: 'Login successful',
      token,
      user: {
        id: user.id,
        email: user.email,
        name: user.name
      }
    });
  } catch (error) {
    console.error('Login error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// ═══════════════════════════════════════════════════════════════
//  COMPLAINT ROUTES (Protected)
// ═══════════════════════════════════════════════════════════════

// Get all complaints for authenticated user
app.get('/api/complaints', authenticateToken, async (req, res) => {
  const userId = req.user.userId;
  
  try {
    const { data: complaints, error } = await supabase
      .from('complaints')
      .select('*')
      .eq('user_id', userId)
      .order('timestamp', { ascending: false });

    if (error) {
      console.error('Supabase fetch error:', error);
      return res.status(500).json({ error: 'Database error' });
    }

    res.json(complaints || []);
  } catch (error) {
    console.error('Get complaints error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Create new complaint
app.post('/api/complaints', authenticateToken, async (req, res) => {
  const userId = req.user.userId;
  const complaintData = {
    id: req.body.id,
    user_id: userId,
    text: req.body.text,
    category: req.body.category,
    final_category: req.body.final_category,
    severity: req.body.severity,
    priority_flag: req.body.priority_flag,
    confidence: req.body.confidence,
    confidence_category: req.body.confidence_category,
    confidence_severity: req.body.confidence_severity,
    location: req.body.location,
    coordinates: req.body.coordinates, // JSONB in Supabase
    zone: req.body.zone,
    train_no: req.body.trainNo,
    timestamp: req.body.timestamp,
    ai_analysis: req.body.aiAnalysis // JSONB in Supabase
  };

  try {
    const { data: newComplaint, error } = await supabase
      .from('complaints')
      .insert([complaintData])
      .select()
      .single();

    if (error) {
      console.error('Supabase insert error:', error);
      return res.status(500).json({ error: 'Error saving complaint' });
    }

    res.status(201).json({ 
      message: 'Complaint saved successfully',
      complaintId: newComplaint.id 
    });
  } catch (error) {
    console.error('Create complaint error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Get specific complaint by ID
app.get('/api/complaints/:id', authenticateToken, async (req, res) => {
  const userId = req.user.userId;
  const complaintId = req.params.id;

  try {
    const { data: complaint, error } = await supabase
      .from('complaints')
      .select('*')
      .eq('id', complaintId)
      .eq('user_id', userId)
      .single();

    if (error || !complaint) {
      return res.status(404).json({ error: 'Complaint not found' });
    }

    res.json(complaint);
  } catch (error) {
    console.error('Get complaint error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Update complaint
app.put('/api/complaints/:id', authenticateToken, async (req, res) => {
  const userId = req.user.userId;
  const complaintId = req.params.id;

  try {
    const { data: updatedComplaint, error } = await supabase
      .from('complaints')
      .update({
        text: req.body.text,
        category: req.body.category,
        final_category: req.body.final_category,
        severity: req.body.severity,
        priority_flag: req.body.priority_flag,
        confidence: req.body.confidence,
        confidence_category: req.body.confidence_category,
        confidence_severity: req.body.confidence_severity,
        location: req.body.location,
        coordinates: req.body.coordinates,
        zone: req.body.zone,
        train_no: req.body.trainNo,
        ai_analysis: req.body.aiAnalysis,
        updated_at: new Date().toISOString()
      })
      .eq('id', complaintId)
      .eq('user_id', userId)
      .select()
      .single();

    if (error || !updatedComplaint) {
      return res.status(404).json({ error: 'Complaint not found or update failed' });
    }

    res.json({ 
      message: 'Complaint updated successfully',
      complaint: updatedComplaint 
    });
  } catch (error) {
    console.error('Update complaint error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Delete complaint
app.delete('/api/complaints/:id', authenticateToken, async (req, res) => {
  const userId = req.user.userId;
  const complaintId = req.params.id;

  try {
    const { error } = await supabase
      .from('complaints')
      .delete()
      .eq('id', complaintId)
      .eq('user_id', userId);

    if (error) {
      return res.status(404).json({ error: 'Complaint not found or delete failed' });
    }

    res.json({ message: 'Complaint deleted successfully' });
  } catch (error) {
    console.error('Delete complaint error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Get user statistics
app.get('/api/stats', authenticateToken, async (req, res) => {
  const userId = req.user.userId;

  try {
    // Get all complaints for the user
    const { data: complaints, error } = await supabase
      .from('complaints')
      .select('severity, timestamp')
      .eq('user_id', userId);

    if (error) {
      console.error('Supabase stats error:', error);
      return res.status(500).json({ error: 'Database error' });
    }

    // Calculate statistics
    const totalComplaints = complaints.length;
    const highSeverity = complaints.filter(c => c.severity === 'High').length;
    const mediumSeverity = complaints.filter(c => c.severity === 'Medium').length;
    const lowSeverity = complaints.filter(c => c.severity === 'Low').length;
    
    const today = new Date().toISOString().split('T')[0];
    const todayComplaints = complaints.filter(c => 
      c.timestamp && c.timestamp.startsWith(today)
    ).length;

    res.json({
      totalComplaints,
      highSeverity,
      mediumSeverity,
      lowSeverity,
      todayComplaints
    });
  } catch (error) {
    console.error('Get stats error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// ═══════════════════════════════════════════════════════════════
//  ADMIN ROUTES (Optional)
// ═══════════════════════════════════════════════════════════════

// Get all users (admin only - add admin authentication as needed)
app.get('/api/admin/users', authenticateToken, async (req, res) => {
  try {
    const { data: users, error } = await supabase
      .from('users')
      .select('id, email, name, created_at')
      .order('created_at', { ascending: false });

    if (error) {
      return res.status(500).json({ error: 'Database error' });
    }

    res.json(users || []);
  } catch (error) {
    console.error('Get users error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Get all complaints (admin only - add admin authentication as needed)
app.get('/api/admin/complaints', authenticateToken, async (req, res) => {
  try {
    const { data: complaints, error } = await supabase
      .from('complaints')
      .select(`
        *,
        users:user_id (
          email,
          name
        )
      `)
      .order('timestamp', { ascending: false });

    if (error) {
      return res.status(500).json({ error: 'Database error' });
    }

    res.json(complaints || []);
  } catch (error) {
    console.error('Get all complaints error:', error);
    res.status(500).json({ error: 'Server error' });
  }
});

// Start server
app.listen(PORT, () => {
  console.log(`✅ Server running on http://localhost:${PORT}`);
  console.log(`📊 Database: Supabase`);
  console.log(`🔐 JWT Secret: ${JWT_SECRET.substring(0, 10)}...`);
  console.log(`\n⚠️  Make sure to run the SQL schema in your Supabase SQL Editor`);
  console.log(`   Check supabase-config.js for the initialization SQL\n`);
});

module.exports = app;
