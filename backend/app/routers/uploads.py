from fastapi import APIRouter, Depends, UploadFile
from starlette.concurrency import run_in_threadpool

from ..deps import Session, require_admin
from ..images import process_upload, read_upload, store_image

router = APIRouter(prefix="/admin/uploads", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("", status_code=201)
async def upload_product_photo(file: UploadFile, session: Session) -> dict:
    processed = await run_in_threadpool(process_upload, await read_upload(file))
    saved = await store_image(session, processed)
    return {"url": saved.url, "width": saved.width, "height": saved.height}
