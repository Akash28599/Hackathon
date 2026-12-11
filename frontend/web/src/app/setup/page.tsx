"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  Compass,
  ExternalLink,
  KeyRound,
  Play,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  Users,
  Waypoints,
} from "lucide-react";
import { AppNav } from "@/components/AppNav";
import { KnowledgeGraph3D, type GraphNode } from "@/components/graph/KnowledgeGraph3D";
import { adminWsUrl, apiFetch } from "@/lib/api";

interface EditableTeamMember {
  id?: string;
  name: string;
  role: string;
  email: string;
  calendar_id: string;
  slack_handle: string;
  is_available: boolean;
}

interface SetupPayload {
  product: { name: string; url: string; demo_user: string; demo_pass_masked: string };
  product_map: Record<string, unknown>;
  version: number;
  team_members: EditableTeamMember[];
  routing_rules: Array<{ id: string; topic: string; role: string; team_member_id: string | null }>;
  integrations: {
    mock_mode: string;
    mocked: Record<string, boolean>;
    google_calendar_configured: boolean;
  };
}

export default function SetupPage() {
  const router = useRouter();
  const [setup, setSetup] = useState<SetupPayload | null>(null);
  const [crawlUrl, setCrawlUrl] = useState("http://localhost:3001");
  const [productName, setProductName] = useState("Orbit CRM");
  const [crawling, setCrawling] = useState(false);
  const [launchingSite, setLaunchingSite] = useState(false);
  const [crawlStatus, setCrawlStatus] = useState("");
  const [livePages, setLivePages] = useState<Array<{ path: string; title: string; purpose?: string }>>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [mapDraft, setMapDraft] = useState("");
  const [demoUser, setDemoUser] = useState("");
  const [demoPass, setDemoPass] = useState("");
  const [teamDraft, setTeamDraft] = useState<EditableTeamMember[]>([]);
  const [savingTeam, setSavingTeam] = useState(false);
  const [saveToast, setSaveToast] = useState("");

  async function loadSetup() {
    const res = await apiFetch<SetupPayload>("/api/setup");
    setSetup(res);
    setCrawlUrl(res.product.url || "http://localhost:3001");
    setProductName(res.product.name || "Orbit CRM");
    setDemoUser(res.product.demo_user || "");
    setMapDraft(JSON.stringify(res.product_map, null, 2));
    setTeamDraft(
      (res.team_members || []).map((m) => ({
        ...m,
        calendar_id: m.calendar_id || m.email || "",
        is_available: m.is_available !== false,
      }))
    );
  }

  useEffect(() => {
    void loadSetup();
  }, []);

  function startLiveCrawl() {
    setCrawling(true);
    setLivePages([]);
    setCrawlStatus("Launching Scout headless browser...");
    const ws = new WebSocket(adminWsUrl("/ws/setup/crawl"));
    ws.onopen = () => {
      ws.send(JSON.stringify({ url: crawlUrl, product_name: productName }));
    };
    ws.onmessage = (evt) => {
      const msg = JSON.parse(evt.data as string) as {
        type: string;
        page?: { path: string; title: string; purpose?: string };
        count?: number;
        pages_count?: number;
        features_count?: number;
        product_map?: Record<string, unknown>;
        error?: string;
      };
      if (msg.type === "crawl.progress" && msg.page) {
        const foundPage = msg.page;
        setLivePages((prev) => [...prev, foundPage]);
        setCrawlStatus(`Found ${msg.count ?? 0} pages so far...`);
      } else if (msg.type === "crawl.complete" && msg.product_map) {
        setCrawlStatus(
          `Crawl complete — Found ${msg.pages_count ?? 0} pages, ${msg.features_count ?? 0} features.`
        );
        setMapDraft(JSON.stringify(msg.product_map, null, 2));
        setCrawling(false);
        void loadSetup();
        ws.close();
      } else if (msg.type === "crawl.error") {
        setCrawlStatus(`Crawl error: ${msg.error}`);
        setCrawling(false);
        ws.close();
      }
    };
    ws.onerror = () => {
      setCrawlStatus("WebSocket crawl failed — running REST crawl fallback");
      void apiFetch<{ pages_count: number; features_count: number; product_map: Record<string, unknown> }>(
        "/api/setup/crawl",
        {
          method: "POST",
          body: JSON.stringify({ url: crawlUrl, product_name: productName }),
        }
      )
        .then((res) => {
          setCrawlStatus(`Found ${res.pages_count} pages, ${res.features_count} features.`);
          setMapDraft(JSON.stringify(res.product_map, null, 2));
          void loadSetup();
        })
        .finally(() => setCrawling(false));
    };
  }

  async function saveMap() {
    const parsed = JSON.parse(mapDraft) as Record<string, unknown>;
    await apiFetch("/api/setup/product-map", {
      method: "PUT",
      body: JSON.stringify({ map_json: parsed }),
    });
    setSaveToast("Saved new product map version");
    await loadSetup();
    setTimeout(() => setSaveToast(""), 2500);
  }

  async function saveCredentials(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/setup/credentials", {
      method: "PUT",
      body: JSON.stringify({ url: crawlUrl, demo_user: demoUser, demo_pass: demoPass }),
    });
    setDemoPass("");
    setSaveToast("Credentials updated server-side (masked)");
    await loadSetup();
    setTimeout(() => setSaveToast(""), 2500);
  }

  async function launchDemoOnUrl() {
    if (launchingSite || !crawlUrl.trim()) return;
    setLaunchingSite(true);
    try {
      const res = await apiFetch<{ call_id: string }>("/api/calls", {
        method: "POST",
        body: JSON.stringify({
          prospect_name: "Demo Guest",
          prospect_company: productName || "Website Review",
          team_size: 10,
          language: "en-IN",
          target_url: crawlUrl.trim(),
          product_name: productName.trim(),
          start_browser: true,
        }),
      });
      router.push(`/call/${res.call_id}`);
    } finally {
      setLaunchingSite(false);
    }
  }

  async function restoreOrbitDefault() {
    await apiFetch("/api/setup/restore-orbit", { method: "POST" });
    setSaveToast("Restored Orbit CRM default product map");
    await loadSetup();
    setTimeout(() => setSaveToast(""), 2500);
  }

  async function saveTeamRoster() {
    setSavingTeam(true);
    try {
      await apiFetch("/api/setup/team", {
        method: "PUT",
        body: JSON.stringify({ members: teamDraft }),
      });
      setSaveToast("Saved Team Roster & Calendar IDs to PostgreSQL");
      await loadSetup();
      setTimeout(() => setSaveToast(""), 3000);
    } finally {
      setSavingTeam(false);
    }
  }

  function addTeamMemberRow() {
    setTeamDraft((prev) => [
      ...prev,
      {
        name: "",
        role: "sales,marketing",
        email: "",
        calendar_id: "",
        slack_handle: "",
        is_available: true,
      },
    ]);
  }

  return (
    <div className="min-h-screen bg-[#171717] text-zinc-100">
      <AppNav />

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-white flex items-center gap-2">
              <Compass className="h-6 w-6 text-violet-400" />
              Zero-Setup Product Intelligence
            </h1>
            <p className="text-sm text-zinc-400 mt-1">
              Paste your product URL — Scout crawls pages, builds the 3D knowledge graph, and updates
              MetaMate&apos;s demo map automatically.
            </p>
          </div>
          {saveToast && (
            <span className="px-3.5 py-1.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {saveToast}
            </span>
          )}
        </div>

        {/* Crawler bar */}
        <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 flex flex-wrap items-end gap-4">
          <div className="flex-1 min-w-[260px]">
            <label className="block text-xs text-zinc-400 mb-1">Product URL</label>
            <input
              data-testid="setup-crawl-url"
              value={crawlUrl}
              onChange={(e) => setCrawlUrl(e.target.value)}
              className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white"
            />
          </div>
          <div className="w-52">
            <label className="block text-xs text-zinc-400 mb-1">Product Name</label>
            <input
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3.5 py-2.5 text-sm text-white"
            />
          </div>
          <button
            type="button"
            disabled={crawling}
            onClick={startLiveCrawl}
            data-testid="setup-crawl-btn"
            className="rounded-xl bg-[#FFF21A] hover:bg-[#f2e400] px-5 py-2.5 text-sm font-bold text-[#171717] flex items-center gap-2 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {crawling ? "Crawling..." : "Crawl & Build Map"}
          </button>
          <button
            type="button"
            disabled={launchingSite}
            onClick={() => void launchDemoOnUrl()}
            data-testid="setup-launch-demo-btn"
            className="rounded-xl bg-violet-600 hover:bg-violet-500 px-4 py-2.5 text-sm font-semibold text-white flex items-center gap-1.5 disabled:opacity-60"
          >
            <ExternalLink className="h-4 w-4" />
            {launchingSite ? "Launching..." : "Demo This URL"}
          </button>
          <button
            type="button"
            onClick={() => void restoreOrbitDefault()}
            className="rounded-xl bg-zinc-800 hover:bg-zinc-700 px-3.5 py-2.5 text-xs font-medium text-zinc-200 flex items-center gap-1.5"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Restore Orbit CRM
          </button>
          {crawlStatus && <div className="w-full text-xs text-teal-300">{crawlStatus}</div>}
        </div>

        {/* 3D Knowledge Graph + Node Inspector */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8">
            {setup && (
              <KnowledgeGraph3D
                productMap={setup.product_map}
                livePages={livePages}
                onSelectNode={(n) => setSelectedNode(n)}
              />
            )}
          </div>

          <div className="lg:col-span-4 rounded-2xl bg-zinc-900 border border-zinc-800 p-5 flex flex-col justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white mb-2 flex items-center gap-2">
                <Waypoints className="h-4 w-4 text-sky-400" />
                Node Inspector
              </h2>
              {selectedNode ? (
                <div className="space-y-2 text-xs">
                  <div className="text-base font-semibold text-violet-300">{selectedNode.name}</div>
                  <div className="uppercase tracking-wider text-[10px] text-zinc-400">
                    Type: {selectedNode.kind}
                  </div>
                  <pre className="rounded-xl bg-zinc-950 border border-zinc-800 p-3 text-[11px] text-zinc-300 overflow-x-auto max-h-72">
                    {JSON.stringify(selectedNode.meta ?? {}, null, 2)}
                  </pre>
                </div>
              ) : (
                <p className="text-xs text-zinc-400">
                  Click any node in the 3D knowledge graph to inspect discovered pages, benefits, and
                  Playwright steps.
                </p>
              )}
            </div>

            <div className="border-t border-zinc-800 pt-4 mt-4 space-y-2 text-xs">
              <div className="font-medium text-zinc-300">Integration Status</div>
              {setup && (
                <div className="flex flex-wrap gap-2">
                  {Object.entries(setup.integrations.mocked).map(([k, isMock]) => (
                    <span
                      key={k}
                      className={`px-2.5 py-1 rounded-full border ${
                        isMock
                          ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
                          : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                      }`}
                    >
                      {k}: {isMock ? "mock" : "live"}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Product Map Editor + Credentials + Routing */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">
                Active Product Map (v{setup?.version ?? 1})
              </h2>
              <button
                type="button"
                onClick={() => void saveMap()}
                className="rounded-lg bg-zinc-800 hover:bg-zinc-700 px-3 py-1.5 text-xs font-medium text-white flex items-center gap-1.5"
              >
                <Save className="h-3.5 w-3.5" />
                Save Map
              </button>
            </div>
            <textarea
              value={mapDraft}
              onChange={(e) => setMapDraft(e.target.value)}
              rows={14}
              className="w-full rounded-xl bg-zinc-950 border border-zinc-800 p-3 font-mono text-xs text-zinc-300 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div className="lg:col-span-5 space-y-6">
            <form
              onSubmit={(e) => void saveCredentials(e)}
              className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-3"
            >
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-emerald-400" />
                Demo Credentials (Server-side only)
              </h2>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Demo User</label>
                <input
                  value={demoUser}
                  onChange={(e) => setDemoUser(e.target.value)}
                  className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">
                  Demo Password ({setup?.product.demo_pass_masked || "not set"})
                </label>
                <input
                  type="password"
                  value={demoPass}
                  onChange={(e) => setDemoPass(e.target.value)}
                  placeholder="Leave blank to keep existing server password"
                  className="w-full rounded-xl bg-zinc-950 border border-zinc-800 px-3 py-2 text-xs text-white"
                />
              </div>
              <button
                type="submit"
                className="rounded-lg bg-zinc-800 hover:bg-zinc-700 px-3.5 py-2 text-xs font-medium text-white"
              >
                Update Server Credentials
              </button>
            </form>

            <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Human Handoff Routing Rules</h2>
              <div className="space-y-2 text-xs">
                {setup?.routing_rules.map((r) => {
                  const member = setup.team_members.find((m) => m.id === r.team_member_id);
                  return (
                    <div
                      key={r.id}
                      className="rounded-xl bg-zinc-950 border border-zinc-800 px-3 py-2.5 flex items-center justify-between"
                    >
                      <div>
                        <div className="font-medium text-zinc-200">{r.topic}</div>
                        <div className="text-zinc-500">Role: {r.role}</div>
                      </div>
                      <span className="text-teal-300 font-medium">{member?.name || r.role}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>

        {/* Team Roster & Multi-Candidate Calendar Configuration */}
        <div className="rounded-2xl bg-zinc-900 border border-zinc-800 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <Users className="h-4 w-4 text-teal-400" />
                Team Roster & Calendar Schedule (Sales · Marketing · BA)
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                MetaMate checks all matching teammates&apos; calendars and rings whoever is free right
                now. Set real emails/Calendar IDs or toggle Free/Busy live.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={addTeamMemberRow}
                className="rounded-lg bg-zinc-800 hover:bg-zinc-700 px-3 py-1.5 text-xs font-medium text-white flex items-center gap-1"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Teammate
              </button>
              <button
                type="button"
                disabled={savingTeam}
                data-testid="setup-save-team-btn"
                onClick={() => void saveTeamRoster()}
                className="rounded-lg bg-teal-600 hover:bg-teal-500 px-4 py-1.5 text-xs font-semibold text-white flex items-center gap-1.5 disabled:opacity-60"
              >
                <Save className="h-3.5 w-3.5" />
                {savingTeam ? "Saving..." : "Save Team Roster"}
              </button>
            </div>
          </div>

          <div className="space-y-2.5 overflow-x-auto">
            {teamDraft.map((m, idx) => (
              <div
                key={m.id || `new-${idx}`}
                className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center rounded-xl bg-zinc-950 border border-zinc-800 p-3 text-xs"
              >
                <input
                  value={m.name}
                  placeholder="Name (e.g. Mrunali)"
                  onChange={(e) =>
                    setTeamDraft((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, name: e.target.value } : row))
                    )
                  }
                  className="md:col-span-2 rounded-lg bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-white"
                />
                <input
                  value={m.role}
                  placeholder="Roles (sales,marketing,ba)"
                  onChange={(e) =>
                    setTeamDraft((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, role: e.target.value } : row))
                    )
                  }
                  className="md:col-span-2 rounded-lg bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-zinc-200"
                />
                <input
                  value={m.email}
                  placeholder="Email (name@company.com)"
                  onChange={(e) =>
                    setTeamDraft((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, email: e.target.value } : row))
                    )
                  }
                  className="md:col-span-3 rounded-lg bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-zinc-200"
                />
                <input
                  value={m.calendar_id}
                  placeholder="Google Calendar ID"
                  onChange={(e) =>
                    setTeamDraft((prev) =>
                      prev.map((row, i) =>
                        i === idx ? { ...row, calendar_id: e.target.value } : row
                      )
                    )
                  }
                  className="md:col-span-3 rounded-lg bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-zinc-300"
                />
                <div className="md:col-span-2 flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setTeamDraft((prev) =>
                        prev.map((row, i) =>
                          i === idx ? { ...row, is_available: !row.is_available } : row
                        )
                      )
                    }
                    className={`px-2.5 py-1 rounded-full font-medium border ${
                      m.is_available
                        ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                        : "bg-amber-500/15 border-amber-500/40 text-amber-300"
                    }`}
                  >
                    {m.is_available ? "Free Now" : "Busy"}
                  </button>
                  <button
                    type="button"
                    aria-label={`Remove ${m.name || "member"}`}
                    onClick={() => setTeamDraft((prev) => prev.filter((_, i) => i !== idx))}
                    className="p-1.5 rounded-lg text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}
