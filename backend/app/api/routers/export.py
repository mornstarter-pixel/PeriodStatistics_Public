from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.timezone import today_in_app_tz
from app.db.session import get_db
from app.models.user import User
from app.services.exporter import build_export_csv, to_excel_friendly_csv_bytes

router = APIRouter(prefix="/export", tags=["export"])


@router.get("/csv")
def export_csv(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> Response:
    csv_content = build_export_csv(db, current_user.id)
    csv_bytes = to_excel_friendly_csv_bytes(csv_content)
    filename = f"period_statistics_{today_in_app_tz().isoformat()}.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
