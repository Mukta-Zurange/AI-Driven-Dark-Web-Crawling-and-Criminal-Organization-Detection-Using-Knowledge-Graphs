import { useEffect, useState } from "react";
import { api } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { ORG_LABEL, ROLE_LABEL } from "../roles.js";

export default function AdminUsers() {
  const { token, user: me } = useAuth();
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/admin/users", { token }).then(setRows).catch((e) => setError(e.message));
  }, [token]);

  const changeRole = async (id, role) => {
    setError("");
    try {
      await api(`/api/admin/users/${id}/role`, { method: "PATCH", token, body: { role } });
      setRows(rows.map((r) => (r.id === id ? { ...r, role } : r)));
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <section className="users">
      <h2>Users</h2>
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="table-wrap">
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Organization</th><th>Role</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.name}</td>
                <td>{r.email}</td>
                <td>{ORG_LABEL[r.org_type] || "Other"}</td>
                <td>
                  <select value={r.role} disabled={r.id === me.id}
                          aria-label={`Role for ${r.name}`}
                          onChange={(e) => changeRole(r.id, e.target.value)}>
                    {Object.entries(ROLE_LABEL).map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}