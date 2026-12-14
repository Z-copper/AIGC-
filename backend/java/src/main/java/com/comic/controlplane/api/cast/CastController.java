package com.comic.controlplane.api.cast;

import com.comic.controlplane.api.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 人物外观审查接口：出完定妆图后，把角色逐个摆给用户，确认满意或打回。
 * 统一返回 {code, msg, data}。
 */
@RestController
@RequestMapping("/api/runs/{runNo}/cast")
public class CastController {

    private final CastService service;

    public CastController(CastService service) {
        this.service = service;
    }

    public record ReviewRequest(String decision, String comment) {
    }

    @GetMapping
    public ApiResponse cast(@PathVariable String runNo) {
        return ApiResponse.ok(service.cast(runNo));
    }

    @PostMapping("/{anchor}/review")
    public ApiResponse review(@PathVariable String runNo, @PathVariable String anchor,
                              @RequestBody ReviewRequest body) {
        return ApiResponse.ok(service.review(runNo, anchor, body.decision(), body.comment()));
    }
}
