import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, errorText, type RegionRequest } from "../api";
import { day } from "../format";
import { useAdmin } from "./BuildLayout";

const STATUS: Record<string, string> = { open: "Open", defined: "Being built", building: "Being built", rejected: "Rejected" };

/** What users asked for: a pin outside every region pack becomes a request. An admin builds it, or declines it. */
export function BuildRequests() {
  const { requests, canAct, refresh } = useAdmin();
  const navigate = useNavigate();
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reject = async (request: RegionRequest) => {
    setBusy(true);
    setError(null);
    try {
      await api.rejectRequest(request.id, reason.trim() || null);
      setRejecting(null);
      setReason("");
      refresh();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="page build-requests">
      <div className="heading">
        <div className="heading-title">
          <p className="eyebrow">Region requests</p>
          <h1>Regions users have asked for</h1>
          <p className="muted">
            When a user drops a pin outside every region pack on the Brief screen, they can request that region and take a quick look
            with global data. Each request waits here: build the region (it runs the full onboarding, with your two sign-offs), or
            reject it with a reason. Nothing is built automatically.
          </p>
        </div>
      </div>

      {error && <div className="callout callout-bad">{error}</div>}
      <section className="panel" aria-label="Region requests">
        {!requests && <p className="empty">Loading…</p>}
        {requests && requests.length === 0 && <p className="empty">No region requests yet.</p>}
        {requests && requests.length > 0 && (
          <table className="table requests-table">
            <thead>
              <tr>
                <th>Place</th>
                <th>Asked by</th>
                <th>When</th>
                <th>Their note</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => (
                <tr key={r.id} className={r.status === "rejected" ? "request-rejected" : undefined}>
                  <td>
                    <strong>{r.label}</strong>
                    {r.label !== r.place && <span className="muted small"> · asked as “{r.place}”</span>}
                  </td>
                  <td>{r.requested_by_name ?? "a visitor"}</td>
                  <td className="mono small">{day(r.created_at)}</td>
                  <td className="small">{r.note ?? ""}</td>
                  <td>
                    <span className={`req-status req-${r.status}`}>{STATUS[r.status] ?? r.status}</span>
                    {r.status === "rejected" && (
                      <span className="muted small">
                        {" "}
                        by {r.rejected_by}
                        {r.rejected_reason ? `: ${r.rejected_reason}` : ""}
                      </span>
                    )}
                  </td>
                  <td className="row-actions">
                    {r.status === "open" && canAct && rejecting !== r.id && (
                      <>
                        <button
                          type="button"
                          className="button primary small-btn"
                          onClick={() =>
                            navigate("/build/new", {
                              state: { state: r.admin_area ?? r.place, country: r.country ?? "", requestId: r.id, place: r.label },
                            })
                          }
                        >
                          Build this region
                        </button>
                        <button type="button" className="button small-btn danger" onClick={() => setRejecting(r.id)}>
                          Reject
                        </button>
                      </>
                    )}
                    {rejecting === r.id && (
                      <form
                        className="reject-form"
                        onSubmit={(event) => {
                          event.preventDefault();
                          reject(r);
                        }}
                      >
                        <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why (optional)" maxLength={500} autoFocus />
                        <button type="submit" className="button small-btn danger" disabled={busy}>
                          {busy ? "Rejecting…" : "Reject"}
                        </button>
                        <button type="button" className="button small-btn" onClick={() => setRejecting(null)}>
                          Cancel
                        </button>
                      </form>
                    )}
                    {r.build_run_id && (
                      <Link className="button small-btn" to={`/build/packs/${r.build_run_id}`}>
                        Watch the build
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      {!canAct && <p className="fineprint">Sign in with Google to build or reject a request.</p>}
    </main>
  );
}
