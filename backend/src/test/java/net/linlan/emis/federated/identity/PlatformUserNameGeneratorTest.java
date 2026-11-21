package net.linlan.emis.federated.identity;

import net.linlan.emis.user.mapper.EmisUserMapper;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class PlatformUserNameGeneratorTest {

    @Test
    void githubNameUsesNumericSubject() {
        EmisUserMapper mapper = mock(EmisUserMapper.class);
        when(mapper.countByUserNameIncludeDeleted(anyString())).thenReturn(0);
        assertThat(new PlatformUserNameGenerator(mapper).generate("github", "12345"))
                .isEqualTo("gh_12345");
    }

    @Test
    void wechatNameDoesNotLeakUnionId() {
        EmisUserMapper mapper = mock(EmisUserMapper.class);
        when(mapper.countByUserNameIncludeDeleted(anyString())).thenReturn(0);
        String base = new PlatformUserNameGenerator(mapper).generate("wechat", "union-secret-1");
        assertThat(base).startsWith("wx_").hasSize(15).doesNotContain("union-secret-1");
    }

    @Test
    void conflictFallsBackToSuffix() {
        EmisUserMapper mapper = mock(EmisUserMapper.class);
        when(mapper.countByUserNameIncludeDeleted("gh_1")).thenReturn(1);
        when(mapper.countByUserNameIncludeDeleted("gh_1_2")).thenReturn(0);
        assertThat(new PlatformUserNameGenerator(mapper).generate("github", "1")).isEqualTo("gh_1_2");
    }
}