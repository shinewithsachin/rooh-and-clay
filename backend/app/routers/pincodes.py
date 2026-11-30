from typing import Annotated

from fastapi import APIRouter, Path, Response

from ..pincodes import lookup

router = APIRouter(prefix="/pincodes", tags=["catalog"])


@router.get("/{pincode}")
async def pincode_info(pincode: Annotated[str, Path(pattern=r"^[1-9]\d{5}$")], response: Response) -> dict:
    """
    City/state for a PIN code. Unknown PINs return found=false (not 404), so the
    storefront can tell "no such PIN" apart from "endpoint unavailable".
    """
    info = lookup(pincode)
    # Postal data changes rarely; let browsers and proxies reuse answers for a day.
    response.headers["Cache-Control"] = "public, max-age=86400"
    if info is None:
        return {"pincode": pincode, "found": False}
    return {
        "pincode": pincode,
        "found": True,
        "city": info.city,
        "state": info.state,
        "states": list(info.states),
        "localities": list(info.localities),
    }
