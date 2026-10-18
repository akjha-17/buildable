import { Count } from "../components/Count";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, errorText, type Brief, type BriefTurn, type FieldSource, type LayerData, type Preview, type QuickLook } from "../api";
import { SourceTag } from "../components/bits";
import { flyTo, MapView, type Camera } from "../components/MapView";
import { RegionDrawer } from "../components/RegionDrawer";
import { useAsync, useReducedMotion } from "../hooks";
import { circleLayers, outlineLayer, waterColumns } from "../mapLayers";
import { BRIEF_FIELDS, num, stressWords } from "../words";

const REGION = "maharashtra"; // the brief conversation reads the default pack (app/api/brief.py)
const JAPAC: Camera = { lat: 14, lon: 98, zoom: 3.1, tilt: 35, heading: 0 };

const EXAMPLES = [
  "200 MW within 80 km of Navi Mumbai, online by 2029, at least 40 ha, hybrid cooling on recycled water, no drinking water for cooling",
  "100 MW near Pune within 60 km by 2030, 25 ha, closed-loop cooling",
  "A 300 MW campus within 150 km of Nagpur, online 2031, 60 ha, evaporative cooling",
];

// Quick replies for a required field still missing: each sends a short answer the model reads like any other.
const QUICK: Record<string, string[]> = {
  anchor: ["Near Navi Mumbai", "Near Pune", "Near Nagpur"],
  max_distance_km: ["Within 50 km", "Within 80 km", "Within 150 km"],
  capacity_mw: ["100 MW", "200 MW", "300 MW"],
  online_year: ["Online by 2028", "Online by 2029", "Online by 2031"],
  min_area_ha: ["At least 25 ha", "At least 40 ha", "At least 60 ha"],
  cooling: ["Hybrid cooling", "Evaporative cooling", "Closed-loop cooling", "Compare all three coolings"],
};

interface Message {
  role: "user" | "assistant";
  text: string;
}

export function BriefScreen() {
  const { runId: routeRunId } = useParams();
  const navigate = useNavigate();
  const [runId, setRunId] = useState<string | null>(routeRunId ?? null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [brief, setBrief] = useState<Brief | null>(null);
  const [sources, setSources] = useState<Record<string, FieldSource>>({});
  const [turn, setTurn] = useState<BriefTurn | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [starting, setStarting] = useState(false);
  const [liveCheck, setLiveCheck] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [drawer, setDrawer] = useState(false);
  const usage = useAsync(() => api.usage(), [turn?.run_id]);
  const chatEnd = useRef<HTMLDivElement>(null);
  const closeDrawer = useCallback(() => setDrawer(false), []);

  // Coming back to a draft: pick up its conversation where it was left.
  useEffect(() => {
    if (!routeRunId || messages.length) return;
    api
      .sitingRun(routeRunId, 0)
      .then(({ run }) => {
        if (run.status !== "draft") return navigate(`/runs/${run.id}`, { replace: true });
        setMessages(run.brief_messages);
        setBrief(run.brief);
        setSources(run.field_sources);
        setRunId(run.id);
      })
      .catch((reason) => setError(errorText(reason)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeRunId]);

  // Effects must return nothing or a clean-up function: scrollIntoView returns a Promise in current Chrome.
  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const send = async (message: string) => {
    const said = message.trim();
    if (!said || sending) return;
    setText("");
    setError(null);
    setMessages((have) => [...have, { role: "user", text: said }]);
    setSending(true);
    try {
      const answer = await api.briefTurn(said, runId);
      setTurn(answer);
      setBrief(answer.brief);
      setSources(answer.field_sources);
      setMessages((have) => [...have, { role: "assistant", text: answer.assistant_message }]);
      if (!runId) {
        setRunId(answer.run_id);
        navigate(`/brief/${answer.run_id}`, { replace: true });
      }
    } catch (reason) {
      setError(errorText(reason));
      setMessages((have) => have.slice(0, -1));
      setText(said);
    } finally {
      setSending(false);
    }
  };

  const start = async () => {
    if (!runId) return;
    setStarting(true);
    setError(null);
    try {
      await api.startRun(runId, liveCheck);
      navigate(`/runs/${runId}/pipeline`);
    } catch (reason) {
      setError(reason instanceof ApiError && reason.status === 429 ? `Daily limit reached: ${reason.message}` : errorText(reason));
      setStarting(false);
    }
  };

  const missing = brief ? requiredMissing(brief) : BRIEF_FIELDS.filter((f) => f.required).map((f) => f.key);
  const requiredCount = BRIEF_FIELDS.filter((f) => f.required).length;
  const insidePack = Boolean(brief?.region);
  const ready = Boolean(brief) && missing.length === 0 && insidePack;
  const outside = brief?.anchor?.lat != null && !insidePack;
  const runsLeft = usage.value?.siting_runs;

  return (
    <main className="brief">
      <section className="brief-chat" aria-label="Your brief">
        <header className="brief-head">
          <p className="eyebrow">Step 1 · Brief</p>
          <h1>What do you need?</h1>
          <p className="muted">Say it the way you would to a colleague. One model call reads it; code finds the place on the map.</p>
        </header>

        <div className="chat" aria-live="polite">
          {messages.length === 0 && (
            <div className="examples">
              <p className="muted small">Try one of these, or write your own:</p>
              {EXAMPLES.map((example) => (
                <button key={example} type="button" className="example" onClick={() => send(example)} disabled={sending}>
                  {example}
                </button>
              ))}
            </div>
          )}
          <AnimatePresence initial={false}>
            {messages.map((message, i) => (
              <motion.div
                key={i}
                className={`bubble bubble-${message.role}`}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.2 }}
              >
                {message.role === "assistant" && <span className="tag tag-ai">AI</span>}
                <p>{message.text}</p>
              </motion.div>
            ))}
          </AnimatePresence>
          {sending && (
            <div className="bubble bubble-assistant typing">
              <span className="tag tag-ai">AI</span>
              <span className="dots" aria-label="Reading your brief">
                <i />
                <i />
                <i />
              </span>
            </div>
          )}
          {brief && missing.length > 0 && !sending && (
            <div className="quick">
              {missing.slice(0, 1).flatMap((key) => QUICK[key] ?? []).map((reply) => (
                <button key={reply} type="button" className="chip" onClick={() => send(reply)}>
                  {reply}
                </button>
              ))}
            </div>
          )}
          <div ref={chatEnd} />
        </div>

        {outside && brief?.anchor && <Outside place={brief.anchor.name} lat={brief.anchor.lat!} lon={brief.anchor.lon!} />}

        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault();
            send(text);
          }}
        >
          <label className="sr-only" htmlFor="brief-input">
            Your brief
          </label>
          <textarea
            id="brief-input"
            value={text}
            rows={2}
            placeholder={messages.length ? "Answer, or change anything…" : "e.g. 200 MW near Navi Mumbai by 2029…"}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send(text);
              }
            }}
          />
          <button type="submit" className="button primary" disabled={sending || !text.trim()}>
            Send
          </button>
        </form>
        {error && <div className="callout callout-bad">{error}</div>}
      </section>

      <section className="brief-side" aria-label="What we understood">
        <div className="understood">
          <div className="understood-head">
            <h2>What we understood</h2>
            <span className={`req ${missing.length ? "" : "req-done"}`}>
              Required <Count value={requiredCount - missing.length} /> of {requiredCount}
            </span>
          </div>
          <ul className="fields">
            {BRIEF_FIELDS.map((field) => {
              const value = brief ? field.show(brief) : null;
              const needed = field.required && !value;
              return (
                <li key={field.key} className={needed ? "field field-needed" : value ? "field" : "field field-empty"}>
                  <span className="field-label">{field.label}</span>
                  <span className="field-value">{value ?? (needed ? "needed" : "not set")}</span>
                  {value && <SourceTag source={sources[field.key]} />}
                </li>
              );
            })}
          </ul>
          {brief?.clarify && brief.clarify.length > 0 && (
            <ul className="clarify">
              {brief.clarify.map((question) => (
                <li key={question}>{question}</li>
              ))}
            </ul>
          )}
        </div>

        <BriefMap brief={brief} onDrawer={() => setDrawer(true)} />

        <div className="start">
          <div className="start-text">
            <label className="check">
              <input type="checkbox" checked={liveCheck} onChange={(event) => setLiveCheck(event.target.checked)} />
              Also check the web for anything newer than the pack (labelled unreviewed)
            </label>
            <p className="muted small">
              Code screens every parcel in under a second. Then AI specialists and an AI auditor review the top{" "}
              {brief?.review_budget ?? 5}, three sites at a time: a few minutes each.
              {runsLeft && typeof runsLeft === "object" ? ` Runs left today: ${runsLeft.limit - runsLeft.used} of ${runsLeft.limit}.` : ""}
            </p>
          </div>
          <button type="button" className="button primary big" disabled={!ready || starting} onClick={start}>
            {starting ? "Starting…" : "Start screening"}
          </button>
        </div>
      </section>
      <RegionDrawer region={REGION} open={drawer} onClose={closeDrawer} />
    </main>
  );
}

function requiredMissing(brief: Brief): string[] {
  return BRIEF_FIELDS.filter((f) => f.required && !f.show(brief)).map((f) => f.key);
}

/** The map: 2050 water stress across JAPAC first, then a flight into the region pack (docs/project.md §3). */
function BriefMap({ brief, onDrawer }: { brief: Brief | null; onDrawer: () => void }) {
  const reduced = useReducedMotion();
  const [map, setMap] = useState<google.maps.Map | null>(null);
  const [arrived, setArrived] = useState(false);
  const japac = useAsync<LayerData>(() => api.japac(), []);
  const region = useAsync(() => api.region(REGION), []);
  const boundary = useAsync(() => api.boundary(REGION), []);
  const anchor = brief?.anchor?.lat != null ? { lat: brief.anchor.lat, lon: brief.anchor.lon! } : null;
  const km = brief?.max_distance_km ?? null;
  const preview = usePreview(anchor, km, brief?.min_area_ha ?? 0, Boolean(brief?.region));

  // The opening flight, once the map and the region's camera are ready.
  useEffect(() => {
    if (!map || !region.value || arrived) return;
    const camera = region.value.camera;
    const timer = window.setTimeout(() => {
      flyTo(map, { lat: camera.lat, lon: camera.lon, zoom: 7.4, tilt: 0, heading: 0 }, 4200, reduced).then(() => setArrived(true));
    }, reduced ? 0 : 1600);
    return () => window.clearTimeout(timer);
  }, [map, region.value, arrived, reduced]);

  // A new pin or radius: frame the circle.
  useEffect(() => {
    if (!map || !anchor || !arrived) return;
    const zoom = km ? Math.max(6.2, Math.min(11.5, 12.1 - Math.log2(km / 10))) : 9.5;
    flyTo(map, { lat: anchor.lat, lon: anchor.lon, zoom, tilt: 0, heading: 0 }, 1400, reduced);
  }, [map, anchor?.lat, anchor?.lon, km, arrived]); // eslint-disable-line react-hooks/exhaustive-deps

  const layers = useMemo(() => {
    const out = [];
    if (japac.value && !arrived) out.push(waterColumns("japac", japac.value, "y2050", { metres: 650_000, opacity: 0.9, pickable: false, coverage: 0.88 }));
    if (boundary.value) out.push(outlineLayer("boundary", boundary.value, [14, 94, 82], 2));
    if (anchor) out.push(...circleLayers("brief", anchor.lat, anchor.lon, km));
    return out;
  }, [japac.value, arrived, boundary.value, anchor?.lat, anchor?.lon, km]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="brief-map">
      <MapView camera={JAPAC} layers={layers} onMap={setMap} label="Map: the region pack and your search circle">
        {!arrived && japac.value && (
          <div className="map-caption">
            <strong>Water stress in 2050 across JAPAC</strong>
            <span>WRI Aqueduct 4.0, business as usual. Basin scale: screening only.</span>
          </div>
        )}
        <div className="map-chips">
          {region.value && (
            <button type="button" className="map-chip" onClick={onDrawer}>
              <span className="tag tag-build">BUILD</span> {region.value.label}: {region.value.status_label} · How this region was built
            </button>
          )}
        </div>
        {anchor && preview && (
          <motion.div className="count-card" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
            {preview.pin_inside_pack ? (
              <>
                <span className="count-big">
                  <Count value={preview.candidates} />
                </span>
                <span>
                  candidate parcels{brief?.min_area_ha ? ` of ${num(brief.min_area_ha)} ha or more` : ""} in this circle
                  {preview.share_outside_pack > 0.05 ? ` · ${Math.round(preview.share_outside_pack * 100)}% of the circle is outside the pack` : ""}
                </span>
              </>
            ) : (
              <span>This pin is outside the {region.value?.label ?? "region"} pack.</span>
            )}
          </motion.div>
        )}
      </MapView>
    </div>
  );
}

/** The live candidate count, from code, under 50 ms (GET /regions/{r}/preview). */
function usePreview(anchor: { lat: number; lon: number } | null, km: number | null, ha: number, inside: boolean): Preview | null {
  const [preview, setPreview] = useState<Preview | null>(null);
  useEffect(() => {
    if (!anchor || !km) {
      setPreview(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .preview(REGION, anchor.lat, anchor.lon, km, ha)
        .then((answer) => !cancelled && setPreview(answer))
        .catch(() => !cancelled && setPreview(null));
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [anchor?.lat, anchor?.lon, km, ha, inside]); // eslint-disable-line react-hooks/exhaustive-deps
  return preview;
}

/** A pin outside every pack (D5): request the region, or take a quick look with global data. Never a live build. */
function Outside({ place, lat, lon }: { place: string; lat: number; lon: number }) {
  const [requested, setRequested] = useState<string | null>(null);
  const [look, setLook] = useState<QuickLook | null>(null);
  const [busy, setBusy] = useState<"request" | "look" | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="outside">
      <p>
        <strong>{place}</strong> is outside every published region pack. An admin can build one from your request.
      </p>
      <div className="row">
        <button
          type="button"
          className="button"
          disabled={busy !== null || requested !== null}
          onClick={async () => {
            setBusy("request");
            try {
              const made = await api.requestRegion(place, undefined, lat, lon);
              setRequested(made.label);
            } catch (reason) {
              setError(errorText(reason));
            } finally {
              setBusy(null);
            }
          }}
        >
          {requested ? "Requested" : busy === "request" ? "Requesting…" : "Request this region"}
        </button>
        <button
          type="button"
          className="button"
          disabled={busy !== null}
          onClick={async () => {
            setBusy("look");
            try {
              setLook(await api.quickLook(lat, lon));
            } catch (reason) {
              setError(errorText(reason));
            } finally {
              setBusy(null);
            }
          }}
        >
          {busy === "look" ? "Asking Earth Engine…" : "Quick look with global data"}
        </button>
      </div>
      {requested && <p className="muted small">Request recorded for {requested}. Admins see it in Region Data Packs (Admin).</p>}
      {error && <div className="callout callout-bad">{error}</div>}
      {look && (
        <dl className="look">
          <div>
            <dt>Water stress today</dt>
            <dd>{look.water.today_label ?? stressWords(look.water.today)}</dd>
          </div>
          <div>
            <dt>In 2050</dt>
            <dd>{look.water.y2050_label ?? stressWords(look.water.y2050)}</dd>
          </div>
          <div>
            <dt>Mapped floods within 1 km</dt>
            <dd>{look.floods.events_within_1km}</dd>
          </div>
          <div>
            <dt>Land cover</dt>
            <dd>{look.land_cover.label ?? "–"}</dd>
          </div>
          <div className="wide">
            <dt>Protected areas within 10 km</dt>
            <dd>{look.protected_within_10km.length ? look.protected_within_10km.map((p) => `${p.name} (${p.km} km)`).join("; ") : "none in public WDPA"}</dd>
          </div>
          <p className="fineprint wide">
            Live from Earth Engine{look.from_cache ? " (cached)" : ""}. Global data only: no parcels, rules or documents. {look.water.caveat}{" "}
            {look.protected_caveat}
          </p>
        </dl>
      )}
    </div>
  );
}
