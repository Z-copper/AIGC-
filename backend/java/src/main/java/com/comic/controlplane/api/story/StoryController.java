package com.comic.controlplane.api.story;

import com.comic.controlplane.api.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 故事阶段的读接口：梗概、分集、角色（含人物形象）。
 * 统一返回 {code, msg, data}。
 */
@RestController
@RequestMapping("/api/runs/{runNo}/story")
public class StoryController {

    private final StoryService service;

    public StoryController(StoryService service) {
        this.service = service;
    }

    @GetMapping
    public ApiResponse story(@PathVariable String runNo) {
        return ApiResponse.ok(service.story(runNo));
    }
}
