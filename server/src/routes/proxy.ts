import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';

const HOP_BY_HOP = new Set([
  'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
  'te', 'trailer', 'transfer-encoding', 'upgrade', 'host', 'content-length'
]);

export const proxyRoutes = async (app: FastifyInstance): Promise<void> => {
  app.all('/api/*', async (request: FastifyRequest, reply: FastifyReply) => {
    const target = `${app.emisConfig.backendUrl}${request.url}`;
    const headers: Record<string, string> = {};
    for (const [key, value] of Object.entries(request.headers)) {
      if (value === undefined || HOP_BY_HOP.has(key.toLowerCase())) continue;
      headers[key] = Array.isArray(value) ? value.join(',') : String(value);
    }

    const init: RequestInit = {
      method: request.method,
      headers,
      redirect: 'manual',
      signal: AbortSignal.timeout(app.emisConfig.requestTimeoutMs)
    };
    if (request.method !== 'GET' && request.method !== 'HEAD' && request.body !== undefined) {
      init.body = typeof request.body === 'string' ? request.body : JSON.stringify(request.body);
      headers['content-type'] ??= 'application/json';
    }

    try {
      const response = await fetch(target, init);
      reply.status(response.status);
      const contentType = response.headers.get('content-type');
      if (contentType) reply.header('content-type', contentType);
      const location = response.headers.get('location');
      if (location) reply.header('location', location);
      const cookies = response.headers.getSetCookie();
      if (cookies.length === 1) {
        reply.header('set-cookie', cookies[0]);
      } else if (cookies.length > 1) {
        reply.header('set-cookie', cookies);
      }
      const body = await response.text();
      return reply.send(body);
    } catch (error) {
      request.log.warn({ err: error, target }, 'backend request failed');
      return reply.status(502).send({
        code: 50200,
        message: '第三方服务暂时不可用，请稍后重试',
        data: null
      });
    }
  });
};
