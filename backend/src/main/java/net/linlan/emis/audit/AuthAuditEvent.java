package net.linlan.emis.audit;

/** 本地账号审计事件（脱敏后写入 emis_auth_audit）。 */
public record AuthAuditEvent(String eventType, String eventResult, String errorCode,
                             String requestId, String subjectType, Long userId, Long tenantId,
                             String clientId, String clientIp, String userAgent,
                             String subjectMask, String extraInfo) {
}
