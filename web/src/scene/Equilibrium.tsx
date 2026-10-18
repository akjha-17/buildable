// The Equilibrium scene (D48): a data-centre hall in a garden that greys while the hall runs hard and turns
// green again as the load eases. It stands for the balance the product looks for: between AI infrastructure
// and the nature around it, and between the companies that build and the communities they build for.
//
// Illustration, not data: no numbers anywhere, never wired to a run's results (framing rule 6, and no
// blended "health" colour for a real site). Hand-built SVG; animated values go straight to the DOM from one
// requestAnimationFrame loop (CSS variables and attributes), so React renders the geometry once.

import { useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { motion } from "motion/react";
import { useReducedMotion } from "../hooks";
import { at, box, clamp, groundMatrix, lerp, pts, ring, seeded, smoothstep, type Iso } from "./iso";
import "./scene.css";

type Cooling = "evaporative" | "hybrid" | "closed_loop";
type Source = "municipal" | "recycled";
type Period = "today" | "2050";

interface Controls {
  load: number; // 0..1
  cooling: Cooling;
  source: Source;
  period: Period;
}

const W = 26;
const D = 26;
const ISO: Iso = { k: 21, ox: 560, oy: 178 };
const VIEW = { w: 1120, h: 790 };
const VIEW_TOP = 40; // the drawing starts here: no sky inside it, the page is the sky
const HALL = { x: 10, y: 9.5, w: 6.5, d: 4.5, h: 2.8 };
const HALL_C = { x: HALL.x + HALL.w / 2, y: HALL.y + HALL.d / 2 };
const RINGS = [5.4, 7.4, 9.4, 11.6]; // ring k ends here (units from the hall's centre); ring 5 is everything beyond
const EDGES = [0.74, 0.62, 0.5, 0.38, 0.26]; // the vitality at which ring k turns
const TOWERS = [
  { x: 11.6, y: 7.7 },
  { x: 14.7, y: 7.7 },
];
const CHILLERS = [10.6, 12.0, 13.4];
const SWITCH = 0.62; // hybrid: above this temperature the towers take over (the 29.4 °C switch-over, as a shape)
const DAY_SECONDS = 40; // one day and night across the whole page
const LEVELS = 5; // the load slider's steps above zero: at the default choices each step greys one more ring
const STEP_SECONDS = 1.6; // the sweep's rhythm: one heartbeat, then one step
const VITALITY = [0.86, 0.68, 0.56, 0.44, 0.32, 0.14]; // the garden with 0 to 5 rings greyed (between the EDGES)

// ---- Geometry: computed once ---------------------------------------------------------------------------

interface Tree {
  x: number;
  y: number;
  ring: number;
  kind: "round" | "pine" | "bush";
  size: number;
  delay: number;
}

interface Flower {
  x: number;
  y: number;
  ring: number;
  colour: string;
}

const RIVER: [number, number][] = [
  [0.4, -0.2],
  [2.3, 3.4],
  [1.7, 7.4],
  [3.3, 11.4],
  [2.5, 15.4],
  [3.7, 19.4],
  [2.9, 23.0],
  [3.5, 26.3],
];
const RESERVOIR = { x: 6.4, y: 5.0, r: 2.1 };
const HOUSES = [
  { x: 5.4, y: 17.2 },
  { x: 7.3, y: 18.9 },
  { x: 5.0, y: 20.8 },
  { x: 8.6, y: 21.4 },
  { x: 6.6, y: 23.0 },
];
const TANK = { x: 9.9, y: 18.1 };
const CLARIFIERS = [
  { x: 14.4, y: 20.8, r: 1.25 },
  { x: 17.3, y: 21.8, r: 1.0 },
];

/** Where nothing else stands: the garden grows only on free ground. */
function blocked(x: number, y: number): boolean {
  const inRect = (x0: number, y0: number, x1: number, y1: number) => x >= x0 && x <= x1 && y >= y0 && y <= y1;
  if (inRect(HALL.x - 1.2, HALL.y - 3.6, HALL.x + HALL.w + 0.9, HALL.y + HALL.d + 1.0)) return true; // hall and towers
  if (inRect(17.6, 8.2, 22.6, 12.9)) return true; // substation
  if (inRect(17.6, -0.5, 26, 3.6)) return true; // power plant
  if (inRect(21.6, 3.2, 24.4, 7.6)) return true; // line towers
  if (inRect(4.2, 16.2, 10.8, 24.4)) return true; // village
  if (inRect(11.2, 15.0, 18.6, 23.4)) return true; // treatment plant and pipe
  if (inRect(12.4, 13.8, 14.2, 16.5)) return true; // pipe
  if (Math.hypot(x - RESERVOIR.x, y - RESERVOIR.y) < RESERVOIR.r + 0.9) return true;
  for (let i = 0; i < RIVER.length - 1; i++) {
    const [ax, ay] = RIVER[i];
    const [bx, by] = RIVER[i + 1];
    const t = clamp(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2));
    if (Math.hypot(x - (ax + t * (bx - ax)), y - (ay + t * (by - ay))) < 1.5) return true;
  }
  return x < 0.6 || y < 0.6 || x > W - 0.6 || y > D - 0.6;
}

function ringOf(x: number, y: number): number {
  const r = Math.hypot(x - HALL_C.x, y - HALL_C.y);
  const k = RINGS.findIndex((edge) => r < edge);
  return k === -1 ? 5 : k + 1;
}

function plantGarden(): { trees: Tree[]; flowers: Flower[] } {
  const random = seeded(48);
  const trees: Tree[] = [];
  let tries = 0;
  while (trees.length < 96 && tries < 6000) {
    tries++;
    const x = 0.6 + random() * (W - 1.2);
    const y = 0.6 + random() * (D - 1.2);
    if (blocked(x, y)) continue;
    if (trees.some((t) => Math.hypot(t.x - x, t.y - y) < 1.05)) continue;
    const r = ringOf(x, y);
    const roll = random();
    trees.push({ x, y, ring: r, kind: roll < 0.28 ? "pine" : roll < 0.42 ? "bush" : "round", size: 0.8 + random() * 0.45, delay: 650 + r * 110 + random() * 260 });
  }
  const flowers: Flower[] = [];
  const colours = ["#e98bb0", "#f2c94c", "#fff3d6", "#c99be6", "#f08a5d"];
  tries = 0;
  while (flowers.length < 120 && tries < 4000) {
    tries++;
    const x = 0.6 + random() * (W - 1.2);
    const y = 0.6 + random() * (D - 1.2);
    if (blocked(x, y) || trees.some((t) => Math.hypot(t.x - x, t.y - y) < 0.5)) continue;
    flowers.push({ x, y, ring: ringOf(x, y), colour: colours[Math.floor(random() * colours.length)] });
  }
  // Paint back to front.
  trees.sort((a, b) => a.x + a.y - (b.x + b.y));
  return { trees, flowers };
}

/** A smooth path through screen points (Catmull-Rom as cubic Béziers). */
function smooth(points: [number, number][]): string {
  if (points.length < 2) return "";
  let d = `M${points[0][0].toFixed(1)} ${points[0][1].toFixed(1)}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(0, i - 1)];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[Math.min(points.length - 1, i + 2)];
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C${c1[0].toFixed(1)} ${c1[1].toFixed(1)} ${c2[0].toFixed(1)} ${c2[1].toFixed(1)} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
  }
  return d;
}

// ---- The model behind the picture (shapes, not numbers) -----------------------------------------------------

interface State {
  vitality: number;
  evap: number;
  water: number;
  pipe: number;
  power: number;
  load: number;
  temp: number;
}

/** How much the cooling evaporates: the towers drink, the chillers don't. */
function evaporates(c: Controls): number {
  return c.cooling === "evaporative" ? 1 : c.cooling === "hybrid" ? 0.5 : 0;
}

/** Electricity drawn: dry cooling costs more of it. */
function powerOf(load: number, c: Controls): number {
  return load * (c.cooling === "closed_loop" ? 1.35 : c.cooling === "hybrid" ? 1.12 : 1);
}

/** How many rings of the garden grey at a load level: one for every step, less the steps the choices save. */
function strainOf(level: number, c: Controls): number {
  if (level === 0) return 0;
  let relief = c.cooling === "evaporative" ? 0 : 1; // hybrid and closed-loop evaporate less (closed-loop pays in power)
  if (c.source === "recycled") relief += Math.round(2 * evaporates(c)); // treated wastewater spares the river, if the towers drink
  if (c.period === "2050") relief -= 1; // the same draw bites harder in a stressed basin
  return clamp(level - relief, 0, LEVELS);
}

/** How full the river runs: the towers' draw on it, and the power plant cooling itself with the same water. */
function riverOf(load: number, c: Controls): number {
  const towers = load * evaporates(c) * (c.source === "municipal" ? 1 : 0.1);
  const plant = 0.25 * powerOf(load, c);
  return clamp(1 - 0.62 * (towers + plant) * (c.period === "2050" ? 1.3 : 1));
}

function evapTarget(c: Controls, temp: number): number {
  if (c.cooling === "evaporative") return 1;
  if (c.cooling === "closed_loop") return 0;
  return temp > SWITCH ? 1 : 0.18;
}

/** What the picture shows, in words: the loop reports it only when a step changes, never per frame. */
type Reading = { level: number; strain: number };
type Mood = "idle" | "balanced" | "some" | "strained";

const LOAD_WORDS = ["No load", "Light load", "Steady load", "Heavy load", "Very heavy load", "Full load"];
const GARDEN_WORDS = [
  "and the garden stays green.",
  "and the trees nearest the hall begin to dry.",
  "and the drying spreads into the garden.",
  "and half the garden has greyed.",
  "and the forest edge is greying too.",
  "and the whole landscape is under strain.",
];
const MOOD_WORDS: Record<Mood, string> = { idle: "Idle", balanced: "In balance", some: "Some strain", strained: "Under strain" };

function caption(r: Reading): string {
  if (r.level === 0) return "No load: the hall is idle, with no heat to shed and no water drawn.";
  return `${LOAD_WORDS[r.level]}, ${GARDEN_WORDS[r.strain]}`;
}

/** Why, for the choices made: it changes with the choices, not with the load. */
function because(c: Controls): string {
  const cooling = {
    evaporative:
      c.source === "municipal"
        ? "Evaporative towers drink from the river the village and the garden share."
        : "Treated wastewater feeds the towers, so the river is spared.",
    hybrid:
      c.source === "municipal"
        ? "Hybrid cooling evaporates only in the afternoon heat; chillers do the rest."
        : "Hybrid cooling on treated wastewater: the river is spared most of the day.",
    closed_loop: "Closed-loop cooling: no plumes, but the power plant burns and cools harder for the extra electricity.",
  }[c.cooling];
  return c.period === "2050" ? `${cooling} By 2050 the same basin has less to give.` : cooling;
}

function moodOf(r: Reading): Mood {
  return r.level === 0 ? "idle" : r.strain === 0 ? "balanced" : r.strain <= 2 ? "some" : "strained";
}

function describe(c: Controls, r: Reading): string {
  const cooling = { evaporative: "evaporative", hybrid: "hybrid", closed_loop: "closed-loop" }[c.cooling];
  return `Illustration, not data: a data-centre hall with ${cooling} cooling on ${c.source} water, ${c.period === "2050" ? "in 2050" : "today"}. ${caption(r)}`;
}

// ---- The scene ---------------------------------------------------------------------------------------

export function EquilibriumScene() {
  const reduced = useReducedMotion();
  const [controls, setControls] = useState<Controls>({ load: 0, cooling: "evaporative", source: "municipal", period: "today" });
  const [taken, setTaken] = useState(false); // someone has used a control: the sweep and the heartbeat stop for good
  const [reading, setReading] = useState<Reading>({ level: 0, strain: 0 });
  const [parts, setParts] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const live = useRef({ controls, taken });
  live.current = { controls, taken };
  const root = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const slider = useRef<HTMLInputElement>(null);
  const sun = useRef<HTMLDivElement>(null);
  const moon = useRef<HTMLDivElement>(null);
  const garden = useMemo(plantGarden, []);
  const auto = !taken && !reduced;
  const mood = moodOf(reading);

  const set = (patch: Partial<Controls>) => setControls((c) => ({ ...c, ...patch }));

  // The sweep is there to show that the controls can be used: the first touch on any of them stops it where it is.
  const takeOver = () => {
    if (live.current.taken) return;
    live.current = { ...live.current, taken: true };
    const level = Math.round(Number(slider.current?.value ?? 0));
    if (slider.current) slider.current.value = String(level);
    setTaken(true);
    set({ load: level / LEVELS });
  };

  useEffect(() => {
    const host = root.current;
    const drawing = svg.current;
    if (!host || !drawing) return;
    return runScene(host, drawing, live, setReading, reduced, { slider: slider.current, sky: { sun: sun.current, moon: moon.current } });
  }, [reduced]);

  const visible = (id: string) => parts || hover === id;

  return (
    <div className="scene" ref={root}>
      <div className="scene-stage">
        <svg
          ref={svg}
          className="scene-svg"
          viewBox={`0 ${VIEW_TOP} ${VIEW.w} ${VIEW.h - VIEW_TOP}`}
          role="img"
          aria-label={describe(controls, reading)}
          onMouseLeave={() => setHover(null)}
        >
          <Defs />
          <g className="enter-plate">
            <Plate />
            <Flowers flowers={garden.flowers} />
            <River />
            <Pipe />
            <Paths />
            <Drawables trees={garden.trees} onHover={setHover} />
          </g>
          <Concerns />
          <Birds />
          <Callouts visible={visible} />
        </svg>
      </div>

      <section className="eq-panel" aria-label="See what happens">
        <header className="eq-head">
          <div className="eq-heading">
            <h2 className="eq-title">See what happens</h2>
            <span className="eq-tag">Illustration, not data</span>
          </div>
          <span className="eq-status" data-mood={mood}>
            <span className="eq-dot" aria-hidden="true" />
            {MOOD_WORDS[mood]}
          </span>
        </header>
        <div className="eq-words" aria-live={auto ? "off" : "polite"}>
          <p className="eq-sub">{caption(reading)}</p>
          <p className="eq-why">{because(controls)}</p>
        </div>

        <div className="eq-load" data-auto={auto ? "" : undefined}>
          <div className="eq-label-row">
            <span className="eq-label">IT load</span>
            <span className="eq-note">
              {auto ? "Stepping on its own. Use any control to take over." : taken ? `Set by you: ${LOAD_WORDS[reading.level].toLowerCase()}` : "Drag it to change the load."}
            </span>
          </div>
          <div className="eq-range-row">
            <span className="eq-end">zero</span>
            <div className="eq-track">
              <input
                ref={slider}
                className="eq-range"
                type="range"
                min={0}
                max={LEVELS}
                step={auto ? "any" : 1}
                defaultValue={0}
                onPointerDown={takeOver}
                onKeyDown={(e) => {
                  if (e.key !== "Tab" && e.key !== "Shift") takeOver();
                }}
                onInput={(e) => {
                  takeOver();
                  set({ load: Math.round(Number((e.target as HTMLInputElement).value)) / LEVELS });
                }}
                aria-label="IT load"
                aria-valuetext={LOAD_WORDS[reading.level]}
              />
              <span className="eq-ticks" aria-hidden="true">
                {Array.from({ length: LEVELS + 1 }, (_, i) => (
                  <span key={i} className={i <= reading.level ? "on" : undefined} />
                ))}
              </span>
            </div>
            <span className="eq-end">full</span>
          </div>
        </div>

        <div className="eq-grid">
          <Pills
            name="Cooling"
            value={controls.cooling}
            options={[
              ["evaporative", "Evaporative"],
              ["hybrid", "Hybrid"],
              ["closed_loop", "Closed-loop"],
            ]}
            onChange={(cooling) => {
              takeOver();
              set({ cooling: cooling as Cooling });
            }}
          />
          <Pills
            name="Water"
            value={controls.source}
            options={[
              ["municipal", "Municipal"],
              ["recycled", "Recycled"],
            ]}
            onChange={(source) => {
              takeOver();
              set({ source: source as Source });
            }}
          />
          <Pills
            name="When"
            value={controls.period}
            options={[
              ["today", "Today"],
              ["2050", "2050"],
            ]}
            onChange={(period) => {
              takeOver();
              set({ period: period as Period });
            }}
          />
        </div>

        <footer className="eq-foot">
          <label className="eq-switch">
            <input
              type="checkbox"
              role="switch"
              checked={parts}
              onChange={(e) => {
                takeOver();
                setParts(e.target.checked);
              }}
            />
            <span className="eq-track-switch" aria-hidden="true">
              <span className="eq-knob" />
            </span>
            <span className="eq-label">Show the parts</span>
          </label>
          <span className="eq-foot-hint">or point at any part of the scene to name it</span>
        </footer>
      </section>

      <PageSky sun={sun} moon={moon} />
    </div>
  );
}

/** Pill toggles with a highlight that slides to the choice. */
function Pills({ name, value, options, onChange }: { name: string; value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return (
    <div className="eq-field">
      <span className="eq-label">{name}</span>
      <div className="eq-pills" role="radiogroup" aria-label={name}>
        {options.map(([id, label]) => (
          <button key={id} type="button" role="radio" aria-checked={value === id} onClick={() => onChange(id)}>
            {value === id && <motion.span layoutId={`eq-pill-${name}`} className="eq-pill" transition={{ type: "spring", stiffness: 520, damping: 40 }} />}
            <span className="eq-pill-text">{label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

// ---- The page's sky: the sun and moon cross the whole landing page, and the night brings the company out --------

/** The sun and the moon on one clockwise arc across the whole page, and the stars at night. Behind every word. */
function PageSky({ sun, moon }: { sun: RefObject<HTMLDivElement | null>; moon: RefObject<HTMLDivElement | null> }) {
  const stars = useMemo(() => {
    const random = seeded(11);
    return Array.from({ length: 54 }, () => ({ x: random() * 100, y: random() * 58, size: 1 + random() * 2.2, delay: random() * 5 }));
  }, []);
  return createPortal(
    <div className="page-sky" aria-hidden="true">
      <div className="sky-stars">
        {stars.map((s, i) => (
          <span key={i} style={{ left: `${s.x}%`, top: `${s.y}%`, width: s.size, height: s.size, animationDelay: `${-s.delay}s` }} />
        ))}
      </div>
      <Fauna />
      <div className="sky-moon" ref={moon}>
        <span className="moon-disc" />
      </div>
      <div className="sky-sun" ref={sun}>
        <span className="sun-disc" />
      </div>
    </div>,
    document.body,
  );
}

// Birds cross the page and butterflies wander it by day; they rest at night.
const FLOCKS = [
  { top: 7, birds: 5, duration: 34, delay: -6 },
  { top: 13, birds: 4, duration: 42, delay: -24 },
  { top: 10, birds: 3, duration: 29, delay: -15 },
];
const BUTTERFLIES = [
  { path: 0, colour: "#f2994a", duration: 26, delay: -3 },
  { path: 1, colour: "#f2c94c", duration: 31, delay: -11 },
  { path: 2, colour: "#56b4e9", duration: 23, delay: -7 },
  { path: 0, colour: "#e98bb0", duration: 35, delay: -19 },
  { path: 1, colour: "#9b8cf2", duration: 28, delay: -22 },
  { path: 2, colour: "#f2994a", duration: 33, delay: -2 },
];

function Fauna() {
  return (
    <div className="sky-fauna">
      {FLOCKS.map((flock, f) => (
        <div key={f} className="flock" style={{ top: `${flock.top}vh`, animationDuration: `${flock.duration}s`, animationDelay: `${flock.delay}s` }}>
          {Array.from({ length: flock.birds }, (_, i) => (
            <svg key={i} className="bird" viewBox="-9 -6 18 8" style={{ left: `${i * 22}px`, top: `${Math.abs(i - Math.floor(flock.birds / 2)) * 11}px`, animationDelay: `${-i * 0.17}s` }}>
              <path d="M-8 0 Q-4 -5 0 0 Q4 -5 8 0" fill="none" stroke="#3b3f3c" strokeWidth="1.7" strokeLinecap="round" />
            </svg>
          ))}
        </div>
      ))}
      {BUTTERFLIES.map((b, i) => (
        <div key={i} className={`butterfly flutter-${b.path}`} style={{ animationDuration: `${b.duration}s`, animationDelay: `${b.delay}s` }}>
          <svg viewBox="-10 -9 20 18">
            <g className="wing-l">
              <path d="M0 0 C-4 -9 -10 -9 -9 -3 C-8 1 -4 1 0 0 Z" fill={b.colour} />
              <path d="M0 0 C-3 3 -8 7 -6 8 C-3 9 -1 4 0 0 Z" fill={b.colour} opacity="0.85" />
            </g>
            <g className="wing-r">
              <path d="M0 0 C4 -9 10 -9 9 -3 C8 1 4 1 0 0 Z" fill={b.colour} />
              <path d="M0 0 C3 3 8 7 6 8 C3 9 1 4 0 0 Z" fill={b.colour} opacity="0.85" />
            </g>
            <ellipse cx={0} cy={0.5} rx={0.9} ry={4} fill="#2b2f3a" />
          </svg>
        </div>
      ))}
    </div>
  );
}

// ---- The loop: everything that moves ------------------------------------------------------------------

interface SceneOptions {
  steadyGarden?: boolean; // the Pipeline's hall: the garden stays green, whatever the hall does
  slider?: HTMLInputElement | null; // the landing page's load slider, stepped by the sweep until someone takes over
  sky?: { sun: HTMLElement | null; moon: HTMLElement | null } | null; // the landing page's sun and moon, across the whole page
}

function runScene(
  host: HTMLDivElement,
  drawing: SVGSVGElement,
  live: { current: { controls: Controls; taken: boolean } },
  report: (r: Reading) => void,
  reduced: boolean,
  options: SceneOptions = {},
): () => void {
  const { steadyGarden = false, slider = null, sky = null } = options;
  const q = <T extends Element>(selector: string) => [...drawing.querySelectorAll<T>(selector)];
  const leds = q<SVGGElement>("[data-led]");
  const towerFans = q<SVGGElement>("[data-fan='tower']");
  const chillerFans = q<SVGGElement>("[data-fan='chiller']");
  const bridges = q<SVGGElement>("[data-bridge]");
  const plumes = q<SVGCircleElement>("[data-plume]");
  const smoke = q<SVGCircleElement>("[data-smoke]");
  const steam = q<SVGCircleElement>("[data-steam]");
  const birds = q<SVGGElement>("[data-bird]");
  const thermo = drawing.querySelector<SVGRectElement>("[data-thermo]");
  const style = host.style;
  const last: Record<string, number> = {};
  const put = (name: string, value: number) => {
    if (last[name] !== undefined && Math.abs(last[name] - value) < 0.004) return;
    last[name] = value;
    style.setProperty(name, value.toFixed(3));
  };

  // The whole page follows the sky: the root carries the night, and the page's colours are mixed from it.
  const page = sky ? document.documentElement : null;
  if (page) page.dataset.sky = "";
  let view = { w: window.innerWidth, h: window.innerHeight };
  const onResize = () => {
    view = { w: window.innerWidth, h: window.innerHeight };
  };
  window.addEventListener("resize", onResize);

  const s: State = { vitality: VITALITY[0], evap: 1, water: 1, pipe: 0, power: 0, load: 0, temp: 0.5 };
  let day = reduced ? 0.56 : 0.27; // the sweep starts at sunrise; a still page holds the early afternoon, the sun above the farm
  let said: Reading = { level: -1, strain: -1 };
  let nightShown = -1;
  let dark = false;
  let angleT = 0;
  let angleC = 0;
  let angleB = 0;
  let time = 0;
  let raf = 0;
  let running = false;
  let previous = 0;
  const startAt = performance.now() + (reduced ? 0 : 1250); // after the entrance

  const frame = (now: number, still = false) => {
    const dt = still ? 1 : Math.min(0.05, (now - previous) / 1000 || 0);
    previous = now;
    const { controls: c, taken } = live.current;
    const ramp = still ? 1 : clamp((now - startAt) / 900);
    if (!still && now > startAt) {
      time += dt;
      day = (day + dt / DAY_SECONDS) % 1;
    }
    s.temp = clamp(0.5 + 0.42 * Math.sin(2 * Math.PI * (day - 0.33)) + (c.period === "2050" ? 0.12 : 0));

    // The load: until someone uses a control, one heartbeat on the slider's thumb, then one step, then a heartbeat.
    let value = c.load * LEVELS;
    let beat = 0;
    if (!taken && !still) {
      const t = time / STEP_SECONDS;
      const n = Math.floor(t);
      const f = t - n;
      const seq = (k: number) => {
        const m = k % (2 * LEVELS);
        return m <= LEVELS ? m : 2 * LEVELS - m;
      };
      value = lerp(seq(n), seq(n + 1), smoothstep(0.45, 0.8, f));
      beat = ramp * Math.exp(-(((f - 0.16) / 0.075) ** 2));
      if (slider) slider.value = value.toFixed(3);
    }
    if (slider) {
      slider.style.setProperty("--fill", `${((value / LEVELS) * 100).toFixed(1)}%`);
      slider.style.setProperty("--beat", beat.toFixed(3));
    }
    const level = Math.round(value);
    const strain = steadyGarden ? 0 : strainOf(level, c);
    if (level !== said.level || strain !== said.strain) {
      said = { level, strain };
      report(said);
    }

    // The picture follows the step: every step moves the garden and the river by the same amount.
    s.load = lerp(s.load, value / LEVELS, still ? 1 : 1 - Math.exp(-dt * 6));
    s.evap = lerp(s.evap, evapTarget(c, still ? 0.5 : s.temp), still ? 1 : 1 - Math.exp(-dt * 1.6));
    s.power = powerOf(s.load, c);
    const follow = still ? 1 : 1 - Math.exp(-dt * 3.2);
    s.vitality = steadyGarden ? 0.95 : lerp(s.vitality, VITALITY[strain], follow);
    s.water = steadyGarden ? 0.95 : lerp(s.water, riverOf(level / LEVELS, c), follow);
    s.pipe = lerp(s.pipe, c.source === "recycled" ? 0.3 + 0.7 * clamp(s.load * evaporates(c) * 1.6) : 0, still ? 1 : 1 - Math.exp(-dt * 3));

    EDGES.forEach((edge, i) => put(`--h${i + 1}`, smoothstep(edge - 0.05, edge + 0.05, s.vitality)));
    put("--water", s.water);
    put("--res", 0.42 + 0.58 * s.water);
    put("--tank", 0.18 + 0.82 * s.water);
    put("--pipe", s.pipe);
    put("--heat", clamp(s.load * 1.25 - 0.35));
    put("--glow", clamp((s.power - 0.45) * 1.4));
    put("--lights", ramp);
    put("--hybrid", c.cooling === "hybrid" ? 1 : 0);
    put("--birds", level > 0 && strain === 0 ? 1 : 0);

    // The sky: the sun by day and the moon by night, on one clockwise arc (rising left, setting right).
    const sunUp = day > 0.22 && day < 0.78;
    const sunA = Math.PI * clamp((day - 0.22) / 0.56);
    const moonA = Math.PI * clamp((((day + 0.5) % 1) - 0.22) / 0.56);
    const night = clamp(Math.cos(2 * Math.PI * day) * 1.9 + 0.05);
    put("--night", night);

    // Light and shadow on the diorama follow whichever is up; at the horizon both go flat, so nothing jumps.
    const lightA = sunUp ? sunA : moonA;
    const lift = Math.sin(lightA);
    const fade = smoothstep(0, 0.22, lift) * (sunUp ? 1 : 0.4);
    const dirX = -Math.cos(lightA); // -1: from the left (morning), +1: from the right (evening)
    put("--sunL", 0.5 - 0.5 * dirX * fade);
    put("--shx", -dirX * (0.3 + 1.1 * (1 - lift)));
    put("--sho", fade);
    put("--golden", sunUp ? 1 - smoothstep(0.08, 0.5, lift) : 0);

    if (sky && page) {
      const place = (el: HTMLElement | null, a: number, up: boolean) => {
        if (!el) return;
        const x = view.w / 2 - (view.w / 2 + 40) * Math.cos(a);
        const y = view.h + 90 - (view.h + 90 - 150) * Math.sin(a);
        el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
        el.style.opacity = up ? "1" : "0";
      };
      place(sky.sun, sunA, sunUp);
      place(sky.moon, moonA, !sunUp);
      sky.sun?.style.setProperty("--warm", (1 - smoothstep(0.1, 0.55, Math.sin(sunA))).toFixed(3));
      // The page restyles in small steps, not every frame.
      const stepped = Math.round(night * 40) / 40;
      if (stepped !== nightShown) {
        nightShown = stepped;
        page.style.setProperty("--night", String(stepped));
      }
      if (!dark && night > 0.6) {
        dark = true;
        page.dataset.dark = "";
      } else if (dark && night < 0.4) {
        dark = false;
        delete page.dataset.dark;
      }
    }

    // Fans: the towers spin while they evaporate; the chillers take over when they don't.
    const towerSpeed = ramp * (60 + 900 * s.load * s.evap);
    const chillerSpeed = ramp * (40 + 700 * s.load * (1 - s.evap * 0.85));
    angleT = (angleT + towerSpeed * dt) % 360;
    angleC = (angleC + chillerSpeed * dt) % 360;
    angleB = (angleB + 9 * dt) % 360;
    towerFans.forEach((g, i) => g.setAttribute("transform", `rotate(${(angleT + i * 37).toFixed(1)})`));
    chillerFans.forEach((g, i) => g.setAttribute("transform", `rotate(${(angleC + i * 53).toFixed(1)})`));
    bridges.forEach((g, i) => g.setAttribute("transform", `rotate(${(angleB * (i ? -1.3 : 1)).toFixed(1)})`));

    // Rack lights: three groups that blink faster as the load climbs.
    leds.forEach((g, i) => {
      const v = 0.3 + 0.7 * (0.5 + 0.5 * Math.sin(time * (2.5 + 11 * s.load) + i * 2.1));
      g.setAttribute("opacity", (ramp * (still ? 0.85 : v) * (0.25 + 0.75 * Math.min(1, s.load * 4))).toFixed(2));
    });

    // Plumes rise and fade; smoke and steam from the power plant follow the electricity used.
    puff(plumes, time, 0.45 + 0.5 * s.load, s.load * s.evap * ramp, { rise: 92, grow: 22, drift: 26 }, still);
    puff(smoke, time, 0.32 + 0.4 * s.power, clamp(s.power * 0.85) * ramp, { rise: 110, grow: 16, drift: 34 }, still);
    puff(steam, time, 0.35 + 0.4 * s.power, clamp(s.power * 0.75) * ramp, { rise: 70, grow: 24, drift: 20 }, still);

    // Birds cross only when it balances.
    birds.forEach((g, i) => {
      const t = (time * 0.035 + i * 0.17) % 1;
      const x = -60 + t * (VIEW.w + 120);
      const y = 120 + i * 18 + Math.sin(t * Math.PI * 2 + i) * 14;
      const flap = Math.sin(time * 9 + i * 1.7) * 0.35 + 0.65;
      g.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(1 ${flap.toFixed(2)})`);
    });
    thermo?.setAttribute("transform", `scale(1 ${Math.max(0.05, s.temp).toFixed(3)})`);
  };

  const loop = (now: number) => {
    frame(now);
    raf = requestAnimationFrame(loop);
  };
  const play = () => {
    if (running || reduced) return;
    running = true;
    previous = performance.now();
    raf = requestAnimationFrame(loop);
  };
  const pause = () => {
    running = false;
    cancelAnimationFrame(raf);
  };
  const leave = () => {
    window.removeEventListener("resize", onResize);
    if (!page) return;
    delete page.dataset.sky;
    delete page.dataset.dark;
    page.style.removeProperty("--night");
  };

  if (reduced) {
    // One still frame at the current controls; the controls still change it.
    const draw = () => frame(performance.now(), true);
    draw();
    const timer = window.setInterval(draw, 250);
    return () => {
      window.clearInterval(timer);
      leave();
    };
  }

  // The landing page's sky keeps turning while the page is open; the Pipeline's hall rests when it is out of view.
  const seen = sky ? null : new IntersectionObserver(([entry]) => (entry.isIntersecting && !document.hidden ? play() : pause()), { threshold: 0.05 });
  seen?.observe(host);
  if (sky && !document.hidden) play();
  const onVisibility = () => (document.hidden ? pause() : play());
  document.addEventListener("visibilitychange", onVisibility);
  return () => {
    pause();
    seen?.disconnect();
    document.removeEventListener("visibilitychange", onVisibility);
    leave();
  };
}

function puff(
  circles: SVGCircleElement[],
  time: number,
  speed: number,
  intensity: number,
  shape: { rise: number; grow: number; drift: number },
  still: boolean,
) {
  const groups = new Map<string, SVGCircleElement[]>();
  for (const c of circles) {
    const key = c.dataset.src ?? "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(c);
  }
  for (const list of groups.values()) {
    list.forEach((c, i) => {
      const x0 = Number(c.dataset.x);
      const y0 = Number(c.dataset.y);
      const phase = still ? (i + 0.5) / list.length : (time * speed * 0.42 + i / list.length) % 1;
      const ease = 1 - (1 - phase) * (1 - phase);
      c.setAttribute("cx", (x0 + ease * shape.drift + Math.sin(phase * 6 + i) * 3).toFixed(1));
      c.setAttribute("cy", (y0 - ease * shape.rise).toFixed(1));
      c.setAttribute("r", (5 + phase * shape.grow).toFixed(1));
      c.setAttribute("opacity", (intensity * Math.sin(phase * Math.PI) * 0.8).toFixed(3));
    });
  }
}

// ---- Drawing ----------------------------------------------------------------------------------------

const mix = (healthy: string, dry: string, v: string) => `color-mix(in oklab, ${healthy} calc(${v} * 100%), ${dry})`;

// Faces turn with the light: `lit` is a face's colour in the sun, `shaded` in the shade. Left faces catch the
// morning sun, right faces the evening's; at noon and at night both sit in between.
const sunLeft = (lit: string, shaded: string) => `color-mix(in oklab, ${lit} calc(var(--sunL, 1) * 100%), ${shaded})`;
const sunRight = (lit: string, shaded: string) => `color-mix(in oklab, ${shaded} calc(var(--sunL, 1) * 100%), ${lit})`;

/** A shadow on the ground that swings and stretches away from the light, pivoting at the foot of what casts it. */
function Shade({ foot, cx, cy, rx, ry, opacity }: { foot: [number, number]; cx: number; cy: number; rx: number; ry: number; opacity: number }) {
  return (
    <ellipse
      className="shade"
      cx={cx}
      cy={cy}
      rx={rx}
      ry={ry}
      fill="#2a2c20"
      style={{ transformOrigin: `${foot[0].toFixed(1)}px ${foot[1].toFixed(1)}px`, opacity: `calc(var(--sho, 1) * ${opacity})` }}
    />
  );
}

function Defs() {
  return (
    <defs>
      <linearGradient id="eq-cyl" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" style={{ stopColor: sunLeft("#efece5", "#bdb8ac") }} />
        <stop offset="0.45" stopColor="#dedad0" />
        <stop offset="1" style={{ stopColor: sunRight("#efece5", "#bdb8ac") }} />
      </linearGradient>
      <linearGradient id="eq-steel" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" style={{ stopColor: sunLeft("#b9b4aa", "#87827a") }} />
        <stop offset="0.5" stopColor="#a39e93" />
        <stop offset="1" style={{ stopColor: sunRight("#b9b4aa", "#87827a") }} />
      </linearGradient>
      <linearGradient id="eq-tank" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" style={{ stopColor: sunLeft("#d7e3e6", "#a9bcc1") }} />
        <stop offset="1" style={{ stopColor: sunRight("#d7e3e6", "#a9bcc1") }} />
      </linearGradient>
      <linearGradient id="eq-glass" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#25313b" />
        <stop offset="1" stopColor="#141b21" />
      </linearGradient>
      <radialGradient id="eq-glow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stopColor="#ffe9a8" stopOpacity="0.9" />
        <stop offset="1" stopColor="#ffe9a8" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="eq-puff" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stopColor="#ffffff" stopOpacity="1" />
        <stop offset="0.6" stopColor="#ffffff" stopOpacity="0.85" />
        <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="eq-smoke" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" stopColor="#8b877f" stopOpacity="1" />
        <stop offset="0.6" stopColor="#97938b" stopOpacity="0.8" />
        <stop offset="1" stopColor="#a19d95" stopOpacity="0" />
      </radialGradient>
      <filter id="eq-soft" x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="3.2" />
      </filter>
      <clipPath id="eq-plate">
        <polygon points={pts(ISO, [[0, 0, 0], [W, 0, 0], [W, D, 0], [0, D, 0]])} />
      </clipPath>
    </defs>
  );
}

function Plate() {
  const top = pts(ISO, [[0, 0, 0], [W, 0, 0], [W, D, 0], [0, D, 0]]);
  const sideL = (z0: number, z1: number) => pts(ISO, [[0, D, z0], [W, D, z0], [W, D, z1], [0, D, z1]]);
  const sideR = (z0: number, z1: number) => pts(ISO, [[W, 0, z0], [W, D, z0], [W, D, z1], [W, 0, z1]]);
  const [hx, hy] = at(ISO, HALL_C.x, HALL_C.y, 0);
  const random = seeded(7);
  const pebbles = Array.from({ length: 26 }, () => {
    const onLeft = random() < 0.5;
    const t = random();
    const z = -0.6 - random() * 0.7;
    const [x, y] = onLeft ? at(ISO, t * W, D, z) : at(ISO, W, t * D, z);
    return { x, y, r: 1.2 + random() * 2.2 };
  });
  return (
    <g aria-hidden="true">
      <polygon points={pts(ISO, [[0, D, 0], [W, D, 0], [W, 0, 0], [W + 0.6, 0, -2.2], [W + 0.6, D + 0.6, -2.2], [0, D + 0.6, -2.2]])} fill="#1a1d1b" opacity="0.08" filter="url(#eq-soft)" />
      <polygon points={sideL(0, -0.55)} style={{ fill: sunLeft("#9b8264", "#86704f") }} />
      <polygon points={sideL(-0.55, -1.5)} style={{ fill: sunLeft("#7d705f", "#6a5f50") }} />
      <polygon points={sideR(0, -0.55)} style={{ fill: sunRight("#9b8264", "#86704f") }} />
      <polygon points={sideR(-0.55, -1.5)} style={{ fill: sunRight("#7d705f", "#6a5f50") }} />
      {pebbles.map((p, i) => (
        <ellipse key={i} cx={p.x} cy={p.y} rx={p.r * 1.4} ry={p.r} fill="#5d5346" opacity="0.45" />
      ))}
      <polyline points={pts(ISO, [[0, D, -0.55], [W, D, -0.55], [W, 0, -0.55]])} fill="none" stroke="#5f5141" strokeWidth="1" opacity="0.5" />
      <polygon points={top} style={{ fill: mix("#a9d08f", "#d8d0b6", "var(--h5)") }} />
      <g clipPath="url(#eq-plate)">
        {[...RINGS].reverse().map((r, i) => {
          const { rx, ry } = ring(ISO, r);
          const k = RINGS.length - i;
          return <ellipse key={r} cx={hx} cy={hy} rx={rx} ry={ry} style={{ fill: mix(k % 2 ? "#a2cc89" : "#a8d090", k % 2 ? "#d6ccb0" : "#dbd3ba", `var(--h${k})`) }} />;
        })}
      </g>
      <polyline points={pts(ISO, [[0, D, 0], [0, 0, 0], [W, 0, 0]])} fill="none" stroke="#ffffff" strokeWidth="1.2" opacity="0.55" />
      <polyline points={pts(ISO, [[0, D, 0], [W, D, 0], [W, 0, 0]])} fill="none" stroke="#6e6a4f" strokeWidth="1" opacity="0.35" />
    </g>
  );
}

function Flowers({ flowers }: { flowers: Flower[] }) {
  return (
    <g aria-hidden="true">
      {flowers.map((f, i) => {
        const [x, y] = at(ISO, f.x, f.y, 0);
        return <circle key={i} cx={x} cy={y} r={1.7} fill={f.colour} style={{ opacity: `calc(var(--h${f.ring}) * 0.9)` }} />;
      })}
    </g>
  );
}

function River() {
  const screen = RIVER.map(([x, y]) => at(ISO, x, y, 0));
  const path = smooth(screen);
  const [rx, ry] = at(ISO, RESERVOIR.x, RESERVOIR.y, 0);
  const res = ring(ISO, RESERVOIR.r);
  const channel = smooth([at(ISO, 2.1, 4.4, 0), at(ISO, 3.6, 4.8, 0), at(ISO, RESERVOIR.x - 1.4, RESERVOIR.y, 0)]);
  const water = "color-mix(in oklab, #4c9ac6 calc(var(--water) * 100%), #a6c4cc)";
  return (
    <g aria-hidden="true">
      <path d={path} fill="none" stroke="#e3d5ae" strokeWidth="30" strokeLinecap="round" strokeLinejoin="round" />
      <path d={channel} fill="none" stroke="#e3d5ae" strokeWidth="16" strokeLinecap="round" />
      <ellipse cx={rx} cy={ry} rx={res.rx + 7} ry={res.ry + 5} fill="#e3d5ae" />
      <ellipse cx={rx} cy={ry} rx={res.rx + 2} ry={res.ry + 1.5} fill="#cdb98a" opacity="0.5" />
      <ellipse className="res-water" cx={rx} cy={ry} rx={res.rx} ry={res.ry} style={{ fill: water }} />
      <path d={channel} fill="none" style={{ stroke: water, strokeWidth: "calc(2px + var(--water) * 7px)" }} strokeLinecap="round" />
      <path d={path} fill="none" style={{ stroke: water, strokeWidth: "calc(5px + var(--water) * 16px)" }} strokeLinecap="round" strokeLinejoin="round" />
      <path className="ripples" d={path} fill="none" stroke="#ffffff" strokeWidth="1.4" strokeDasharray="3 16" strokeLinecap="round" opacity="0.7" />
      <ellipse className="res-ripple" cx={rx - 8} cy={ry - 2} rx={res.rx * 0.45} ry={res.ry * 0.4} fill="none" stroke="#ffffff" strokeWidth="1" opacity="0.5" />
    </g>
  );
}

function Pipe() {
  const route = smooth([at(ISO, 13.7, 19.6, 0.12), at(ISO, 13.7, 16.4, 0.12), at(ISO, 13.3, 14.05, 0.12)]);
  return (
    <g aria-hidden="true">
      <path d={route} fill="none" stroke="#9fb3b9" strokeWidth="6" strokeLinecap="round" />
      <path d={route} fill="none" stroke="#c9d6d9" strokeWidth="2" strokeLinecap="round" />
      <path className="pipe-flow" d={route} fill="none" stroke="#25b4de" strokeWidth="4" strokeDasharray="7 9" strokeLinecap="round" style={{ opacity: "var(--pipe)" }} />
    </g>
  );
}

function Paths() {
  // A footpath from the village to the hall: where the neighbours walk past.
  const walk = smooth([at(ISO, 9.2, 19.6, 0), at(ISO, 10.4, 17.2, 0), at(ISO, 11.4, 15.4, 0), at(ISO, 12.0, 14.2, 0)]);
  return (
    <g aria-hidden="true">
      <path d={walk} fill="none" stroke="#e8dcbd" strokeWidth="7" strokeLinecap="round" opacity="0.9" />
      <path d={walk} fill="none" stroke="#d8c9a1" strokeWidth="1" strokeDasharray="2 6" />
    </g>
  );
}

interface Drawable {
  depth: number;
  node: ReactNode;
}

function Drawables({ trees, onHover }: { trees: Tree[]; onHover: (id: string | null) => void }) {
  const items: Drawable[] = [];
  trees.forEach((tree, i) => items.push({ depth: tree.x + tree.y, node: <TreeShape key={`t${i}`} tree={tree} /> }));
  HOUSES.forEach((house, i) => items.push({ depth: house.x + house.y + 1.2, node: <House key={`h${i}`} x={house.x} y={house.y} i={i} onHover={onHover} /> }));
  items.push({ depth: TANK.x + TANK.y + 0.6, node: <WaterTank key="tank" onHover={onHover} /> });
  TOWERS.forEach((t, i) => items.push({ depth: t.x + t.y, node: <CoolingTower key={`ct${i}`} x={t.x} y={t.y} i={i} onHover={onHover} /> }));
  items.push({ depth: HALL_C.x + HALL_C.y, node: <Hall key="hall" onHover={onHover} /> });
  items.push({ depth: 20 + 10.5, node: <Substation key="sub" onHover={onHover} /> });
  items.push({ depth: 22.6 + 6.6, node: <LineTower key="lt1" x={22.6} y={6.6} /> });
  items.push({ depth: 23.6 + 3.9, node: <LineTower key="lt2" x={23.6} y={3.9} /> });
  items.push({ depth: 19.3 + 1.7, node: <HyperbolicTower key="hyp" onHover={onHover} /> });
  items.push({ depth: 22.9 + 1.6, node: <PowerPlant key="plant" onHover={onHover} /> });
  items.push({ depth: 12.5 + 22.2, node: <TreatmentHouse key="tw" onHover={onHover} /> });
  CLARIFIERS.forEach((c, i) => items.push({ depth: c.x + c.y, node: <Clarifier key={`cl${i}`} {...c} i={i} onHover={onHover} /> }));
  items.sort((a, b) => a.depth - b.depth);
  return (
    <g>
      <Wires />
      {items.map((item) => item.node)}
    </g>
  );
}

function TreeShape({ tree }: { tree: Tree }) {
  const [x, y] = at(ISO, tree.x, tree.y, 0);
  const s = tree.size;
  const style = { ["--d" as string]: String(Math.round(tree.delay)) };
  const h = `var(--h${tree.ring})`;
  if (tree.kind === "pine") {
    return (
      <g className="grow" style={style} aria-hidden="true">
        <Shade foot={[x, y]} cx={x + 3} cy={y + 1} rx={9 * s} ry={4 * s} opacity={0.16} />
        <rect x={x - 1.4} y={y - 7 * s} width={2.8} height={7 * s} fill="#6f5139" />
        <polygon points={`${x},${y - 34 * s} ${x - 9 * s},${y - 13 * s} ${x + 9 * s},${y - 13 * s}`} style={{ fill: mix("#2f7449", "#958f7c", h) }} />
        <polygon points={`${x},${y - 42 * s} ${x - 7 * s},${y - 24 * s} ${x + 7 * s},${y - 24 * s}`} style={{ fill: mix("#3b8653", "#a39d89", h) }} />
        <polygon points={`${x},${y - 42 * s} ${x},${y - 13 * s} ${x + 9 * s},${y - 13 * s}`} fill="#000" opacity="0.1" />
      </g>
    );
  }
  if (tree.kind === "bush") {
    return (
      <g className="grow" style={style} aria-hidden="true">
        <Shade foot={[x, y]} cx={x + 2} cy={y + 1} rx={9 * s} ry={3.5 * s} opacity={0.15} />
        <ellipse cx={x} cy={y - 5 * s} rx={9 * s} ry={6.5 * s} style={{ fill: mix("#4a9257", "#a29c88", h) }} />
        <ellipse cx={x - 2.5 * s} cy={y - 7.5 * s} rx={4.5 * s} ry={3.2 * s} style={{ fill: mix("#77ba78", "#bcb6a2", h) }} />
        <circle cx={x + 4 * s} cy={y - 7 * s} r={1.6} fill="#e98bb0" style={{ opacity: h }} />
      </g>
    );
  }
  return (
    <g className="grow" style={style} aria-hidden="true">
      <Shade foot={[x, y]} cx={x + 4} cy={y + 1.5} rx={12 * s} ry={4.5 * s} opacity={0.16} />
      <rect x={x - 1.6} y={y - 12 * s} width={3.2} height={12 * s} fill="#76563c" />
      <circle cx={x} cy={y - 21 * s} r={12 * s} style={{ fill: mix("#3f8a54", "#9d9885", h) }} />
      <circle cx={x + 5 * s} cy={y - 16 * s} r={8 * s} style={{ fill: mix("#367b4a", "#928d7b", h) }} />
      <circle cx={x - 4 * s} cy={y - 25 * s} r={6 * s} style={{ fill: mix("#6db471", "#bbb5a1", h) }} />
    </g>
  );
}

function Face({ points, fill, stroke }: { points: string; fill: string; stroke?: string }) {
  return <polygon points={points} style={{ fill }} stroke={stroke ?? "none"} strokeWidth={stroke ? 0.6 : 0} strokeLinejoin="round" />;
}

function Hall({ onHover }: { onHover: (id: string | null) => void }) {
  const { x, y, w, d, h } = HALL;
  const b = box(ISO, x, y, 0, w, d, h);
  const inset = 0.16;
  const roofInner = pts(ISO, [[x + inset, y + inset, h], [x + w - inset, y + inset, h], [x + w - inset, y + d - inset, h], [x + inset, y + d - inset, h]]);
  // The glass band on the long face, with racks behind it.
  const band = pts(ISO, [[x + 0.35, y + d, 0.85], [x + w - 0.35, y + d, 0.85], [x + w - 0.35, y + d, 2.2], [x + 0.35, y + d, 2.2]]);
  const columns = 13;
  const racks = Array.from({ length: columns }, (_, i) => x + 0.6 + (i * (w - 1.2)) / (columns - 1));
  const ledColours = ["#45d8b4", "#f5c451", "#7fb3ff"];
  const seams = Array.from({ length: 7 }, (_, i) => x + ((i + 1) * w) / 8);
  const seamsR = Array.from({ length: 4 }, (_, i) => y + ((i + 1) * d) / 5);
  const [sx0, sy0] = at(ISO, x + w + 0.02, y + 1.1, 0);
  const shutter = pts(ISO, [[x + w + 0.02, y + 1.0, 0], [x + w + 0.02, y + 2.4, 0], [x + w + 0.02, y + 2.4, 1.35], [x + w + 0.02, y + 1.0, 1.35]]);
  const hallFoot = at(ISO, x + w * 0.6, y + d * 0.6, 0);
  return (
    <g className="grow part" style={{ ["--d" as string]: "320" }} onMouseEnter={() => onHover("hall")} onFocus={() => onHover("hall")}>
      <polygon
        className="shade"
        points={pts(ISO, [[x, y + d, 0], [x + w, y + d, 0], [x + w + 1.4, y + d + 0.5, 0], [x + w + 1.4, y + 0.5, 0], [x + w, y, 0]])}
        fill="#2a2c20"
        style={{ transformOrigin: `${hallFoot[0].toFixed(1)}px ${hallFoot[1].toFixed(1)}px`, opacity: "calc(var(--sho, 1) * 0.14)" }}
      />
      <Face points={b.left} fill={sunLeft("#ddd9ce", "#c6c1b4")} />
      <Face points={b.right} fill={sunRight("#ddd9ce", "#c6c1b4")} />
      {seams.map((sx) => (
        <polyline key={sx} points={pts(ISO, [[sx, y + d, 0.05], [sx, y + d, h - 0.05]])} stroke="#c9c4b8" strokeWidth="0.8" />
      ))}
      {seamsR.map((sy) => (
        <polyline key={sy} points={pts(ISO, [[x + w, sy, 0.05], [x + w, sy, h - 0.05]])} stroke="#b3aea2" strokeWidth="0.8" />
      ))}
      <polygon points={band} fill="url(#eq-glass)" />
      {racks.map((rx) => (
        <polyline key={rx} points={pts(ISO, [[rx, y + d + 0.01, 0.9], [rx, y + d + 0.01, 2.15]])} stroke="#3a4752" strokeWidth="2.2" />
      ))}
      {[0, 1, 2].map((group) => (
        <g key={group} data-led opacity="0">
          {racks.flatMap((rx, i) =>
            [1.1, 1.45, 1.8].map((z, j) => {
              if ((i + j) % 3 !== group) return null;
              const [lx, ly] = at(ISO, rx + 0.12, y + d + 0.02, z);
              return <rect key={`${i}-${j}`} x={lx - 1.6} y={ly - 0.9} width={3.2} height={1.8} rx={0.6} fill={ledColours[(i * 7 + j) % 3]} />;
            }),
          )}
        </g>
      ))}
      <polyline points={pts(ISO, [[x + 0.35, y + d, 2.2], [x + w - 0.35, y + d, 2.2]])} stroke="#eceae3" strokeWidth="1.2" />
      <polygon points={shutter} fill="#b7b1a4" />
      {[0.25, 0.5, 0.75, 1.0, 1.2].map((z) => (
        <polyline key={z} points={pts(ISO, [[x + w + 0.03, y + 1.0, z], [x + w + 0.03, y + 2.4, z]])} stroke="#a29c90" strokeWidth="0.7" />
      ))}
      <rect x={sx0 - 2} y={sy0 - 34} width={4} height={4} fill="#45d8b4" opacity="0.9" />
      <Face points={b.top} fill="#ece9e1" />
      <polygon points={roofInner} fill="#e1ded5" />
      {[1, 2, 3, 4, 5].map((i) => (
        <polyline key={i} points={pts(ISO, [[x + (i * w) / 6, y + inset, h], [x + (i * w) / 6, y + d - inset, h]])} stroke="#d6d2c7" strokeWidth="0.7" />
      ))}
      {CHILLERS.map((cx, i) => (
        <Chiller key={cx} x={cx} y={y + 0.55} i={i} />
      ))}
      {[0, 1, 2].map((i) => (
        <Vent key={i} x={x + 5.0 + i * 0.55} y={y + 3.3} />
      ))}
      <Shimmer />
      <Thermometer />
    </g>
  );
}

function Chiller({ x, y, i }: { x: number; y: number; i: number }) {
  const b = box(ISO, x, y, HALL.h, 1.05, 1.05, 0.42);
  const top = HALL.h + 0.42;
  return (
    <g>
      <Face points={b.left} fill={sunLeft("#c3beb2", "#aca79b")} />
      <Face points={b.right} fill={sunRight("#c3beb2", "#aca79b")} />
      <Face points={b.top} fill="#d4d0c6" />
      {[0.15, 0.27].map((z) => (
        <polyline key={z} points={pts(ISO, [[x + 1.05, y + 0.1, HALL.h + z], [x + 1.05, y + 0.95, HALL.h + z]])} stroke="#958f83" strokeWidth="0.7" />
      ))}
      <g transform={groundMatrix(ISO, x + 0.52, y + 0.52, top + 0.01)}>
        <circle r={8.4} fill="#4a5354" />
        <g data-fan="chiller">
          {[0, 90, 180, 270].map((a) => (
            <path key={a} d="M0 0 L7 -1.6 L7 1.6 Z" fill="#cfd5d4" transform={`rotate(${a + i * 20})`} />
          ))}
        </g>
        <circle r={1.6} fill="#2e3536" />
      </g>
    </g>
  );
}

function Vent({ x, y }: { x: number; y: number }) {
  const [cx, cy] = at(ISO, x, y, HALL.h);
  const r = ring(ISO, 0.18);
  return (
    <g>
      <rect x={cx - r.rx} y={cy - 9} width={r.rx * 2} height={9} fill="url(#eq-steel)" />
      <ellipse cx={cx} cy={cy - 9} rx={r.rx} ry={r.ry} fill="#6c675f" />
    </g>
  );
}

function Shimmer() {
  const [cx, cy] = at(ISO, HALL_C.x, HALL_C.y, HALL.h + 0.6);
  return (
    <g className="shimmer" style={{ opacity: "calc(var(--heat) * 0.75)" }} aria-hidden="true">
      {[-60, -10, 40].map((dx, i) => (
        <path key={dx} d={`M${cx + dx} ${cy - 4} q 6 -10 0 -20 q -6 -10 0 -20 q 6 -10 0 -20`} fill="none" stroke="#f3b67a" strokeWidth="2" strokeLinecap="round" style={{ animationDelay: `${i * -0.7}s` }} />
      ))}
    </g>
  );
}

function Thermometer() {
  // Hybrid only: the towers take over above the switch-over line (a shape, no number).
  const [tx, ty] = at(ISO, HALL.x + HALL.w + 0.05, HALL.y + 0.35, 0.4);
  return (
    <g style={{ opacity: "var(--hybrid)" }} className="thermo" aria-hidden="true">
      <rect x={tx + 6} y={ty - 54} width={8} height={50} rx={4} fill="#ffffff" stroke="#8b867b" strokeWidth="1" />
      <g transform={`translate(${tx + 10} ${ty - 6})`}>
        <rect data-thermo x={-2.5} y={-46} width={5} height={46} fill="#d4543a" style={{ transformOrigin: "50% 100%", transformBox: "fill-box" }} transform="scale(1 0.5)" />
      </g>
      <circle cx={tx + 10} cy={ty - 2} r={6} fill="#d4543a" stroke="#8b867b" strokeWidth="1" />
      <line x1={tx + 3} x2={tx + 17} y1={ty - 6 - 46 * SWITCH} y2={ty - 6 - 46 * SWITCH} stroke="#1a1d1b" strokeWidth="1.4" strokeDasharray="2 2" />
    </g>
  );
}

function CoolingTower({ x, y, i, onHover }: { x: number; y: number; i: number; onHover: (id: string | null) => void }) {
  const r = 1.0;
  const h = 2.35;
  const [bx, by] = at(ISO, x, y, 0);
  const [tx, ty] = at(ISO, x, y, h);
  const e = ring(ISO, r);
  const body = `M${bx - e.rx} ${by} L${tx - e.rx} ${ty} L${tx + e.rx} ${ty} L${bx + e.rx} ${by} A${e.rx} ${e.ry} 0 0 1 ${bx - e.rx} ${by} Z`;
  const louvers = [0.35, 0.7, 1.05, 1.4];
  return (
    <g className="grow part" style={{ ["--d" as string]: String(420 + i * 90) }} onMouseEnter={() => onHover("towers")}>
      <Shade foot={[bx, by]} cx={bx + 6} cy={by + 2} rx={e.rx + 6} ry={e.ry + 2} opacity={0.15} />
      <path d={body} fill="url(#eq-cyl)" />
      {louvers.map((z) => {
        const [lx, ly] = at(ISO, x, y, z);
        return <path key={z} d={`M${lx - e.rx} ${ly} A${e.rx} ${e.ry} 0 0 0 ${lx + e.rx} ${ly}`} fill="none" stroke="#b5afa3" strokeWidth="1.1" />;
      })}
      <ellipse cx={tx} cy={ty} rx={e.rx} ry={e.ry} fill="#c8c3b7" />
      <ellipse cx={tx} cy={ty} rx={e.rx * 0.86} ry={e.ry * 0.86} fill="#4a5455" />
      <g transform={groundMatrix(ISO, x, y, h + 0.02)}>
        <g data-fan="tower">
          {[0, 72, 144, 216, 288].map((a) => (
            <path key={a} d="M0 0 L15 -3 Q17 0 15 3 Z" fill="#d6dcdb" transform={`rotate(${a})`} />
          ))}
        </g>
        <circle r={2.4} fill="#2c3334" />
      </g>
      {[0, 1, 2, 3, 4, 5].map((k) => (
        <circle key={k} data-plume data-src={`t${i}`} data-x={tx} data-y={ty - 6} cx={tx} cy={ty - 6} r={6} fill="url(#eq-puff)" opacity="0" />
      ))}
    </g>
  );
}

function Substation({ onHover }: { onHover: (id: string | null) => void }) {
  const pad = pts(ISO, [[18, 8.6, 0.05], [22.2, 8.6, 0.05], [22.2, 12.5, 0.05], [18, 12.5, 0.05]]);
  const fence: [number, number][] = [
    [18, 8.6],
    [22.2, 8.6],
    [22.2, 12.5],
    [18, 12.5],
    [18, 8.6],
  ];
  const posts = fence.slice(0, 4).flatMap(([px, py], i) => {
    const [nx, ny] = fence[i + 1];
    return [0, 0.25, 0.5, 0.75].map((t) => [px + (nx - px) * t, py + (ny - py) * t] as [number, number]);
  });
  return (
    <g className="grow part" style={{ ["--d" as string]: "520" }} onMouseEnter={() => onHover("substation")}>
      <polygon points={pad} fill="#d5cfbf" />
      <Transformer x={18.5} y={9.2} />
      <Transformer x={20.4} y={9.2} />
      <Gantry />
      {posts.map(([px, py], i) => (
        <polyline key={i} points={pts(ISO, [[px, py, 0.05], [px, py, 0.55]])} stroke="#8a857a" strokeWidth="1.1" />
      ))}
      <polyline points={pts(ISO, fence.map(([px, py]) => [px, py, 0.55]))} fill="none" stroke="#8a857a" strokeWidth="0.9" />
      <polyline points={pts(ISO, fence.map(([px, py]) => [px, py, 0.3]))} fill="none" stroke="#8a857a" strokeWidth="0.5" opacity="0.7" />
      <polyline points={pts(ISO, [[18, 11.0, 0.02], [16.5, 11.0, 0.02]])} stroke="#6b665d" strokeWidth="2" strokeDasharray="4 3" />
    </g>
  );
}

function Transformer({ x, y }: { x: number; y: number }) {
  const b = box(ISO, x, y, 0.05, 1.15, 0.95, 0.85);
  return (
    <g>
      <Face points={b.left} fill={sunLeft("#8e9a9c", "#788385")} />
      <Face points={b.right} fill={sunRight("#8e9a9c", "#788385")} />
      <Face points={b.top} fill="#a9b3b4" />
      {[0.15, 0.3, 0.45, 0.6, 0.75].map((t) => (
        <polyline key={t} points={pts(ISO, [[x + 1.16, y + t, 0.12], [x + 1.16, y + t, 0.8]])} stroke="#5f696a" strokeWidth="1.3" />
      ))}
      {[0.25, 0.55, 0.85].map((t) => {
        const [ix, iy] = at(ISO, x + t, y + 0.45, 0.9);
        return (
          <g key={t}>
            <line x1={ix} y1={iy} x2={ix} y2={iy - 13} stroke="#c9bf9f" strokeWidth="2.2" />
            {[3, 6.5, 10].map((dy) => (
              <ellipse key={dy} cx={ix} cy={iy - dy} rx={2.6} ry={1} fill="#e2d8b7" />
            ))}
          </g>
        );
      })}
    </g>
  );
}

function Gantry() {
  const a = at(ISO, 19.0, 11.9, 0.05);
  const b = at(ISO, 21.6, 11.9, 0.05);
  const aTop = at(ISO, 19.0, 11.9, 2.1);
  const bTop = at(ISO, 21.6, 11.9, 2.1);
  return (
    <g>
      <line x1={a[0]} y1={a[1]} x2={aTop[0]} y2={aTop[1]} stroke="#7d786e" strokeWidth="2.4" />
      <line x1={b[0]} y1={b[1]} x2={bTop[0]} y2={bTop[1]} stroke="#7d786e" strokeWidth="2.4" />
      <line x1={aTop[0]} y1={aTop[1]} x2={bTop[0]} y2={bTop[1]} stroke="#7d786e" strokeWidth="2.4" />
      {[0.25, 0.5, 0.75].map((t) => {
        const x = aTop[0] + (bTop[0] - aTop[0]) * t;
        const y = aTop[1] + (bTop[1] - aTop[1]) * t;
        return <line key={t} x1={x} y1={y} x2={x} y2={y + 9} stroke="#c9bf9f" strokeWidth="2" />;
      })}
    </g>
  );
}

function LineTower({ x, y }: { x: number; y: number }) {
  const base = [
    [x - 0.4, y - 0.4],
    [x + 0.4, y - 0.4],
    [x + 0.4, y + 0.4],
    [x - 0.4, y + 0.4],
  ].map(([bx, by]) => at(ISO, bx, by, 0));
  const top = at(ISO, x, y, 3.3);
  const waist = [0.9, 1.8, 2.6].map((z) => at(ISO, x, y, z));
  const armL = at(ISO, x - 0.9, y + 0.9, 2.9);
  const armR = at(ISO, x + 0.9, y - 0.9, 2.9);
  return (
    <g className="grow" style={{ ["--d" as string]: "600" }} aria-hidden="true">
      {base.map(([bx, by], i) => (
        <line key={i} x1={bx} y1={by} x2={top[0]} y2={top[1]} stroke="#7a776e" strokeWidth="1.3" />
      ))}
      {waist.map(([wx, wy], i) => (
        <line key={i} x1={wx - 10 + i * 2.6} y1={wy} x2={wx + 10 - i * 2.6} y2={wy} stroke="#7a776e" strokeWidth="1" />
      ))}
      <line x1={armL[0]} y1={armL[1]} x2={armR[0]} y2={armR[1]} stroke="#7a776e" strokeWidth="1.6" />
    </g>
  );
}

const WIRE_POINTS: [number, number, number][] = [
  [21.6, 11.9, 2.1],
  [22.6, 6.6, 2.9],
  [23.6, 3.9, 2.9],
  [24.3, 2.4, 2.0],
];

function Wires() {
  const segments = WIRE_POINTS.slice(0, -1).map((p, i) => {
    const a = at(ISO, ...p);
    const b = at(ISO, ...WIRE_POINTS[i + 1]);
    const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 12];
    return `M${a[0].toFixed(1)} ${a[1].toFixed(1)} Q${mid[0].toFixed(1)} ${mid[1].toFixed(1)} ${b[0].toFixed(1)} ${b[1].toFixed(1)}`;
  });
  return (
    <g aria-hidden="true">
      {segments.map((d, i) => (
        <g key={i}>
          <path d={d} fill="none" stroke="#ffcf5a" strokeWidth="5" strokeLinecap="round" style={{ opacity: "calc(var(--glow) * 0.75)" }} />
          <path d={d} fill="none" stroke="#545149" strokeWidth="1" />
        </g>
      ))}
    </g>
  );
}

function PowerPlant({ onHover }: { onHover: (id: string | null) => void }) {
  const b = box(ISO, 21.2, 0.4, 0, 3.9, 2.5, 1.7);
  const stack = { x: 24.6, y: 0.9, r: 0.38, h: 5.4 };
  const [sbx, sby] = at(ISO, stack.x, stack.y, 1.7);
  const [stx, sty] = at(ISO, stack.x, stack.y, stack.h);
  const e = ring(ISO, stack.r);
  const windows = Array.from({ length: 6 }, (_, i) => 21.5 + i * 0.6);
  return (
    <g className="grow part" style={{ ["--d" as string]: "560" }} onMouseEnter={() => onHover("plant")}>
      <Face points={b.left} fill={sunLeft("#9c968b", "#858075")} />
      <Face points={b.right} fill={sunRight("#9c968b", "#858075")} />
      <Face points={b.top} fill="#aca69b" />
      {windows.map((wx) => (
        <polygon key={wx} points={pts(ISO, [[wx, 2.91, 0.8], [wx + 0.35, 2.91, 0.8], [wx + 0.35, 2.91, 1.25], [wx, 2.91, 1.25]])} fill="#5d5a52" />
      ))}
      <path d={`M${sbx - e.rx} ${sby} L${stx - e.rx * 0.8} ${sty} L${stx + e.rx * 0.8} ${sty} L${sbx + e.rx} ${sby} Z`} fill="url(#eq-steel)" />
      {[0.14, 0.3].map((t) => (
        <rect key={t} x={stx - e.rx * 0.85} y={sty + t * (sby - sty) * 0.25} width={e.rx * 1.7} height={4} fill={t < 0.2 ? "#c2553b" : "#f2efe8"} />
      ))}
      <ellipse cx={stx} cy={sty} rx={e.rx * 0.8} ry={e.ry * 0.8} fill="#3c3a35" />
      {[0, 1, 2, 3, 4, 5, 6].map((k) => (
        <circle key={k} data-smoke data-src="stack" data-x={stx} data-y={sty - 4} cx={stx} cy={sty - 4} r={5} fill="url(#eq-smoke)" opacity="0" />
      ))}
    </g>
  );
}

function HyperbolicTower({ onHover }: { onHover: (id: string | null) => void }) {
  const x = 19.4;
  const y = 1.7;
  const r = 1.35;
  const h = 3.3;
  const [bx, by] = at(ISO, x, y, 0);
  const [wx, wy] = at(ISO, x, y, h * 0.68);
  const [tx, ty] = at(ISO, x, y, h);
  const e = ring(ISO, r);
  const waist = e.rx * 0.68;
  const lip = e.rx * 0.8;
  const body = `M${bx - e.rx} ${by} Q${wx - waist * 0.9} ${wy + 18} ${wx - waist} ${wy} Q${wx - waist * 1.02} ${wy - 12} ${tx - lip} ${ty} L${tx + lip} ${ty} Q${wx + waist * 1.02} ${wy - 12} ${wx + waist} ${wy} Q${wx + waist * 0.9} ${wy + 18} ${bx + e.rx} ${by} A${e.rx} ${e.ry} 0 0 1 ${bx - e.rx} ${by} Z`;
  return (
    <g className="grow part" style={{ ["--d" as string]: "600" }} onMouseEnter={() => onHover("plant")}>
      <Shade foot={[bx, by]} cx={bx + 8} cy={by + 3} rx={e.rx + 8} ry={e.ry + 3} opacity={0.14} />
      <path d={body} fill="url(#eq-cyl)" />
      <ellipse cx={tx} cy={ty} rx={lip} ry={e.ry * 0.8} fill="#cfcabe" />
      <ellipse cx={tx} cy={ty} rx={lip * 0.9} ry={e.ry * 0.72} fill="#5b625f" />
      {[0, 1, 2, 3, 4].map((k) => (
        <circle key={k} data-steam data-src="hyp" data-x={tx} data-y={ty - 4} cx={tx} cy={ty - 4} r={6} fill="url(#eq-puff)" opacity="0" />
      ))}
    </g>
  );
}

function TreatmentHouse({ onHover }: { onHover: (id: string | null) => void }) {
  const b = box(ISO, 11.6, 21.6, 0, 1.7, 1.4, 1.0);
  return (
    <g className="grow part" style={{ ["--d" as string]: "480" }} onMouseEnter={() => onHover("treatment")}>
      <Face points={b.left} fill={sunLeft("#e7e3d9", "#d1ccc0")} />
      <Face points={b.right} fill={sunRight("#e7e3d9", "#d1ccc0")} />
      <Face points={b.top} fill="#f1eee7" />
      <polygon points={pts(ISO, [[12.0, 23.01, 0.15], [12.5, 23.01, 0.15], [12.5, 23.01, 0.75], [12.0, 23.01, 0.75]])} fill="#8fb2bd" />
    </g>
  );
}

function Clarifier({ x, y, r, i, onHover }: { x: number; y: number; r: number; i: number; onHover: (id: string | null) => void }) {
  const h = 0.38;
  const [bx, by] = at(ISO, x, y, 0);
  const [tx, ty] = at(ISO, x, y, h);
  const e = ring(ISO, r);
  const wall = `M${bx - e.rx} ${by} L${tx - e.rx} ${ty} L${tx + e.rx} ${ty} L${bx + e.rx} ${by} A${e.rx} ${e.ry} 0 0 1 ${bx - e.rx} ${by} Z`;
  return (
    <g className="grow part" style={{ ["--d" as string]: String(500 + i * 80) }} onMouseEnter={() => onHover("treatment")}>
      <path d={wall} fill="url(#eq-tank)" />
      <ellipse cx={tx} cy={ty} rx={e.rx} ry={e.ry} fill="#c8d6d9" />
      <ellipse cx={tx} cy={ty} rx={e.rx * 0.9} ry={e.ry * 0.9} style={{ fill: "color-mix(in oklab, #6fb7cc calc(var(--pipe) * 100%), #9fbcc4)" }} />
      <g transform={groundMatrix(ISO, x, y, h + 0.02)}>
        <g data-bridge>
          <rect x={-r * ISO.k * 0.9} y={-1.4} width={r * ISO.k * 1.8} height={2.8} fill="#6d7476" />
        </g>
        <circle r={3} fill="#e7ecec" stroke="#6d7476" strokeWidth="1" />
      </g>
    </g>
  );
}

function House({ x, y, i, onHover }: { x: number; y: number; i: number; onHover: (id: string | null) => void }) {
  const w = 1.3;
  const d = 1.0;
  const h = 0.85;
  const rise = 0.6;
  const b = box(ISO, x, y, 0, w, d, h);
  const roof = pts(ISO, [[x - 0.08, y + d + 0.08, h], [x + w + 0.08, y + d + 0.08, h], [x + w + 0.08, y + d / 2, h + rise], [x - 0.08, y + d / 2, h + rise]]);
  const gable = pts(ISO, [[x + w, y, h], [x + w, y + d, h], [x + w, y + d / 2, h + rise]]);
  const backRoof = pts(ISO, [[x - 0.08, y - 0.08, h], [x + w + 0.08, y - 0.08, h], [x + w + 0.08, y + d / 2, h + rise], [x - 0.08, y + d / 2, h + rise]]);
  const win = (wx: number) => pts(ISO, [[wx, y + d + 0.01, 0.35], [wx + 0.28, y + d + 0.01, 0.35], [wx + 0.28, y + d + 0.01, 0.62], [wx, y + d + 0.01, 0.62]]);
  const roofColour = i % 2 ? "#b8603f" : "#c6714d";
  return (
    <g className="grow part" style={{ ["--d" as string]: String(560 + i * 60) }} onMouseEnter={() => onHover("village")}>
      <Shade foot={at(ISO, x + w / 2, y + d / 2, 0)} cx={at(ISO, x + w, y + d, 0)[0]} cy={at(ISO, x + w, y + d, 0)[1]} rx={18} ry={6} opacity={0.12} />
      <polygon points={backRoof} fill="#a65537" />
      <Face points={b.left} fill={sunLeft("#f4f0e7", "#ddd7ca")} />
      <Face points={b.right} fill={sunRight("#f4f0e7", "#ddd7ca")} />
      <polygon points={gable} style={{ fill: sunRight("#f4f0e7", "#ddd7ca") }} />
      <polygon points={win(x + 0.15)} fill="#6e7f88" />
      <polygon points={win(x + 0.15)} fill="#ffd57a" style={{ opacity: "var(--night)" }} />
      <polygon points={pts(ISO, [[x + 0.8, y + d + 0.01, 0], [x + 1.1, y + d + 0.01, 0], [x + 1.1, y + d + 0.01, 0.62], [x + 0.8, y + d + 0.01, 0.62]])} fill="#8a6a4d" />
      <polygon points={roof} fill={roofColour} />
      {[0.25, 0.5, 0.75].map((t) => (
        <polyline key={t} points={pts(ISO, [[x - 0.08 + t * (w + 0.16), y + d + 0.08, h], [x - 0.08 + t * (w + 0.16), y + d / 2, h + rise]])} stroke="#9e4f33" strokeWidth="0.6" opacity="0.6" />
      ))}
    </g>
  );
}

function WaterTank({ onHover }: { onHover: (id: string | null) => void }) {
  const { x, y } = TANK;
  const legs = [
    [x - 0.35, y - 0.35],
    [x + 0.35, y - 0.35],
    [x + 0.35, y + 0.35],
    [x - 0.35, y + 0.35],
  ];
  const z0 = 1.35;
  const h = 0.9;
  const r = 0.62;
  const [bx, by] = at(ISO, x, y, z0);
  const [tx, ty] = at(ISO, x, y, z0 + h);
  const e = ring(ISO, r);
  const body = `M${bx - e.rx} ${by} L${tx - e.rx} ${ty} L${tx + e.rx} ${ty} L${bx + e.rx} ${by} A${e.rx} ${e.ry} 0 0 1 ${bx - e.rx} ${by} Z`;
  const gauge = { x: bx - 4, y: ty + 4, w: 8, h: by - ty - 4 };
  return (
    <g className="grow part" style={{ ["--d" as string]: "700" }} onMouseEnter={() => onHover("village")}>
      {legs.map(([lx, ly], i) => {
        const [ax, ay] = at(ISO, lx, ly, 0);
        const [cx2, cy2] = at(ISO, lx * 0.6 + x * 0.4, ly * 0.6 + y * 0.4, z0);
        return <line key={i} x1={ax} y1={ay} x2={cx2} y2={cy2} stroke="#7b766c" strokeWidth="1.6" />;
      })}
      <path d={body} fill="url(#eq-tank)" />
      <ellipse cx={tx} cy={ty} rx={e.rx} ry={e.ry} fill="#c5d2d5" />
      <rect x={gauge.x} y={gauge.y} width={gauge.w} height={gauge.h} rx={2} fill="#eef3f4" stroke="#8fa3a8" strokeWidth="0.8" />
      <rect className="tank-level" x={gauge.x + 1.5} y={gauge.y + 1.5} width={gauge.w - 3} height={gauge.h - 3} rx={1.5} fill="#4c9ac6" />
    </g>
  );
}

function Concerns() {
  // The neighbours' concerns, the only words about them: water, noise, heat. Concerns to address.
  const [x, y] = at(ISO, 6.8, 19.6, 3.1);
  const chips: [string, string][] = [
    ["water", "calc(0.15 + (1 - var(--water)) * 1.2)"],
    ["noise", "calc(0.15 + var(--heat) * 0.9)"],
    ["heat", "calc(0.1 + var(--heat) * 1.1)"],
  ];
  return (
    <g className="concerns-chips" aria-hidden="true">
      {chips.map(([word, opacity], i) => (
        <g key={word} transform={`translate(${x - 70 + i * 52} ${y - (i === 1 ? 10 : 0)})`} style={{ opacity }}>
          <rect x={0} y={-12} width={46} height={18} rx={9} fill="#ffffff" stroke="#c9b28a" strokeWidth="1" />
          <circle cx={9} cy={-3} r={3} fill={word === "water" ? "#4c9ac6" : word === "noise" ? "#7d7a72" : "#d4543a"} />
          <text x={16} y={1} fontSize="10.5" fill="#4f5551" fontFamily="IBM Plex Sans, sans-serif">
            {word}
          </text>
        </g>
      ))}
    </g>
  );
}

function Birds() {
  return (
    <g style={{ opacity: "var(--birds)", transition: "opacity 1.2s" }} aria-hidden="true">
      {[0, 1, 2, 3, 4].map((i) => (
        <g key={i} data-bird>
          <path d="M-7 0 Q-3.5 -4 0 0 Q3.5 -4 7 0" fill="none" stroke="#3b3f3c" strokeWidth="1.6" strokeLinecap="round" />
        </g>
      ))}
    </g>
  );
}

// The parts, labelled around the diorama, a leader line to each part.
const CALLOUTS: { id: string; at: [number, number, number]; box: [number, number, number]; title: string; text: string }[] = [
  { id: "river", at: [2.0, 9.0, 0], box: [96, 132, 200], title: "River and reservoir", text: "The basin everyone shares" },
  { id: "towers", at: [11.6, 7.7, 2.4], box: [300, 58, 262], title: "Cooling towers", text: "Evaporate water to carry the heat away" },
  { id: "chillers", at: [12.5, 10.1, 3.3], box: [640, 50, 236], title: "Chillers", text: "Cool without water, using more power" },
  { id: "plant", at: [24.6, 0.9, 4.2], box: [884, 150, 226], title: "Thermal power plant", text: "Dry cooling moves water use here" },
  { id: "hall", at: [11.5, 14.0, 1.6], box: [14, 318, 214], title: "Data hall", text: "Servers turn electricity into heat" },
  { id: "village", at: [7.0, 20.4, 1.4], box: [8, 528, 196], title: "Village", text: "The neighbours: concerns to address" },
  { id: "treatment", at: [14.4, 20.8, 0.4], box: [96, 648, 262], title: "Treatment plant", text: "Treated wastewater, reused for cooling" },
  { id: "substation", at: [20.2, 10.0, 1.0], box: [872, 548, 200], title: "Substation", text: "The grid connection" },
  { id: "garden", at: [18.0, 16.5, 0.4], box: [770, 664, 214], title: "Garden and forest", text: "Greys as the balance tips" },
];

function Callouts({ visible }: { visible: (id: string) => boolean }) {
  return (
    <g className="callouts" aria-hidden="true">
      {CALLOUTS.map((c) => {
        const [x, y] = at(ISO, ...c.at);
        const [bx, by, bw] = c.box;
        const bh = 40;
        // The leader meets the label on the side that faces the part.
        const ex = x < bx ? bx : x > bx + bw ? bx + bw : x;
        const ey = x < bx || x > bx + bw ? by + bh / 2 : y < by ? by : by + bh;
        const on = visible(c.id) || (c.id === "chillers" && visible("hall"));
        return (
          <g key={c.id} className={`callout ${on ? "callout-on" : ""}`}>
            <polyline points={`${x},${y} ${ex},${ey}`} fill="none" stroke="#1a1d1b" strokeWidth="1" />
            <circle cx={x} cy={y} r={3.5} fill="#fbfaf7" stroke="#1a1d1b" strokeWidth="1.5" />
            <rect x={bx} y={by} width={bw} height={bh} rx={6} fill="#fbfaf7" stroke="#1a1d1b" strokeWidth="1" />
            <text x={bx + 10} y={by + 16} fontSize="12.5" fontWeight="600" fill="#1a1d1b" fontFamily="IBM Plex Sans, sans-serif">
              {c.title}
            </text>
            <text x={bx + 10} y={by + 31} fontSize="11" fill="#4f5551" fontFamily="IBM Plex Sans, sans-serif">
              {c.text}
            </text>
          </g>
        );
      })}
    </g>
  );
}

// ---- The small hall for the Pipeline screen ---------------------------------------------------------------

/** A small hall that hums while the agents work: illustration, never tied to the run's results. */
export function HallLoop() {
  const reduced = useReducedMotion();
  const svg = useRef<SVGSVGElement>(null);
  const host = useRef<HTMLDivElement>(null);
  const live = useRef({ controls: { load: 0.8, cooling: "hybrid" as Cooling, source: "recycled" as Source, period: "today" as Period }, taken: true });
  useEffect(() => {
    if (!host.current || !svg.current) return;
    return runScene(host.current, svg.current, live, () => undefined, reduced, { steadyGarden: true });
  }, [reduced]);
  // Frame the hall: the same drawing, cropped.
  const [cx, cy] = at(ISO, HALL_C.x, HALL_C.y, 1.2);
  return (
    <div className="hall-loop scene" ref={host}>
      <svg ref={svg} viewBox={`${cx - 190} ${cy - 175} 380 250`} role="img" aria-label="Illustration: a data-centre hall at work while the AI specialists review the shortlist">
        <Defs />
        <Plate />
        <Pipe />
        <Drawables trees={HALL_TREES} onHover={() => undefined} />
        <Birds />
      </svg>
    </div>
  );
}

const HALL_TREES: Tree[] = [
  { x: 8.6, y: 12.6, ring: 1, kind: "round", size: 0.9, delay: 0 },
  { x: 9.0, y: 15.2, ring: 1, kind: "pine", size: 0.9, delay: 0 },
  { x: 17.6, y: 13.8, ring: 1, kind: "round", size: 1.0, delay: 0 },
  { x: 15.6, y: 15.6, ring: 1, kind: "bush", size: 1.0, delay: 0 },
  { x: 11.2, y: 15.8, ring: 1, kind: "round", size: 0.85, delay: 0 },
  { x: 17.2, y: 7.0, ring: 1, kind: "pine", size: 1.0, delay: 0 },
];
