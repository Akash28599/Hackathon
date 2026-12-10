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
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <aside className="w-60 shrink-0 bg-slate-950 text-slate-100 flex flex-col border-r border-slate-800">
        <div className="px-5 py-5 flex items-center gap-2.5 border-b border-slate-800">
          <div className="h-9 w-9 rounded-xl bg-violet-600 flex items-center justify-center">
            <Orbit className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-white">Orbit CRM</div>
            <div className="text-xs text-slate-400">Lagos · NGN (₦)</div>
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
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                  active
                    ? "bg-violet-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="p-4 border-t border-slate-800 space-y-1.5 text-xs text-slate-400">
          <div className="flex items-center gap-2 text-emerald-400 font-medium">
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
            PostgreSQL Synced
          </div>
          <div>Nigerian B2B Revenue Suite</div>
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <header className="bg-white border-b border-slate-200 px-8 py-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
            <p className="text-sm text-slate-500 mt-0.5">{subtitle}</p>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="inline-flex items-center rounded-full bg-violet-50 px-3 py-1 text-xs font-medium text-violet-700 border border-violet-200">
              Live Database
            </span>
            <span className="inline-flex items-center rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 border border-emerald-200">
              NGN Default · Africa/Lagos
            </span>
          </div>
        </header>
        <div className="p-8">{children}</div>
      </main>
    </div>
  );
}
