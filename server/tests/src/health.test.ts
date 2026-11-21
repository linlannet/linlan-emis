import { describe, expect, it } from 'vitest';
import { buildApp } from '../../src/app.ts';

describe('emis-api', () => {
  it('reports health without contacting the backend', async () => {
    const app = buildApp({ backendUrl: 'http://127.0.0.1:1' });
    const response = await app.inject({ method: 'GET', url: '/health' });
    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({ status: 'ok', service: 'emis-api' });
    await app.close();
  });

  it('returns 502 when backend is unreachable', async () => {
    const app = buildApp({ backendUrl: 'http://127.0.0.1:1', requestTimeoutMs: 500 });
    const response = await app.inject({ method: 'GET', url: '/api/auth/me' });
    expect(response.statusCode).toBe(502);
    expect(response.json()).toMatchObject({ code: 50200 });
    await app.close();
  });
});
