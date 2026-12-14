package com.comic.controlplane.api.project;

import com.comic.controlplane.api.common.ApiResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** 项目库接口。项目列表页读这里，不再用前端常量。 */
@RestController
@RequestMapping("/api/projects")
public class ProjectController {

    private final ProjectService service;

    public ProjectController(ProjectService service) {
        this.service = service;
    }

    public record CreateProjectRequest(String name, String topic, String genre, String artStyle,
                                       Integer episodeCount, Integer budgetPerEpisode) {
    }

    @GetMapping
    public ApiResponse list() {
        return ApiResponse.ok(service.list());
    }

    @GetMapping("/{id}")
    public ApiResponse get(@PathVariable long id) {
        return ApiResponse.ok(service.get(id));
    }

    @PostMapping
    public ApiResponse create(@RequestBody CreateProjectRequest body) {
        return ApiResponse.ok(service.create(body.name(), body.topic(), body.genre(),
                body.artStyle(), body.episodeCount(), body.budgetPerEpisode()));
    }
}
