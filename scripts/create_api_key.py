"""Create an API key and print it once. Only its hash is stored."""

import argparse
import asyncio

from app.auth import generate_api_key, hash_api_key
from app.database import SessionLocal, engine
from app.models import ApiKey


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


async def create_api_key(name: str, requests_per_minute: int) -> str:
    raw_key = generate_api_key()
    async with SessionLocal.begin() as session:
        session.add(
            ApiKey(
                name=name,
                key_hash=hash_api_key(raw_key),
                requests_per_minute=requests_per_minute,
            )
        )
    await engine.dispose()
    return raw_key


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--requests-per-minute", type=positive_int, default=60)
    args = parser.parse_args()
    print(asyncio.run(create_api_key(args.name, args.requests_per_minute)))


if __name__ == "__main__":
    main()
