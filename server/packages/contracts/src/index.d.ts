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
export declare const FEDERATED_ERROR_CODES: {
    readonly NOT_CONFIGURED: 50300;
    readonly CANCELLED: 40110;
    readonly STATE_INVALID: 40111;
    readonly CODE_INVALID: 40112;
    readonly SUBJECT_MISSING: 40113;
    readonly APP_CREDENTIAL_INVALID: 40114;
    readonly UNIONID_MISSING: 40115;
    readonly REBIND_REQUIRED: 40310;
    readonly ACCOUNT_DISABLED: 40311;
    readonly BIND_CONFLICT: 40312;
    readonly UNBIND_LAST_METHOD: 40313;
    readonly EXPERIENCE_TENANT_UNAVAILABLE: 40314;
    readonly SCOPE_INSUFFICIENT: 40320;
    readonly EMAIL_CONFLICT: 40910;
    readonly RATE_LIMITED: 42900;
    readonly PROVIDER_ERROR: 50200;
};
export type FederatedErrorCode = (typeof FEDERATED_ERROR_CODES)[keyof typeof FEDERATED_ERROR_CODES];
export declare const PLATFORM_GRANTS: readonly ["authorization_code", "refresh_token", "client_credentials"];
export type PlatformGrant = (typeof PLATFORM_GRANTS)[number];
export interface MachineTokenClaims {
    sub: string;
    client_id: string;
    tenant_id: number;
    scope: string;
    grant_type: 'client_credentials';
    principal_type: 'client';
}
