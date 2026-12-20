import { useState } from "react";
import { NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import {
  BadgeCheck, Boxes, Contact, House, LayoutDashboard, LogOut, Menu, MessagesSquare,
  Package, ShoppingBag, Sparkles, Ticket, UserRound, Users, X,
} from "lucide-react";
import { useAuth } from "../lib/auth.jsx";
import { useAgentConsole } from "../lib/useAgentConsole.js";
import { Loading } from "./ui.jsx";
import "../pages/customer/portal.css";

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
  const agentConsole = useAgentConsole(user.id);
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
        <Outlet context={agentConsole} />
      </main>
    </div>
  );
}

const CUSTOMER_LINKS = [
  { to: "/portal", label: "Home", Icon: House, end: true },
  { to: "/portal/products", label: "Products", Icon: ShoppingBag },
  { to: "/portal/orders", label: "My orders", shortLabel: "Orders", Icon: Package },
  { to: "/portal/tickets", label: "My requests", shortLabel: "Requests", Icon: Ticket },
  { to: "/portal/assistant", label: "Ask for help", shortLabel: "Help", Icon: MessagesSquare },
];

export function CustomerLayout() {
  const { customer, user } = useAuth();
  return (
    <div className="customer-portal">
      <header className="customer-header">
        <div className="customer-header-inner">
          <Brand to="/portal" />
          <nav className="customer-nav" aria-label="Customer navigation">
            {CUSTOMER_LINKS.map(({ to, label, shortLabel, Icon, end }) => (
              <NavLink key={to} to={to} end={end} aria-label={label}>
                <Icon size={17} aria-hidden="true" />
                {shortLabel ? (
                  <>
                    <span className="customer-nav-label">{label}</span>
                    <span className="customer-nav-short">{shortLabel}</span>
                  </>
                ) : label}
              </NavLink>
            ))}
          </nav>
          <NavLink className="customer-account-link" to="/portal/profile" aria-label="My profile">
            <span className="customer-avatar"><UserRound size={18} aria-hidden="true" /></span>
            <span className="customer-account-name">
              <strong>My profile</strong>
              <span>{customer?.name || user?.email}</span>
            </span>
          </NavLink>
        </div>
      </header>
      <main className="customer-main">
        <Outlet />
      </main>
    </div>
  );
}
