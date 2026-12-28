"use client";

export default function HeroFallbackIllustration({ compact = false }: { compact?: boolean }) {
  return (
    <div
      className={`relative flex w-full items-center justify-center overflow-hidden rounded-xl border border-white/10 bg-[#0B1026] p-6 ${
        compact ? "h-full min-h-[300px]" : "h-[380px]"
      }`}
      aria-label="Illustration of documents, glass cubes, shield, and orbital rings"
    >
      <div
        className="pointer-events-none absolute -top-16 -left-16 h-56 w-56 rounded-full opacity-25 blur-3xl"
        style={{ background: "#2F6BFF" }}
      />
      <div
        className="pointer-events-none absolute -bottom-16 -right-12 h-56 w-56 rounded-full opacity-25 blur-3xl"
        style={{ background: "#7C4DFF" }}
      />
      <svg
        viewBox="0 0 380 280"
        className="relative h-full w-full max-w-[360px]"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        {/* Orbital rings */}
        <ellipse cx="190" cy="140" rx="145" ry="52" transform="rotate(-14 190 140)" stroke="#22D3EE" strokeOpacity="0.45" strokeWidth="1.5" />
        <ellipse cx="190" cy="140" rx="125" ry="70" transform="rotate(18 190 140)" stroke="#7C4DFF" strokeOpacity="0.4" strokeWidth="1.2" />

        {/* Glass cubes */}
        <rect x="46" y="64" width="32" height="32" rx="6" transform="rotate(-15 46 64)" fill="#2F6BFF" fillOpacity="0.22" stroke="#22D3EE" strokeOpacity="0.7" />
        <rect x="302" y="176" width="28" height="28" rx="6" transform="rotate(20 302 176)" fill="#7C4DFF" fillOpacity="0.24" stroke="#EC4899" strokeOpacity="0.65" />
        <rect x="288" y="54" width="20" height="20" rx="4" transform="rotate(12 288 54)" fill="#22D3EE" fillOpacity="0.2" stroke="#22D3EE" strokeOpacity="0.6" />

        {/* Back document */}
        <rect x="86" y="62" width="124" height="154" rx="8" transform="rotate(-7 86 62)" fill="#162145" stroke="#2F6BFF" strokeOpacity="0.6" />
        {/* Front document */}
        <rect x="132" y="44" width="132" height="168" rx="8" fill="#F8FAFC" stroke="#CBD5E1" strokeWidth="1.2" />
        <rect x="150" y="64" width="62" height="8" rx="2" fill="#0B1026" />
        <rect x="150" y="84" width="94" height="5" rx="2" fill="#CBD5E1" />
        <rect x="150" y="96" width="76" height="5" rx="2" fill="#CBD5E1" />
        <rect x="150" y="114" width="94" height="16" rx="3" fill="#EFF6FF" stroke="#2F6BFF" strokeOpacity="0.4" />
        <rect x="150" y="138" width="94" height="16" rx="3" fill="#FDF2F8" stroke="#EC4899" strokeOpacity="0.45" />
        <rect x="150" y="170" width="54" height="6" rx="2" fill="#94A3B8" />
        <rect x="210" y="170" width="34" height="6" rx="2" fill="#2F6BFF" />

        {/* Shield badge */}
        <path
          d="M250 112 L278 122 V146 C278 164 266 177 250 184 C234 177 222 164 222 146 V122 Z"
          fill="#2F6BFF"
          stroke="#22D3EE"
          strokeWidth="1.5"
        />
        <path d="M239 147 L247 155 L262 138" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />

        {/* Scan line */}
        <rect x="120" y="128" width="156" height="3" rx="1.5" fill="#22D3EE" />
      </svg>
    </div>
  );
}
