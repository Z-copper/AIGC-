package com.comic.controlplane.api.project;

import com.comic.controlplane.api.common.ApiError;
import com.comic.controlplane.api.common.ApiResponse;
import com.comic.controlplane.repo.ProjectRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/** 项目库：项目本身只存选题与配置，进度、花费从它最新那次运行取，不重复存。 */
@Service
public class ProjectService {

    private final ProjectRepository repo;

    public ProjectService(ProjectRepository repo) {
        this.repo = repo;
    }

    public List<ApiResponse.ProjectView> list() {
        return repo.list().stream().map(ProjectService::toView).toList();
    }

    public ApiResponse.ProjectView get(long id) {
        return repo.find(id).map(ProjectService::toView)
                .orElseThrow(() -> new ApiError(404, "没有这个项目: " + id));
    }

    @Transactional
    public ApiResponse.ProjectView create(String name, String topic, String genre, String artStyle,
                                          Integer episodeCount, Integer budgetPerEpisode) {
        if (name == null || name.isBlank()) {
            throw new ApiError(400, "项目名不能为空");
        }
        if (topic == null || topic.isBlank()) {
            throw new ApiError(400, "选题不能为空");
        }
        String style = artStyle == null || artStyle.isBlank() ? "ANIME" : artStyle.trim().toUpperCase();
        if (!"ANIME".equals(style) && !"REAL".equals(style)) {
            throw new ApiError(400, "artStyle 只能是 ANIME / REAL");
        }
        int eps = episodeCount == null ? 1 : episodeCount;
        int budget = budgetPerEpisode == null ? 600 : budgetPerEpisode;
        if (eps <= 0) {
            throw new ApiError(400, "集数必须大于 0");
        }
        if (budget <= 0) {
            throw new ApiError(400, "单集预算必须大于 0");
        }
        long id = repo.insert(name.trim(), topic.trim(), genre == null ? "" : genre.trim(), style, eps, budget);
        return get(id);
    }

    /** 三态展示口径：没跑过是草稿；跑完所有环节是已完成；其余算制作中。 */
    private static String displayStatus(ProjectRepository.ProjectRow r) {
        if (r.runNo() == null || r.runNo().isBlank()) {
            return "草稿";
        }
        if ("SUCCEEDED".equals(r.runStatus()) && r.stepsTotal() > 0 && r.stepsDone() == r.stepsTotal()) {
            return "已完成";
        }
        return "制作中";
    }

    private static ApiResponse.ProjectView toView(ProjectRepository.ProjectRow r) {
        return new ApiResponse.ProjectView(r.id(), r.name(), r.topic(), r.genre(), r.artStyle(),
                r.episodeCount(), r.budgetPerEpisode(), r.coverRef(), displayStatus(r),
                r.runNo(), r.stage(), r.runStatus(), r.stepsDone(), r.stepsTotal(),
                r.spentCredit(), r.budgetCredit(), r.updated());
    }
}
