export interface WhatsAppRecapInput {
  product?: string;
  company?: string;
  prospectName?: string;
  planName?: string;
  planPrice?: string;
  monthlyRoiNgn?: number | null;
  summary?: string;
  nextStep?: string;
  owner?: string;
  proposalUrl?: string;
}

/** Build a direct https://wa.me/?text=... URL that opens WhatsApp with a formatted demo recap. */
export function buildWhatsAppRecapUrl(input: WhatsAppRecapInput): string {
  const company = input.company?.trim() || "your team";
  const product = input.product?.trim() || "Orbit CRM";
  const lines: string[] = [`*${product} — Demo Recap for ${company}*`];

  if (input.prospectName?.trim()) {
    lines.push(`Prepared for: ${input.prospectName.trim()}`);
  }
  if (input.summary?.trim()) {
    lines.push("", input.summary.trim());
  }
  if (input.planName?.trim()) {
    const priceSuffix = input.planPrice?.trim() ? ` (${input.planPrice.trim()})` : "";
    lines.push(`Recommended Plan: *${input.planName.trim()}*${priceSuffix}`);
  }
  if (typeof input.monthlyRoiNgn === "number" && input.monthlyRoiNgn > 0) {
    lines.push(`Estimated Monthly Value: *₦${input.monthlyRoiNgn.toLocaleString()}/mo*`);
  }
  if (input.nextStep?.trim()) {
    lines.push(`Agreed Next Step: ${input.nextStep.trim()}`);
  }
  if (input.owner?.trim()) {
    lines.push(`Owner: ${input.owner.trim()}`);
  }
  if (input.proposalUrl?.trim()) {
    lines.push("", `View full proposal: ${input.proposalUrl.trim()}`);
  }

  return `https://wa.me/?text=${encodeURIComponent(lines.join("\n"))}`;
}
