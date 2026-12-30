import { useId } from "react";

interface LogoProps {
  variant?: "dark" | "light";
  subtitle?: string;
  size?: "md" | "sm";
}

export function LogoMark({ size = 40 }: { size?: number }) {
  const rawId = useId();
  const gradId = `lg-${rawId.replace(/:/g, "")}`;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="shrink-0"
      aria-hidden="true"
    >
      <defs>
        <linearGradient
          id={gradId}
          x1="7"
          y1="4"
          x2="41"
          y2="44"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#2F6BFF" />
          <stop offset="1" stopColor="#7C4DFF" />
        </linearGradient>
      </defs>
      <path
        d="M24 3L42 10V22C42 33.5 34.5 41.5 24 45C13.5 41.5 6 33.5 6 22V10L24 3Z"
        fill={`url(#${gradId})`}
      />
      <path
        d="M15 16H33M15 22H25"
        stroke="white"
        strokeOpacity="0.6"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M17 30L22 35L33 23"
        stroke="white"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function Logo({
  variant = "dark",
  subtitle = "Parakho, phir pay karo",
  size = "md",
}: LogoProps) {
  const isDark = variant === "dark";
  const markSize = size === "sm" ? 32 : 40;
  const textSize = size === "sm" ? "text-[18px]" : "text-[21px]";

  return (
    <div className="flex flex-col">
      <div className="flex items-center gap-3">
        <LogoMark size={markSize} />
        <span
          className={`${textSize} font-bold leading-none tracking-[-0.02em]`}
        >
          <span className={isDark ? "text-white" : "text-[#0B1026]"}>
            Pay
          </span>
          <span className={isDark ? "text-[#22D3EE]" : "text-[#2F6BFF]"}>
            Parakh
          </span>
        </span>
      </div>
      {subtitle && (
        <span
          className={`mt-1.5 text-center text-[10px] leading-tight ${
            isDark ? "text-slate-400" : "text-slate-500"
          }`}
        >
          {subtitle}
        </span>
      )}
    </div>
  );
}
