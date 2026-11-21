package net.linlan.emis.config;

import net.linlan.emis.security.OAuth2ClientSeedProperties;
import net.linlan.emis.security.OAuth2ServiceClientProperties;
import net.linlan.emis.user.entity.EmisUser;
import net.linlan.emis.user.mapper.EmisUserMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.CommandLineRunner;
import org.springframework.core.annotation.Order;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.oauth2.core.AuthorizationGrantType;
import org.springframework.security.oauth2.core.ClientAuthenticationMethod;
import org.springframework.security.oauth2.core.oidc.OidcScopes;
import org.springframework.security.oauth2.server.authorization.client.RegisteredClient;
import org.springframework.security.oauth2.server.authorization.client.RegisteredClientRepository;
import org.springframework.security.oauth2.server.authorization.settings.ClientSettings;
import org.springframework.security.oauth2.server.authorization.settings.TokenSettings;
import org.springframework.stereotype.Component;

import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Duration;
import java.util.List;

/**
 * 数据初始化（开发/演示用）：首次启动时写入默认租户 + 管理员/访客账号 + 测试 OIDC 客户端。
 */
@Component
@Order(10)
public class DataInitializer implements CommandLineRunner {

    private static final Logger log = LoggerFactory.getLogger(DataInitializer.class);

    private final EmisUserMapper userMapper;
    private final JdbcTemplate jdbcTemplate;
    private final BCryptPasswordEncoder encoder;
    private final RegisteredClientRepository registeredClientRepository;
    private final OAuth2ClientSeedProperties seedProperties;
    private final OAuth2ServiceClientProperties serviceClientProperties;

    public DataInitializer(EmisUserMapper userMapper, JdbcTemplate jdbcTemplate, BCryptPasswordEncoder encoder,
                           RegisteredClientRepository registeredClientRepository,
                           OAuth2ClientSeedProperties seedProperties,
                           OAuth2ServiceClientProperties serviceClientProperties) {
        this.userMapper = userMapper;
        this.jdbcTemplate = jdbcTemplate;
        this.encoder = encoder;
        this.registeredClientRepository = registeredClientRepository;
        this.seedProperties = seedProperties;
        this.serviceClientProperties = serviceClientProperties;
    }

    @Override
    public void run(String... args) {
        Long tenantCount = jdbcTemplate.queryForObject("SELECT COUNT(*) FROM emis_tenant", Long.class);
        if (tenantCount != null && tenantCount == 0) {
            jdbcTemplate.update(
                    "INSERT INTO emis_tenant (tenant_id, tenant_name, status, created_at) VALUES (1, '默认租户', '0', NOW())");
        }
        seedExperienceTenant();

        if (userMapper.count() == 0) {
            EmisUser admin = new EmisUser();
            admin.setTenantId(null);
            admin.setRoleLevel(0);
            admin.setUserName("admin");
            admin.setNickName("管理员");
            admin.setPassword(encoder.encode("admin123"));
            admin.setStatus("0");
            admin.setCreatedBy("seed");
            userMapper.insert(admin);

            EmisUser guest = new EmisUser();
            guest.setTenantId(1L);
            guest.setRoleLevel(2);
            guest.setUserName("guest");
            guest.setNickName("访客");
            guest.setPassword(encoder.encode("guest123"));
            guest.setStatus("0");
            guest.setCreatedBy("seed");
            userMapper.insert(guest);
        }

        seedTestClient();
        seedIntrospectorClient();
        seedServiceClient();
        ensureOauth2AuthorizationIndex();
        ensureAuthAuditIndexes();
    }

    /**
     * 幂等创建 oauth2_authorization 辅助索引。
     * MySQL 不支持 CREATE INDEX IF NOT EXISTS；不同驱动对 catalog/schema 大小写处理也不同，
     * 因此先查元数据（多组合兜底），再执行建索引；任何异常都不阻断启动。
     */
    private void ensureOauth2AuthorizationIndex() {
        String indexName = "ix_oauth2_authorization_rpid_pn";
        String table = "oauth2_authorization";
        try {
            if (indexExists(indexName, table)) {
                return;
            }
            jdbcTemplate.execute("CREATE INDEX " + indexName + " ON " + table
                    + " (registered_client_id, principal_name)");
            log.info("已创建 oauth2_authorization 辅助索引 {}", indexName);
        } catch (Exception ex) {
            log.debug("oauth2_authorization 辅助索引检查/创建跳过: {}", ex.getClass().getSimpleName());
        }
    }

    private void ensureAuthAuditIndexes() {
        ensureIndex("ix_auth_audit_time", "emis_auth_audit",
                "CREATE INDEX ix_auth_audit_time ON emis_auth_audit (event_time)");
        ensureIndex("ix_auth_audit_tenant_time", "emis_auth_audit",
                "CREATE INDEX ix_auth_audit_tenant_time ON emis_auth_audit (tenant_id, event_time)");
    }

    private void ensureIndex(String indexName, String table, String ddl) {
        try {
            if (indexExists(indexName, table)) {
                return;
            }
            jdbcTemplate.execute(ddl);
            log.info("已创建 {} 索引 {}", table, indexName);
        } catch (Exception ex) {
            log.debug("{} 索引检查/创建跳过: {}", table, ex.getClass().getSimpleName());
        }
    }

    private boolean indexExists(String indexName, String table) throws SQLException {
        try (Connection connection = jdbcTemplate.getDataSource().getConnection()) {
            DatabaseMetaData meta = connection.getMetaData();
            String catalog = connection.getCatalog();
            String schema = connection.getSchema();
            String[][] scopes = {{catalog, schema}, {catalog, null}, {null, schema}, {null, null}};
            String[] tables = {table, table.toUpperCase(), table.toLowerCase()};
            for (String[] scope : scopes) {
                for (String name : tables) {
                    try (ResultSet rs = meta.getIndexInfo(scope[0], scope[1], name, false, false)) {
                        while (rs.next()) {
                            if (indexName.equalsIgnoreCase(rs.getString("INDEX_NAME"))) {
                                return true;
                            }
                        }
                    }
                }
            }
        }
        return false;
    }

    /**
     * 下游内省/撤销客户端：仅 client_credentials，无用户侧业务权限；默认关闭。
     */
    private void seedIntrospectorClient() {
        if (!seedProperties.isEnabled()) {
            return;
        }
        String clientId = seedProperties.getClientId();
        String secret = seedProperties.getClientSecret();
        if (clientId == null || clientId.isBlank() || secret == null || secret.isBlank()) {
            log.warn("introspector 客户端已启用但 client-id/client-secret 不完整，已跳过注册");
            return;
        }
        if (registeredClientRepository.findByClientId(clientId) != null) {
            return;
        }
        RegisteredClient client = RegisteredClient.withId(clientId)
                .clientId(clientId)
                .clientSecret(encoder.encode(secret))
                .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_BASIC)
                .authorizationGrantType(AuthorizationGrantType.CLIENT_CREDENTIALS)
                .scope("token:introspect")
                .clientSettings(ClientSettings.builder().requireAuthorizationConsent(false).build())
                .tokenSettings(TokenSettings.builder().accessTokenTimeToLive(Duration.ofMinutes(5)).build())
                .build();
        registeredClientRepository.save(client);
        log.info("已注册 introspector 客户端 {}", clientId);
    }

    /**
     * 服务客户端（机器身份最小形态）：SAS 原生 client_credentials，租户绑定在 client_settings。
     */
    private void seedServiceClient() {
        if (!serviceClientProperties.isEnabled()) {
            return;
        }
        String clientId = serviceClientProperties.getClientId();
        String secret = serviceClientProperties.getClientSecret();
        if (secret == null || secret.isBlank()) {
            log.warn("服务客户端已启用但 client-secret 未注入，已跳过注册");
            return;
        }
        if (registeredClientRepository.findByClientId(clientId) != null) {
            return;
        }
        ClientSettings.Builder settings = ClientSettings.builder()
                .requireAuthorizationConsent(false)
                .setting("emis.tenant_id", String.valueOf(serviceClientProperties.getTenantId()));
        RegisteredClient client = RegisteredClient.withId(clientId)
                .clientId(clientId)
                .clientSecret(encoder.encode(secret))
                .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_BASIC)
                .authorizationGrantType(AuthorizationGrantType.CLIENT_CREDENTIALS)
                .scopes(scopes -> scopes.addAll(serviceClientProperties.parsedScopes()))
                .clientSettings(settings.build())
                .tokenSettings(TokenSettings.builder()
                        .accessTokenTimeToLive(serviceClientProperties.getTokenTtl())
                        .build())
                .build();
        registeredClientRepository.save(client);
        log.info("已注册服务客户端 {}", clientId);
    }

    /** 体验租户幂等播种：联合登录自助开户的默认落点，不复用默认租户 1 */
    private void seedExperienceTenant() {
        List<Long> existing = jdbcTemplate.queryForList(
                "SELECT tenant_id FROM emis_tenant WHERE tenant_name = ?", Long.class, "体验租户");
        if (!existing.isEmpty()) {
            return;
        }
        try {
            jdbcTemplate.update(
                    "INSERT INTO emis_tenant (tenant_id, tenant_name, status, created_at) VALUES (2, '体验租户', '0', NOW())");
        } catch (DuplicateKeyException ex) {
            log.warn("体验租户 ID 2 已被占用，请运维核对 provisioning.default-tenant-id");
        }
    }

    /** 落库一个测试 OIDC 客户端（机密客户端，供 test-client 模块走标准授权码登录） */
    private void seedTestClient() {
        if (registeredClientRepository.findByClientId("test-client") != null) {
            return;
        }
        RegisteredClient client = RegisteredClient.withId("test-client")
                .clientId("test-client")
                // 客户端密钥以 BCrypt 存储：SAS 的 RegisteredClientAuthenticationProvider 使用容器的 PasswordEncoder(BCrypt) 校验
                .clientSecret(encoder.encode("test-secret"))
                .clientAuthenticationMethod(ClientAuthenticationMethod.CLIENT_SECRET_BASIC)
                .authorizationGrantType(AuthorizationGrantType.AUTHORIZATION_CODE)
                .authorizationGrantType(AuthorizationGrantType.REFRESH_TOKEN)
                .redirectUri("http://localhost:8081/login/oauth2/code/buddyone")
                .postLogoutRedirectUri("http://localhost:8081/")
                .scope(OidcScopes.OPENID)
                .scope(OidcScopes.PROFILE)
                .scope("tenant")
                .clientSettings(ClientSettings.builder().requireAuthorizationConsent(false).build())
                .tokenSettings(TokenSettings.builder().accessTokenTimeToLive(Duration.ofHours(1)).build())
                .build();
        registeredClientRepository.save(client);
    }
}
