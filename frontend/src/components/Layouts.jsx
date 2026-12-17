import { useState } from "react";
import { NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import {
  BadgeCheck, Boxes, Contact, House, LayoutDashboard, LogOut, Menu, MessagesSquare,
  Package, Sparkles, Ticket, Users, X,
} from "lucide-react";
import { useAuth } from "../lib/auth.jsx";
import { Loading } from "./ui.jsx";

export function Brand({ to = "/" }) {
  return (
    <NavLink to={to} className="brand">
      <img src="/favicon.svg" alt="" width="35" height="35" />
      <span>CartNest</span>
    </NavLink>
  );
}

export function RequireRole({ role }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading label="Checking your session" />;
  if (!user) {
    const to = role === "admin" ? "/staff/login" : "/login";
    return <Navigate to={to} replace state={{ from: location.pathname }} />;
  }
  if (role === "admin" && user.role !== "admin") return <Navigate to="/portal" replace />;
  if (role === "customer" && user.role === "admin") return <Navigate to="/admin" replace />;
  return <Outlet />;
}

const ADMIN_LINKS = [
  ["/admin", "Overview", LayoutDashboard, true],
  ["/admin/approvals", "Approvals", BadgeCheck],
  ["/admin/tickets", "Tickets", Ticket],
  ["/admin/agent", "Agent console", Sparkles],
  ["/admin/customers", "Customers", Contact],
  ["/admin/orders", "Orders", Package],
  ["/admin/products", "Products", Boxes],
  ["/admin/users", "Users", Users],
];

export function AdminLayout({ pendingCount }) {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="admin-shell">
      <aside className="sidebar">
        <Brand to="/admin" />
        <p className="sidebar-role">Support desk</p>
        <button
          className="menu-toggle"
          aria-expanded={menuOpen}
          aria-controls="staff-navigation"
          aria-label="Staff navigation"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          {menuOpen ? <X size={22} /> : <Menu size={22} />}
        </button>
        <nav id="staff-navigation" className={menuOpen ? "is-open" : ""}>
          {ADMIN_LINKS.map(([to, label, Icon, end]) => (
            <NavLink key={to} to={to} end={end} className="side-link" onClick={() => setMenuOpen(false)}>
              <Icon size={18} /> {label}
              {to === "/admin/approvals" && pendingCount > 0 && (
                <span className="count" aria-label={`${pendingCount} waiting`}>
                  {pendingCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="who" title={user?.email}>
            {user?.email}
          </span>
          <button className="btn btn-quiet btn-sm" onClick={() => logout()}>
            <LogOut size={16} /> Sign out
          </button>
        </div>
      </aside>
      <main className="admin-main">
        <Outlet />
      </main>
    </div>
  );
}

export function CustomerLayout() {
  const { customer, user, logout } = useAuth();
  return (
    <div className="portal-shell">
      <header className="topbar">
        <Brand to="/portal" />
        <nav className="topnav">
          <NavLink to="/portal" end>
            <House size={17} /> Home
          </NavLink>
          <NavLink to="/portal/assistant"><MessagesSquare size={17} /> Ask for help</NavLink>
          <NavLink to="/portal/tickets"><Ticket size={17} /> My requests</NavLink>
          <NavLink to="/portal/orders"><Package size={17} /> My orders</NavLink>
        </nav>
        <div className="topbar-user">
          <span className="who">{customer?.name || user?.email}</span>
          <button className="btn btn-quiet btn-sm" onClick={() => logout()}>
            <LogOut size={16} /> Sign out
          </button>
        </div>
      </header>
      <main className="portal-main">
        <Outlet />
      </main>
    </div>
  );
}
