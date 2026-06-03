from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status,Query
from sqlalchemy import select,func
from  sqlalchemy.ext.asyncio import AsyncSession
import models

from database import get_db
from sqlalchemy.orm import selectinload

from schemas import PostCreate, PostResponse, PostUpdate,PaginatedPostsResponse
from auth import CurrentUser
from config import settings

router=APIRouter()


@router.get("",response_model=PaginatedPostsResponse)
async def get_posts(
    db: Annotated[AsyncSession, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=settings.post_per_page, ge=1, le=100)
):
    # Get the total number of posts
    total_result = await db.execute(select(func.count()).select_from(models.Post))
    total = total_result.scalar() or 0

    # Get the posts for the current page
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .order_by(models.Post.date_posted.desc())
        .offset(skip)
        .limit(limit)
    )
    posts = result.scalars().all()

    # Determine if there are more posts available
    has_more = skip + len(posts) < total

    return PaginatedPostsResponse(
        posts=[PostResponse.model_validate(post) for post in posts],
        total=total,
        skip=skip,
        limit=limit,
        has_more=has_more
    )
    



@router.get("/{post_id}", response_model=PostResponse)
async def get_post(post_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id)
    )
    post = result.scalars().first()

    if post:
        return post

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not Found")



@router.put("/{post_id}",response_model=PostResponse)
async def update_full_post(post_id:int,post_update:PostCreate,db:Annotated[AsyncSession,Depends(get_db)], current_user:CurrentUser):
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id)
    )
    post=result.scalars().first()
    
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Post Not Found")
    
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You don't have permission to update this post")
    
    post.title=post_update.title
    post.content=post_update.content

    await db.commit()
    await db.refresh(post, attribute_names=["author"])
    return post



@router.patch("/{post_id}", response_model=PostResponse)
async def update_post(post_id: int, post_update: PostUpdate, db: Annotated[AsyncSession, Depends(get_db)], current_user: CurrentUser):
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id)
    )
    post = result.scalars().first()

    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not Found")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You don't have permission to update this post")

    for key, value in post_update.model_dump(exclude_unset=True).items():
        setattr(post, key, value)

    await db.commit()
    await db.refresh(post, attribute_names=["author"])
    return post



@router.post("",response_model=PostResponse,status_code=status.HTTP_201_CREATED)
async def create_post(
    post:PostCreate,
    db:Annotated[AsyncSession,Depends(get_db)],
    current_user:CurrentUser
):
    
    new_post=models.Post(
        title=post.title,
        content=post.content,
        user_id=current_user.id
    )
    db.add(new_post)
    await db.commit()
    await db.refresh(new_post, attribute_names=["author"]) ## refresh the post to get the author relationship loaded
    return new_post





@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id:int,db:Annotated[AsyncSession,Depends(get_db)], current_user:CurrentUser):
    result=await db.execute(select(models.Post).where(models.Post.id==post_id))
    post=result.scalars().first()

    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Post Not Found")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You don't have permission to delete this post")

    await db.delete(post)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)




