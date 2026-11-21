import { buildApp } from './app.js';

const app = buildApp();

const shutdown = async (signal: string): Promise<void> => {
  app.log.info({ signal }, 'shutting down');
  await app.close();
  process.exit(0);
};

process.on('SIGINT', () => void shutdown('SIGINT'));
process.on('SIGTERM', () => void shutdown('SIGTERM'));

try {
  const address = await app.listen({ port: app.emisConfig.port, host: app.emisConfig.host });
  app.log.info({ address, backend: app.emisConfig.backendUrl }, 'emis-api started');
} catch (error) {
  app.log.error(error);
  process.exit(1);
}
