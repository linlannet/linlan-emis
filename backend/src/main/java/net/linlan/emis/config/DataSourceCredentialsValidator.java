package net.linlan.emis.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.stereotype.Component;

/**
 * 数据源凭据校验：生产（非 standalone）必须由环境变量提供，仓库内不得出现真实口令。
 */
@Component
public class DataSourceCredentialsValidator implements InitializingBean {

    private static final Logger log = LoggerFactory.getLogger(DataSourceCredentialsValidator.class);
    private static final String LEGACY_PASSWORD = "DB_Lldba_2023!";

    private final Environment environment;
    private final String url;
    private final String username;
    private final String password;

    public DataSourceCredentialsValidator(Environment environment,
                                          @Value("${spring.datasource.url:}") String url,
                                          @Value("${spring.datasource.username:}") String username,
                                          @Value("${spring.datasource.password:}") String password) {
        this.environment = environment;
        this.url = url;
        this.username = username;
        this.password = password;
    }

    @Override
    public void afterPropertiesSet() {
        if (environment.acceptsProfiles(Profiles.of("standalone"))) {
            return;
        }
        require(url, "EMIS_DB_URL");
        require(username, "EMIS_DB_USERNAME");
        require(password, "EMIS_DB_PASSWORD");
        if (!url.startsWith("jdbc:")) {
            throw new IllegalStateException("EMIS_DB_URL 必须以 jdbc: 开头");
        }
        if (LEGACY_PASSWORD.equals(password)) {
            log.warn("检测到历史数据库口令，请立即轮换并通过 EMIS_DB_PASSWORD 注入新口令");
        }
    }

    private static void require(String value, String envName) {
        if (value == null || value.isBlank()) {
            throw new IllegalStateException(envName + " 未配置：生产环境必须通过环境变量注入数据源凭据");
        }
    }
}
