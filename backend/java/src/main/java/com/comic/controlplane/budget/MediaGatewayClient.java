package com.comic.controlplane.budget;

import com.comic.controlplane.api.common.ApiError;
import com.comic.controlplane.config.ControlPlaneProperties;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * media-gateway 的客户端：只做两件事——问价、下单。
 *
 * 第一期网关里全是 Mock Provider，不联网不花钱；第二期把网关内部的 Provider
 * 换成真平台，这里一行都不用改。网关没起来时直接报错，不假装成功。
 */
@Component
public class MediaGatewayClient {

    private final ControlPlaneProperties props;
    private final ObjectMapper mapper = new ObjectMapper();
    private final HttpClient http = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5))
            .build();

    public MediaGatewayClient(ControlPlaneProperties props) {
        this.props = props;
    }

    /** 问价：只算钱，不产生任务。渠道与镜数决定了单价口径。 */
    public int quote(String runNo, String channel, int count, double seconds) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("runNo", runNo);
        body.put("episodes", 1);
        body.put("shotsPerEpisode", count);
        body.put("channels", java.util.List.of(channel));
        body.put("shots", java.util.stream.IntStream.range(0, count)
                .mapToObj(i -> Map.of("seconds", seconds))
                .toList());
        JsonNode data = post("/api/estimate", body);
        return data.path("totalCredit").asInt(0);
    }

    /** 出片成本预估（整集口径，不产生任务、不扣费）。 */
    public int estimate(String runNo, int episodes, int shotsPerEpisode) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("runNo", runNo);
        body.put("episodes", episodes);
        body.put("shotsPerEpisode", shotsPerEpisode);
        JsonNode data = post("/api/estimate", body);
        return data.path("totalCredit").asInt(0);
    }

    /** 提交一次生成，返回这次要扣的积分。 */
    public int generate(String runNo, String channel, int count, double seconds) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("runNo", runNo);
        body.put("channel", channel);
        body.put("count", count);
        body.put("seconds", seconds);
        JsonNode data = post("/api/generate", body);
        return data.path("credit").asInt(0);
    }

    private JsonNode post(String path, Map<String, Object> body) {
        String base = props.mediaGateway() == null ? "" : props.mediaGateway().url();
        if (base == null || base.isBlank()) {
            throw new ApiError(502, "没有配置 media-gateway 地址");
        }
        try {
            HttpRequest request = HttpRequest.newBuilder()
                    .uri(URI.create(base + path))
                    .timeout(Duration.ofSeconds(30))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body)))
                    .build();
            HttpResponse<String> resp = http.send(request, HttpResponse.BodyHandlers.ofString());
            if (resp.statusCode() != 200) {
                throw new ApiError(502, "media-gateway 返回 " + resp.statusCode() + "：" + trim(resp.body()));
            }
            JsonNode root = mapper.readTree(resp.body());
            if (root.path("code").asInt(-1) != 0) {
                throw new ApiError(502, "media-gateway 报错：" + root.path("msg").asText());
            }
            return root.path("data");
        } catch (ApiError e) {
            throw e;
        } catch (Exception e) {
            throw new ApiError(502, "调 media-gateway 失败（" + base + "）：" + e.getMessage());
        }
    }

    private String trim(String s) {
        String t = s == null ? "" : s.replace("\n", " ").trim();
        return t.length() > 160 ? t.substring(0, 160) : t;
    }
}
