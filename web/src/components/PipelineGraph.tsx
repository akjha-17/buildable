// The run as a pipeline, the way CI pipelines are drawn: one node per step, arrows between them, a status mark on each
// that changes as the run moves. AI review opens into what ADK actually runs per site: three specialists in parallel
// (ParallelAgent), then the adjudicator and the AI auditor in a loop (LoopAgent), the whole in a SequentialAgent.
// Every node is a filter for the activity log below it, and its "i" says what the step does.

import type { ReactNode } from "react";
import type { SitingEvent, SitingRun, Site, Stage, StageKind } from "../api";
import { duration, secondsBetween } from "../format";
import { WorkTag } from "./bits";
import { Info } from "./Info";

export type StepKey = "region" | "brief" | "candidates" | "rules" | "measurements" | "review" | "water" | "policy" | "community" | "loop" | "decision";
type NodeStatus = "pending" | "running" | "done" | "waiting" | "failed" | "skipped";

export const STEP_WORDS: Record<StepKey, string> = {
  region: "Region pack",
  brief: "Brief",
  candidates: "Find candidates",
  rules: "Rules",
  measurements: "Measurements",
  review: "AI review",
  water: "Water specialist",
  policy: "Policy specialist",
  community: "Community specialist",
  loop: "Adjudicator and AI auditor",
  decision: "Your decision",
};

/** What each step does, for its "i". Kept to what the code and the agents actually do. */
function stepInfo(step: StepKey, budget: number): ReactNode {
  switch (step) {
    case "region":
      return "Everything the run reads about the region, built before any run by the onboarding job: industrial parcels with facts measured once by Earth Engine, map layers, hard rules and reviewed documents. A person approved its recipe and its documents. Select it to see how it was built.";
    case "brief":
      return "One Gemini Flash call turns your words into the brief's fields. Code geocodes the place: the model never sets coordinates. Anything unclear becomes a question for you, never a guess.";
    case "candidates":
      return "Code finds every industrial parcel in the region pack that touches your circle and has the land you asked for. A spatial query on the pack: no model and no Earth Engine call.";
    case "rules":
      return "Code checks every hard rule in the pack's rules.yaml for every candidate: protected areas, notified eco-sensitive zones, mangroves within 50 m, repeated flooding, and grid distance if you set a limit. One failure rules a site out; every result is kept.";
    case "measurements":
      return `Code compares the survivors on measured factors: water stress today and in 2050, mapped floods, distance to a 220/400 kV substation and substations within 10 km. It drops every site another beats on all of them, ranks the rest by your priorities, and the top ${budget} form the trade-off set, which the AI reviews in full. No weighted score.`;
    case "review":
      return "For each site in the trade-off set, ADK runs a SequentialAgent in its own session, up to three sites at once: three specialists in parallel, then the adjudicator and the AI auditor in a loop. The verdict can overturn code's rank; both are shown.";
    case "water":
      return "Gemini Flash with tools: the site's water stress today and in 2050, hot days for cooling, the water your cooling choice uses, and a search of the pack's reviewed water-supply documents. It asks whether documented supply covers this demand through 2050.";
    case "policy":
      return "Gemini Flash searching the pack's reviewed policy and power documents, plus a labelled live check for anything newer: which rules bind this site, enacted or draft, conflicts with India's NDC, how renewable power can be bought, and what the site's flags require.";
    case "community":
      return "Gemini Flash searching SEAC minutes, hearings of nearby projects, municipal records and news, in English and Marathi, plus a labelled live check: the concerns to address near this site, each with its source. Never the strength of opposition.";
    case "loop":
      return "The adjudicator (Gemini Flash) drafts the verdict and the commitments from the three findings. Code then checks every citation and number, and the AI auditor (Gemini Pro) rejects unsupported claims and sends objections back. Up to 3 rounds; it ends when the auditor is satisfied.";
    case "decision":
      return "You decide each reviewed site, separately from the AI's verdict; both are kept. A decision that differs from the verdict needs a reason. Advance and Conditional sites get a siting memo.";
  }
}

const LOOP_AGENTS = new Set(["Adjudicator", "Critic", "Code check", "Verdict"]);
const REVIEW_AGENTS = new Set(["AI review", "Water", "Policy", "Community", ...LOOP_AGENTS]);

/** Which log entries a step produced. */
export function stepMatches(step: StepKey, e: SitingEvent): boolean {
  switch (step) {
    case "brief":
    case "candidates":
    case "rules":
    case "measurements":
      return e.stage === step;
    case "review":
      return REVIEW_AGENTS.has(e.agent ?? "");
    case "water":
      return e.agent === "Water";
    case "policy":
      return e.agent === "Policy";
    case "community":
      return e.agent === "Community";
    case "loop":
      return LOOP_AGENTS.has(e.agent ?? "");
    case "decision":
      return e.kind === "decision" || e.agent === "You";
    default:
      return false;
  }
}

interface Props {
  run: SitingRun;
  events: SitingEvent[];
  sites: Site[] | null;
  now: number;
  region: string | null;
  selected: StepKey | null;
  onSelect: (step: StepKey) => void;
  onRegion: () => void;
}

export function PipelineGraph({ run, events, sites, now, region, selected, onSelect, onRegion }: Props) {
  const stage = (key: string) => run.stages.find((s) => s.key === key);
  const review = stage("review");
  const shortlist = (sites ?? []).filter((s) => s.funnel_state === "shortlist");
  const agents = {
    water: agentState("Water", review, shortlist, events),
    policy: agentState("Policy", review, shortlist, events),
    community: agentState("Community", review, shortlist, events),
    loop: loopState(review, shortlist, events),
  };
  const budget = run.brief.review_budget ?? 5;
  const info = (step: StepKey) => <Info label={`About ${STEP_WORDS[step].toLowerCase()}`}>{stepInfo(step, budget)}</Info>;
  const node = (key: "brief" | "candidates" | "rules" | "measurements" | "decision", icon: ReactNode) => {
    const s = stage(key);
    return (
      <StepNode
        step={key}
        icon={icon}
        kind={s?.kind ?? "code"}
        status={(s?.status as NodeStatus) ?? "pending"}
        result={s?.result ?? s?.what ?? ""}
        time={stageTime(s, now)}
        selected={selected === key}
        onSelect={onSelect}
        info={info(key)}
      />
    );
  };
  const flowing = (a?: Stage, b?: Stage) => a?.status === "done" && (b?.status === "running" || b?.status === "waiting");

  return (
    <section className="pg" aria-label="Pipeline: select a step to filter the activity log">
      <div className="pg-node pg-build" data-status={region ? "done" : "pending"}>
        <button type="button" className="pg-hit" aria-label="Region pack: how this region was built" onClick={onRegion} />
        <NodeTop icon={<IconPack />} kind="build" status={region ? "done" : "pending"} />
        <span className="pg-name">Region pack</span>
        <span className="pg-result">{region ?? "Loading…"}</span>
        <span className="pg-foot-row">
          <span className="pg-foot pg-foot-link">How this region was built</span>
          {info("region")}
        </span>
      </div>
      <Arrow active={false} />
      {node("brief", <IconBrief />)}
      <Arrow active={flowing(stage("brief"), stage("candidates"))} />
      {node("candidates", <IconRadar />)}
      <Arrow active={flowing(stage("candidates"), stage("rules"))} />
      {node("rules", <IconGavel />)}
      <Arrow active={flowing(stage("rules"), stage("measurements"))} />
      {node("measurements", <IconScale />)}
      <Arrow active={flowing(stage("measurements"), review)} />

      <div className="pg-group" data-status={review?.status ?? "pending"}>
        <div className={`pg-group-head ${selected === "review" ? "pg-on" : ""}`}>
          <button type="button" className="pg-hit" aria-pressed={selected === "review"} aria-label="AI review: show its log entries" onClick={() => onSelect("review")} />
          <IconLens />
          <span className="pg-name">AI review</span>
          <span className="pg-adk">ADK · SequentialAgent, one session per site</span>
          <span className="grow" />
          <StatusMark status={(review?.status as NodeStatus) ?? "pending"} />
          <span className="mono small muted">{stageTime(review, now)}</span>
          {info("review")}
        </div>
        <div className="pg-review">
          <FanArrows out active={review?.status === "running"} />
          <div className="pg-lane">
            <span className="pg-adk pg-lane-label">ParallelAgent</span>
            <AgentNode step="water" icon={<IconDrop />} state={agents.water} selected={selected} onSelect={onSelect} info={info("water")} />
            <AgentNode step="policy" icon={<IconDoc />} state={agents.policy} selected={selected} onSelect={onSelect} info={info("policy")} />
            <AgentNode step="community" icon={<IconPeople />} state={agents.community} selected={selected} onSelect={onSelect} info={info("community")} />
          </div>
          <FanArrows active={review?.status === "running"} />
          <div className={`pg-loop ${selected === "loop" ? "pg-on" : ""}`} data-status={agents.loop.status}>
            <button type="button" className="pg-hit" aria-pressed={selected === "loop"} aria-label="Adjudicator and AI auditor: show their log entries" onClick={() => onSelect("loop")} />
            <span className="pg-loop-top">
              <span className="pg-adk pg-lane-label">LoopAgent · up to 3 rounds</span>
              <span className="grow" />
              {info("loop")}
            </span>
            <span className="pg-loop-node">
              <IconStamp />
              <span>
                <span className="pg-name">Adjudicator</span>
                <span className="pg-result">drafts the verdict and promises</span>
              </span>
            </span>
            <span className="pg-bi" aria-hidden="true">
              <span className="pg-bi-down">
                <svg viewBox="0 0 14 40">
                  <path d="M7 2v34M2.5 31.5L7 36l4.5-4.5" />
                </svg>
                <span>draft · code check</span>
              </span>
              <span className="pg-bi-up">
                <svg viewBox="0 0 14 40">
                  <path d="M7 38V4M2.5 8.5L7 4l4.5 4.5" />
                </svg>
                <span>objections</span>
              </span>
            </span>
            <span className="pg-loop-node">
              <IconShield />
              <span>
                <span className="pg-name">AI auditor</span>
                <span className="pg-result">checks every claim</span>
              </span>
            </span>
            <span className="pg-loop-foot">
              <StatusMark status={agents.loop.status} />
              <span className="small">{agents.loop.text}</span>
            </span>
          </div>
        </div>
      </div>

      <Arrow active={flowing(review, stage("decision"))} />
      {node("decision", <IconDecide />)}
    </section>
  );
}

interface AgentState {
  status: NodeStatus;
  text: string;
}

function agentState(agent: string, review: Stage | undefined, shortlist: Site[], events: SitingEvent[]): AgentState {
  const n = shortlist.length;
  const finished = new Set(shortlist.filter((s) => s.verdict || s.review.status === "done" || s.review.status === "failed").map((s) => s.id));
  for (const e of events) if (e.agent === agent && e.kind === "stage" && e.site_id) finished.add(e.site_id);
  const started = new Set(events.filter((e) => e.agent === agent && e.site_id).map((e) => e.site_id));
  const calls = events.filter((e) => e.agent === agent && e.kind === "tool_call").length;
  const done = [...finished].filter((id) => shortlist.some((s) => s.id === id)).length;
  const status: NodeStatus = !n || review?.status === "pending" ? "pending" : done >= n ? "done" : started.size || review?.status === "running" ? "running" : "pending";
  return { status, text: n ? `${done} of ${n} sites · ${calls} tool calls` : "waits for the shortlist" };
}

function loopState(review: Stage | undefined, shortlist: Site[], events: SitingEvent[]): AgentState {
  const n = shortlist.length;
  const verdicts = shortlist.filter((s) => s.verdict).length;
  const objections = events.filter((e) => e.agent === "Critic" && e.kind === "objection").length;
  const started = events.some((e) => LOOP_AGENTS.has(e.agent ?? ""));
  const status: NodeStatus = !n || review?.status === "pending" ? "pending" : verdicts >= n ? "done" : started || review?.status === "running" ? "running" : "pending";
  return { status, text: n ? `${verdicts} of ${n} verdicts · ${objections} objection${objections === 1 ? "" : "s"} raised` : "waits for the specialists" };
}

function stageTime(stage: Stage | undefined, now: number): string {
  if (!stage) return "";
  if (stage.status === "running" && stage.started_at) return duration(secondsBetween(stage.started_at, now));
  if (stage.seconds == null) return "";
  return stage.seconds >= 0.05 ? duration(stage.seconds) : "< 0.1 s";
}

// A node is a box with one button stretched over it (it selects the step) and the "i" above that button, since a
// button can't hold another button.
function StepNode(props: { step: StepKey; icon: ReactNode; kind: StageKind; status: NodeStatus; result: string; time: string; selected: boolean; onSelect: (s: StepKey) => void; info: ReactNode }) {
  const { step, icon, kind, status, result, time, selected, onSelect, info } = props;
  return (
    <div className={`pg-node ${selected ? "pg-on" : ""}`} data-status={status}>
      <button type="button" className="pg-hit" aria-pressed={selected} aria-label={`${STEP_WORDS[step]}: show its log entries`} onClick={() => onSelect(step)} />
      <NodeTop icon={icon} kind={kind} status={status} />
      <span className="pg-name">{STEP_WORDS[step]}</span>
      <span className="pg-result" title={result}>
        {result}
      </span>
      <span className="pg-foot-row">
        <span className="pg-foot mono small muted">{time}</span>
        {info}
      </span>
    </div>
  );
}

function AgentNode(props: { step: StepKey; icon: ReactNode; state: AgentState; selected: StepKey | null; onSelect: (s: StepKey) => void; info: ReactNode }) {
  const { step, icon, state, selected, onSelect, info } = props;
  return (
    <div className={`pg-agent ${selected === step ? "pg-on" : ""}`} data-status={state.status}>
      <button type="button" className="pg-hit" aria-pressed={selected === step} aria-label={`${STEP_WORDS[step]}: show its log entries`} onClick={() => onSelect(step)} />
      <span className="pg-ico-wrap">{icon}</span>
      <span className="pg-agent-body">
        <span className="pg-name">{STEP_WORDS[step]}</span>
        <span className="pg-result">{state.text}</span>
      </span>
      <StatusMark status={state.status} />
      {info}
    </div>
  );
}

function NodeTop({ icon, kind, status }: { icon: ReactNode; kind: StageKind | "build"; status: NodeStatus }) {
  return (
    <span className="pg-top">
      <span className="pg-ico-wrap">{icon}</span>
      <WorkTag kind={kind} />
      <span className="grow" />
      <StatusMark status={status} />
    </span>
  );
}

const STATUS_LABEL: Record<NodeStatus, string> = {
  pending: "Not run yet",
  running: "Running",
  done: "Done",
  waiting: "Waiting for you",
  failed: "Failed",
  skipped: "Reused",
};

/** The status mark, as CI pipelines draw it: a check, a spinner, a waiting dot, a cross. */
function StatusMark({ status }: { status: NodeStatus }) {
  return (
    <span className={`pg-status pg-status-${status}`} role="img" aria-label={STATUS_LABEL[status]} title={STATUS_LABEL[status]}>
      {status === "done" || status === "skipped" ? (
        <svg viewBox="0 0 16 16">
          <path d="M4.2 8.4l2.4 2.4 5.2-5.6" />
        </svg>
      ) : status === "failed" ? (
        <svg viewBox="0 0 16 16">
          <path d="M5 5l6 6M11 5l-6 6" />
        </svg>
      ) : null}
    </span>
  );
}

function Arrow({ active }: { active: boolean }) {
  return (
    <span className={`pg-arrow ${active ? "pg-arrow-on" : ""}`} aria-hidden="true">
      <svg viewBox="0 0 34 14">
        <path className="pg-arrow-line" d="M1 7h27" />
        <path d="M24 2.5L29.5 7 24 11.5" />
      </svg>
    </span>
  );
}

/** One arrow splitting into three (into the parallel specialists), or three joining into one (into the loop). */
function FanArrows({ out = false, active }: { out?: boolean; active: boolean }) {
  return (
    <span className={`pg-fan ${active ? "pg-arrow-on" : ""}`} aria-hidden="true">
      <svg viewBox="0 0 30 180" preserveAspectRatio="none">
        {out ? (
          <>
            <path className="pg-arrow-line" d="M0 90 C14 90 14 30 26 30" />
            <path className="pg-arrow-line" d="M0 90 H26" />
            <path className="pg-arrow-line" d="M0 90 C14 90 14 150 26 150" />
          </>
        ) : (
          <>
            <path className="pg-arrow-line" d="M2 30 C16 30 16 90 28 90" />
            <path className="pg-arrow-line" d="M2 90 H28" />
            <path className="pg-arrow-line" d="M2 150 C16 150 16 90 28 90" />
          </>
        )}
      </svg>
    </span>
  );
}

// ---- Icons: line drawings that move a little, never emoji ------------------------------------------------------

function Ico({ className, children }: { className: string; children: ReactNode }) {
  return (
    <svg className={`pg-ico ${className}`} viewBox="0 0 24 24" aria-hidden="true">
      {children}
    </svg>
  );
}

function IconPack() {
  return (
    <Ico className="ico-pack">
      <path d="M3.5 8.5L12 4.5l8.5 4v9L12 21.5l-8.5-4z" />
      <path d="M3.5 8.5L12 12.5l8.5-4M12 12.5v9" />
      <path className="ico-lid" d="M7.6 6.6l8.6 4" />
    </Ico>
  );
}

function IconBrief() {
  return (
    <Ico className="ico-brief">
      <path d="M4 5.5h16v10H10l-4.5 3.5v-3.5H4z" />
      <circle className="ico-dot ico-dot-1" cx="8.5" cy="10.5" r="1.1" />
      <circle className="ico-dot ico-dot-2" cx="12" cy="10.5" r="1.1" />
      <circle className="ico-dot ico-dot-3" cx="15.5" cy="10.5" r="1.1" />
    </Ico>
  );
}

function IconRadar() {
  return (
    <Ico className="ico-radar">
      <circle cx="12" cy="12" r="8.5" />
      <circle cx="12" cy="12" r="5" />
      <circle cx="12" cy="12" r="1.2" className="ico-fill" />
      <g className="ico-sweep">
        <path d="M12 12L12 3.5" />
        <path className="ico-wedge" d="M12 12L12 3.5A8.5 8.5 0 0 1 18 6z" />
      </g>
      <circle className="ico-blip" cx="16.2" cy="14.6" r="1.1" />
    </Ico>
  );
}

function IconGavel() {
  return (
    <Ico className="ico-gavel">
      <rect x="2.8" y="18.2" width="9.4" height="2.6" rx="0.7" />
      <g className="ico-hammer">
        <path d="M10.8 10.8L19.2 19.2" />
        <rect x="4.5" y="6.5" width="9" height="5" rx="1.1" transform="rotate(-45 9 9)" />
      </g>
    </Ico>
  );
}

function IconScale() {
  return (
    <Ico className="ico-scale">
      <path d="M12 4v16M8 20.5h8" />
      <g className="ico-beam">
        <path d="M4.5 7.5h15" />
        <path d="M4.5 7.5L2.5 12.5h4zM19.5 7.5l-2 5h4z" />
      </g>
      <circle cx="12" cy="4" r="1" className="ico-fill" />
    </Ico>
  );
}

function IconLens() {
  return (
    <Ico className="ico-lens">
      <circle cx="10.5" cy="10.5" r="6" />
      <path d="M15 15l5.5 5.5" />
      <path className="ico-spark" d="M10.5 7v7M7 10.5h7M8.3 8.3l4.4 4.4M12.7 8.3l-4.4 4.4" />
    </Ico>
  );
}

function IconDrop() {
  return (
    <Ico className="ico-drop">
      <path d="M12 3.5C15.5 8 17.5 11 17.5 14a5.5 5.5 0 0 1-11 0c0-3 2-6 5.5-10.5z" />
      <path className="ico-ripple" d="M9.5 15.5c.5 1.4 1.5 2 2.5 2" />
    </Ico>
  );
}

function IconDoc() {
  return (
    <Ico className="ico-doc">
      <path d="M6 3.5h8.5L18.5 7.5V20.5H6z" />
      <path d="M14.5 3.5v4h4" />
      <path d="M8.8 11h6.8M8.8 14h6.8M8.8 17h4.4" />
      <path className="ico-scan" d="M7.5 11h9.5" />
    </Ico>
  );
}

function IconPeople() {
  return (
    <Ico className="ico-people">
      <circle cx="6.5" cy="9" r="2.2" />
      <circle className="ico-bob" cx="12" cy="7.5" r="2.5" />
      <circle cx="17.5" cy="9" r="2.2" />
      <path d="M2.5 19c.5-3 2-4.5 4-4.5M21.5 19c-.5-3-2-4.5-4-4.5M7.5 19.5c.6-3.6 2.4-5.4 4.5-5.4s3.9 1.8 4.5 5.4" />
    </Ico>
  );
}

function IconStamp() {
  return (
    <Ico className="ico-stamp">
      <path d="M4 20.5h16" />
      <g className="ico-press">
        <path d="M9.5 4.5h5v4.5l2.5 2.5v3h-10v-3L9.5 9z" />
      </g>
      <path className="ico-mark" d="M7.5 18h9" />
    </Ico>
  );
}

function IconShield() {
  return (
    <Ico className="ico-shield">
      <path d="M12 3l7.5 3v5.5c0 4.7-3.2 8-7.5 9.5-4.3-1.5-7.5-4.8-7.5-9.5V6z" />
      <path className="ico-tick" d="M8.5 12.2l2.4 2.4 4.6-5" />
    </Ico>
  );
}

function IconDecide() {
  return (
    <Ico className="ico-decide">
      <circle cx="10" cy="7.5" r="3.2" />
      <path d="M3.5 20c.8-4 3.3-6 6.5-6 1.2 0 2.3.3 3.2.9" />
      <path className="ico-tick" d="M14.5 17.2l2 2 4-4.4" />
    </Ico>
  );
}
