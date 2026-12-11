import { AdminGuard } from "@/components/AdminGuard";

export default function SetupLayout({ children }: { children: React.ReactNode }) {
  return <AdminGuard>{children}</AdminGuard>;
}
