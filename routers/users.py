from typing import Annotated

from fastapi import APIRouter, HTTPException, status, Depends, Response,UploadFile,File,Query
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import models
from database import get_db
from schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    PaginatedPostsResponse,
    PostResponse,
    ResetPasswordRequest,
    Token,
    UserCreate,
    UserPrivate,
    UserPublic,
    UserUpdate,
)
from fastapi.security import  OAuth2PasswordRequestForm
from auth import (
    CurrentUser,
    create_access_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from datetime import UTC, datetime, timedelta
from config import settings
from email_utils import send_password_reset_email
from starlette.concurrency import run_in_threadpool
from image_utils import process_profile_image,delete_profile_image
from PIL import UnidentifiedImageError
router = APIRouter()







@router.post("",response_model=UserPrivate,status_code=status.HTTP_201_CREATED)
async def create_user(user:UserCreate,db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(models.User).where(func.lower(models.User.username)==func.lower(user.username)))
    existing_user=result.scalars().first()

    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail='Username already Exists')
    


    result=await db.execute(select(models.User).where(func.lower(models.User.email)==func.lower(user.email)))
    existing_email=result.scalars().first()

    if existing_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail='Email already Exists')
    

    new_user = models.User(
        username=user.username,
        email=user.email,
        password_hash=hash_password(user.password)
    )

    db.add(new_user) ## add new user  into database
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists",
        )
    await db.refresh(new_user)


    return new_user



@router.post("/login",response_model=Token)
async def login_for_access_token(form_data:Annotated[OAuth2PasswordRequestForm,Depends()],db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(models.User).where(func.lower(models.User.email)==form_data.username.lower()))
    user=result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    return Token(access_token=access_token, token_type="bearer")




@router.get("/me",response_model=UserPrivate)
async def get_current_user(current_user:CurrentUser):
    return current_user 


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    reset_request: ForgotPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result=await db.execute(select(models.User).where(func.lower(models.User.email)==reset_request.email.lower()))
    user=result.scalars().first()

    if not user:
        return {"message":"If that email exists, a password reset link has been sent."}

    token=generate_reset_token()
    token_hash=hash_reset_token(token)
    expires_at=datetime.now(UTC)+timedelta(minutes=settings.reset_token_expire_minutes)

    await db.execute(delete(models.PasswordResetToken).where(models.PasswordResetToken.user_id==user.id))
    db.add(
        models.PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    await db.commit()

    await send_password_reset_email(
        to_email=user.email,
        username=user.username,
        token=token,
    )

    return {"message":"If that email exists, a password reset link has been sent."}


@router.post("/reset-password")
async def reset_password(
    reset_request: ResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    token_hash=hash_reset_token(reset_request.token)
    now=datetime.now(UTC)

    result=await db.execute(
        select(models.PasswordResetToken)
        .options(selectinload(models.PasswordResetToken.user))
        .where(
            models.PasswordResetToken.token_hash==token_hash,
            models.PasswordResetToken.expires_at > now,
        )
    )
    reset_token=result.scalars().first()

    if not reset_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    reset_token.user.password_hash=hash_password(reset_request.new_password)
    await db.delete(reset_token)
    await db.commit()

    return {"message":"Password reset successfully"}


@router.post("/change-password")
async def change_password(
    password_request: ChangePasswordRequest,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if not verify_password(password_request.current_password,current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    current_user.password_hash=hash_password(password_request.new_password)
    await db.commit()

    return {"message":"Password changed successfully"}


@router.get("/{user_id}",response_model=UserPublic)
async def get_user(user_id:int,db:Annotated[AsyncSession,Depends(get_db)]):
    result=await db.execute(select(models.User).where(models.User.id==user_id))
    existing_user=result.scalars().first()

    if not existing_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User Not Found")
    
    return existing_user



@router.get("/{user_id}/posts",response_model=PaginatedPostsResponse)
async def get_user_posts(
    user_id:int,
    db:Annotated[AsyncSession,Depends(get_db)],
    skip:int=Query(default=0,ge=0),
    limit:int=Query(default=settings.post_per_page,ge=1,le=100),
):
    result=await db.execute(select(models.User).where(models.User.id==user_id))
    user=result.scalars().first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User Not Found")

    total_result=await db.execute(select(func.count()).select_from(models.Post).where(models.Post.user_id==user_id))
    total=total_result.scalar() or 0

    result=await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.user_id==user_id)
        .order_by(models.Post.date_posted.desc())
        .offset(skip)
        .limit(limit)
    )
    posts=result.scalars().all()

    return PaginatedPostsResponse(
        posts=[PostResponse.model_validate(post) for post in posts],
        total=total,
        skip=skip,
        limit=limit,
        has_more=skip + len(posts) < total,
    )



@router.patch("/{user_id}",response_model=UserPrivate)
async def update_user(user_id:int,user_update:UserUpdate,current_user:CurrentUser,db:Annotated[AsyncSession,Depends(get_db)]):
    if user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You don't have permission to update this user")
    
    result=await db.execute(select(models.User).where(models.User.id==user_id))
    user=result.scalars().first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User Not Found")
    
    if user_update.username is not None and user_update.username.lower() != user.username.lower():
        result=await db.execute(select(models.User).where(func.lower(models.User.username)==func.lower(user_update.username)))
        existing_user=result.scalars().first()
        if existing_user and existing_user.id != user_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Username already Exists")
    
    if user_update.email is not None and user_update.email.lower() != user.email.lower():
        result=await db.execute(select(models.User).where(func.lower(models.User.email)==func.lower(user_update.email)))
        existing_email=result.scalars().first()
        if existing_email and existing_email.id != user_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Email already Exists")
    
    if user_update.email is not None:
        user.email=user_update.email.lower()
    if user_update.username is not None:
        user.username=user_update.username

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already exists",
        )
    await db.refresh(user)
    return user




@router.delete("/{user_id}",status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id:int,current_user:CurrentUser,db:Annotated[AsyncSession,Depends(get_db)]):
    if user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You don't have permission to delete this user")

    result=await db.execute(select(models.User).where(models.User.id==user_id))
    user=result.scalars().first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User Not Found")
    
    await db.delete(user)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)





@router.post("/{user_id}/profile-picture",response_model=UserPrivate)
async def upload_profile_picture(
    user_id:int,
    current_user:CurrentUser,
    db:Annotated[AsyncSession,Depends(get_db)],
    file:UploadFile=File(...),
):
    if user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You don't have permission to update this user")

    if file.content_type is None or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="File must be an image")

    content=await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Empty file uploaded")

    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,detail="Image is too large")

    result=await db.execute(select(models.User).where(models.User.id==user_id))
    user=result.scalars().first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User Not Found")

    old_image_file=user.image_file

    try:
        new_image_file=await run_in_threadpool(process_profile_image,content)
    except UnidentifiedImageError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid image file")

    user.image_file=new_image_file

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        await run_in_threadpool(delete_profile_image,new_image_file)
        raise

    await db.refresh(user)
    await run_in_threadpool(delete_profile_image,old_image_file)

    return user









