package com.comic.controlplane.api;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * 用户端补齐的读模型（P2 用户端 5 处）：
 *   - board：分镜机位（景别/运镜/动机/转场），给分镜表真数据；
 *   - media：每镜花费（估价产物的 clips），给花费页真数据；
 *   - package：素材包清单 + AI 生成标识（合规要求，见标识办法）。
 *
 * 全部只读 artifacts，不写库、不抢锁。数据缺时 live=false，
 * 前端显示「还没跑到」，绝不用假数据顶上。
 */
@RestController
public class UserViewController {

    private final UserViewService service;

    public UserViewController(UserViewService service) {
        this.service = service;
    }

    @GetMapping("/api/runs/{runNo}/board")
    public Map<String, Object> board(@PathVariable String runNo) {
        return service.board(runNo);
    }

    @GetMapping("/api/runs/{runNo}/media")
    public Map<String, Object> media(@PathVariable String runNo) {
        return service.media(runNo);
    }

    @GetMapping("/api/runs/{runNo}/package")
    public Map<String, Object> package_(@PathVariable String runNo) {
        return service.packageList(runNo);
    }

    /** 市场分析读模型：选题映射 / 趋势 / 对标 / 定位，market 页真数据来源。 */
    @GetMapping("/api/runs/{runNo}/market")
    public Map<String, Object> market(@PathVariable String runNo) {
        return service.market(runNo);
    }

    /**
     * 单环节产物原文。创作工坊「查看产物」用：环节跑完点什么就能看到它生产了什么。
     * 没跑到或没产物时 found=false，前端显示「还没跑到」，不放假数据。
     */
    @GetMapping("/api/runs/{runNo}/artifacts/{stepKey}")
    public Map<String, Object> artifact(@PathVariable String runNo, @PathVariable String stepKey) {
        return service.artifact(runNo, stepKey);
    }
}
