import fs from "node:fs";
import path from "node:path";

function readRootEnvValue(key: string): string | undefined {
  if (process.env[key]) return process.env[key];
  try {
    const rootEnv = path.resolve(process.cwd(), "..", "..", ".env");
    if (!fs.existsSync(rootEnv)) return undefined;
    const lines = fs.readFileSync(rootEnv, "utf8").split(/\r?\n/);
    for (const line of lines) {
      if (!line || line.startsWith("#")) continue;
      const idx = line.indexOf("=");
      if (idx > 0 && line.slice(0, idx).trim() === key) {
        return line.slice(idx + 1).trim();
      }
    }
  } catch {
    return undefined;
  }
  return undefined;
}

export function getEnvValue(key: string): string | undefined {
  return readRootEnvValue(key);
}

export function getDemoCredentials(): { user: string; pass: string; resetToken: string } {
  return {
    user: readRootEnvValue("DEMO_USER") ?? "demo@orbitcrm.test",
    pass: readRootEnvValue("DEMO_PASS") ?? "",
    resetToken: readRootEnvValue("DEMO_RESET_TOKEN") ?? "",
  };
}
