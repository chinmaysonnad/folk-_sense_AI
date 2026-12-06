import type { CSSProperties, ReactElement } from "react";

/* Low-opacity botanical drawings that sit behind the page content.
   Purely decorative: aria-hidden, pointer-events off, motion stops under
   prefers-reduced-motion (see .botanic in styles.css). */

function Leaf() {
  return (
    <svg viewBox="0 0 100 160" aria-hidden="true">
      <path d="M50 4C86 40 92 98 50 156C8 98 14 40 50 4Z" fill="currentColor" />
      <path
        d="M50 18V150M50 52l-18-14M50 52l18-14M50 80l-22-16M50 80l22-16M50 108l-20-15M50 108l20-15"
        stroke="#0e1a12"
        strokeWidth="2.2"
        fill="none"
        opacity=".5"
      />
    </svg>
  );
}

function Branch() {
  return (
    <svg viewBox="0 0 220 320" aria-hidden="true">
      <path
        d="M110 316C104 240 112 160 128 70C132 46 140 22 152 6"
        stroke="currentColor"
        strokeWidth="4"
        fill="none"
        strokeLinecap="round"
      />
      <g fill="currentColor">
        <path d="M112 250c-34-6-58-26-66-54 30 2 56 20 66 54z" />
        <path d="M114 215c30-14 60-12 82 6-26 16-56 16-82-6z" />
        <path d="M118 170c-32-10-52-34-54-62 28 8 50 30 54 62z" />
        <path d="M122 132c26-20 56-24 80-12-22 22-52 26-80 12z" />
        <path d="M128 92c-26-14-40-38-38-62 24 10 40 34 38 62z" />
        <path d="M136 58c20-20 44-28 66-22-16 22-40 30-66 22z" />
      </g>
    </svg>
  );
}

function Wheat() {
  return (
    <svg viewBox="0 0 80 320" aria-hidden="true">
      <path d="M40 318V60" stroke="currentColor" strokeWidth="3" fill="none" />
      <g fill="currentColor">
        {[70, 96, 122, 148].map((y) => (
          <g key={y}>
            <ellipse cx="31" cy={y} rx="7" ry="14" transform={`rotate(-24 31 ${y})`} />
            <ellipse cx="49" cy={y} rx="7" ry="14" transform={`rotate(24 49 ${y})`} />
          </g>
        ))}
        <ellipse cx="40" cy="48" rx="6" ry="14" />
        <path d="M40 230c-18-6-30-22-32-40 16 4 28 18 32 40zM40 260c18-6 30-22 32-40-16 4-28 18-32 40z" />
      </g>
    </svg>
  );
}

function Sprout() {
  return (
    <svg viewBox="0 0 160 160" aria-hidden="true">
      <path d="M80 156V70" stroke="currentColor" strokeWidth="4" fill="none" strokeLinecap="round" />
      <path
        fill="currentColor"
        d="M80 78C78 40 50 18 12 20c4 38 30 60 68 58zM80 92c4-34 30-54 66-52-6 34-30 54-66 52z"
      />
    </svg>
  );
}

type Spot = {
  Shape: () => ReactElement;
  style: Record<string, string | number>;
  float?: "" | "slow";
};

const SPOTS: Spot[] = [
  { Shape: Branch, float: "", style: { "--rot": "-18deg", width: 230, height: 330, right: -50, top: 40, opacity: 0.07 } },
  { Shape: Wheat, style: { width: 70, height: 280, left: -18, top: 260, opacity: 0.07, transform: "rotate(8deg)" } },
  { Shape: Leaf, float: "slow", style: { "--rot": "14deg", width: 90, height: 150, left: "44%", top: 640, opacity: 0.06 } },
  { Shape: Sprout, float: "", style: { "--rot": "24deg", width: 150, height: 150, left: -30, top: 940, opacity: 0.07 } },
  { Shape: Branch, style: { width: 210, height: 300, right: -60, top: 1220, opacity: 0.07, transform: "rotate(-160deg)" } },
  { Shape: Leaf, float: "slow", style: { "--rot": "-22deg", width: 80, height: 130, right: "12%", top: 1700, opacity: 0.05 } },
  { Shape: Wheat, style: { width: 60, height: 240, left: -10, top: 2050, opacity: 0.06, transform: "rotate(-6deg)" } },
];

export default function Botanicals() {
  return (
    <div className="botanicals" aria-hidden="true">
      {SPOTS.map(({ Shape, style, float }, i) => (
        <div
          key={i}
          className={`botanic${float !== undefined ? ` float ${float}` : ""}`}
          style={style as CSSProperties}
        >
          <Shape />
        </div>
      ))}
    </div>
  );
}
