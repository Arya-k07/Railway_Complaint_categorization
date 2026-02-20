import React, { useState, useCallback } from "react";
import { BrowserRouter as Router, Routes, Route, Navigate, useNavigate } from "react-router-dom";
import { ThemeProvider } from "./contexts/ThemeContext";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import DashboardPage from "./pages/DashboardPage";
import ComplaintsPage from "./pages/ComplaintsPage";
import InputPage from "./pages/InputPage";
import OutputPage from "./pages/OutputPage";
import Sidebar from "./components/Sidebar";
import Toast from "./components/Toast";

// ─── Protected Route Wrapper ────────────────────────────────────────
const ProtectedRoute = ({ children }) => {
  const { isAuthenticated, loading } = useAuth();
  
  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-gray-950">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-blue-500"></div>
      </div>
    );
  }
  
  return isAuthenticated ? children : <Navigate to="/login" replace />;
};

// ─── App Shell (main layout) ────────────────────────────────────────
const AppShell = () => {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [toast, setToast] = useState(null);
  const navigate = useNavigate();

  const handleViewComplaint = useCallback((complaint) => {
    navigate(`/output/${complaint.id}`);
  }, [navigate]);

  const handleToast = useCallback((msg, type = "success") => {
    setToast({ msg, type });
  }, []);

  return (
    <div className={`min-h-screen bg-white dark:bg-gray-950 text-gray-900 dark:text-gray-100 flex`}>
      <Sidebar collapsed={sidebarCollapsed} setCollapsed={setSidebarCollapsed} />

      <main className="flex-1 transition-all duration-300 min-h-screen p-6 md:p-8 bg-white dark:bg-gray-950 overflow-auto">
        <Routes>
          <Route path="dashboard" element={<DashboardPage onToast={handleToast} />} />
          <Route path="complaints" element={<ComplaintsPage onView={handleViewComplaint} />} />
          <Route path="input" element={<InputPage onToast={handleToast} />} />
          <Route path="output/:complaintId" element={<OutputPage />} />
          <Route path="/" element={<Navigate to="/app/dashboard" replace />} />
        </Routes>
      </main>

      {toast && (
        <Toast
          msg={toast.msg}
          type={toast.type}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
};

// ─── Main App Component ────────────────────────────────────────
const App = () => {
  return (
    <Router>
      <ThemeProvider>
        <AuthProvider>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/app/*" element={
              <ProtectedRoute>
                <AppShell />
              </ProtectedRoute>
            } />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AuthProvider>
      </ThemeProvider>
    </Router>
  );
};

export default App;
