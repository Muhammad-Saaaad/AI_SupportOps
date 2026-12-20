import { ArrowRight, LogOut, Package, Ticket, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Empty, ErrorNote, KeyValues, Loading, PageHead } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { humanize } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";

export default function Profile() {
  const { user, logout } = useAuth();
  const customerId = user.customer_id;
  const { data: profile, error, loading, reload } = useAsync(
    () => customerId ? api.customer(customerId) : Promise.resolve(null),
    [customerId]
  );

  return (
    <div className="store-stack">
      <PageHead title="My profile" lede="View your account and contact details.">
        <button className="btn btn-quiet" onClick={() => logout()}><LogOut size={17} /> Sign out</button>
      </PageHead>
      <ErrorNote error={error} onRetry={reload} />
      {loading && <Loading label="Loading your profile" />}
      {!customerId && !loading && <Empty title="No customer profile is linked to this account" />}
      {profile && (
        <div className="profile-grid">
          <section className="profile-card" aria-labelledby="profile-name">
            <header className="profile-card-head">
              <span className="customer-avatar"><UserRound size={29} aria-hidden="true" /></span>
              <div>
                <h2 id="profile-name">{profile.name}</h2>
                <p>{profile.email || user.email}</p>
              </div>
              <Badge value={profile.account_status} />
            </header>
            <div className="profile-fields">
              <h3>Account details</h3>
              <KeyValues items={[
                ["Customer ID", profile.customer_id],
                ["Full name", profile.name],
                ["Email address", profile.email || user.email],
                ["City", profile.city || "Unspecified"],
                ["Account tier", humanize(profile.tier)],
                ["Account status", humanize(profile.account_status)],
              ]} />
            </div>
          </section>
          <section className="panel profile-links">
            <h2>Account activity</h2>
            <Link to="/portal/orders"><Package size={20} /> My orders <ArrowRight size={17} /></Link>
            <Link to="/portal/tickets"><Ticket size={20} /> My requests <ArrowRight size={17} /></Link>
          </section>
        </div>
      )}
    </div>
  );
}
