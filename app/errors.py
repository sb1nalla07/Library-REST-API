class AppError(Exception):
    def __init__(self, status, code, message, field=None, **details):
        super().__init__(message)
        self.status = status
        self.code = code
        self.field = field
        self.details = details


class NotFound(AppError):
    def __init__(self, entity, ident):
        super().__init__(404, f"{entity.upper()}_NOT_FOUND", "Объект не найден", id=ident)


class Conflict(AppError):
    def __init__(self, code, message):
        super().__init__(409, code, message)


class Unauthorized(AppError):
    def __init__(self):
        super().__init__(401, "UNAUTHORIZED", "Неверные учётные данные или токен")


class Forbidden(AppError):
    def __init__(self):
        super().__init__(403, "FORBIDDEN", "Недостаточно прав")


class StorageError(AppError):
    def __init__(self):
        super().__init__(502, "STORAGE_UNAVAILABLE", "Ошибка доступа к хранилищу сканов")
