import { useCallback, useEffect, useLayoutEffect, useRef } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";
import { NavLink, useLocation } from "react-router-dom";

export type InkNavItem = {
  to: string;
  label: string;
  end?: boolean;
  count?: number;
};

type Box = { left: number; width: number };

function boxOf(el: HTMLElement): Box {
  return { left: el.offsetLeft, width: el.offsetWidth };
}

function place(el: HTMLElement | null, box: Box | null) {
  if (!el) return;
  if (!box) {
    el.style.width = "0px";
    return;
  }
  el.style.left = `${box.left}px`;
  el.style.width = `${box.width}px`;
}

/* Rounded pill nav. A white pill marks the current page and springs to the
   next one on navigation; a translucent "ink" blob follows the pointer,
   stretching across both items before settling on the new one. Both live
   inside the bar (overflow hidden), so nothing leaks outside it. */
export default function InkNav({ items, label }: { items: InkNavItem[]; label: string }) {
  const barRef = useRef<HTMLElement>(null);
  const activeRef = useRef<HTMLSpanElement>(null);
  const inkRef = useRef<HTMLSpanElement>(null);
  const hoverRef = useRef<HTMLElement | null>(null);
  const timerRef = useRef<number>(0);
  const location = useLocation();

  const placeActive = useCallback((animate: boolean) => {
    const bar = barRef.current;
    const pill = activeRef.current;
    if (!bar || !pill) return;
    const current = bar.querySelector<HTMLElement>("a.active");
    if (!animate) pill.style.transition = "none";
    place(pill, current ? boxOf(current) : null);
    if (!animate) {
      void pill.offsetWidth;
      pill.style.transition = "";
    }
    // keep the current page visible when the bar scrolls (narrow screens)
    if (current && bar.scrollWidth > bar.clientWidth) {
      const left = current.offsetLeft - (bar.clientWidth - current.offsetWidth) / 2;
      bar.scrollTo({ left: Math.max(0, left), behavior: animate ? "smooth" : "auto" });
    }
  }, []);

  const first = useRef(true);
  useLayoutEffect(() => {
    placeActive(!first.current);
    first.current = false;
  }, [location.pathname, placeActive]);

  useEffect(() => {
    const bar = barRef.current;
    if (!bar) return;
    // labels change width when fonts finish loading or the language changes
    const observer = new ResizeObserver(() => placeActive(false));
    observer.observe(bar);
    bar.querySelectorAll("a").forEach((a) => observer.observe(a));
    return () => {
      observer.disconnect();
      window.clearTimeout(timerRef.current);
    };
  }, [items, placeActive]);

  const onEnter = (a: HTMLElement) => {
    const ink = inkRef.current;
    const bar = barRef.current;
    if (!ink || !bar) return;
    const to = boxOf(a);
    const from = hoverRef.current;
    window.clearTimeout(timerRef.current);
    if (from && from !== a) {
      const f = boxOf(from);
      const left = Math.min(f.left, to.left);
      const right = Math.max(f.left + f.width, to.left + to.width);
      ink.classList.add("stretch");
      place(ink, { left, width: right - left });
      timerRef.current = window.setTimeout(() => {
        ink.classList.remove("stretch");
        place(ink, to);
      }, 140);
    } else {
      ink.classList.add("stretch");
      place(ink, to);
      void ink.offsetWidth;
      ink.classList.remove("stretch");
    }
    hoverRef.current = a;
    bar.classList.add("hovering");
  };

  const onMove = (a: HTMLElement, e: ReactMouseEvent) => {
    const r = a.getBoundingClientRect();
    const dx = (e.clientX - r.left - r.width / 2) / r.width;
    const dy = (e.clientY - r.top - r.height / 2) / r.height;
    const span = a.firstElementChild as HTMLElement | null;
    if (span) span.style.transform = `translate(${dx * 6}px, ${dy * 4}px)`;
  };

  const onLeaveItem = (a: HTMLElement) => {
    const span = a.firstElementChild as HTMLElement | null;
    if (span) span.style.transform = "";
  };

  return (
    <nav
      ref={barRef}
      className="ink-nav"
      aria-label={label}
      onMouseLeave={() => {
        barRef.current?.classList.remove("hovering");
        hoverRef.current = null;
      }}
    >
      <span ref={activeRef} className="ink-active" aria-hidden="true" />
      <span ref={inkRef} className="ink" aria-hidden="true" />
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) => (isActive ? "active" : "")}
          onMouseEnter={(e) => onEnter(e.currentTarget)}
          onMouseMove={(e) => onMove(e.currentTarget, e)}
          onMouseLeave={(e) => onLeaveItem(e.currentTarget)}
          onFocus={(e) => onEnter(e.currentTarget)}
          onBlur={() => {
            barRef.current?.classList.remove("hovering");
            hoverRef.current = null;
          }}
        >
          <span>
            {item.label}
            {item.count ? <em className="ink-count">{item.count}</em> : null}
          </span>
        </NavLink>
      ))}
    </nav>
  );
}
