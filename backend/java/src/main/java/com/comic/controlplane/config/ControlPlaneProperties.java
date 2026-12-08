package com.comic.controlplane.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.List;

/**
 * 控制面配置。对应 application.yml 的 comic.control-plane。
 */
@ConfigurationProperties(prefix = "comic.control-plane")
public record ControlPlaneProperties(
        AgentRuntime agentRuntime,
        MediaGateway mediaGateway,
        Llm llm,
        Revision revision
) {
    public record AgentRuntime(String cmd, String script, long timeoutMs, String mode,
                               List<String> mockInsufficientOnce) {
        public boolean mockMode() {
            return !"subprocess".equalsIgnoreCase(mode);
        }

        public List<String> insufficientOnce() {
            return mockInsufficientOnce == null ? List.of() : mockInsufficientOnce;
        }
    }

    public record MediaGateway(String url) {
    }

    public record Llm(String mode, String deepseekKey, String deepseekBaseUrl) {
    }

    public record Revision(int maxRounds) {
    }
}
