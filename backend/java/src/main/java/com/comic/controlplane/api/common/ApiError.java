package com.comic.controlplane.api.common;

/** 业务异常：带 HTTP 状态码，由 ApiExceptionHandler 转成统一返回格式。 */
public class ApiError extends RuntimeException {

    private final int status;

    public ApiError(int status, String message) {
        super(message);
        this.status = status;
    }

    public int status() {
        return status;
    }
}
