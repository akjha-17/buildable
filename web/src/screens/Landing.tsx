import { motion } from "motion/react";
import { lazy, Suspense, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import { useReducedMotion } from "../hooks";
import { DataCentreArt, HarmonyArt, HeadingLamp, PackArt, SitingArt, Story } from "./landingArt";

// The scene builds its whole drawing when it loads: only the landing page pays for it.
const EquilibriumScene = lazy(() => import("../scene/Equilibrium").then((m) => ({ default: m.EquilibriumScene })));

/**
 * The front door (D47, D48): the Equilibrium scene, then a short story in alternating sections: the data centre,
 * the balance it has to keep, siting (the answer) and region data packs (what makes siting quick). No sign-in to site.
 */
export function Landing() {
  const reduced = useReducedMotion();
  const jump = (id: string) => (event: MouseEvent) => {
    event.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  };
  return (
    <main className="landing">
      <section className="hero">
        <motion.div className="hero-copy" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: "easeOut" }}>
          <div className="lamp-host">
            <HeadingLamp />
            <h1>
              Building AI's home,
              <br />
              <em>in harmony with ours.</em>
            </h1>
          </div>
          <p className="lead">
            Buildable screens every industrial parcel in a state against protected land, flood history, water
            stress today and in 2050, the grid, policy and what neighbours are concerned about. Code does the maths; AI
            specialists and an AI auditor do the reading; you decide.
          </p>
          <div className="doors">
            <a href="#siting" className="door door-primary" onClick={jump("siting")}>
              <span className="door-title">Siting</span>
              <span className="door-text">Where a data centre could go, and what it would have to promise. No sign-in needed.</span>
            </a>
            <a href="#packs" className="door" onClick={jump("packs")}>
              <span className="door-title">Region data packs</span>
              <span className="door-text">How each region's facts and sources are prepared, once, before anyone sites there.</span>
            </a>
          </div>
          <p className="fineprint">
            Screening, not certification: a shortlist to investigate, never a substitute for a hydrological or environmental study.
          </p>
        </motion.div>
        <div className="hero-scene">
          <Suspense fallback={<div className="scene-wait" aria-hidden="true" />}>
            <EquilibriumScene />
          </Suspense>
        </div>
      </section>

      <Story id="questions" side="right" label="The data centre" art={<DataCentreArt />}>
        <div className="lamp-host">
          <HeadingLamp />
          <p className="eyebrow">The data centre</p>
          <h2>Five plain questions, for every site</h2>
        </div>
        <p className="story-lead">
          A hyperscale data centre runs for 25 to 40 years and needs land, water, power and neighbours for all of them. Before
          a site is worth a visit, it has to answer five plain questions.
        </p>
        <ol className="questions">
          <li>
            <strong>Is it allowed here?</strong>
            <span>Protected areas, notified eco-sensitive zones, mangroves: hard rules in code.</span>
          </li>
          <li>
            <strong>Will it stay safe?</strong>
            <span>Repeated floods rule a site out; heat is shown, never scored.</span>
          </li>
          <li>
            <strong>Will there be water, now and in 2050?</strong>
            <span>Basin stress today and in 2050, and where the water would really come from.</span>
          </li>
          <li>
            <strong>Can it get power, reliably and cleanly?</strong>
            <span>220 kV+ substations nearby; how renewable power can be bought.</span>
          </li>
          <li>
            <strong>What would it mean for the community around it?</strong>
            <span>Sourced concerns, each answered by a promise.</span>
          </li>
        </ol>
      </Story>

      <Story id="balance" side="left" label="The balance" art={<HarmonyArt />}>
        <div className="lamp-host">
          <HeadingLamp />
          <p className="eyebrow">The balance</p>
          <h2>AI for everyone, in balance with where it is built</h2>
        </div>
        <p className="story-lead">
          Equal participation in the AI transformation matters for the whole world, and most of all for the Global South, much
          of it in the JAPAC region.
        </p>
        <p>
          That transformation cannot be sustained if data centres are built blind to their environmental impact, or to their
          social, economic and cultural impact on the communities around them. It needs a balance: nature, and the people who
          live where data centres are built, brought into the AI revolution as participants.
        </p>
        <ul className="pillars">
          <li>
            <strong>Environment</strong>
            <span>Protected land, water today and in 2050, a warming climate.</span>
          </li>
          <li>
            <strong>Communities</strong>
            <span>Concerns heard, with sources, and promises that answer them.</span>
          </li>
          <li>
            <strong>Participation</strong>
            <span>One analysis that developers, regulators and neighbours can all read.</span>
          </li>
        </ul>
      </Story>

      <Story id="siting" side="right" label="Siting" art={<SitingArt />}>
        <div className="lamp-host">
          <HeadingLamp />
          <p className="eyebrow">The solution · Siting</p>
          <h2>Where it could go, and what it would have to promise</h2>
        </div>
        <p className="story-lead">
          A siting run turns a brief in plain words into an ordered shortlist: each site with a verdict (advance, conditional or
          do not advance), cited evidence, and the commitments that answer the concerns of the people who live there.
        </p>
        <ol className="steps">
          <li>
            <strong>Brief.</strong> Capacity, place, go-live year, cooling and water source, in your words.
          </li>
          <li>
            <strong>Screening, in code.</strong> Every industrial parcel in your circle, against protected land, eco-sensitive
            zones, mangroves and repeated floods; the rest compared on water stress today and in 2050, and the grid. No weighted
            score.
          </li>
          <li>
            <strong>AI review.</strong> Water, policy and community AI specialists read cited sources for each shortlisted site; an
            AI auditor checks every claim before you see it.
          </li>
          <li>
            <strong>You decide.</strong> The AI's verdict meant only as guidance for informing your decision.
          </li>
        </ol>
        <dl className="tabs-list">
          <div>
            <dt>Pipeline</dt>
            <dd>Every stage and agent at work, live.</dd>
          </div>
          <div>
            <dt>Workspace</dt>
            <dd>The map, the funnel filtering sites, and a dossier for every site.</dd>
          </div>
          <div>
            <dt>Decide</dt>
            <dd>Compare, see why each site ranks where it does, record your decision.</dd>
          </div>
        </dl>
        <p>
          A site is chosen for its water in 2050 and for its neighbours as much as for its land and its grid: the balance achieved,
          made into a decision you can defend.
        </p>
        <div className="cta-row">
          <Link to="/sample" className="cta">
            Sample siting run
          </Link>
          <Link to="/brief" className="cta cta-primary">
            Site a new data centre <span aria-hidden="true">→</span>
          </Link>
        </div>
        <p className="stat">Sample: 200 MW · within 80 km of Navi Mumbai · online by 2029 · hybrid cooling · recycled water</p>
      </Story>

      <Story id="packs" side="left" label="Region data packs" art={<PackArt />}>
        <div className="lamp-host">
          <HeadingLamp />
          <p className="eyebrow">The groundwork · Region data packs</p>
          <h2>The heavy work, done once per region</h2>
        </div>
        <p className="story-lead">
          Before anyone sites in a region, a build job assembles its pack. Siting runs then read facts, not satellites, so they are
          quick and inexpensive.
        </p>
        <dl className="pack-list">
          <div>
            <dt>Map</dt>
            <dd>Every industrial parcel, protected area, eco-sensitive zone and substation, from one OpenStreetMap extract.</dd>
          </div>
          <div>
            <dt>Earth Engine</dt>
            <dd>
              Water stress today and in 2050, flood history, land cover and mangroves, and heat from datasets like WRI, ESA, WDPA, six CMIP6
              climate models, computed for every parcel in batch.
            </dd>
          </div>
          <div>
            <dt>Documents</dt>
            <dd>Policy, water and community sources found by AI agents, approved by a person, searchable with citations.</dd>
          </div>
          <div>
            <dt>Checkpoints</dt>
            <dd>A person approves the recipe before the build, and the pack after it.</dd>
          </div>
        </dl>
        <p>Screening a brief against a pack takes seconds; only the AI review takes minutes.</p>
        <div className="cta-row">
          <Link to="/build/packs" className="cta">
            Sample region data pack build
          </Link>
          <Link to="/build/new" className="cta cta-primary">
            Build a region data pack <span aria-hidden="true">→</span>
          </Link>
        </div>
        <p className="stat">Sample: Maharashtra, version 1 - 1,392 industrial parcels · five map layers · 52 approved documents</p>
        <div className="admin-note" role="note">
          <svg className="admin-note-icon" viewBox="0 0 24 24" aria-hidden="true">
            <rect x="5" y="10.5" width="14" height="10" rx="2.2" fill="currentColor" />
            <path d="M8 10.5 V7.8 a4 4 0 0 1 8 0 V10.5" fill="none" stroke="currentColor" strokeWidth="2.2" />
          </svg>
          <div>
            <p>
              <strong>
                Region Data Pack builds are protected behind logins to enforce limits on the number of runs due to limited Earth
                Engine computation credits.
              </strong>
            </p>
            <p>
              <em>
                Both open Region Data Packs (Admin), which asks for Google sign-in. For the hackathon any Google account may use it; production
                would use role-based access control.
              </em>
            </p>
          </div>
        </div>
      </Story>

      <footer className="site-foot">
        <div className="foot-grid">
          <div className="foot-brand">
            <p className="foot-name">Buildable</p>
            <p className="foot-sub">Siting under constraints</p>
            <p>Building AI's home, in harmony with ours.</p>
            <p className="foot-fine">A prototype for the Google AI Builder Cup 2026.</p>
            <p className="foot-fine">Screening, not certification. The illustrations are not data.</p>
          </div>
          <FootColumn title="Data sources" links={DATA_SOURCES} />
          <FootColumn title="Built on" links={BUILT_ON} />
          <nav className="foot-col" aria-label="Project">
            <h3>Project</h3>
            <ul>
              <li>
                <a href={REPO} target="_blank" rel="noreferrer">
                  Buildable on GitHub
                </a>
              </li>
              {TEAM.map((person) => (
                <li key={person.name} className="foot-person">
                  <span className="foot-person-name">{person.name}</span>
                  <span className="foot-person-links">
                    {person.links.map(([label, href]) => (
                      <a key={label} href={href} target="_blank" rel="noreferrer">
                        {label}
                      </a>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </nav>
        </div>
        <div className="foot-base">
          <span>
            Map data © OpenStreetMap contributors, ODbL. WDPA and Earth Engine data are used under non-commercial terms; every
            dataset belongs to its provider.
          </span>
          <span>© 2026 · A prototype</span>
        </div>
      </footer>
    </main>
  );
}

type FootLink = [label: string, href: string];

const CATALOG = "https://developers.google.com/earth-engine/datasets/catalog/";
const DATA_SOURCES: FootLink[] = [
  ["OpenStreetMap contributors (ODbL)", "https://www.openstreetmap.org/copyright"],
  ["Geofabrik OpenStreetMap extracts", "https://download.geofabrik.de/asia/india.html"],
  ["WRI Aqueduct 4.0: water stress today", `${CATALOG}WRI_Aqueduct_Water_Risk_V4_baseline_annual`],
  ["WRI Aqueduct 4.0: water stress in 2050", `${CATALOG}WRI_Aqueduct_Water_Risk_V4_future_annual`],
  ["Global Flood Database", `${CATALOG}GLOBAL_FLOOD_DB_MODIS_EVENTS_V1`],
  ["ESA WorldCover: land cover and mangroves", `${CATALOG}ESA_WorldCover_v200`],
  ["WDPA: protected areas and recorded forest", `${CATALOG}WCMC_WDPA_current_polygons`],
  ["NASA GDDP-CMIP6: climate models for heat", `${CATALOG}NASA_GDDP-CMIP6`],
];
const BUILT_ON: FootLink[] = [
  ["Google Earth Engine", "https://cloud.google.com/earth-engine"],
  ["Google Maps Platform", "https://developers.google.com/maps/documentation/javascript/overview"],
  ["Gemini on Vertex AI", "https://cloud.google.com/vertex-ai/generative-ai/docs/overview"],
  ["Agent Development Kit (ADK)", "https://google.github.io/adk-docs/"],
  ["Vertex AI Search", "https://cloud.google.com/generative-ai-app-builder/docs/introduction"],
  ["Cloud Run: the API", "https://cloud.google.com/run"],
  ["Cloud Run jobs: region builds", "https://cloud.google.com/run/docs/create-jobs"],
  ["Firestore", "https://cloud.google.com/firestore"],
  ["Cloud Storage", "https://cloud.google.com/storage"],
  ["Firebase Hosting", "https://firebase.google.com/docs/hosting"],
  ["Firebase Authentication", "https://firebase.google.com/docs/auth"],
];
const REPO = "https://github.com/akjha-17/buildable";
// The team: each name once, its profiles beneath it.
const TEAM: { name: string; links: FootLink[] }[] = [
  {
    name: "Aman Kumar Jha",
    links: [
      ["GitHub", "https://github.com/akjha-17"],
      ["LinkedIn", "https://www.linkedin.com/in/aman-kumar-jha-akj/"],
    ],
  },
  {
    name: "Kaustubh Banninthaya",
    links: [
      ["GitHub", "https://github.com/kaustubh-devsecops"],
      ["LinkedIn", "https://www.linkedin.com/in/kaustubh-banninthaya-a4077812a/"],
    ],
  },
];

function FootColumn({ title, links }: { title: string; links: FootLink[] }) {
  return (
    <nav className="foot-col" aria-label={title}>
      <h3>{title}</h3>
      <ul>
        {links.map(([label, href]) => (
          <li key={label}>
            <a href={href} target="_blank" rel="noreferrer">
              {label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
