import { createClient } from "@insforge/sdk";

/**
 * Shared InsForge client used for auth, realtime, and the investigations table.
 * Configured only from NEXT_PUBLIC_* env vars — never hardcode keys here.
 */
export const insforge = createClient({
  baseUrl: process.env.NEXT_PUBLIC_INSFORGE_URL,
  anonKey: process.env.NEXT_PUBLIC_INSFORGE_ANON_KEY,
});
