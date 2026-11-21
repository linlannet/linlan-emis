package net.linlan.emis.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import net.linlan.emis.audit.AuthAuditService;
import net.linlan.emis.audit.LocalAuditEventType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;

/**
 * 令牌端点审计：只记录路径与结果，不读取请求体/令牌内容。
 */
@Component
public class TokenEndpointAuditFilter extends OncePerRequestFilter {

    private final AuthAuditService auditService;

    public TokenEndpointAuditFilter(AuthAuditService auditService) {
        this.auditService = auditService;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String path = request.getRequestURI();
        return !("/oauth2/token".equals(path) || "/oauth2/revoke".equals(path));
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {
        try {
            filterChain.doFilter(request, response);
        } finally {
            boolean revoke = "/oauth2/revoke".equals(request.getRequestURI());
            boolean success = response.getStatus() >= 200 && response.getStatus() < 300;
            LocalAuditEventType type = revoke
                    ? (success ? LocalAuditEventType.CLIENT_TOKEN_REVOKED : LocalAuditEventType.CLIENT_TOKEN_DENIED)
                    : (success ? LocalAuditEventType.CLIENT_TOKEN_ISSUED : LocalAuditEventType.CLIENT_TOKEN_DENIED);
            auditService.recordClient(type, success ? "success" : "rejected", null,
                    "path=" + request.getRequestURI() + " status=" + response.getStatus());
        }
    }
}
