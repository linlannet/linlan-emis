package net.linlan.emis.audit;

import jakarta.servlet.http.HttpServletRequest;
import net.linlan.emis.federated.security.ClientIpResolver;
import net.linlan.emis.federated.security.SensitiveMasker;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import java.util.concurrent.atomic.AtomicLong;

/**
 * 本地账号审计：落表 + 结构化日志；任何失败只 WARN，不阻断主流程。
 */
@Service
public class AuthAuditService {

    private static final Logger log = LoggerFactory.getLogger(AuthAuditService.class);

    private final AuthAuditMapper mapper;
    private final boolean enabled;
    private final ClientIpResolver clientIpResolver;
    private final AtomicLong failureCount = new AtomicLong();

    public AuthAuditService(AuthAuditMapper mapper,
                            @Value("${emis.audit.enabled:true}") boolean enabled,
                            ClientIpResolver clientIpResolver) {
        this.mapper = mapper;
        this.enabled = enabled;
        this.clientIpResolver = clientIpResolver;
    }

    public void record(LocalAuditEventType type, String result, String errorCode,
                       Long userId, Long tenantId, String subject, String extra) {
        HttpServletRequest request = currentRequest();
        String requestId = MDC.get("request_id");
        String subjectMask = SensitiveMasker.maskSubject(subject);
        AuthAuditEvent event = new AuthAuditEvent(type.name(), result, errorCode, requestId,
                "user", userId, tenantId, null,
                request == null ? null : clientIpResolver.resolve(request),
                truncate(request == null ? null : request.getHeader("User-Agent"), 255),
                subjectMask, truncate(extra, 1000));
        try {
            if (enabled) {
                mapper.insert(event);
            }
        } catch (Exception ex) {
            failureCount.incrementAndGet();
            log.warn("auth audit insert failed type={} result={}", type, result);
        }
        log.info("auth event={} result={} uid={} tid={} req={}", type, result, userId, tenantId, requestId);
    }

    public void recordClient(LocalAuditEventType type, String result, String clientId, String extra) {
        AuthAuditEvent event = new AuthAuditEvent(type.name(), result, null, MDC.get("request_id"),
                "client", null, null, clientId, null, null, null, truncate(extra, 1000));
        try {
            if (enabled) {
                mapper.insert(event);
            }
        } catch (Exception ex) {
            failureCount.incrementAndGet();
            log.warn("auth audit (client) insert failed type={} result={}", type, result);
        }
        log.info("auth client event={} result={} client={} req={}", type, result, clientId, MDC.get("request_id"));
    }

    public void success(LocalAuditEventType type, Long userId, Long tenantId, String subject) {
        record(type, "success", null, userId, tenantId, subject, null);
    }

    public void rejected(LocalAuditEventType type, Long userId, Long tenantId, String subject, String extra) {
        record(type, "rejected", null, userId, tenantId, subject, extra);
    }

    public void failed(LocalAuditEventType type, Long userId, Long tenantId, String subject, String extra) {
        record(type, "failure", null, userId, tenantId, subject, extra);
    }

    public long getFailureCount() {
        return failureCount.get();
    }

    private static HttpServletRequest currentRequest() {
        if (RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attributes) {
            return attributes.getRequest();
        }
        return null;
    }

    private static String truncate(String value, int max) {
        if (value == null) {
            return null;
        }
        return value.length() <= max ? value : value.substring(0, max);
    }
}
