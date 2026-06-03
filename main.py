from fastapi import FastAPI, Request,HTTPException,status,Depends
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from typing import Annotated

from sqlalchemy import select,func
from  sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
import models
from contextlib import asynccontextmanager
from database import engine,get_db
from fastapi.exception_handlers import request_validation_exception_handler
from routers import users
from routers import posts
from config import settings




@asynccontextmanager
async def lifespan(app:FastAPI):
    yield
    ## Dispose the engine when the application shuts down to close all connections
    await engine.dispose()



# 1. Main engine create kiya
app = FastAPI(lifespan=lifespan)
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(posts.router, prefix="/api/posts", tags=["Posts"])

app.mount("/static",StaticFiles(directory="static"),name="static")

app.mount("/media",StaticFiles(directory="media"),name="media")


# 2. FastAPI ko bataya ki HTML files 'templates' folder mein hain
templates = Jinja2Templates(directory="templates")

@app.get("/",include_in_schema=False,name="home")
@app.post("/post",include_in_schema=False,name="posts")
async def home_page(request: Request,db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(func.count()).select_from(models.Post))
    total=result.scalar() or 0

    result=await db.execute(select(models.Post).options(selectinload(models.Post.author)).order_by(models.Post.date_posted.desc()).limit(settings.post_per_page))
    posts=result.scalars().all()
    has_more=len(posts)<total

    return templates.TemplateResponse(
        request,
        "home.html",
        {
            "posts":posts,
            "total":total,
            "limit":settings.post_per_page,
            "has_more":has_more,
            "title":"Home"
        }
    )




@app.get("/posts/{post_id}", include_in_schema=False, name="post_page")
async def post_page(request:Request,post_id:int,db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(models.Post).options(selectinload(models.Post.author)).where(models.Post.id==post_id)
                            ,)
    post=result.scalars().first()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Post  Not Found")
    else:
        title=post.title[:50]
        return templates.TemplateResponse(
            request=request,
            name="post.html",
            context={"post":post,"title":title}
        )
    

@app.get("/users/{user_id}/posts", include_in_schema=False, name="user_posts")
async def user_posts_page(
    request: Request,
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    count_result = await db.execute(
        select(func.count())
        .select_from(models.Post)
        .where(models.Post.user_id == user_id),
    )
    total = count_result.scalar() or 0

    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.user_id == user_id)
        .order_by(models.Post.date_posted.desc())
        .limit(settings.post_per_page),
    )
    posts = result.scalars().all()

    has_more = len(posts) < total

    return templates.TemplateResponse(
        request,
        "user_posts.html",
        {
            "posts": posts,
            "user": user,
            "title": f"{user.username}'s Posts",
            "limit": settings.post_per_page,
            "has_more": has_more,
        },
    )








@app.post("/posts/{post_id}",include_in_schema=False,name="delete_post")
async def delete_post_page(request:Request,post_id:int,db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(models.Post).where(models.Post.id==post_id))
    post=result.scalars().first()

    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Post Not Found")
    
    await db.delete(post)
    await db.commit()
    return templates.TemplateResponse(
        request=request,
        name="delete_confirmation.html",
        context={"title":"Post Deleted"}
    )


@app.get("/login",include_in_schema=False,name="login_page")
async def login_page(request:Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"title":"Login"}
    )



@app.get("/register",include_in_schema=False,name="register_page")
async def register_page(request:Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"title":"Register"}
    )


@app.get("/account",include_in_schema=False,name="account_page")
async def account_page(request:Request):
    return templates.TemplateResponse(
        request=request,
        name="account.html",
        context={"title":"Account"}
    )



@app.get("/forgot-password",include_in_schema=False,name="forgot_password_page")
async def forgot_password_page(request:Request):
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"title":"Forgot Password"}
    )


@app.get("/reset-password",include_in_schema=False,name="reset_password_page")
async def reset_password_page(request:Request):
    response= templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={"title":"Reset Password"}
    )

    response.headers["Referrer-Policy"]="no-referrer"
    return response
     



@app.exception_handler(StarletteHTTPException) ##tell it to catch uh this starlett http exception the handler function receives the request 
async  def general_http_exception_handler(request:Request,exception:StarletteHTTPException):
    message=(
        exception.detail
        if exception.detail
        else "An error occurred,Please Check request and try again."
    )

    if request.url.path.startswith("/api"):
        return JSONResponse(
            status_code=exception.status_code,
            content={"detail":message},
        )
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code":exception.status_code,
            "title":exception.status_code,
            "message":message,
        },
        status_code=exception.status_code
    )



## RequestValidation Handler
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request:Request,exception:RequestValidationError):
    if request.url.path.startswith("/api"):
        return await request_validation_exception_handler(request, exception)
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code":status.HTTP_422_UNPROCESSABLE_CONTENT,
            "title":status.HTTP_422_UNPROCESSABLE_CONTENT,
            "message":"Invalid request. Please Check your input and  try again",

        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
    )
    
 
