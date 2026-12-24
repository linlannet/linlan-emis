-- linlan-emis 最小化租户/权限 schema
-- 整合来源：
--   dsh-java-ontology -> onto_sys_user（tenant_id + role_level 多租户/角色层级）
--   emis-java-backend -> UserInfo 用户字段词汇（username/password/nick_name/email/phonenumber/avatar...）

CREATE TABLE IF NOT EXISTS emis_tenant (
    tenant_id   BIGINT       AUTO_INCREMENT PRIMARY KEY COMMENT '租户ID',
    tenant_name VARCHAR(128) NOT NULL COMMENT '租户名称',
    status      CHAR(1)      NOT NULL DEFAULT '0' COMMENT '0=正常 1=停用',
    created_at  DATETIME     DEFAULT NOW() COMMENT '创建时间'
) COMMENT='租户表';

CREATE TABLE IF NOT EXISTS emis_user (
    user_id     BIGINT       AUTO_INCREMENT PRIMARY KEY COMMENT '用户ID',
    tenant_id   BIGINT COMMENT '所属租户ID',
    role_level  INT          NOT NULL DEFAULT 2 COMMENT '0=主任/1=研究员/2=访客',
    user_name   VARCHAR(64)  NOT NULL UNIQUE COMMENT '登录用户名',
    nick_name   VARCHAR(64) COMMENT '昵称',
    email       VARCHAR(128) COMMENT '邮箱（可选 JWT claim 来源）',
    phonenumber VARCHAR(32) COMMENT '手机号',
    avatar_url  VARCHAR(255) COMMENT '头像地址',
    password    VARCHAR(128) NOT NULL COMMENT '密码哈希（禁明文）',
    status      CHAR(1)      NOT NULL DEFAULT '0' COMMENT '0=正常 1=停用',
    del_flag    CHAR(1)      NOT NULL DEFAULT '0' COMMENT '0=正常 1=删除',
    login_ip    VARCHAR(64) COMMENT '最近登录IP',
    login_date  DATETIME COMMENT '最近登录时间',
    created_by  VARCHAR(64) COMMENT '创建人',
    created_at DATETIME DEFAULT NOW() COMMENT '创建时间',
    updated_by  VARCHAR(64) COMMENT '更新人',
    updated_at DATETIME COMMENT '更新时间',
    remark      VARCHAR(255) COMMENT '备注'
) COMMENT='平台用户表（登录主数据，wayto.ai 不建本地用户表）';

-- ===== Spring Authorization Server 1.x 客户端/授权记录表（H2 MySQL 模式 + 生产 MySQL 通用） =====
-- 来源：spring-security-oauth2-authorization-server 官方 schema（oauth2_registered_client / oauth2_authorization / oauth2_authorization_consent）
CREATE TABLE IF NOT EXISTS oauth2_registered_client (
    id                              VARCHAR(100) NOT NULL COMMENT '主键ID',
    client_id                       VARCHAR(100) NOT NULL COMMENT '客户端ID',
    client_id_issued_at             TIMESTAMP    DEFAULT CURRENT_TIMESTAMP COMMENT '客户端ID签发时间',
    client_secret                   VARCHAR(200) DEFAULT NULL COMMENT '客户端密钥（加密存储）',
    client_secret_expires_at        TIMESTAMP    DEFAULT NULL COMMENT '客户端密钥过期时间',
    client_name                     VARCHAR(200) NOT NULL COMMENT '客户端名称',
    client_authentication_methods   VARCHAR(1000) NOT NULL COMMENT '客户端认证方式列表',
    authorization_grant_types       VARCHAR(1000) NOT NULL COMMENT '授权的 grant type 列表',
    redirect_uris                   VARCHAR(1000) DEFAULT NULL COMMENT '重定向URI列表',
    post_logout_redirect_uris       VARCHAR(1000) DEFAULT NULL COMMENT '退出后重定向URI列表',
    scopes                          VARCHAR(1000) NOT NULL COMMENT '允许的 scope 列表',
    client_settings                 VARCHAR(2000) NOT NULL COMMENT '客户端设置（序列化）',
    token_settings                  VARCHAR(2000) NOT NULL COMMENT '令牌设置（序列化）',
    PRIMARY KEY (id)
) COMMENT='OAuth2/OIDC 客户端注册表';

CREATE TABLE IF NOT EXISTS oauth2_authorization (
    id                              VARCHAR(100) NOT NULL COMMENT '主键ID',
    registered_client_id            VARCHAR(100) NOT NULL COMMENT '关联客户端ID',
    principal_name                  VARCHAR(200) NOT NULL COMMENT '资源所有者主体名',
    authorization_grant_type        VARCHAR(100) NOT NULL COMMENT '授权类型',
    authorized_scopes               VARCHAR(1000) DEFAULT NULL COMMENT '已授权 scope 列表',
    attributes                      BLOB         DEFAULT NULL COMMENT '扩展属性（序列化）',
    state                           VARCHAR(500) DEFAULT NULL COMMENT 'OAuth2 state',
    authorization_code_value        BLOB         DEFAULT NULL COMMENT '授权码值',
    authorization_code_issued_at    TIMESTAMP    DEFAULT NULL COMMENT '授权码签发时间',
    authorization_code_expires_at   TIMESTAMP    DEFAULT NULL COMMENT '授权码过期时间',
    authorization_code_metadata     VARCHAR(2000) DEFAULT NULL COMMENT '授权码元数据',
    access_token_value              BLOB         DEFAULT NULL COMMENT '访问令牌值',
    access_token_issued_at          TIMESTAMP    DEFAULT NULL COMMENT '访问令牌签发时间',
    access_token_expires_at         TIMESTAMP    DEFAULT NULL COMMENT '访问令牌过期时间',
    access_token_metadata           VARCHAR(2000) DEFAULT NULL COMMENT '访问令牌元数据',
    access_token_type               VARCHAR(100) DEFAULT NULL COMMENT '访问令牌类型',
    access_token_scopes             VARCHAR(1000) DEFAULT NULL COMMENT '访问令牌 scope',
    oidc_id_token_value             BLOB         DEFAULT NULL COMMENT 'OIDC ID Token 值',
    oidc_id_token_issued_at         TIMESTAMP    DEFAULT NULL COMMENT 'ID Token 签发时间',
    oidc_id_token_expires_at        TIMESTAMP    DEFAULT NULL COMMENT 'ID Token 过期时间',
    oidc_id_token_metadata          VARCHAR(2000) DEFAULT NULL COMMENT 'ID Token 元数据',
    refresh_token_value             BLOB         DEFAULT NULL COMMENT '刷新令牌值',
    refresh_token_issued_at         TIMESTAMP    DEFAULT NULL COMMENT '刷新令牌签发时间',
    refresh_token_expires_at        TIMESTAMP    DEFAULT NULL COMMENT '刷新令牌过期时间',
    refresh_token_metadata          VARCHAR(2000) DEFAULT NULL COMMENT '刷新令牌元数据',
    user_code_value                 VARCHAR(200) DEFAULT NULL COMMENT '用户验证码',
    user_code_issued_at             TIMESTAMP    DEFAULT NULL COMMENT '用户验证码签发时间',
    user_code_expires_at            TIMESTAMP    DEFAULT NULL COMMENT '用户验证码过期时间',
    user_code_metadata              VARCHAR(2000) DEFAULT NULL COMMENT '用户验证码元数据',
    device_code_value               BLOB         DEFAULT NULL COMMENT '设备验证码',
    device_code_issued_at           TIMESTAMP    DEFAULT NULL COMMENT '设备验证码签发时间',
    device_code_expires_at          TIMESTAMP    DEFAULT NULL COMMENT '设备验证码过期时间',
    device_code_metadata            VARCHAR(2000) DEFAULT NULL COMMENT '设备验证码元数据',
    PRIMARY KEY (id)
) COMMENT='OAuth2 授权与令牌记录表';

CREATE TABLE IF NOT EXISTS oauth2_authorization_consent (
    registered_client_id            VARCHAR(100) NOT NULL COMMENT '客户端ID',
    principal_name                  VARCHAR(200) NOT NULL COMMENT '用户主体名',
    authorities                     VARCHAR(1000) NOT NULL COMMENT '已同意的权限列表',
    PRIMARY KEY (registered_client_id, principal_name)
) COMMENT='OAuth2 用户授权同意记录表';

-- 注：oauth2_authorization 的辅助索引由 DataInitializer 幂等创建。
-- MySQL 不支持 CREATE INDEX IF NOT EXISTS，放在 schema.sql 会导致二次启动失败。

-- ===== v1.1.0 联合登录：外部身份绑定 + 审计（不存任何密钥/令牌/授权码） =====
CREATE TABLE IF NOT EXISTS emis_federated_identity (
    binding_id       BIGINT        AUTO_INCREMENT PRIMARY KEY COMMENT '绑定ID',
    user_id          BIGINT        NOT NULL COMMENT '平台用户ID（创建后不可变）',
    tenant_id        BIGINT        DEFAULT NULL COMMENT '绑定时用户租户快照（权威值在 emis_user）',
    provider         VARCHAR(32)   NOT NULL COMMENT 'github / wechat',
    provider_subject VARCHAR(128)  NOT NULL COMMENT 'github=数字用户ID；wechat=unionid',
    open_id          VARCHAR(128)  DEFAULT NULL COMMENT '仅 wechat；记录最近一次 openid',
    display_name     VARCHAR(128)  DEFAULT NULL COMMENT '展示用，不参与身份判定',
    avatar_url       VARCHAR(512)  DEFAULT NULL COMMENT '展示用，不参与身份判定',
    status           VARCHAR(16)   NOT NULL DEFAULT 'active' COMMENT 'active / unbound / invalid',
    active_flag      CHAR(1)       DEFAULT NULL COMMENT 'active 时为 Y，其余为 NULL',
    bound_at         DATETIME      NOT NULL COMMENT '绑定建立时间',
    unbound_at       DATETIME      DEFAULT NULL COMMENT '解绑时间',
    last_login_at    DATETIME      DEFAULT NULL COMMENT '最近一次经该绑定成功登录',
    login_count      BIGINT        NOT NULL DEFAULT 0 COMMENT '经该绑定成功登录次数',
    extra_json       VARCHAR(2000) DEFAULT NULL COMMENT '扩展位：禁存 token/secret/私钥/授权码',
    created_at       DATETIME      NOT NULL COMMENT '创建时间',
    updated_at       DATETIME      DEFAULT NULL COMMENT '更新时间',
    CONSTRAINT uk_fed_subject_active UNIQUE (provider, provider_subject, active_flag),
    CONSTRAINT uk_fed_user_provider_active UNIQUE (user_id, provider, active_flag),
    CONSTRAINT ck_fed_provider CHECK (provider IN ('github', 'wechat')),
    CONSTRAINT ck_fed_status CHECK (status IN ('active', 'unbound', 'invalid')),
    CONSTRAINT ck_fed_active_flag CHECK (
        (status = 'active' AND active_flag = 'Y') OR
        (status <> 'active' AND active_flag IS NULL)
    )
) COMMENT='联合登录外部身份绑定表（不存密钥/令牌/授权码）';

CREATE TABLE IF NOT EXISTS emis_federated_audit (
    audit_id     BIGINT        AUTO_INCREMENT PRIMARY KEY COMMENT '审计ID',
    event_time   DATETIME      NOT NULL COMMENT '事件时间',
    provider     VARCHAR(32)   DEFAULT NULL COMMENT 'github / wechat / null（平台级事件）',
    event_type   VARCHAR(64)   NOT NULL COMMENT '见 FederatedAuditEventType',
    event_result VARCHAR(16)   NOT NULL COMMENT 'success / failure / rejected',
    error_code   VARCHAR(16)   DEFAULT NULL COMMENT '业务码',
    request_id   VARCHAR(64)   DEFAULT NULL COMMENT '请求关联 ID',
    user_id      BIGINT        DEFAULT NULL COMMENT '仅当已知',
    tenant_id    BIGINT        DEFAULT NULL COMMENT '仅当已知',
    client_ip    VARCHAR(64)   DEFAULT NULL COMMENT '客户端IP',
    user_agent   VARCHAR(255)  DEFAULT NULL COMMENT '客户端User-Agent',
    subject_mask VARCHAR(64)   DEFAULT NULL COMMENT '掩码后的 subject',
    extra_info   VARCHAR(1000) DEFAULT NULL COMMENT '脱敏补充；禁存敏感值'
) COMMENT='联合登录审计表（脱敏，不存密钥/令牌/授权码）';

-- ===== v1.1.1 本地账号审计（登录/注册/注销；不含密钥/令牌/密码） =====
CREATE TABLE IF NOT EXISTS emis_auth_audit (
    audit_id     BIGINT        AUTO_INCREMENT PRIMARY KEY COMMENT '审计ID',
    event_time   DATETIME      NOT NULL COMMENT '事件时间',
    event_type   VARCHAR(64)   NOT NULL COMMENT 'LocalAuditEventType',
    event_result VARCHAR(16)   NOT NULL COMMENT 'success / failure / rejected',
    error_code   VARCHAR(16)   DEFAULT NULL COMMENT '业务码',
    request_id   VARCHAR(64)   DEFAULT NULL COMMENT '请求关联 ID',
    subject_type VARCHAR(16)   DEFAULT NULL COMMENT 'user / client（预留）',
    user_id      BIGINT        DEFAULT NULL COMMENT '用户ID（仅当已知）',
    tenant_id    BIGINT        DEFAULT NULL COMMENT '租户ID（仅当已知）',
    client_id    VARCHAR(100)  DEFAULT NULL COMMENT '服务客户端（预留）',
    client_ip    VARCHAR(64)   DEFAULT NULL COMMENT '客户端IP',
    user_agent   VARCHAR(255)  DEFAULT NULL COMMENT '客户端User-Agent',
    subject_mask VARCHAR(64)   DEFAULT NULL COMMENT '掩码后的用户名',
    extra_info   VARCHAR(1000) DEFAULT NULL COMMENT '脱敏补充；禁存敏感值'
) COMMENT='本地账号审计表（登录/注册/注销，不含密码/令牌/密钥）';
