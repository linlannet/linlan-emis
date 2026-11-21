package net.linlan.emis.federated.state;

import net.linlan.emis.federated.config.FederatedProperties;
import org.junit.jupiter.api.Test;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.*;

import static org.assertj.core.api.Assertions.assertThat;

class FederatedStateServiceTest {

    private FederatedStateService service(Duration ttl) {
        FederatedProperties props = new FederatedProperties();
        props.getState().setTtl(ttl);
        props.getState().setMaxEntries(100);
        return new FederatedStateService(props);
    }

    @Test
    void consumeIsOneShot() {
        FederatedStateService service = service(Duration.ofMinutes(10));
        FederatedState state = service.create("github", "verifier",
                FederatedState.ResponseMode.JSON, FederatedState.StateMode.LOGIN, null, null);

        assertThat(service.consume(state.state())).isNotNull();
        assertThat(service.consume(state.state())).isNull();
    }

    @Test
    void expiredStateIsRejected() {
        FederatedStateService service = service(Duration.ofMillis(1));
        FederatedState state = service.create("github", null,
                FederatedState.ResponseMode.JSON, FederatedState.StateMode.LOGIN, null, null);
        sleep(5);
        assertThat(service.consume(state.state())).isNull();
    }

    @Test
    void concurrentConsumeSucceedsOnce() throws Exception {
        FederatedStateService service = service(Duration.ofMinutes(10));
        FederatedState state = service.create("github", null,
                FederatedState.ResponseMode.JSON, FederatedState.StateMode.LOGIN, null, null);
        ExecutorService pool = Executors.newFixedThreadPool(8);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<Boolean>> futures = new ArrayList<>();
        for (int i = 0; i < 8; i++) {
            futures.add(pool.submit(() -> {
                start.await();
                return service.consume(state.state()) != null;
            }));
        }
        start.countDown();
        int successes = 0;
        for (Future<Boolean> future : futures) {
            if (future.get(5, TimeUnit.SECONDS)) {
                successes++;
            }
        }
        pool.shutdownNow();
        assertThat(successes).isEqualTo(1);
    }

    private static void sleep(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        }
    }
}