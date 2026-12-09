import { useAuth } from "../context/AuthContext.jsx";
import AdminUsers from "../components/AdminUsers.jsx";
import { ROLE_LABEL, ROLE_SECTIONS, SECTIONS } from "../roles.js";
import "../roles.css";

const DASHBOARD_URL = import.meta.env.VITE_DASHBOARD_URL || "http://localhost:8501";

export default function Dashboard() {
  const { user, logout } = useAuth();
  const visible = ROLE_SECTIONS[user?.role] || ROLE_SECTIONS.researcher;

  return (
    <main className="home">
      <header>
        <p className="brand dark">Dark Web Investigator</p>
        <button className="ghost" onClick={logout}>Sign out</button>
      </header>
      <h1>Welcome, {user?.name?.split(" ")[0]}</h1>
      <p className="sub">
        Signed in as {user?.email} <span className="badge">{ROLE_LABEL[user?.role]}</span>
      </p>
      
      <dl className="sections">
        {visible.map((t) => (
          <div key={t}><dt>{t}</dt><dd>{SECTIONS[t]}</dd></div>
        ))}
      </dl>
      {user?.role === "admin" && <AdminUsers />}
    </main>
  );
}