const BRANDS = [
  "Orbit CRM",
  "Eko Logistics",
  "PrimeBank",
  "TradeMax",
  "AltoTech",
];

export function TrustedLogos() {
  return (
    <section className="border-y border-[#171638]/[0.07] bg-white py-7">
      <div className="max-w-7xl mx-auto px-6 flex flex-col sm:flex-row items-center justify-between gap-6">
        <span className="text-xs font-semibold tracking-wider uppercase text-[#525072] shrink-0">
          Built for modern revenue teams
        </span>
        <div className="flex flex-wrap items-center justify-center sm:justify-end gap-x-10 gap-y-4">
          {BRANDS.map((name, idx) => (
            <div
              key={name}
              className="flex items-center gap-2 text-[#525072] hover:text-[#702CF5] transition"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                {idx % 2 === 0 ? (
                  <rect x="4" y="4" width="16" height="16" rx="4" stroke="currentColor" strokeWidth="1.8" />
                ) : (
                  <polygon points="12,3 21,19 3,19" stroke="currentColor" strokeWidth="1.8" />
                )}
              </svg>
              <span className="text-sm font-semibold tracking-tight">{name}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
