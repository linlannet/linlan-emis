package net.linlan.emis.config;

import org.springframework.beans.BeansException;
import org.springframework.beans.factory.config.BeanFactoryPostProcessor;
import org.springframework.beans.factory.config.ConfigurableListableBeanFactory;
import org.springframework.context.EnvironmentAware;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.stereotype.Component;

/**
 * 在 DataSource 创建前检查生产数据源环境变量，避免驱动把未解析的占位符当作 URL。
 */
@Component
public class DatabaseEnvironmentGuard implements BeanFactoryPostProcessor, EnvironmentAware {

    private Environment environment;

    @Override
    public void setEnvironment(Environment environment) {
        this.environment = environment;
    }

    @Override
    public void postProcessBeanFactory(ConfigurableListableBeanFactory beanFactory) throws BeansException {
        if (environment.acceptsProfiles(Profiles.of("standalone"))) {
            return;
        }
        require(environment.getProperty("EMIS_DB_URL"), "EMIS_DB_URL");
        require(environment.getProperty("EMIS_DB_USERNAME"), "EMIS_DB_USERNAME");
        require(environment.getProperty("EMIS_DB_PASSWORD"), "EMIS_DB_PASSWORD");
    }

    private static void require(String value, String name) {
        if (value == null || value.isBlank()) {
            throw new IllegalStateException(name + " 未配置：生产环境必须通过环境变量注入数据源凭据");
        }
    }
}
