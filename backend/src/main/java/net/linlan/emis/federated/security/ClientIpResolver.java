package net.linlan.emis.federated.security;

import jakarta.servlet.http.HttpServletRequest;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * 统一客户端 IP 取值：默认只信任 remoteAddr；仅在显式开启后信任单层可信代理的 X-Forwarded-For。
 */
@Component
public class ClientIpResolver {

    private static final int MAX_LENGTH = 64;

    private final boolean trustForwardedFor;

    public ClientIpResolver(@Value("${emis.rate-limit.trust-forwarded-for:false}") boolean trustForwardedFor) {
        this.trustForwardedFor = trustForwardedFor;
    }

    public String resolve(HttpServletRequest request) {
        String ip = null;
        if (trustForwardedFor) {
            String forwarded = request.getHeader("X-Forwarded-For");
            if (forwarded != null && !forwarded.isBlank()) {
                ip = forwarded.split(",")[0].trim();
            }
        }
        if (ip == null || ip.isBlank()) {
            ip = request.getRemoteAddr();
        }
        if (ip == null) {
            return "unknown";
        }
        return ip.length() <= MAX_LENGTH ? ip : ip.substring(0, MAX_LENGTH);
    }

    public boolean isTrustForwardedFor() {
        return trustForwardedFor;
    }
}
