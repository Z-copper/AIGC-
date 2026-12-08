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
        Revision revision,
        Artifacts artifacts
) {
    public record AgentRuntime(String cmd, String script, long timeoutMs, String mode,
                               String url, List<String> mockInsufficientOnce) {
        /** 只有显式声明 subprocess / http 才真跑，其余一律按 mock。 */
        public boolean mockMode() {
            return !"subprocess".equalsIgnoreCase(mode) && !"http".equalsIgnoreCase(mode);
        }

        public boolean httpMode() {
            return "http".equalsIgnoreCase(mode);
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

    /** 产物落盘目录：Python 写文件、控制面只读，库里只存 ref。 */
    public record Artifacts(String dir) {
    }
}
