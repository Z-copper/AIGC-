package com.comic.controlplane.state;

/**
 * 生产阶段：一个选题 → 一集成片，拆成四阶段。
 */
public enum Stage {
    MARKET,  // 市场分析
    STORY,   // 故事开发
    BOARD,   // 分镜与资产
    MEDIA    // 媒体生成
}
