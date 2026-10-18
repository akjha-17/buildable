// The landing page's story (D48): sections that alternate sides, words on one and a picture on the other. Every
// picture is an illustration, not data. A section's picture zooms in as the section arrives and out as it leaves;
// at night a street light stands over each heading.

import { useEffect, useId, useMemo, useRef, type ReactNode } from "react";
import { motion, useScroll, useTransform } from "motion/react";
import { useReducedMotion } from "../hooks";
import { at, box, groundMatrix, pts, seeded, type Iso } from "../scene/iso";

/** One section of the story: the words on `side`, the picture on the other, zooming with the scroll. */
export function Story({ id, side, label, art, children }: { id: string; side: "left" | "right"; label: string; art: ReactNode; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start end", "end start"] });
  const scale = useTransform(scrollYProgress, [0, 0.4, 0.6, 1], [0.5, 1, 1, 0.5]);
  const opacity = useTransform(scrollYProgress, [0, 0.28, 0.72, 1], [0, 1, 1, 0]);
  return (
    <section id={id} ref={ref} className={`story story-text-${side}`} aria-label={label}>
      <motion.div className="story-art" style={reduced ? undefined : { scale, opacity }} aria-hidden="true">
        {art}
      </motion.div>
      <motion.div
        className="story-text"
        initial={reduced ? false : { opacity: 0, y: 28 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ amount: 0.2 }}
        transition={{ duration: 0.7, ease: [0.2, 0.8, 0.2, 1] }}
      >
        {children}
      </motion.div>
    </section>
  );
}

/** A street light over a heading: it pops up when night falls (the root's data-dark) and lights the words. */
export function HeadingLamp() {
  return (
    <span className="heading-lamp" aria-hidden="true">
      <span className="hl-glow" />
      <span className="hl-post" />
      <svg className="hl-head" viewBox="0 0 68 32">
        <path d="M5 31 C5 12 18 6 46 8" fill="none" stroke="#2e344c" strokeWidth="3.4" strokeLinecap="round" />
        <path d="M37 5 L60 5 L55 13 L42 13 Z" fill="#262b40" />
        <ellipse cx={48.5} cy={14} rx={6} ry={2.6} fill="#ffd394" />
      </svg>
    </span>
  );
}

// ---- The data centre: concrete and glass by day, lit floor by floor at night --------------------------------

const DC: Iso = { k: 9, ox: 0, oy: 0 };
const TOWER = { x: 0, y: 0, w: 14, d: 10, h: 13 };
const WINGS = [
  { x: -15, y: 3, w: 15, d: 7, h: 6.5 },
  { x: 4, y: -15, w: 7, d: 15, h: 6.5 },
];
const PAD = { x: -19, y: -19, w: 38, d: 33 };

/** A colour that follows the page's sky: `day` by day, `dark` at night. */
const sky = (day: string, dark: string) => `color-mix(in oklab, ${dark} calc(var(--night, 0) * 100%), ${day})`;

function Poly({ points, fill, className }: { points: string; fill: string; className?: string }) {
  return <polygon className={className} points={points} style={{ fill }} />;
}

interface Pane {
  k: number;
  points: string;
  colour: string;
}

function dataCentre() {
  const random = seeded(23);
  const colours = ["#9ff7e1", "#d5f6ff", "#9ff7e1", "#ffd27a", "#9fc0ff"];
  const panes: Pane[] = [];
  const pane = (corners: [number, number, number][]) =>
    panes.push({ k: panes.length, points: pts(DC, corners), colour: random() > 0.1 ? colours[Math.floor(random() * colours.length)] : "#2a3150" });
  const floors = (h: number) => Array.from({ length: Math.floor((h - 1.0) / 1.55) }, (_, f) => 0.9 + f * 1.55);
  const along = (from: number, to: number) => Array.from({ length: Math.floor((to - from - 0.6) / 1.1) }, (_, i) => from + 0.6 + i * 1.1);
  WINGS.forEach((wing, i) => {
    for (const z of floors(wing.h)) {
      if (i === 0) for (const x of along(wing.x, wing.x + wing.w)) pane([[x, wing.y + wing.d, z], [x + 0.75, wing.y + wing.d, z], [x + 0.75, wing.y + wing.d, z + 0.85], [x, wing.y + wing.d, z + 0.85]]);
      else for (const y of along(wing.y, wing.y + wing.d)) pane([[wing.x + wing.w, y, z], [wing.x + wing.w, y + 0.75, z], [wing.x + wing.w, y + 0.75, z + 0.85], [wing.x + wing.w, y, z + 0.85]]);
    }
  });
  const { x, y, w, d, h } = TOWER;
  for (const z of floors(h)) {
    for (const wx of along(x, x + w)) pane([[wx, y + d, z], [wx + 0.75, y + d, z], [wx + 0.75, y + d, z + 0.85], [wx, y + d, z + 0.85]]);
    for (const wy of along(y, y + d)) pane([[x + w, wy, z], [x + w, wy + 0.75, z], [x + w, wy + 0.75, z + 0.85], [x + w, wy, z + 0.85]]);
  }
  const trees: [number, number][] = [
    [-17, -12], [-17, -3], [-8, -17], [1, -17.5], [13, -17], [-17, 9], [-13, 12], [-8, 12.5], [-3, 12], [16, 11], [16.5, 4], [16, -3], [16.5, -10],
  ];
  const chillers = [1.5, 4.4, 7.3].flatMap((cy) => [1.5, 4.6, 7.7, 10.8].map((cx) => ({ cx, cy })));
  const lights = Array.from({ length: 14 }, (_, i) => (i < 7 ? [PAD.x + 2 + i * 5.5, PAD.y + PAD.d - 0.6] : [PAD.x + PAD.w - 0.6, PAD.y + 2 + (i - 7) * 4.6]) as [number, number]);
  const corners: [number, number, number][] = [
    [PAD.x, PAD.y, 0],
    [PAD.x + PAD.w, PAD.y, 0],
    [PAD.x + PAD.w, PAD.y + PAD.d, -1.2],
    [PAD.x, PAD.y + PAD.d, -1.2],
    [TOWER.x + 1, TOWER.y + 1, TOWER.h + 3.8],
    [WINGS[0].x, WINGS[0].y, WINGS[0].h + 1],
  ];
  const xs = corners.map((c) => at(DC, ...c)[0]);
  const ys = corners.map((c) => at(DC, ...c)[1]);
  const view = [Math.min(...xs) - 12, Math.min(...ys) - 12, Math.max(...xs) - Math.min(...xs) + 24, Math.max(...ys) - Math.min(...ys) + 24];
  return { panes, trees, chillers, lights, view: view.map((v) => v.toFixed(1)).join(" ") };
}

export function DataCentreArt() {
  const { panes, trees, chillers, lights, view } = useMemo(dataCentre, []);
  const tower = box(DC, TOWER.x, TOWER.y, 0, TOWER.w, TOWER.d, TOWER.h);
  const wings = WINGS.map((wing) => box(DC, wing.x, wing.y, 0, wing.w, wing.d, wing.h));
  const pad = box(DC, PAD.x, PAD.y, -1.2, PAD.w, PAD.d, 1.2);
  const yard = pts(DC, [[-16.5, -16.5, 0.01], [15.5, -16.5, 0.01], [15.5, 11.5, 0.01], [-16.5, 11.5, 0.01]]);
  const mastFoot = at(DC, TOWER.x + 1, TOWER.y + 1, TOWER.h);
  const mastTop = at(DC, TOWER.x + 1, TOWER.y + 1, TOWER.h + 3.2);
  const tree = ([tx, ty]: [number, number], i: number) => {
    const [x, y] = at(DC, tx, ty, 0);
    return (
      <g key={`t${i}`}>
        <ellipse cx={x + 4} cy={y + 2} rx={11} ry={4} fill="#2a2c20" opacity="0.14" />
        <rect x={x - 1.4} y={y - 12} width={2.8} height={12} fill="#6f5139" />
        <circle cx={x} cy={y - 19} r={10} style={{ fill: sky("#4f9a5f", "#2f4a46") }} />
        <circle cx={x - 3} cy={y - 23} r={5} style={{ fill: sky("#79bf7c", "#3b5a55") }} />
      </g>
    );
  };
  return (
    <svg className="art art-dc" viewBox={view}>
      <Poly points={pad.left} fill={sky("#b9a88a", "#363b55")} />
      <Poly points={pad.right} fill={sky("#a69576", "#2c3049")} />
      <Poly points={pad.top} fill={sky("#cfe1bf", "#4d5574")} />
      <Poly points={yard} fill={sky("#dcded8", "#5a627f")} />
      {trees.filter(([tx, ty]) => tx + ty < 0).map(tree)}
      {wings.map((b, i) => (
        <g key={i}>
          <Poly points={b.left} fill={sky("#dfe2e9", "#323a5a")} />
          <Poly points={b.right} fill={sky("#c4c8d3", "#272d45")} />
          <Poly points={b.top} fill={sky("#eceef2", "#424b6e")} />
        </g>
      ))}
      <Poly points={tower.left} fill={sky("#e4e6ec", "#363e60")} />
      <Poly points={tower.right} fill={sky("#c9cdd8", "#2a3049")} />
      <Poly points={tower.top} fill={sky("#f1f2f5", "#454e72")} />
      {panes.map((p) => (
        <g key={p.k}>
          <polygon points={p.points} style={{ fill: sky("#5d6d88", "#2a3150") }} />
          <polygon className="dc-lit" points={p.points} fill={p.colour} style={{ ["--k" as string]: String(p.k % 60) }} />
        </g>
      ))}
      {chillers.map(({ cx, cy }, i) => {
        const b = box(DC, cx, cy, TOWER.h, 2.4, 2.2, 0.8);
        return (
          <g key={i}>
            <Poly points={b.left} fill={sky("#d3d6de", "#525b80")} />
            <Poly points={b.right} fill={sky("#bfc3cd", "#414968")} />
            <Poly points={b.top} fill={sky("#e3e5ea", "#5f698f")} />
            <g transform={groundMatrix(DC, cx + 1.2, cy + 1.1, TOWER.h + 0.82)}>
              <circle r={7.5} fill="#3a4152" />
              <g className="dc-fan" style={{ animationDelay: `${-i * 0.13}s` }}>
                {[0, 90, 180, 270].map((a) => (
                  <path key={a} d="M0 0 L6.5 -1.5 L6.5 1.5 Z" fill="#cfd5d4" transform={`rotate(${a})`} />
                ))}
              </g>
            </g>
          </g>
        );
      })}
      <line x1={mastFoot[0]} y1={mastFoot[1]} x2={mastTop[0]} y2={mastTop[1]} stroke="#59628a" strokeWidth="2" />
      <circle className="dc-beacon" cx={mastTop[0]} cy={mastTop[1]} r={3.2} fill="#ff4d3d" />
      {trees.filter(([tx, ty]) => tx + ty >= 0).map(tree)}
      {lights.map(([lx, ly], i) => {
        const [x, y] = at(DC, lx, ly, 0.4);
        return <circle key={`l${i}`} className="dc-yard-light" cx={x} cy={y} r={2.4} fill="#ffc46b" />;
      })}
    </svg>
  );
}

// ---- Harmony: the people of the region, nature and the AI transformation, brought together ----------------

const PEOPLE = [
  { skin: "#8d5524", cloth: "#e07a5f" },
  { skin: "#e0ac69", cloth: "#3d5a80" },
  { skin: "#c68642", cloth: "#81b29a" },
  { skin: "#f1c27d", cloth: "#f2a65a" },
  { skin: "#6b4226", cloth: "#6d597a" },
  { skin: "#ffdbac", cloth: "#2a9d8f" },
  { skin: "#a86b3c", cloth: "#e5989b" },
];
const PENNANTS = ["#e76f51", "#f4a261", "#e9c46a", "#2a9d8f", "#457b9d", "#8ab17d", "#b5838d"];

function Land() {
  // Abstract land, centred on Asia and the Pacific; drawn twice so the globe can turn without a seam.
  const shapes = (
    <>
      <path d="M40 168 C90 140 170 134 232 150 C272 160 302 176 292 206 C282 230 242 226 226 246 C210 266 182 252 162 262 C132 280 102 256 82 240 C56 220 30 198 40 168 Z" />
      <path d="M150 260 C166 260 179 274 173 295 C169 311 161 323 156 332 C148 318 140 300 138 285 C136 272 140 262 150 260 Z" />
      <ellipse cx={242} cy={292} rx={12} ry={6} />
      <ellipse cx={266} cy={302} rx={10} ry={5} />
      <ellipse cx={290} cy={297} rx={14} ry={6} />
      <ellipse cx={306} cy={316} rx={9} ry={5} />
      <path d="M318 178 C330 190 334 206 324 222 C320 214 318 198 314 186 Z" />
      <path d="M298 336 C330 322 374 326 390 346 C400 362 382 380 352 380 C324 382 300 368 296 352 C294 344 294 340 298 336 Z" />
      <ellipse cx={424} cy={384} rx={6} ry={11} />
      <path d="M2 236 C22 228 42 244 38 272 C34 300 22 330 10 346 C0 320 -6 282 2 236 Z" />
    </>
  );
  return (
    <g className="hm-land" fill="#7cc28a">
      <g>{shapes}</g>
      <g transform="translate(480 0)">{shapes}</g>
    </g>
  );
}

export function HarmonyArt() {
  const clip = useId().replace(/:/g, "");
  const cx = 280;
  const cy = 252;
  const r = 114;
  // An olive branch on each side: a stem arcing under the globe, leaves in pairs along it.
  const branch = (side: 1 | -1) => {
    const R = r + 20;
    const from = (200 * Math.PI) / 180;
    const to = (100 * Math.PI) / 180;
    const point = (t: number) => {
      const a = from + (to - from) * t;
      return [cx + side * Math.cos(a) * R, cy + Math.sin(a) * R, a] as const;
    };
    const [x0, y0] = point(0);
    const [x1, y1] = point(1);
    const leaves = Array.from({ length: 9 }, (_, i) => {
      const t = 0.08 + i * 0.105;
      const [x, y, a] = point(t);
      const along = (Math.atan2(-Math.cos(a), side * Math.sin(a)) * 180) / Math.PI; // the stem's direction here, toward its tip
      return [-1, 1].map((s) => {
        const angle = along + s * 38;
        const lx = x + Math.cos((angle * Math.PI) / 180) * 9;
        const ly = y + Math.sin((angle * Math.PI) / 180) * 9;
        return <ellipse key={`${i}${s}`} cx={lx} cy={ly} rx={9} ry={3.6} transform={`rotate(${angle} ${lx} ${ly})`} fill={(i + s) % 2 ? "#6f9d5a" : "#8db96f"} />;
      });
    });
    return (
      <g>
        <path d={`M${x0} ${y0} A${R} ${R} 0 0 ${side === 1 ? 0 : 1} ${x1} ${y1}`} fill="none" stroke="#6f8f4a" strokeWidth="2.2" strokeLinecap="round" />
        {leaves}
      </g>
    );
  };
  const string = (t: number) => {
    const [x0, y0, x1, y1, x2, y2] = [36, 40, 280, 92, 524, 40];
    const x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2;
    const y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2;
    return [x, y];
  };
  return (
    <svg className="art art-harmony" viewBox="0 0 560 500">
      <defs>
        <radialGradient id={`${clip}-halo`} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#f6efc9" stopOpacity="0.9" />
          <stop offset="1" stopColor="#f6efc9" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={`${clip}-sea`} cx="0.38" cy="0.32" r="0.8">
          <stop offset="0" stopColor="#b9e2ef" />
          <stop offset="1" stopColor="#4f9cc4" />
        </radialGradient>
        <clipPath id={`${clip}-globe`}>
          <circle cx={cx} cy={cy} r={r} />
        </clipPath>
      </defs>
      <circle cx={cx} cy={cy} r={r + 70} fill={`url(#${clip}-halo)`} />
      {/* bunting of many colours: many nations, one string */}
      <path d="M36 40 Q280 92 524 40" fill="none" stroke="#8b867b" strokeWidth="1.4" />
      {Array.from({ length: 13 }, (_, i) => {
        const [x, y] = string(0.06 + (i * 0.88) / 12);
        return <polygon key={i} className="hm-pennant" points={`${x - 10},${y} ${x + 10},${y} ${x},${y + 22}`} fill={PENNANTS[i % PENNANTS.length]} style={{ animationDelay: `${-i * 0.37}s` }} />;
      })}
      <circle cx={cx} cy={cy} r={r} fill={`url(#${clip}-sea)`} />
      <g clipPath={`url(#${clip}-globe)`}>
        <g transform={`translate(${cx - r - 60} 0)`}>
          <Land />
        </g>
        <path d={`M${cx - r} ${cy} Q${cx} ${cy + 26} ${cx + r} ${cy}`} fill="none" stroke="#ffffff" strokeOpacity="0.35" />
        <path d={`M${cx} ${cy - r} Q${cx + 40} ${cy} ${cx} ${cy + r}`} fill="none" stroke="#ffffff" strokeOpacity="0.3" />
        <ellipse cx={cx - 42} cy={cy - 52} rx={44} ry={26} fill="#ffffff" opacity="0.22" transform={`rotate(-30 ${cx - 42} ${cy - 52})`} />
      </g>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#2f6f8f" strokeOpacity="0.35" strokeWidth="2" />
      {/* a seedling on top of the world */}
      <path d={`M${cx} ${cy - r + 2} C${cx - 2} ${cy - r - 14} ${cx + 2} ${cy - r - 24} ${cx} ${cy - r - 34}`} fill="none" stroke="#4f7d3a" strokeWidth="3" strokeLinecap="round" />
      <path d={`M${cx} ${cy - r - 26} C${cx - 22} ${cy - r - 44} ${cx - 34} ${cy - r - 28} ${cx - 30} ${cy - r - 22} C${cx - 20} ${cy - r - 16} ${cx - 8} ${cy - r - 20} ${cx} ${cy - r - 26} Z`} fill="#7cc28a" className="hm-leaf" />
      <path d={`M${cx} ${cy - r - 30} C${cx + 20} ${cy - r - 50} ${cx + 34} ${cy - r - 36} ${cx + 30} ${cy - r - 28} C${cx + 20} ${cy - r - 22} ${cx + 8} ${cy - r - 24} ${cx} ${cy - r - 30} Z`} fill="#5fa86b" className="hm-leaf" />
      {/* an olive wreath for peace */}
      {branch(1)}
      {branch(-1)}
      {/* the people of the region, hand in hand */}
      {PEOPLE.map((p, i) => {
        const x = 118 + i * 54;
        const y = 470 - Math.abs(i - 3) * 6;
        const next = i < PEOPLE.length - 1 ? 118 + (i + 1) * 54 : null;
        const nextY = next ? 470 - Math.abs(i + 1 - 3) * 6 : 0;
        return (
          <g key={i} className="hm-person" style={{ animationDelay: `${-i * 0.45}s` }}>
            {next && <path d={`M${x + 10} ${y - 30} Q${(x + next) / 2} ${(y + nextY) / 2 - 10} ${next - 10} ${nextY - 30}`} fill="none" stroke={p.cloth} strokeWidth="5" strokeLinecap="round" />}
            <path d={`M${x - 14} ${y} L${x - 11} ${y - 32} Q${x} ${y - 40} ${x + 11} ${y - 32} L${x + 14} ${y} Z`} fill={p.cloth} />
            <circle cx={x} cy={y - 50} r={11} fill={p.skin} />
          </g>
        );
      })}
      {/* a dove with an olive twig */}
      <g className="hm-dove">
        <g transform="translate(420 134)">
          <path d="M0 0 C14 -8 34 -6 46 2 C38 8 22 12 8 9 C2 8 -6 4 0 0 Z" fill="#ffffff" stroke="#c9cfd8" strokeWidth="1" />
          <path d="M-2 2 L-16 -4 L-12 6 Z" fill="#ffffff" stroke="#c9cfd8" strokeWidth="1" />
          <circle cx={46} cy={0} r={6.5} fill="#ffffff" stroke="#c9cfd8" strokeWidth="1" />
          <circle cx={48} cy={-1.5} r={1.1} fill="#2b2f3a" />
          <path d="M52 1 L58 2 L52 3.5 Z" fill="#f2a65a" />
          <path d="M56 3 C62 8 66 12 70 18" fill="none" stroke="#6f9d5a" strokeWidth="1.6" />
          <ellipse cx={64} cy={9} rx={4.5} ry={1.8} transform="rotate(40 64 9)" fill="#8db96f" />
          <ellipse cx={68} cy={15} rx={4.5} ry={1.8} transform="rotate(60 68 15)" fill="#6f9d5a" />
          <path className="hm-wing" d="M14 -2 C18 -26 30 -38 44 -40 C40 -24 34 -10 26 0 Z" fill="#f4f6fa" stroke="#c9cfd8" strokeWidth="1" />
        </g>
      </g>
    </svg>
  );
}

// ---- Siting: the AI specialists carry a magnifying glass over the land, parcel by parcel ----------------------

const SIT: Iso = { k: 15, ox: 280, oy: 120 };
const CELL = 3;
const MAP = ["ffwppf", "fiwiff", "fpwfiv", "iiwfvv", "fiwiif", "ffwfff"];
// What the review finds at each candidate it visits, in order: advance, conditional, do not advance.
const VISITS: { c: number; r: number; verdict: "advance" | "conditional" | "stop" }[] = [
  { c: 1, r: 1, verdict: "stop" },
  { c: 3, r: 1, verdict: "conditional" },
  { c: 4, r: 2, verdict: "advance" },
  { c: 4, r: 4, verdict: "advance" },
  { c: 3, r: 4, verdict: "conditional" },
  { c: 1, r: 4, verdict: "advance" },
  { c: 0, r: 3, verdict: "stop" },
];
const LENS = 62;
const ZOOM = 1.9;

function SiteTile({ id }: { id: string }) {
  const random = seeded(5);
  const cells = MAP.flatMap((row, r) => row.split("").map((kind, c) => ({ kind, c, r })));
  const corner = (c: number, r: number, inset: number, z = 0): [number, number, number][] => [
    [c * CELL + inset, r * CELL + inset, z],
    [(c + 1) * CELL - inset, r * CELL + inset, z],
    [(c + 1) * CELL - inset, (r + 1) * CELL - inset, z],
    [c * CELL + inset, (r + 1) * CELL - inset, z],
  ];
  const slab = box(SIT, 0, 0, -1, 18, 18, 1);
  return (
    <g id={id}>
      <polygon points={slab.left} fill="#9b8264" />
      <polygon points={slab.right} fill="#86704f" />
      <polygon points={slab.top} fill="#e3dcc4" />
      {cells.map(({ kind, c, r }) => {
        const fill = { f: (c + r) % 2 ? "#b9d99a" : "#a9d08f", p: "#4f8a5b", w: "#69aed3", i: "#d8cdb0", v: "#e6dcc3" }[kind] ?? "#a9d08f";
        return (
          <g key={`${c}-${r}`}>
            <polygon points={pts(SIT, corner(c, r, kind === "w" ? 0 : 0.15))} fill={fill} />
            {kind === "f" && <polyline points={pts(SIT, [[c * CELL + 0.4, r * CELL + 1, 0], [(c + 1) * CELL - 0.4, r * CELL + 1, 0]])} stroke="#93bf78" strokeWidth="1" />}
            {kind === "p" &&
              [0, 1, 2, 3].map((k) => {
                const [tx, ty] = at(SIT, c * CELL + 0.7 + (k % 2) * 1.5 + random() * 0.3, r * CELL + 0.7 + Math.floor(k / 2) * 1.5, 0);
                return <circle key={k} cx={tx} cy={ty - 6} r={6} fill="#2f6b41" />;
              })}
            {kind === "w" && <polyline points={pts(SIT, [[c * CELL + 1.5, r * CELL, 0], [c * CELL + 1.5, (r + 1) * CELL, 0]])} stroke="#ffffff" strokeOpacity="0.6" strokeDasharray="3 8" />}
            {kind === "i" && (() => {
              const b = box(SIT, c * CELL + 0.8, r * CELL + 0.8, 0, 1.4, 1.2, 0.7);
              return (
                <g>
                  <polygon points={b.left} fill="#c9c6bd" />
                  <polygon points={b.right} fill="#b3afa4" />
                  <polygon points={b.top} fill="#e2dfd7" />
                </g>
              );
            })()}
            {kind === "v" &&
              [0, 1].map((k) => {
                const b = box(SIT, c * CELL + 0.6 + k * 1.3, r * CELL + 0.9 + k * 0.7, 0, 0.9, 0.8, 0.5);
                const [rx, ry] = at(SIT, c * CELL + 1.05 + k * 1.3, r * CELL + 1.3 + k * 0.7, 0.85);
                return (
                  <g key={k}>
                    <polygon points={b.left} fill="#f4f0e7" />
                    <polygon points={b.right} fill="#ddd7ca" />
                    <polygon points={`${rx - 9},${ry + 6} ${rx},${ry - 3} ${rx + 9},${ry + 6}`} fill="#c6714d" />
                  </g>
                );
              })}
          </g>
        );
      })}
      {VISITS.map((v, i) => {
        const [x, y] = at(SIT, v.c * CELL + 1.5, v.r * CELL + 1.5, 1.3);
        const colour = { advance: "#0e5e52", conditional: "#b8741a", stop: "#a3321f" }[v.verdict];
        return (
          <g key={i} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)})`}>
            <g className="sit-mark" data-visit={i}>
            <circle r={10} fill="#ffffff" stroke={colour} strokeWidth="2.4" />
            {v.verdict === "advance" && <path d="M-4.5 0 L-1.2 3.5 L5 -3.8" fill="none" stroke={colour} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />}
            {v.verdict === "conditional" && <path d="M0 -5 L0 1.5 M0 4.5 L0 4.6" fill="none" stroke={colour} strokeWidth="2.6" strokeLinecap="round" />}
            {v.verdict === "stop" && <path d="M-4 -4 L4 4 M4 -4 L-4 4" fill="none" stroke={colour} strokeWidth="2.6" strokeLinecap="round" />}
            </g>
          </g>
        );
      })}
    </g>
  );
}

function Bot({ x, y, hand, colour, icon, label, delay }: { x: number; y: number; hand: [number, number]; colour: string; icon: "water" | "policy" | "community"; label: string; delay: number }) {
  return (
    <g className="sit-bot" style={{ animationDelay: `${delay}s` }}>
      <path d={`M${x} ${y + 6} Q${(x + hand[0]) / 2} ${(y + hand[1]) / 2 + 10} ${hand[0]} ${hand[1]}`} fill="none" stroke="#3a4152" strokeWidth="3" strokeLinecap="round" />
      <circle cx={hand[0]} cy={hand[1]} r={3.6} fill="#3a4152" />
      <g transform={`translate(${x} ${y})`}>
        <ellipse className="sit-rotor" cx={0} cy={-27} rx={18} ry={2.4} fill="#3a4152" opacity="0.7" />
        <line x1={0} y1={-27} x2={0} y2={-19} stroke="#3a4152" strokeWidth="2" />
        <rect x={-16} y={-19} width={32} height={22} rx={8} fill="#f6f7fb" stroke="#3a4152" strokeWidth="2" />
        <rect x={-11} y={-14} width={22} height={11} rx={4} fill="#26303f" />
        <circle className="sit-eye" cx={-5} cy={-8.5} r={2.2} fill="#6ff0d6" />
        <circle className="sit-eye" cx={5} cy={-8.5} r={2.2} fill="#6ff0d6" />
        <rect x={-12} y={4} width={24} height={18} rx={6} fill={colour} stroke="#3a4152" strokeWidth="2" />
        {icon === "water" && <path d="M0 7 C3 11 4.5 13 4.5 15.5 A4.5 4.5 0 0 1 -4.5 15.5 C-4.5 13 -3 11 0 7 Z" fill="#ffffff" />}
        {icon === "policy" && <path d="M-4 8 H3 L5 10 V19 H-4 Z M-2 12 H3 M-2 15 H3" fill="#ffffff" stroke={colour} strokeWidth="1" />}
        {icon === "community" && (
          <g fill="#ffffff">
            <circle cx={-4} cy={10} r={2.2} />
            <circle cx={4} cy={10} r={2.2} />
            <path d="M-8 19 C-8 14 0 14 0 19 Z M0 19 C0 14 8 14 8 19 Z" />
          </g>
        )}
        <rect x={-label.length * 3.6 - 7} y={26} width={label.length * 7.2 + 14} height={16} rx={8} fill="#ffffff" stroke="#3a4152" strokeWidth="1" />
        <text y={37.5} textAnchor="middle" fontSize="10.5" fontFamily="IBM Plex Mono, monospace" fill="#26303f">
          {label}
        </text>
      </g>
    </g>
  );
}

export function SitingArt() {
  const reduced = useReducedMotion();
  const tileId = `sit-tile-${useId().replace(/:/g, "")}`;
  const svg = useRef<SVGSVGElement>(null);
  const lens = useRef<SVGGElement>(null);
  const zoom = useRef<SVGUseElement>(null);
  const points = useMemo(() => VISITS.map((v) => at(SIT, v.c * CELL + 1.5, v.r * CELL + 1.5, 0)), []);

  useEffect(() => {
    const drawing = svg.current;
    if (!drawing || !lens.current || !zoom.current) return;
    const marks = [...drawing.querySelectorAll<SVGGElement>(".sit-mark")];
    const place = (x: number, y: number) => {
      lens.current?.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
      zoom.current?.setAttribute("transform", `scale(${ZOOM}) translate(${(-x).toFixed(1)} ${(-y).toFixed(1)})`);
    };
    if (reduced) {
      place(...points[2]);
      marks.forEach((m) => m.classList.add("on"));
      return;
    }
    // The glass travels from candidate to candidate, rests on each while the agents read, and leaves a verdict.
    const travel = 1.1;
    const rest = 1.3;
    const leg = travel + rest;
    let raf = 0;
    let start = 0;
    let running = false;
    const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
    const frame = (now: number) => {
      if (!start) start = now;
      const t = (now - start) / 1000;
      const cycle = points.length * leg + 1.6;
      const local = t % cycle;
      const n = Math.min(points.length - 1, Math.floor(local / leg));
      const f = local - n * leg;
      if (local >= points.length * leg) {
        marks.forEach((m) => m.classList.remove("on")); // a fresh run
        const k = (local - points.length * leg) / 1.6;
        const [ax, ay] = points[points.length - 1];
        const [bx, by] = points[0];
        place(ax + (bx - ax) * ease(k), ay + (by - ay) * ease(k));
      } else {
        const [ax, ay] = points[(n + points.length - 1) % points.length];
        const [bx, by] = points[n];
        const k = n === 0 ? 1 : ease(Math.min(1, f / travel));
        place(ax + (bx - ax) * k, ay + (by - ay) * k);
        if (f > travel + 0.45) marks[n]?.classList.add("on");
      }
      raf = requestAnimationFrame(frame);
    };
    const play = () => {
      if (running) return;
      running = true;
      raf = requestAnimationFrame(frame);
    };
    const pause = () => {
      running = false;
      cancelAnimationFrame(raf);
    };
    const seen = new IntersectionObserver(([entry]) => (entry.isIntersecting ? play() : pause()), { threshold: 0.1 });
    seen.observe(drawing);
    return () => {
      pause();
      seen.disconnect();
    };
  }, [reduced, points]);

  const clip = `${tileId}-lens`;
  return (
    <svg ref={svg} className="art art-siting" viewBox="0 0 560 500">
      <defs>
        <clipPath id={clip}>
          <circle r={LENS} />
        </clipPath>
      </defs>
      <ellipse cx={280} cy={400} rx={170} ry={18} fill="#1a1d1b" opacity="0.035" />
      <SiteTile id={tileId} />
      <g ref={lens}>
        <ellipse cx={18} cy={44} rx={LENS} ry={LENS * 0.42} fill="#1a1d1b" opacity="0.08" />
        <g clipPath={`url(#${clip})`}>
          <circle r={LENS} fill="#f4f2ec" />
          <use ref={zoom} href={`#${tileId}`} />
        </g>
        <circle r={LENS} fill="#cfe8ff" opacity="0.12" />
        <path d={`M${-LENS * 0.62} ${-LENS * 0.35} A${LENS * 0.72} ${LENS * 0.72} 0 0 1 ${-LENS * 0.1} ${-LENS * 0.7}`} fill="none" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" opacity="0.7" />
        <circle r={LENS} fill="none" stroke="#2f3a4f" strokeWidth="9" />
        <circle r={LENS - 4} fill="none" stroke="#5b6880" strokeWidth="1.5" />
        <rect x={LENS - 6} y={-7} width={64} height={14} rx={7} fill="#2f3a4f" transform="rotate(45)" />
        <Bot x={98} y={78} hand={[84, 68]} colour="#4c9ac6" icon="water" label="water" delay={0} />
        <Bot x={-104} y={-10} hand={[-LENS - 2, -6]} colour="#6d597a" icon="policy" label="policy" delay={-0.6} />
        <Bot x={14} y={-112} hand={[4, -LENS - 2]} colour="#e07a5f" icon="community" label="community" delay={-1.2} />
      </g>
    </svg>
  );
}

// ---- Region data packs: the satellites, the climate models, the map and the documents, packed once ----------

const PK: Iso = { k: 14, ox: 280, oy: 300 };
const MOUTH: [number, number] = [280, 222];

function Flying({ x, y, delay, children }: { x: number; y: number; delay: number; children: ReactNode }) {
  return (
    <g className="pk-item" style={{ ["--dx" as string]: `${MOUTH[0] - x}px`, ["--dy" as string]: `${MOUTH[1] - y}px`, animationDelay: `${delay}s` }}>
      <g transform={`translate(${x} ${y})`}>{children}</g>
    </g>
  );
}

export function PackArt() {
  const b = { x: -5, y: -5, w: 10, d: 10, h: 6 };
  const faces = box(PK, b.x, b.y, 0, b.w, b.d, b.h);
  const back = pts(PK, [[b.x, b.y, 0], [b.x + b.w, b.y, 0], [b.x + b.w, b.y, b.h], [b.x, b.y, b.h]]);
  const backL = pts(PK, [[b.x, b.y, 0], [b.x, b.y + b.d, 0], [b.x, b.y + b.d, b.h], [b.x, b.y, b.h]]);
  const floor = pts(PK, [[b.x, b.y, 0.02], [b.x + b.w, b.y, 0.02], [b.x + b.w, b.y + b.d, 0.02], [b.x, b.y + b.d, 0.02]]);
  const flapL = pts(PK, [[b.x, b.y + b.d, b.h], [b.x + b.w, b.y + b.d, b.h], [b.x + b.w, b.y + b.d + 3.2, b.h + 2.6], [b.x, b.y + b.d + 3.2, b.h + 2.6]]);
  const flapR = pts(PK, [[b.x + b.w, b.y, b.h], [b.x + b.w, b.y + b.d, b.h], [b.x + b.w + 3.2, b.y + b.d, b.h + 2.6], [b.x + b.w + 3.2, b.y, b.h + 2.6]]);
  const flapB = pts(PK, [[b.x, b.y, b.h], [b.x + b.w, b.y, b.h], [b.x + b.w, b.y - 3.2, b.h + 2.6], [b.x, b.y - 3.2, b.h + 2.6]]);
  const flapBL = pts(PK, [[b.x, b.y, b.h], [b.x, b.y + b.d, b.h], [b.x - 3.2, b.y + b.d, b.h + 2.6], [b.x - 3.2, b.y, b.h + 2.6]]);
  const [lx, ly] = at(PK, b.x + 1.2, b.y + b.d, 3.6);
  return (
    <svg className="art art-pack" viewBox="0 0 560 500">
      <ellipse cx={280} cy={392} rx={130} ry={24} fill="#1a1d1b" opacity="0.05" />
      {/* the satellite, beaming down */}
      <g className="pk-sat">
        <g transform="translate(96 74) rotate(-18)">
          <rect x={-46} y={-9} width={30} height={18} fill="#3d5a80" stroke="#22324a" strokeWidth="1.2" />
          <rect x={16} y={-9} width={30} height={18} fill="#3d5a80" stroke="#22324a" strokeWidth="1.2" />
          {[-38, -30, -22, 24, 32, 40].map((x) => (
            <line key={x} x1={x} y1={-9} x2={x} y2={9} stroke="#7fa3c7" strokeWidth="0.8" />
          ))}
          <line x1={-16} y1={0} x2={16} y2={0} stroke="#8b93a5" strokeWidth="2" />
          <rect x={-10} y={-12} width={20} height={24} rx={3} fill="#e9ecf2" stroke="#8b93a5" strokeWidth="1.2" />
          <path d="M-6 12 L0 22 L6 12 Z" fill="#c9ced8" />
        </g>
      </g>
      <path className="pk-beam" d="M100 98 L240 196 L318 196 Z" fill="#9fd3e6" opacity="0.18" />
      <ellipse className="pk-glow" cx={MOUTH[0]} cy={MOUTH[1]} rx={96} ry={40} fill="#ffe7a8" />
      {/* inside the box */}
      <polygon points={backL} fill="#b38a5a" />
      <polygon points={back} fill="#a67c4e" />
      <polygon points={floor} fill="#8c6a43" />
      <polygon points={flapB} fill="#c79a66" />
      <polygon points={flapBL} fill="#bb8f5d" />
      {/* what goes in */}
      <Flying x={150} y={150} delay={0}>
        <circle r={20} fill="#9fd3e6" stroke="#2f6f8f" strokeWidth="1.6" />
        <path d="M-20 0 H20 M0 -20 V20 M-14 -12 Q0 -6 14 -12 M-14 12 Q0 6 14 12" fill="none" stroke="#2f6f8f" strokeWidth="1" />
        <path d="M-8 -10 C-2 -14 6 -8 4 -2 C2 4 -8 2 -8 -10 Z" fill="#7cc28a" />
      </Flying>
      <Flying x={430} y={130} delay={0.9}>
        {[[-13, 0, "#4c9ac6"], [13, 0, "#d4543a"], [0, 22, "#f2c94c"]].map(([x, y, fill], i) => (
          <polygon key={i} points={[0, 1, 2, 3, 4, 5].map((k) => `${Number(x) + 13 * Math.cos((Math.PI / 3) * k + Math.PI / 6)},${Number(y) + 13 * Math.sin((Math.PI / 3) * k + Math.PI / 6)}`).join(" ")} fill={String(fill)} stroke="#ffffff" strokeWidth="1.5" />
        ))}
      </Flying>
      <Flying x={470} y={250} delay={1.8}>
        <rect x={-18} y={-23} width={36} height={46} rx={3} fill="#ffffff" stroke="#8b867b" strokeWidth="1.4" />
        {[-14, -8, -2, 4].map((y) => (
          <line key={y} x1={-12} y1={y} x2={12} y2={y} stroke="#b5b0a4" strokeWidth="1.6" />
        ))}
        <circle cx={8} cy={13} r={6} fill="none" stroke="#0e5e52" strokeWidth="1.8" />
        <path d="M5 13 L7.4 15.4 L11 11" fill="none" stroke="#0e5e52" strokeWidth="1.8" />
      </Flying>
      <Flying x={380} y={48} delay={2.7}>
        <rect x={-24} y={-17} width={48} height={34} rx={4} fill="#ffffff" stroke="#8b867b" strokeWidth="1.4" />
        <path d="M-18 10 L-8 4 L0 6 L8 -4 L18 -10" fill="none" stroke="#d4543a" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M-18 12 L-8 8 L0 9 L8 2 L18 -2" fill="none" stroke="#e9a23b" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="3 3" />
      </Flying>
      <Flying x={70} y={268} delay={3.6}>
        <path d="M0 -20 C9 -8 14 0 14 7 A14 14 0 0 1 -14 7 C-14 0 -9 -8 0 -20 Z" fill="#4c9ac6" />
        <ellipse cx={-4} cy={5} rx={3} ry={5} fill="#ffffff" opacity="0.5" />
      </Flying>
      <Flying x={200} y={38} delay={4.5}>
        <path d="M-22 -14 L-6 -18 L8 -12 L22 -16 L22 14 L8 18 L-6 12 L-22 16 Z" fill="#e8f0d8" stroke="#7d8f5a" strokeWidth="1.4" />
        <path d="M-6 -18 L-6 12 M8 -12 L8 18" stroke="#7d8f5a" strokeWidth="1" />
        <path d="M2 -4 C2 -9 9 -9 9 -4 C9 0 5.5 4 5.5 4 C5.5 4 2 0 2 -4 Z" fill="#d4543a" />
      </Flying>
      {/* the front of the box, and its label */}
      <polygon points={faces.left} fill="#d8a970" />
      <polygon points={faces.right} fill="#c0915b" />
      <polygon points={flapL} fill="#e2b67e" />
      <polygon points={flapR} fill="#cfa06a" />
      <polyline points={pts(PK, [[b.x + b.w / 2, b.y + b.d, b.h], [b.x + b.w / 2, b.y + b.d, b.h - 1.6]])} stroke="#b88a52" strokeWidth="5" />
      <g transform={`matrix(0.866 0.5 0 1 ${lx.toFixed(1)} ${ly.toFixed(1)})`}>
        <rect x={0} y={-18} width={112} height={30} rx={3} fill="#f6efe2" stroke="#9c7a4c" strokeWidth="1" />
        <text x={8} y={-3} fontSize="11" fontWeight="600" fontFamily="IBM Plex Mono, monospace" fill="#3b2f1e">
          REGION PACK
        </text>
        <text x={8} y={8} fontSize="7.5" fontFamily="IBM Plex Mono, monospace" fill="#6b5536">
          facts · layers · sources
        </text>
      </g>
    </svg>
  );
}
