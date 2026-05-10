from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def error_body(error: str, message: str) -> dict[str, str]:
    return {"error": error, "message": message}


def not_found(message: str = "resource not found") -> HTTPException:
    return HTTPException(404, error_body("not_found", message))


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            return JSONResponse(exc.status_code, exc.detail)
        return JSONResponse(exc.status_code, error_body("http_error", str(exc.detail)))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", []))
        message = first.get("msg", "invalid request")
        return JSONResponse(
            400,
            error_body(
                "invalid_parameter", f"{location}: {message}" if location else message
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(500, error_body("internal_error", str(exc)))
