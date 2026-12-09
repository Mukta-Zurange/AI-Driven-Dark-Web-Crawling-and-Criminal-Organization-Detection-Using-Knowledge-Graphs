import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout.jsx";
import Field from "../components/Field.jsx";
import Select from "../components/Select.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { ORG_TYPES, SELF_ROLES } from "../roles.js";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: "", email: "", password: "", confirm: "",
    role: "researcher", org_type: "academic",
  });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  const roleHint = SELF_ROLES.find(([v]) => v === form.role)?.[2];

  const submit = async (e) => {
    e.preventDefault();
    const errs = {};
    if (form.name.trim().length < 2) errs.name = "Enter your full name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email)) errs.email = "Enter a valid email address.";
    if (form.password.length < 8) errs.password = "Use at least 8 characters.";
    if (form.confirm !== form.password) errs.confirm = "Passwords don’t match.";
    setErrors(errs);
    setFormError("");
    if (Object.keys(errs).length) return;

    setBusy(true);
    try {
      await register(form.name.trim(), form.email.trim(), form.password, form.role, form.org_type);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setFormError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout title="Create your account" subtitle="Registration takes less than a minute."
      footer={<>Already registered? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={submit} noValidate>
        {formError && <p className="alert" role="alert">{formError}</p>}
        <Field label="Full name" name="name" autoComplete="name"
               value={form.name} onChange={set} error={errors.name} />
        <Field label="Email" name="email" type="email" autoComplete="email"
               value={form.email} onChange={set} error={errors.email} />
        <Select label="Organization type" name="org_type" options={ORG_TYPES}
                value={form.org_type} onChange={set} />
        <Select label="Role" name="role"
                options={SELF_ROLES.map(([v, t]) => [v, t])}
                value={form.role} onChange={set} hint={roleHint} />
        <Field label="Password" name="password" type="password" autoComplete="new-password"
               value={form.password} onChange={set} error={errors.password} />
        <Field label="Confirm password" name="confirm" type="password" autoComplete="new-password"
               value={form.confirm} onChange={set} error={errors.confirm} />
        <button className="primary" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
    </AuthLayout>
  );
}