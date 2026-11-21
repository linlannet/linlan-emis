/** 与 Java emis-backend 对齐的公共契约。 */

export interface Result<T> {
  code: number;
  message: string;
  data: T;
}

export interface LoginResponse {
  token: string;
  userId: number;
  userName: string;
  nickName: string | null;
  roleLevel: number;
  tenantId: number | null;
}

export interface ProviderStatusView {
  provider: 'github' | 'wechat';
  enabled: boolean;
  configured: boolean;
  privateKeyLoaded: boolean | null;
}

export interface BindingView {
  bindingId: number;
  provider: 'github' | 'wechat';
  subjectMasked: string;
  displayName: string | null;
  avatarUrl: string | null;
  status: 'active' | 'unbound' | 'invalid';
  boundAt: string | null;
  lastLoginAt: string | null;
}

export interface BindResult {
  provider: 'github' | 'wechat';
  providerSubjectMasked: string;
  boundAtOrUnboundAt: string;
}

export const FEDERATED_ERROR_CODES = {
  NOT_CONFIGURED: 50300,
  CANCELLED: 40110,
  STATE_INVALID: 40111,
  CODE_INVALID: 40112,
  SUBJECT_MISSING: 40113,
  APP_CREDENTIAL_INVALID: 40114,
  UNIONID_MISSING: 40115,
  REBIND_REQUIRED: 40310,
  ACCOUNT_DISABLED: 40311,
  BIND_CONFLICT: 40312,
  UNBIND_LAST_METHOD: 40313,
  EXPERIENCE_TENANT_UNAVAILABLE: 40314,
  SCOPE_INSUFFICIENT: 40320,
  EMAIL_CONFLICT: 40910,
  RATE_LIMITED: 42900,
  PROVIDER_ERROR: 50200
} as const;

export type FederatedErrorCode =
  (typeof FEDERATED_ERROR_CODES)[keyof typeof FEDERATED_ERROR_CODES];

export const PLATFORM_GRANTS = ['authorization_code', 'refresh_token', 'client_credentials'] as const;
export type PlatformGrant = (typeof PLATFORM_GRANTS)[number];

export interface MachineTokenClaims {
  sub: string;
  client_id: string;
  tenant_id: number;
  scope: string;
  grant_type: 'client_credentials';
  principal_type: 'client';
}
