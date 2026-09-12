"use client";

import { motion } from "motion/react";
import type { CSSProperties } from "react";

interface SpotlightProps {
  className?: string;
  fill?: string;
}

export function Spotlight({ className = "", fill = "white" }: SpotlightProps) {
  return (
    <motion.svg
      className={`pointer-events-none absolute z-0 h-[170%] w-[130%] -translate-x-1/2 -translate-y-1/2 opacity-0 blur-[1px] motion-safe:animate-[spotlight-fade_1.8s_ease-out_0.2s_forwards] ${className}`}
      style={{ "--spotlight-fill": fill } as CSSProperties}
      viewBox="0 0 1280 720"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <g filter="url(#spotlight-blur)">
        <ellipse cx="640" cy="170" rx="340" ry="170" fill="url(#spotlight-gradient)" />
      </g>
      <defs>
        <filter id="spotlight-blur" x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="28" />
        </filter>
        <radialGradient id="spotlight-gradient" cx="0" cy="0" r="1" gradientTransform="translate(640 170) rotate(90) scale(170 340)">
          <stop stopColor="var(--spotlight-fill)" stopOpacity="0.28" />
          <stop offset="1" stopColor="var(--spotlight-fill)" stopOpacity="0" />
        </radialGradient>
      </defs>
    </motion.svg>
  );
}
