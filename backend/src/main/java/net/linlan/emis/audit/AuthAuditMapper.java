package net.linlan.emis.audit;

import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface AuthAuditMapper {

    @Insert("INSERT INTO emis_auth_audit (event_time, event_type, event_result, error_code, request_id, " +
            "subject_type, user_id, tenant_id, client_id, client_ip, user_agent, subject_mask, extra_info) " +
            "VALUES (NOW(), #{eventType}, #{eventResult}, #{errorCode}, #{requestId}, " +
            "#{subjectType}, #{userId}, #{tenantId}, #{clientId}, #{clientIp}, #{userAgent}, " +
            "#{subjectMask}, #{extraInfo})")
    int insert(AuthAuditEvent event);
}
