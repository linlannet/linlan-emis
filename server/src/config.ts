export interface ApiConfig {
  port: number;
  host: string;
  backendUrl: string;
  requestTimeoutMs: number;
}

export const loadConfig = (): ApiConfig => ({
  port: Number(process.env.EMIS_API_PORT ?? 8091),
  host: process.env.EMIS_API_HOST ?? '0.0.0.0',
  backendUrl: (process.env.EMIS_BACKEND_URL ?? 'http://localhost:8080').replace(/\/+$/, ''),
  requestTimeoutMs: Number(process.env.EMIS_API_TIMEOUT_MS ?? 15000)
});
