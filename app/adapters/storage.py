import asyncio
from contextlib import asynccontextmanager

from aiohttp import ClientError as HTTPError
from botocore.exceptions import BotoCoreError, ClientError

from app.errors import NotFound, StorageError


@asynccontextmanager
async def translate_errors():
    try:
        yield
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise NotFound("scan", "page") from exc
        raise StorageError() from exc
    except (HTTPError, BotoCoreError, TimeoutError) as exc:
        raise StorageError() from exc


class S3Storage:
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    async def ensure_bucket(self):
        for attempt in range(10):
            try:
                async with translate_errors():
                    try:
                        await self.client.head_bucket(Bucket=self.bucket)
                    except ClientError as e:
                        if e.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                            raise
                        await self.client.create_bucket(Bucket=self.bucket)
                    return
            except StorageError:
                if attempt == 9:
                    raise
                await asyncio.sleep(2)

    async def put(self, key, data):
        async with translate_errors():
            await self.client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType="image/jpeg"
            )

    async def get(self, key):
        async with translate_errors():
            response = await self.client.get_object(Bucket=self.bucket, Key=key)
            async with response["Body"] as stream:
                return await stream.read()

    async def any(self, prefix):
        async with translate_errors():
            response = await self.client.list_objects_v2(
                Bucket=self.bucket, Prefix=prefix, MaxKeys=1
            )
            return bool(response.get("Contents"))

    async def delete(self, key):
        async with translate_errors():
            await self.client.head_object(Bucket=self.bucket, Key=key)
            await self.client.delete_object(Bucket=self.bucket, Key=key)
