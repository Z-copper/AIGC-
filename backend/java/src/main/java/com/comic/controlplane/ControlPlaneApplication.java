package com.comic.controlplane;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

/**
 * AI 漫剧自动化生产平台 · 工作流控制面（Java）启动类。
 * 职责：DAG 编排、7 态状态机、人工门、预算、对外 API。
 * 不做内容生成——内容全在 Python agent-runtime。
 */
@SpringBootApplication
@ConfigurationPropertiesScan
public class ControlPlaneApplication {
    public static void main(String[] args) {
        SpringApplication.run(ControlPlaneApplication.class, args);
    }
}
