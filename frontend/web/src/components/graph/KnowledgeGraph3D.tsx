"use client";

import dynamic from "next/dynamic";
import { useMemo } from "react";

const ForceGraph3D = dynamic(() => import("react-force-graph-3d"), {
  ssr: false,
  loading: () => (
    <div className="h-full w-full flex items-center justify-center text-sm text-[#525072]">
      Loading 3D Knowledge Graph...
    </div>
  ),
});

export interface GraphNode {
  id: string;
  name: string;
  kind: "product" | "page" | "feature";
  color: string;
  val: number;
  meta?: Record<string, unknown>;
}

export function KnowledgeGraph3D({
  productMap,
  livePages = [],
  onSelectNode,
}: {
  productMap: Record<string, unknown>;
  livePages?: Array<{ path: string; title: string; purpose?: string }>;
  onSelectNode?: (node: GraphNode) => void;
}) {
  const graphData = useMemo(() => {
    const productName = String(productMap.product ?? "Orbit CRM");
    const pages = (
      livePages.length > 0
        ? livePages
        : ((productMap.pages as Array<{ path: string; title: string; purpose?: string }>) ?? [])
    );
    const features =
      (productMap.features as Array<{
        id: string;
        name: string;
        page: string;
        description?: string;
        benefit?: string;
        steps?: Array<Record<string, unknown>>;
        safe?: boolean;
      }>) ?? [];

    const nodes: GraphNode[] = [
      {
        id: "root-product",
        name: productName,
        kind: "product",
        color: "#702CF5",
        val: 16,
        meta: { summary: productMap.summary },
      },
    ];
    const links: Array<{ source: string; target: string }> = [];

    for (const p of pages) {
      const pid = `page:${p.path}`;
      nodes.push({
        id: pid,
        name: `${p.title} (${p.path})`,
        kind: "page",
        color: "#FFD21F",
        val: 10,
        meta: p as unknown as Record<string, unknown>,
      });
      links.push({ source: "root-product", target: pid });
    }

    for (const f of features) {
      const fid = `feature:${f.id}`;
      nodes.push({
        id: fid,
        name: f.name,
        kind: "feature",
        color: f.safe === false ? "#E11D48" : "#10B981",
        val: 7,
        meta: f as unknown as Record<string, unknown>,
      });
      const parentPage = `page:${f.page}`;
      const hasPage = nodes.some((n) => n.id === parentPage);
      links.push({
        source: hasPage ? parentPage : "root-product",
        target: fid,
      });
    }

    return { nodes, links };
  }, [productMap, livePages]);

  return (
    <div className="relative h-[420px] w-full rounded-2xl overflow-hidden border border-[#E9D5FF] bg-[#F5F2FF]">
      <ForceGraph3D
        graphData={graphData}
        backgroundColor="#F5F2FF"
        nodeLabel="name"
        nodeColor="color"
        nodeVal="val"
        linkColor={() => "#C4B5FD"}
        linkWidth={1.4}
        onNodeClick={(node) => {
          if (onSelectNode) {
            onSelectNode(node as unknown as GraphNode);
          }
        }}
      />
      <div className="absolute bottom-3 left-3 flex items-center gap-3 rounded-full bg-white/95 border border-[#E9D5FF] px-3 py-1.5 text-[11px] font-medium text-[#171638] shadow-xs">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#702CF5]" /> Product
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#FFD21F]" /> Page
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Safe Feature
        </span>
      </div>
    </div>
  );
}
