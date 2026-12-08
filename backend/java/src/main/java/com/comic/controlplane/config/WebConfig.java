package com.comic.controlplane.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.nio.file.Path;

/**
 * CORS：前端 studio-web(5173) 调 control-plane(8080)。
 * 静态资源：产物目录里的图片（定妆图等）由控制面直出，前端按 URL 引用。
 */
@Configuration
public class WebConfig implements WebMvcConfigurer {

    private final ControlPlaneProperties props;

    public WebConfig(ControlPlaneProperties props) {
        this.props = props;
    }

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/api/**")
                .allowedOrigins("http://localhost:5173", "http://127.0.0.1:5173")
                .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS")
                .allowedHeaders("*")
                .allowCredentials(true);
    }

    /**
     * /artifacts/** 映射到产物根目录。
     *
     * 定妆图的来源可以是 AI 平台、也可以是人工绘制或从别处下载——只要文件按
     * &lt;runNo&gt;/cast/&lt;anchor&gt;_&lt;view&gt;.png 落位，页面就能显示。控制面不关心谁生成的。
     */
    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        Path dir = Path.of(props.artifacts().dir()).toAbsolutePath().normalize();
        registry.addResourceHandler("/artifacts/**")
                .addResourceLocations(dir.toUri().toString());
    }
}
