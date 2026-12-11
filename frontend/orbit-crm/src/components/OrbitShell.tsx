"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Kanban, LayoutDashboard, Orbit, Settings, Users } from "lucide-react";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", testid: "nav-dashboard", icon: LayoutDashboard },
  { href: "/leads", label: "Leads", testid: "nav-leads", icon: Users },
  { href: "/deals", label: "Deals", testid: "nav-deals", icon: Kanban },
  { href: "/reports", label: "Reports", testid: "nav-reports", icon: BarChart3 },
  { href: "/settings", label: "Settings", testid: "nav-settings", icon: Settings },
];

export function OrbitShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();

  return (
    <div className="min-h-screen flex bg-[#FFFEFA] text-[#171638]">
      <aside className="w-60 shrink-0 bg-white text-[#171638] flex flex-col border-r border-[#E9D5FF]">
        <div className="px-5 py-5 flex items-center gap-2.5 border-b border-[#E9D5FF]/70">
          <div className="h-9 w-9 rounded-xl bg-[#702CF5] flex items-center justify-center shadow-sm shadow-[#702CF5]/25">
            <Orbit className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-bold tracking-tight text-[#171638]">Orbit CRM</div>
            <div className="text-xs text-[#525072]">Lagos · NGN (₦)</div>
          </div>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                data-testid={item.testid}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold transition ${
                  active
                    ? "bg-[#702CF5] text-white shadow-sm shadow-[#702CF5]/25"
                    : "text-[#525072] hover:bg-[#F8F5FF] hover:text-[#171638]"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="p-4 border-t border-[#E9D5FF]/70 space-y-1.5 text-xs text-[#525072]">
          <div className="flex items-center gap-2 text-emerald-700 font-semibold">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            PostgreSQL Synced
          </div>
          <div>Nigerian B2B Revenue Suite</div>
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <header className="bg-white/95 backdrop-blur-md border-b border-[#E9D5FF]/80 px-8 py-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-[#171638]">{title}</h1>
            <p className="text-sm text-[#525072] mt-0.5">{subtitle}</p>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="inline-flex items-center rounded-full bg-[#E9D5FF]/60 px-3 py-1 text-xs font-semibold text-[#702CF5] border border-[#E9D5FF]">
              Live Database
            </span>
            <span className="inline-flex items-center rounded-full bg-[#FFD21F]/30 px-3 py-1 text-xs font-semibold text-[#171638] border border-[#FFD21F]">
              NGN Default · Africa/Lagos
            </span>
          </div>
        </header>
        <div className="p-8">{children}</div>
      </main>
    </div>
  );
}
