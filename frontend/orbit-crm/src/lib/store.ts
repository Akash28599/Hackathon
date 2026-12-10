export type LeadStage = "New" | "Contacted" | "Qualified" | "Converted";
export type DealStage = "Discovery" | "Proposal" | "Negotiation" | "Closed Won";

export interface Lead {
  id: string;
  name: string;
  company: string;
  email: string;
  phone?: string;
  region?: string;
  source: string;
  stage: LeadStage;
  valueNgn: number;
  owner: string;
  notes?: string;
  createdAt?: string;
}

export interface Deal {
  id: string;
  title: string;
  company: string;
  stage: DealStage;
  valueNgn: number;
  owner: string;
  probability: number;
  region?: string;
  notes?: string;
  leadId?: string | null;
  createdAt?: string;
}

interface OrbitState {
  leads: Lead[];
  deals: Deal[];
}

const INITIAL_LEADS: Lead[] = [
  {
    id: "lead-1",
    name: "Toluwanimi Bankole",
    company: "Lagos Logistics Hub",
    email: "tolu@lagoslogistics.example",
    phone: "+234 803 000 1101",
    region: "Lagos",
    source: "Website Demo",
    stage: "Qualified",
    valueNgn: 4800000,
    owner: "Joy",
    notes: "Requested 14-seat Naira fleet CRM rollout this quarter.",
  },
  {
    id: "lead-2",
    name: "Ibrahim Danjuma",
    company: "Abuja FinServe Ltd",
    email: "ibrahim@abujafinserve.example",
    phone: "+234 809 000 2202",
    region: "Abuja",
    source: "LinkedIn",
    stage: "New",
    valueNgn: 7200000,
    owner: "Amaka Okafor",
    notes: "Evaluating enterprise security & multi-branch pipeline approvals.",
  },
  {
    id: "lead-3",
    name: "Ngozi Nwosu",
    company: "Enugu Retail Group",
    email: "ngozi@enuguretail.example",
    phone: "+234 802 000 3303",
    region: "Port Harcourt & East",
    source: "Referral",
    stage: "Contacted",
    valueNgn: 3100000,
    owner: "Mrunali",
    notes: "Campaign tracking across 6 regional retail outlets.",
  },
  {
    id: "lead-4",
    name: "Amina Musa",
    company: "Zaria AgroTech",
    email: "amina@zariaagrotech.example",
    phone: "+234 805 000 4404",
    region: "Abuja & Kano",
    source: "WhatsApp Inbound",
    stage: "Qualified",
    valueNgn: 5400000,
    owner: "Veera",
    notes: "Needs ERP & inventory webhook integration spec with BA.",
  },
];

const INITIAL_DEALS: Deal[] = [
  {
    id: "deal-1",
    title: "KongaPay Enterprise Rollout (25 seats)",
    company: "KongaPay Solutions",
    stage: "Discovery",
    valueNgn: 14250000,
    owner: "Joy",
    probability: 35,
    region: "Lagos",
    notes: "Executive sponsor discovery scheduled this week.",
  },
  {
    id: "deal-2",
    title: "Port Harcourt Energy Field CRM",
    company: "Port Harcourt Energy",
    stage: "Proposal",
    valueNgn: 18500000,
    owner: "Veera",
    probability: 60,
    region: "Port Harcourt & Kano",
    notes: "Growth + BA custom API proposal delivered.",
  },
  {
    id: "deal-3",
    title: "Lagos Logistics Fleet Expansion",
    company: "Lagos Logistics Hub",
    stage: "Negotiation",
    valueNgn: 9600000,
    owner: "Amaka Okafor",
    probability: 80,
    region: "Lagos",
    notes: "Annual billing review with Sales leadership.",
  },
  {
    id: "deal-4",
    title: "Ikeja MedTech Renewal",
    company: "Ikeja MedTech",
    stage: "Closed Won",
    valueNgn: 6250000,
    owner: "Priya Nair",
    probability: 100,
    region: "Abuja",
    notes: "Signed 12-month renewal across 3 clinics.",
  },
];

const globalForOrbit = globalThis as unknown as { __orbitState?: OrbitState };

function cloneSeed(): OrbitState {
  return {
    leads: INITIAL_LEADS.map((l) => ({ ...l })),
    deals: INITIAL_DEALS.map((d) => ({ ...d })),
  };
}

export function getOrbitState(): OrbitState {
  if (!globalForOrbit.__orbitState) {
    globalForOrbit.__orbitState = cloneSeed();
  }
  return globalForOrbit.__orbitState;
}

export function resetOrbitState(): OrbitState {
  globalForOrbit.__orbitState = cloneSeed();
  return globalForOrbit.__orbitState;
}
