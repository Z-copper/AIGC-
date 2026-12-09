package com.comic.controlplane.state;

/**
 * 生产阶段：一个选题 → 一集成片，拆成四阶段。
 */
public enum Stage {
    MARKET,  // 市场分析
    STORY,   // 故事开发
    BOARD,   // 分镜与资产
    MEDIA;   // 媒体生成

    /**
     * 上一个阶段。MARKET 没有上游，返回 null。
     *
     * 阶段之间靠「同项目、上一阶段、最近一次跑成功」的运行取产物——
     * 一个 run 只跑一个阶段，下游阶段必须知道去哪找上游那份数据。
     */
    public Stage previous() {
        return switch (this) {
            case MARKET -> null;
            case STORY -> MARKET;
            case BOARD -> STORY;
            case MEDIA -> BOARD;
        };
    }
}
