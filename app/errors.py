from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class GatewayError(Exception):
    """An error returned to the client in OpenAI's error format."""

    def __init__(
        self,
        status_code: int,
        message: str,
        error_type: str,
        headers: dict[str, str] | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.error_type = error_type
        self.headers = headers or {}
        self.code = code


def error_response(error: GatewayError) -> JSONResponse:
    body = {
        "error": {
            "message": error.message,
            "type": error.error_type,
            "param": None,
            "code": error.code,
        }
    }
    return JSONResponse(body, status_code=error.status_code, headers=error.headers)


async def handle_gateway_error(request: Request, error: GatewayError) -> JSONResponse:
    return error_response(error)


async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"] if part != "body")
    message = f"{field}: {first['msg']}" if field else first["msg"]
    return error_response(GatewayError(400, message, "invalid_request_error"))


async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return error_response(GatewayError(500, "Internal server error.", "api_error"))
