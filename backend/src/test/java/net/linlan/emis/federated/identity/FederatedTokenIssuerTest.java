package net.linlan.emis.federated.identity;

import io.jsonwebtoken.Claims;
import net.linlan.emis.user.dto.LoginResponse;
import net.linlan.emis.user.entity.EmisUser;
import net.linlan.emis.scope.ScopeProperties;
import net.linlan.emis.scope.ScopeResolver;
import net.linlan.emis.user.security.JwtUtil;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.util.Base64;

import static org.assertj.core.api.Assertions.assertThat;

class FederatedTokenIssuerTest {

    private final JwtUtil jwtUtil = new JwtUtil("linlan-emis-change-me-in-production-0123456789abcdef", 86_400_000L);
    private final ScopeResolver scopeResolver = new ScopeResolver(new ScopeProperties());
    private final FederatedTokenIssuer issuer = new FederatedTokenIssuer(jwtUtil, scopeResolver);

    @Test
    void tokenUsesHs256AndSameClaimsAsLocalLogin() {
        EmisUser user = new EmisUser();
        user.setUserId(9L);
        user.setTenantId(2L);
        user.setRoleLevel(2);
        user.setUserName("gh_12345");
        user.setNickName("Octocat");
        user.setEmail("linlannet@163.com");

        LoginResponse response = issuer.issue(user);
        String localToken = jwtUtil.generateToken(user.getUserId(), user.getUserName(), user.getEmail(),
                user.getRoleLevel(), user.getTenantId(), scopeResolver.resolve(user.getRoleLevel()));

        assertThat(response.getToken()).isNotBlank();
        assertThat(algorithm(response.getToken())).isEqualTo("HS256");
        Claims federatedClaims = jwtUtil.parseToken(response.getToken());
        Claims localClaims = jwtUtil.parseToken(localToken);
        assertThat(federatedClaims.keySet()).isEqualTo(localClaims.keySet());
        assertThat(federatedClaims.getSubject()).isEqualTo("9");
        assertThat(federatedClaims.get("tenant_id", Integer.class)).isEqualTo(2);
        assertThat(federatedClaims.get("role_level", Integer.class)).isEqualTo(2);
        assertThat(federatedClaims.get("user_name", String.class)).isEqualTo("gh_12345");
        assertThat(federatedClaims.get("email", String.class)).isEqualTo("linlannet@163.com");
        assertThat(federatedClaims.get("scope", String.class)).contains("openid").contains("tenant");
        assertThat(federatedClaims.getExpiration().getTime() - federatedClaims.getIssuedAt().getTime())
                .isEqualTo(86_400_000L);
        assertThat(response.getUserId()).isEqualTo(9L);
        assertThat(response.getTenantId()).isEqualTo(2L);
    }

    private static String algorithm(String token) {
        String header = new String(Base64.getUrlDecoder().decode(token.split("\\.")[0]), StandardCharsets.UTF_8);
        return header.contains("\"alg\":\"HS256\"") ? "HS256" : header;
    }
}