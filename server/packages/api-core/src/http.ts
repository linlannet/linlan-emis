import type { Result } from '@linlan/contracts';

export interface ForwardResult {
  status: number;
  headers: Record<string, string>;
  body: unknown;
}

export const isResult = (value: unknown): value is Result<unknown> =>
  typeof value === 'object' && value !== null && 'code' in value && 'message' in value;
