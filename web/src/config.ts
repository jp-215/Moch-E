/** Runtime config injected via /config.js (§10): one image, every env. */

export interface MochEConfig {
  apiBaseUrl: string;
  cognitoRegion: string;
  userPoolId: string;
  userPoolClientId: string;
  meshEnabled: boolean;
  meshUrl: string;
}

declare global {
  interface Window {
    __MOCHE_CONFIG__?: MochEConfig;
  }
}

export function getConfig(): MochEConfig {
  const config = window.__MOCHE_CONFIG__;
  if (!config) {
    throw new Error("Missing /config.js — the runtime configuration was not loaded.");
  }
  return config;
}
