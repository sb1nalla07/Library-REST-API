import httpx

from app.errors import AppError, NotFound


class OpenLibrary:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def fetch(self, isbn: str) -> str:
        url = f"https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg?default=false"
        try:
            async with self.http.stream("GET", url, follow_redirects=True) as response:
                if response.status_code == 404:
                    raise NotFound("cover", isbn)
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith("image/"):
                    raise AppError(502, "INVALID_COVER", "Сервис вернул неверный формат обложки")
                return url
        except httpx.HTTPError as exc:
            raise AppError(502, "COVER_UNAVAILABLE", "Open Library недоступна") from exc
