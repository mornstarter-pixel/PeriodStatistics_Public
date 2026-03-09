from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.mailbox_message import MailboxMessage
from app.models.token_ledger import TokenLedger
from app.models.user import User
from app.schemas.mailbox import (
    ConversationSummary,
    MailTokenLedgerResponse,
    MailUserSummary,
    MailboxMessageCreateRequest,
    MailboxMessageResponse,
    MailboxTransferRequest,
    MailboxTransferResponse,
    WalletResponse,
)
from app.services.account_system import (
    create_mail_message,
    format_amount,
    normalize_amount,
    transfer_between_users,
    utc_now,
)

router = APIRouter(prefix="/mailbox", tags=["mailbox"])


def _to_message_response(message: MailboxMessage, sender_username: str, receiver_username: str) -> MailboxMessageResponse:
    return MailboxMessageResponse(
        id=message.id,
        sender_id=message.sender_id,
        receiver_id=message.receiver_id,
        sender_username=sender_username,
        receiver_username=receiver_username,
        content=message.content,
        created_at=message.created_at,
        read_at=message.read_at,
        related_token_delta=message.related_token_delta,
    )


@router.get("/users", response_model=list[MailUserSummary])
def list_mail_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MailUserSummary]:
    users = list(db.scalars(select(User).where(User.id != current_user.id).order_by(User.is_admin.desc(), User.id.asc())).all())
    return [
        MailUserSummary(
            id=user.id,
            username=user.username,
            is_admin=user.is_admin,
            is_finance_only=user.is_finance_only,
        )
        for user in users
    ]


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ConversationSummary]:
    messages = list(
        db.scalars(
            select(MailboxMessage)
            .where(or_(MailboxMessage.sender_id == current_user.id, MailboxMessage.receiver_id == current_user.id))
            .order_by(MailboxMessage.created_at.asc())
        ).all()
    )
    if not messages:
        return []

    partner_ids: set[int] = set()
    grouped: dict[int, list[MailboxMessage]] = defaultdict(list)
    for message in messages:
        partner_id = message.receiver_id if message.sender_id == current_user.id else message.sender_id
        partner_ids.add(partner_id)
        grouped[partner_id].append(message)

    users = list(db.scalars(select(User).where(User.id.in_(partner_ids))).all()) if partner_ids else []
    user_map = {user.id: user for user in users}

    items: list[ConversationSummary] = []
    for partner_id, bucket in grouped.items():
        last_message = bucket[-1]
        partner = user_map.get(partner_id)
        partner_is_finance_only = bool(partner.is_finance_only) if partner is not None else False
        partner_is_admin = bool(partner.is_admin) if partner is not None else False
        unread_count = sum(
            1
            for message in bucket
            if message.receiver_id == current_user.id and message.read_at is None and message.sender_id == partner_id
        )
        if partner_is_finance_only:
            unread_count = 0
        items.append(
            ConversationSummary(
                partner_id=partner_id,
                partner_username=partner.username if partner is not None else f"用户#{partner_id}",
                partner_is_admin=partner_is_admin,
                partner_is_finance_only=partner_is_finance_only,
                last_message=last_message.content,
                last_message_at=last_message.created_at,
                unread_count=unread_count,
            )
        )
    return sorted(items, key=lambda item: item.last_message_at, reverse=True)


@router.get("/messages/{partner_id}", response_model=list[MailboxMessageResponse])
def get_conversation_messages(
    partner_id: int,
    limit: int = Query(default=300, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MailboxMessageResponse]:
    partner = db.scalar(select(User).where(User.id == partner_id))
    if partner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")

    rows = list(
        db.scalars(
            select(MailboxMessage)
            .where(
                or_(
                    and_(MailboxMessage.sender_id == current_user.id, MailboxMessage.receiver_id == partner_id),
                    and_(MailboxMessage.sender_id == partner_id, MailboxMessage.receiver_id == current_user.id),
                )
            )
            .order_by(MailboxMessage.created_at.asc())
            .limit(limit)
        ).all()
    )

    changed = False
    mark_time = utc_now()
    for row in rows:
        if row.sender_id == partner_id and row.receiver_id == current_user.id and row.read_at is None:
            row.read_at = mark_time
            changed = True
    if changed:
        db.commit()

    return [
        _to_message_response(
            row,
            sender_username=current_user.username if row.sender_id == current_user.id else partner.username,
            receiver_username=current_user.username if row.receiver_id == current_user.id else partner.username,
        )
        for row in rows
    ]


@router.post("/messages", response_model=MailboxMessageResponse)
def send_message(
    payload: MailboxMessageCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MailboxMessageResponse:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="机器人账号不支持主动发送消息")
    if payload.receiver_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能给自己发消息")
    receiver = db.scalar(select(User).where(User.id == payload.receiver_id))
    if receiver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")
    if receiver.is_finance_only:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="机器人账号不接受主动消息")
    message = create_mail_message(
        db,
        sender_id=current_user.id,
        receiver_id=receiver.id,
        content=payload.content.strip(),
    )
    db.commit()
    db.refresh(message)
    return _to_message_response(
        message,
        sender_username=current_user.username,
        receiver_username=receiver.username,
    )


@router.post("/transfer", response_model=MailboxTransferResponse)
def transfer_tokens(
    payload: MailboxTransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MailboxTransferResponse:
    if current_user.is_finance_only:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="机器人账号不支持主动转账")
    if payload.receiver_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能给自己转账")

    sender = db.scalar(select(User).where(User.id == current_user.id))
    receiver = db.scalar(select(User).where(User.id == payload.receiver_id))
    if sender is None or receiver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")
    if receiver.is_finance_only:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="机器人账号不接受主动转账")

    amount = normalize_amount(payload.amount)
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="转账金额必须大于 0")

    note = (payload.note or "").strip()
    content = f"coin 转账 {format_amount(amount)} coin"
    if note:
        content = f"{content}，备注：{note}"

    message_id = transfer_between_users(
        db,
        sender=sender,
        receiver=receiver,
        amount=amount,
        sender_reason=f"转账给 {receiver.username}",
        receiver_reason=f"收到 {sender.username} 转账",
        message_content=content,
        related_token_delta=amount,
        actor_user_id=sender.id,
    )

    message = db.scalar(select(MailboxMessage).where(MailboxMessage.id == message_id))
    if message is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="转账消息写入失败")

    db.commit()
    db.refresh(sender)
    db.refresh(receiver)
    db.refresh(message)
    return MailboxTransferResponse(
        message=_to_message_response(
            message,
            sender_username=sender.username,
            receiver_username=receiver.username,
        ),
        sender_balance=sender.token_balance,
        receiver_balance=receiver.token_balance,
    )


@router.get("/wallet", response_model=WalletResponse)
def get_wallet(current_user: Annotated[User, Depends(get_current_user)]) -> WalletResponse:
    return WalletResponse(
        user_id=current_user.id,
        username=current_user.username,
        token_balance=current_user.token_balance,
    )


@router.get("/token-ledger", response_model=list[MailTokenLedgerResponse])
def list_my_token_ledger(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MailTokenLedgerResponse]:
    return list(
        db.scalars(
            select(TokenLedger)
            .where(TokenLedger.user_id == current_user.id)
            .order_by(TokenLedger.created_at.desc())
            .limit(limit)
        ).all()
    )

