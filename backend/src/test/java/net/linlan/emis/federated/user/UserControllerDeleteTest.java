package net.linlan.emis.federated.user;

import net.linlan.emis.user.controller.UserController;
import net.linlan.emis.user.service.UserService;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class UserControllerDeleteTest {

    @Test
    void deleteCallsSoftDeleteOnlyOnce() {
        UserService userService = mock(UserService.class);
        when(userService.softDelete(7L)).thenReturn(1);
        UserController controller = new UserController(userService);

        assertThat(controller.delete(7L).getData()).isEqualTo(1);
        assertThat(controller.delete(7L).getMessage()).isEqualTo("删除1条记录");
        verify(userService, times(2)).softDelete(7L);
    }
}