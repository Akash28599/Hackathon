"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Compass, Headphones, Sparkles, Users } from "lucide-react";

const LINKS = [
  { href: "/", label: "Demo", icon: Sparkles },
  { href: "/setup", label: "Setup", icon: Compass },
  { href: "/team", label: "Team Console", icon: Users },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
];

export function AppNav() {
  const pathname = usePathname();
  return (
    <header className="border-b border-white/10 bg-[#171717]/90 backdrop-blur-md sticky top-0 z-40 no-print">
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="h-8 w-8 rounded-full bg-gradient-to-br from-[#A66BFF] to-[#FFF21A] flex items-center justify-center shadow-lg shadow-[#A66BFF]/25">
            <Headphones className="h-4 w-4 text-[#171717]" />
          </span>
          <span className="font-semibold tracking-tight text-white text-lg">MetaMate</span>
          <span className="hidden sm:inline-block text-[11px] px-2.5 py-0.5 rounded-full bg-[#A66BFF]/15 text-[#A66BFF] border border-[#A66BFF]/35 font-medium">
            AI Sales Team
          </span>
        </Link>

        <nav className="flex items-center gap-1.5">
          {LINKS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`px-3.5 py-2 rounded-lg text-sm font-medium flex items-center gap-2 transition ${
                  active
                    ? "bg-[#FFF21A] text-[#171717] font-semibold"
                    : "text-zinc-400 hover:text-white hover:bg-white/5"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
