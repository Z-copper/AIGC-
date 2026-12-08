package com.comic.controlplane.envelope;

/**
 * 产物引用：ref://类型/run/步骤
 * 下游通过 ref 引用上游产物，不复制正文。
 */
public record ArtifactRef(String type, String runNo, String stepKey) {

    public String toUri() {
        return "ref://" + type + "/" + runNo + "/" + stepKey;
    }

    public static ArtifactRef of(String uri) {
        String body = uri.startsWith("ref://") ? uri.substring("ref://".length()) : uri;
        String[] parts = body.split("/", 3);
        if (parts.length < 3) {
            throw new IllegalArgumentException("非法 ref uri: " + uri);
        }
        return new ArtifactRef(parts[0], parts[1], parts[2]);
    }
}
