package com.comic.controlplane.api.view;

import com.comic.controlplane.api.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

/**
 * 用户端补齐的读模型（P2 用户端 5 处）：
 *   - board：分镜机位（景别/运镜/动机/转场），给分镜表真数据；
 *   - media：每镜花费（估价产物的 clips），给花费页真数据；
 *   - package：素材包清单 + AI 生成标识（合规要求，见标识办法）；
 *   - market：选题映射 / 趋势 / 对标 / 定位，市场页真数据；
 *   - artifacts：单环节产物原文，创作工坊「查看产物」用。
 *
 * 全部只读 artifacts，不写库、不抢锁。数据缺时 live=false / found=false，
 * 前端显示「还没跑到」，绝不用假数据顶上。
 *
 * 返回值一律走 ApiResponse.ok(...)：前端 client.ts 的 request() 只认
 * {code:0,msg,data}，返回裸 Map 会让前端在解包时抛错（曾经「查看产物」
 * 永远显示「没取到产物」就是栽在这里）。
 */
@RestController
public class UserViewController {

    private final UserViewService service;

    public UserViewController(UserViewService service) {
        this.service = service;
    }

    @GetMapping("/api/runs/{runNo}/board")
    public ApiResponse board(@PathVariable String runNo) {
        return ApiResponse.ok(service.board(runNo));
    }

    @GetMapping("/api/runs/{runNo}/media")
    public ApiResponse media(@PathVariable String runNo) {
        return ApiResponse.ok(service.media(runNo));
    }

    @GetMapping("/api/runs/{runNo}/package")
    public ApiResponse package_(@PathVariable String runNo) {
        return ApiResponse.ok(service.packageList(runNo));
    }

    /** 市场分析读模型：选题映射 / 趋势 / 对标 / 定位，market 页真数据来源。 */
    @GetMapping("/api/runs/{runNo}/market")
    public ApiResponse market(@PathVariable String runNo) {
        return ApiResponse.ok(service.market(runNo));
    }

    /**
     * 单环节产物原文。创作工坊「查看产物」用：环节跑完点什么就能看到它生产了什么。
     * 没跑到或没产物时 found=false，前端显示「还没跑到」，不放假数据。
     */
    @GetMapping("/api/runs/{runNo}/artifacts/{stepKey}")
    public ApiResponse artifact(@PathVariable String runNo, @PathVariable String stepKey) {
        return ApiResponse.ok(service.artifact(runNo, stepKey));
    }
}
