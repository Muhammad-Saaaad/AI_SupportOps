import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./lib/auth.jsx";
import { api } from "./lib/api.js";
import { AdminLayout, CustomerLayout, RequireRole } from "./components/Layouts.jsx";
import { Loading } from "./components/ui.jsx";
import { LoginPage, RegisterPage } from "./pages/AuthPages.jsx";
import CustomerHome from "./pages/customer/CustomerHome.jsx";
import Assistant from "./pages/customer/Assistant.jsx";
import MyTickets from "./pages/customer/MyTickets.jsx";
import MyOrders from "./pages/customer/MyOrders.jsx";
import Products from "./pages/customer/Products.jsx";
import Checkout from "./pages/customer/Checkout.jsx";
import Profile from "./pages/customer/Profile.jsx";
import AdminOverview from "./pages/admin/AdminOverview.jsx";
import Approvals from "./pages/admin/Approvals.jsx";
import AdminTickets from "./pages/admin/AdminTickets.jsx";
import AgentConsole from "./pages/admin/AgentConsole.jsx";
import { CustomersPage, OrdersPage, ProductsPage, UsersPage } from "./pages/admin/Records.jsx";

function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.role === "admin" ? "/admin" : "/portal"} replace />;
}

/** Keeps the sidebar's "Approvals" count fresh while staff work. */
function AdminArea() {
  const [pending, setPending] = useState(0);
  const refresh = useCallback(() => {
    api
      .approvals({ decision: "pending", limit: 500 })
      .then((list) => setPending(list.length))
      .catch(() => {});
  }, []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 30000);
    window.addEventListener("approvals:changed", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("approvals:changed", refresh);
    };
  }, [refresh]);
  return <AdminLayout pendingCount={pending} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/staff/login" element={<LoginPage staff />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<RequireRole role="customer" />}>
        <Route path="/portal" element={<CustomerLayout />}>
          <Route index element={<CustomerHome />} />
          <Route path="products" element={<Products />} />
          <Route path="products/:productId/checkout" element={<Checkout />} />
          <Route path="profile" element={<Profile />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="tickets" element={<MyTickets />} />
          <Route path="tickets/:ticketId" element={<MyTickets />} />
          <Route path="orders" element={<MyOrders />} />
        </Route>
      </Route>

      <Route element={<RequireRole role="admin" />}>
        <Route path="/admin" element={<AdminArea />}>
          <Route index element={<AdminOverview />} />
          <Route path="approvals" element={<Approvals />} />
          <Route path="approvals/:approvalId" element={<Approvals />} />
          <Route path="tickets" element={<AdminTickets />} />
          <Route path="tickets/:ticketId" element={<AdminTickets />} />
          <Route path="agent" element={<AgentConsole />} />
          <Route path="customers" element={<CustomersPage />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="products" element={<ProductsPage />} />
          <Route path="users" element={<UsersPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
