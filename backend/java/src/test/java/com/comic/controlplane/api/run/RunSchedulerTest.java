package com.comic.controlplane.api.run;

import com.comic.controlplane.api.common.ApiResponse;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;

import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class RunSchedulerTest {

    @Test
    void triggerDuringDispatchSchedulesAnotherPass() throws Exception {
        RunService service = mock(RunService.class);
        @SuppressWarnings("unchecked")
        ObjectProvider<RunService> provider = mock(ObjectProvider.class);
        when(provider.getObject()).thenReturn(service);
        CountDownLatch started = new CountDownLatch(1);
        CountDownLatch release = new CountDownLatch(1);
        CountDownLatch secondPass = new CountDownLatch(1);
        AtomicInteger calls = new AtomicInteger();
        when(service.dispatch("R-TEST")).thenAnswer(invocation -> {
            if (calls.incrementAndGet() == 1) {
                started.countDown();
                if (!release.await(5, TimeUnit.SECONDS)) {
                    throw new IllegalStateException("dispatch was not released");
                }
            } else {
                secondPass.countDown();
            }
            return new ApiResponse.DispatchData("R-TEST", "READY", 0, null, Map.of());
        });

        RunScheduler scheduler = new RunScheduler(provider);
        try {
            assertTrue(scheduler.trigger("R-TEST"));
            assertTrue(started.await(5, TimeUnit.SECONDS));
            assertFalse(scheduler.trigger("R-TEST"));
            release.countDown();
            assertTrue(secondPass.await(5, TimeUnit.SECONDS));
        } finally {
            release.countDown();
            scheduler.shutdown();
        }
    }
}
