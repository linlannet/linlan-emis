export interface TenantContext {
  tenantId: number | null;
  roleLevel: number | null;
  userId: number | null;
}

export const emptyTenantContext = (): TenantContext => ({
  tenantId: null,
  roleLevel: null,
  userId: null
});
