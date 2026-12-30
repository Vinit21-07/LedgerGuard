"use client";

import { ExplanationLang } from "@/lib/explanations";

interface LanguageToggleProps {
  value: ExplanationLang;
  onChange: (lang: ExplanationLang) => void;
}

export default function LanguageToggle({ value, onChange }: LanguageToggleProps) {
  return (
    <div
      role="group"
      aria-label="Explanation language"
      className="inline-flex items-center rounded-md border border-slate-300 bg-white p-0.5 text-[11px] font-semibold"
    >
      <button
        type="button"
        onClick={() => onChange("en")}
        className={`rounded px-2 py-0.5 transition-colors ${
          value === "en"
            ? "bg-indigo-700 text-white"
            : "text-slate-600 hover:bg-slate-100"
        }`}
      >
        English
      </button>
      <button
        type="button"
        onClick={() => onChange("hinglish")}
        className={`rounded px-2 py-0.5 transition-colors ${
          value === "hinglish"
            ? "bg-indigo-700 text-white"
            : "text-slate-600 hover:bg-slate-100"
        }`}
      >
        Hinglish
      </button>
    </div>
  );
}
