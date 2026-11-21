import Fastify, { type FastifyInstance } from 'fastify';
import { randomUUID } from 'node:crypto';
import { loadConfig, type ApiConfig } from './config.js';
import { healthRoutes } from './routes/health.js';
import { proxyRoutes } from './routes/proxy.js';

export const buildApp = (overrides: Partial<ApiConfig> = {}): FastifyInstance => {
  const config: ApiConfig = { ...loadConfig(), ...overrides };
  const app = Fastify({ logger: true, bodyLimit: 1024 * 1024 });

  app.addHook('onRequest', async (request, reply) => {
    const requestId = request.headers['x-request-id'];
    const value = typeof requestId === 'string' && requestId.length > 0 ? requestId : randomUUID();
    request.headers['x-request-id'] = value;
    reply.header('X-Request-Id', value);
  });

  app.decorate('emisConfig', config);
  app.register(healthRoutes);
  app.register(proxyRoutes);

  return app;
};
