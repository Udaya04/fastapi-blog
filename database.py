from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from config import settings





SQLALCHEMY_DATABASE_URL=settings.DATABASE_URL


engine=create_async_engine(
    SQLALCHEMY_DATABASE_URL, ## Enable SQL query logging for debugging
)


AsyncSessionlocal=async_sessionmaker(engine,class_=AsyncSession,expire_on_commit=False) ## expire_on_commit is used to prevent the session from being closed after commit


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionlocal() as session:
        yield session
        
