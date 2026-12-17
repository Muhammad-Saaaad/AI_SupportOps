import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import {
  ACCOUNT_STATUSES,
  ORDER_STATUSES,
  PAYMENT_METHODS,
  PAYMENT_STATUSES,
  TIERS,
  formatDate,
  formatPKR,
  humanize,
  toLocalInput,
} from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import {
  Badge,
  ConfirmButton,
  Empty,
  ErrorNote,
  Field,
  Loading,
  Modal,
  PageHead,
  ResourceForm,
  useToast,
} from "../../components/ui.jsx";

/**
 * Generic list + create/edit/delete page.
 * columns: [{ label, render(row), className }]
 */
function RecordsPage({
  title,
  noun,
  load,
  idOf,
  columns,
  searchText,
  createFields,
  editFields,
  toEditInitial = (row) => row,
  onCreate,
  onUpdate,
  onDelete,
  canDelete = () => true,
  extraActions,
}) {
  const toast = useToast();
  const { data, error, loading, reload } = useAsync(load, []);
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState(null); // row | "new" | null

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return data || [];
    return (data || []).filter((row) => searchText(row).toLowerCase().includes(q));
  }, [data, search, searchText]);

  return (
    <div className="stack-lg">
      <PageHead title={title} lede={data ? `${rows.length} of ${data.length}` : null}>
        {onCreate && (
          <button className="btn btn-primary" onClick={() => setEditing("new")}>
            New {noun}
          </button>
        )}
      </PageHead>

      <div className="filters">
        <Field label="Search">
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
      </div>

      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && rows.length === 0 && <Empty title={`No ${noun}s found`} />}

      {rows.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c.label} className={c.className}>
                    {c.label}
                  </th>
                ))}
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={idOf(row)}>
                  {columns.map((c) => (
                    <td key={c.label} className={c.className}>
                      {c.render(row)}
                    </td>
                  ))}
                  <td className="row-actions">
                    {extraActions?.(row)}
                    {editFields && (
                      <button className="btn btn-quiet btn-sm" onClick={() => setEditing(row)}>
                        Edit
                      </button>
                    )}
                    {onDelete && canDelete(row) && (
                      <ConfirmButton
                        className="btn btn-quiet btn-sm danger-text"
                        prompt={`Delete ${noun} ${idOf(row)}?`}
                        onConfirm={async () => {
                          try {
                            await onDelete(row);
                            toast(`Deleted ${idOf(row)}`, "danger");
                            reload();
                          } catch (err) {
                            toast(err.message, "danger");
                          }
                        }}
                      >
                        Delete
                      </ConfirmButton>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editing && (
        <Modal
          title={editing === "new" ? `New ${noun}` : `Edit ${noun} ${idOf(editing)}`}
          onClose={() => setEditing(null)}
        >
          <ResourceForm
            fields={editing === "new" ? createFields : editFields}
            initial={editing === "new" ? {} : toEditInitial(editing)}
            submitLabel={editing === "new" ? `Create ${noun}` : "Save changes"}
            onCancel={() => setEditing(null)}
            onSubmit={async (payload) => {
              if (editing === "new") {
                const created = await onCreate(payload);
                toast(`Created ${idOf(created)}`);
              } else {
                await onUpdate(editing, payload);
                toast("Changes saved");
              }
              setEditing(null);
              reload();
            }}
          />
        </Modal>
      )}
    </div>
  );
}

/* ---------- Customers ---------- */

const customerFields = [
  { name: "name", label: "Name", required: true },
  { name: "email", label: "Email", type: "email", required: true },
  { name: "city", label: "City", nullable: true },
  { name: "tier", label: "Tier", type: "select", required: true, options: TIERS },
  { name: "account_status", label: "Account status", type: "select", required: true, options: ACCOUNT_STATUSES },
];

export function CustomersPage() {
  return (
    <RecordsPage
      title="Customers"
      noun="customer"
      load={api.customers}
      idOf={(c) => c.customer_id}
      searchText={(c) => `${c.customer_id} ${c.name} ${c.email} ${c.city || ""}`}
      columns={[
        { label: "ID", render: (c) => c.customer_id, className: "nowrap" },
        { label: "Name", render: (c) => c.name },
        { label: "Email", render: (c) => c.email },
        { label: "City", render: (c) => c.city || "—" },
        { label: "Tier", render: (c) => humanize(c.tier) },
        { label: "Status", render: (c) => <Badge value={c.account_status} /> },
      ]}
      extraActions={(c) => (
        <Link className="btn btn-quiet btn-sm" to={`/admin/tickets?customer_id=${c.customer_id}`}>
          Tickets
        </Link>
      )}
      createFields={customerFields}
      editFields={customerFields}
      onCreate={(payload) => api.createCustomer({ tier: "standard", account_status: "active", ...payload })}
      onUpdate={(c, payload) => api.updateCustomer(c.customer_id, payload)}
      onDelete={(c) => api.deleteCustomer(c.customer_id)}
    />
  );
}

/* ---------- Products ---------- */

const productFields = [
  { name: "name", label: "Name", required: true, full: true },
  { name: "category", label: "Category", required: true },
  { name: "price_pkr", label: "Price (PKR)", type: "number", required: true, min: 0 },
  { name: "stock_units", label: "Stock units", type: "number", required: true, min: 0 },
  { name: "warranty_months", label: "Warranty (months)", type: "number", required: true, min: 0 },
];

export function ProductsPage() {
  return (
    <RecordsPage
      title="Products"
      noun="product"
      load={api.products}
      idOf={(p) => p.product_id}
      searchText={(p) => `${p.product_id} ${p.name} ${p.category}`}
      columns={[
        { label: "ID", render: (p) => p.product_id, className: "nowrap" },
        { label: "Name", render: (p) => p.name },
        { label: "Category", render: (p) => humanize(p.category) },
        { label: "Price", render: (p) => formatPKR(p.price_pkr), className: "num" },
        { label: "Stock", render: (p) => p.stock_units, className: "num" },
        { label: "Warranty", render: (p) => `${p.warranty_months} mo`, className: "num" },
      ]}
      createFields={productFields}
      editFields={productFields}
      onCreate={api.createProduct}
      onUpdate={(p, payload) => api.updateProduct(p.product_id, payload)}
      onDelete={(p) => api.deleteProduct(p.product_id)}
    />
  );
}

/* ---------- Orders ---------- */

const orderStateFields = [
  { name: "order_status", label: "Order status", type: "select", required: true, options: ORDER_STATUSES },
  { name: "payment_status", label: "Payment status", type: "select", required: true, options: PAYMENT_STATUSES },
  { name: "payment_method", label: "Payment method", type: "select", required: true, options: PAYMENT_METHODS },
  { name: "quantity", label: "Quantity", type: "number", required: true, min: 1 },
  { name: "total_pkr", label: "Total (PKR)", type: "number", required: true, min: 0 },
  { name: "tracking_number", label: "Tracking number", nullable: true },
  { name: "shipped_at", label: "Shipped at", type: "datetime" },
  { name: "estimated_delivery_at", label: "Estimated delivery", type: "datetime" },
  { name: "delivered_at", label: "Delivered at", type: "datetime" },
];

export function OrdersPage() {
  return (
    <RecordsPage
      title="Orders"
      noun="order"
      load={api.orders}
      idOf={(o) => o.order_id}
      searchText={(o) => `${o.order_id} ${o.customer_id} ${o.product_id} ${o.order_status} ${o.tracking_number || ""}`}
      columns={[
        { label: "Order", render: (o) => o.order_id, className: "nowrap" },
        { label: "Customer", render: (o) => o.customer_id, className: "nowrap" },
        { label: "Product", render: (o) => `${o.product_id}${o.quantity > 1 ? ` × ${o.quantity}` : ""}` },
        { label: "Total", render: (o) => formatPKR(o.total_pkr), className: "num" },
        { label: "Status", render: (o) => <Badge value={o.order_status} /> },
        { label: "Payment", render: (o) => <Badge value={o.payment_status} /> },
        { label: "Placed", render: (o) => formatDate(o.placed_at, false), className: "nowrap" },
      ]}
      createFields={[
        { name: "customer_id", label: "Customer ID", required: true },
        { name: "product_id", label: "Product ID", required: true },
        { name: "placed_at", label: "Placed at", type: "datetime", required: true },
        ...orderStateFields,
      ]}
      editFields={orderStateFields}
      toEditInitial={(o) => ({
        ...o,
        shipped_at: toLocalInput(o.shipped_at),
        estimated_delivery_at: toLocalInput(o.estimated_delivery_at),
        delivered_at: toLocalInput(o.delivered_at),
      })}
      onCreate={api.createOrder}
      onUpdate={(o, payload) => api.updateOrder(o.order_id, payload)}
      onDelete={(o) => api.deleteOrder(o.order_id)}
    />
  );
}

/* ---------- Users ---------- */

export function UsersPage() {
  const { user: me } = useAuth();
  return (
    <RecordsPage
      title="Users"
      noun="user"
      load={api.users}
      idOf={(u) => u.email || u.id}
      searchText={(u) => `${u.email} ${u.role} ${u.customer_id || ""}`}
      columns={[
        { label: "Email", render: (u) => u.email },
        { label: "Role", render: (u) => humanize(u.role) },
        { label: "Customer", render: (u) => u.customer_id || "—", className: "nowrap" },
        { label: "Active", render: (u) => <Badge value={u.is_active ? "active" : "closed"}>{u.is_active ? "Active" : "Disabled"}</Badge> },
      ]}
      createFields={[
        { name: "email", label: "Email", type: "email", required: true },
        { name: "password", label: "Password", type: "password", required: true, minLength: 8, hint: "At least 8 characters" },
        { name: "role", label: "Role", type: "select", required: true, options: ["customer", "admin"] },
        { name: "customer_id", label: "Customer ID", nullable: true, hint: "Required for customer accounts" },
      ]}
      editFields={[
        { name: "role", label: "Role", type: "select", required: true, options: ["customer", "admin"] },
        { name: "is_active", label: "Account", type: "checkbox", checkLabel: "Active, can sign in" },
        { name: "customer_id", label: "Customer ID", nullable: true },
      ]}
      onCreate={(payload) => api.createUser({ role: "customer", ...payload })}
      onUpdate={(u, payload) => api.updateUser(u.id, payload)}
      onDelete={(u) => api.deleteUser(u.id)}
      canDelete={(u) => u.id !== me?.id}
    />
  );
}
