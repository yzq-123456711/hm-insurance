class ApplicationError(Exception):

    status_code: int = 500
    code: str = "Application_ERROR"
    message: str = "服务器内务错误"
