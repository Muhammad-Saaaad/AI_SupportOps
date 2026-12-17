import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth.jsx";
import { ArrowRight, Eye, EyeOff, Headset, LockKeyhole, Mail, MapPin, UserRound } from "lucide-react";
import { Brand } from "../components/Layouts.jsx";
import { ErrorNote } from "../components/ui.jsx";

function AuthFrame({ children, staff }) {
  return (
    <main className="auth-page">
      <section className="auth-panel">
        <Brand />
        {children}
      </section>
      <aside className="auth-story">
        <div className="mascot">
          <img src="/cartnest-assistant.png" alt="" />
        </div>
        <h2>{staff ? "Your support desk" : "How can we help?"}</h2>
        <p>
          {staff
            ? "Review tickets, check order details and manage approvals in one place."
            : "Track your orders, start a return or chat with our support assistant."}
        </p>
      </aside>
    </main>
  );
}

function AuthInput({ label, icon: Icon, type = "text", ...props }) {
  const [visible, setVisible] = useState(false);
  const id = props.autoComplete;
  return (
    <div className="field">
      <label className="field-label" htmlFor={id}>{label}</label>
      <div className="auth-input">
        <Icon size={19} aria-hidden />
        <input id={id} type={visible ? "text" : type} {...props} />
        {type === "password" && (
          <button type="button" aria-label={visible ? "Hide password" : "Show password"}
            onClick={() => setVisible(!visible)}>
            {visible ? <EyeOff size={19} /> : <Eye size={19} />}
          </button>
        )}
      </div>
    </div>
  );
}

export function LoginPage({ staff = false }) {
  const { signIn, user, notice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/portal"} replace />;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = await signIn({ email, password, staff });
      const fallback = me.role === "admin" ? "/admin" : "/portal";
      const from = location.state?.from;
      navigate(from && from.startsWith(me.role === "admin" ? "/admin" : "/portal") ? from : fallback, {
        replace: true,
      });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame staff={staff}>
      <form className="auth-form" onSubmit={submit}>
        <header>
          <h1>{staff ? "Staff sign in" : "Welcome back"}</h1>
          <p>{staff ? "Sign in to your support desk." : "Sign in to your CartNest account."}</p>
        </header>
        {notice && <div className="note note-wait">{notice}</div>}
        <AuthInput label="Email address" icon={Mail} type="email" autoComplete="username"
          placeholder="you@example.com" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <AuthInput label="Password" icon={LockKeyhole} type="password" autoComplete="current-password"
          placeholder="Enter your password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <ErrorNote error={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"} <ArrowRight size={18} />
        </button>
        {!staff && (
          <p className="auth-switch">
            New to CartNest? <Link to="/register">Create an account</Link>
          </p>
        )}
        <div className="auth-divider">or</div>
        <Link className="btn btn-quiet btn-block" to={staff ? "/login" : "/staff/login"}>
          {staff ? <UserRound size={18} /> : <Headset size={18} />}
          {staff ? "Customer sign in" : "Staff sign in"}
        </Link>
      </form>
    </AuthFrame>
  );
}

export function RegisterPage() {
  const { register, user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", city: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={user.role === "admin" ? "/admin" : "/portal"} replace />;
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register({ ...form, city: form.city || null });
      navigate("/portal", { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame>
      <form className="auth-form" onSubmit={submit}>
        <header>
          <h1>Create an account</h1>
          <p>Access your orders and support requests.</p>
        </header>
        <AuthInput label="Full name" icon={UserRound} required autoComplete="name"
          maxLength={255} value={form.name} onChange={set("name")} />
        <AuthInput label="Email address" icon={Mail} type="email" required autoComplete="email"
          maxLength={255} value={form.email} onChange={set("email")} />
        <AuthInput label="Password" icon={LockKeyhole} type="password" required minLength={8}
          maxLength={128} placeholder="At least 8 characters" autoComplete="new-password"
          value={form.password} onChange={set("password")} />
        <AuthInput label="City (optional)" icon={MapPin} autoComplete="address-level2"
          maxLength={100} value={form.city} onChange={set("city")} />
        <ErrorNote error={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
        <p className="auth-switch">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </form>
    </AuthFrame>
  );
}
