"use client";

import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => new QueryClient());
  useEffect(() => {
    // Keep QueryClient stable across client transitions
  }, []);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
