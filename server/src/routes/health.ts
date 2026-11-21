import type { FastifyInstance } from 'fastify';

export const healthRoutes = async (app: FastifyInstance): Promise<void> => {
  app.get('/health', async () => ({
    status: 'ok',
    service: 'emis-api',
    version: '1.1.1',
    backend: app.emisConfig.backendUrl
  }));
};
