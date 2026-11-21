package net.linlan.emis.federated.provider;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;


class WechatErrcodeMapperTest {

    @Test
    void mapsCodeErrors() {
        assertThat(WechatErrcodeMapper.map("40029").getCode()).isEqualTo(40112);
        assertThat(WechatErrcodeMapper.map("40163").getCode()).isEqualTo(40112);
    }

    @Test
    void mapsCredentialErrors() {
        for (String errcode : new String[]{"40013", "40125", "40001"}) {
            assertThat(WechatErrcodeMapper.map(errcode).getCode()).isEqualTo(40114);
        }
    }

    @Test
    void mapsProviderErrors() {
        for (String errcode : new String[]{"-1", "45011", "99999", null}) {
            assertThat(WechatErrcodeMapper.map(errcode).getCode()).isEqualTo(50200);
        }
    }

    @Test
    void labelDoesNotContainErrmsg() {
        assertThat(WechatErrcodeMapper.label("40029")).isEqualTo("wechat:40029");
    }
}