export type LeadStage = "New" | "Qualified" | "Contacted";
export type DealStage = "Discovery" | "Proposal" | "Negotiation" | "Closed Won";

export interface Lead {
  id: string;
  name: string;
  company: string;
  email: string;
  source: string;
  stage: LeadStage;
  valueNgn: number;
  owner: string;
}

export interface Deal {
  id: string;
  title: string;
  company: string;
  stage: DealStage;
  valueNgn: number;
  owner: string;
  probability: number;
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
    source: "Website Demo",
    stage: "Qualified",
    valueNgn: 4800000,
    owner: "Amaka Okafor",
  },
  {
    id: "lead-2",
    name: "Ibrahim Danjuma",
    company: "Abuja FinServe Ltd",
    email: "ibrahim@abujafinserve.example",
    source: "LinkedIn",
    stage: "New",
    valueNgn: 7200000,
    owner: "Tunde Adeyemi",
  },
  {
    id: "lead-3",
    name: "Ngozi Nwosu",
    company: "Enugu Retail Group",
    email: "ngozi@enuguretail.example",
    source: "Referral",
    stage: "Contacted",
    valueNgn: 3100000,
    owner: "Amaka Okafor",
  },
  {
    id: "lead-4",
    name: "Amina Musa",
    company: "Zaria AgroTech",
    email: "amina@zariaagrotech.example",
    source: "WhatsApp Inbound",
    stage: "Qualified",
    valueNgn: 5400000,
    owner: "Priya Nair",
  },
];

const INITIAL_DEALS: Deal[] = [
  {
    id: "deal-1",
    title: "KongaPay Enterprise Rollout (25 seats)",
    company: "KongaPay Solutions",
    stage: "Discovery",
    valueNgn: 14250000,
    owner: "Amaka Okafor",
    probability: 35,
  },
  {
    id: "deal-2",
    title: "Port Harcourt Energy Field CRM",
    company: "Port Harcourt Energy",
    stage: "Proposal",
    valueNgn: 18500000,
    owner: "Tunde Adeyemi",
    probability: 60,
  },
  {
    id: "deal-3",
    title: "Lagos Logistics Fleet Expansion",
    company: "Lagos Logistics Hub",
    stage: "Negotiation",
    valueNgn: 9600000,
    owner: "Amaka Okafor",
    probability: 80,
  },
  {
    id: "deal-4",
    title: "Ikeja MedTech Renewal",
    company: "Ikeja MedTech",
    stage: "Closed Won",
    valueNgn: 6250000,
    owner: "Priya Nair",
    probability: 100,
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
