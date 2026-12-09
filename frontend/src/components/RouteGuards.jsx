import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

export function ProtectedRoute({ children }) {
  const { token, loading } = useAuth();
  const location = useLocation();
  if (loading) return <p className="boot">Checking your session…</p>;
  if (!token) return <Navigate to="/login" state={{ from: location }} replace />;
  return children;
}

export function GuestRoute({ children }) {
  const { token, loading } = useAuth();
  if (loading) return <p className="boot">Checking your session…</p>;
  if (token) return <Navigate to="/dashboard" replace />;
  return children;
}
