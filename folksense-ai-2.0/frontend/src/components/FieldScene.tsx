import { useEffect, useRef } from "react";

/* A wheat field drawn on a canvas: sky and soft clouds behind out-of-focus
   rows, with a few sharp stalks on the right. "hero" fills the first screen;
   "footer" is a low silhouette that closes every page. Deterministic (seeded)
   so it looks the same on every visit. */

type Layer = {
  n: number;
  base: number;
  len: number;
  blur: number;
  c: [number, number, number];
  a: number;
  lw: number;
  head: number;
  g: number;
  right?: boolean;
};

const HERO: Layer[] = [
  { n: 560, base: 0.62, len: 0.1, blur: 5, c: [105, 135, 70], a: 0.9, lw: 1.2, head: 0.22, g: 3 },
  { n: 220, base: 0.78, len: 0.22, blur: 3, c: [85, 118, 55], a: 0.9, lw: 1.2, head: 0.22, g: 3 },
  { n: 16, base: 1.04, len: 0.62, blur: 1, c: [140, 170, 90], a: 0.9, lw: 3, head: 0.28, g: 7, right: true },
];

const FOOTER: Layer[] = [
  { n: 260, base: 0.9, len: 0.55, blur: 3, c: [40, 70, 40], a: 0.55, lw: 1.4, head: 0.25, g: 3 },
  { n: 90, base: 1.0, len: 0.8, blur: 1, c: [70, 100, 55], a: 0.5, lw: 2, head: 0.26, g: 4 },
];

/* Each layer is drawn sharp on a scratch canvas and blurred once when it is
   copied across. Blurring every stalk separately (thousands of filtered
   draws) froze the page for seconds on ordinary laptops and phones. */
function draw(canvas: HTMLCanvasElement, variant: "hero" | "footer") {
  const out = canvas.getContext("2d");
  if (!out) return;
  const d = Math.min(window.devicePixelRatio || 1, 1.5);
  const w = (canvas.width = Math.max(1, Math.round(canvas.offsetWidth * d)));
  const h = (canvas.height = Math.max(1, Math.round(canvas.offsetHeight * d)));
  const scratch = document.createElement("canvas");
  scratch.width = w;
  scratch.height = h;
  const ctx = scratch.getContext("2d");
  if (!ctx) return;
  const flush = (blur: number) => {
    out.filter = blur > 0 ? `blur(${blur}px)` : "none";
    out.drawImage(scratch, 0, 0);
    out.filter = "none";
    ctx.clearRect(0, 0, w, h);
  };
  let seed = variant === "hero" ? 7 : 11;
  const r = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

  if (variant === "hero") {
    for (let i = 0; i < 16; i += 1) {
      const x = r() * w;
      const y = r() * h * 0.38;
      const s = 60 + r() * 150;
      ctx.fillStyle = `rgba(255,255,255,${0.35 + r() * 0.35})`;
      ctx.beginPath();
      ctx.ellipse(x, y, s * d, s * 0.4 * d, 0, 0, 7);
      ctx.fill();
    }
    flush(30 * d);
  }

  for (const L of variant === "hero" ? HERO : FOOTER) {
    const [cr, cg, cb] = L.c;
    for (let i = 0; i < L.n; i += 1) {
      const x = L.right ? w * (0.52 + r() * 0.48) : r() * w;
      const y = h * L.base + r() * h * 0.1;
      const len = h * L.len * (0.6 + r() * 0.5);
      const sway = (r() - 0.5) * len * 0.15;
      ctx.strokeStyle = `rgba(${cr},${cg},${cb},${L.a})`;
      ctx.lineWidth = L.lw * d;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.quadraticCurveTo(x + sway * 0.3, y - len * 0.5, x + sway, y - len);
      ctx.stroke();
      const head = len * L.head;
      const gx = x + sway;
      const gy = y - len;
      ctx.fillStyle = `rgba(${cr + 30},${cg + 40},${cb + 20},${L.a})`;
      for (let k = 0; k < 12; k += 1) {
        const t = k / 12;
        const px = gx + sway * 0.05 * t;
        const py = gy + head * t;
        const sz = L.g * d * (1 - t * 0.3);
        ctx.beginPath();
        ctx.ellipse(px - sz * 0.7, py, sz * 0.55, sz, -0.5, 0, 7);
        ctx.fill();
        ctx.beginPath();
        ctx.ellipse(px + sz * 0.7, py, sz * 0.55, sz, 0.5, 0, 7);
        ctx.fill();
      }
    }
    flush(L.blur * d);
  }
}

export default function FieldScene({ variant }: { variant: "hero" | "footer" }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    let frame = 0;
    let lastW = 0;
    const redraw = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        // Height changes alone (mobile URL bar) do not need a redraw.
        if (canvas.offsetWidth === lastW && lastW !== 0) return;
        lastW = canvas.offsetWidth;
        draw(canvas, variant);
      });
    };
    redraw();
    const observer = new ResizeObserver(redraw);
    observer.observe(canvas);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [variant]);
  return <canvas ref={ref} className={`field-scene field-scene-${variant}`} aria-hidden="true" />;
}
