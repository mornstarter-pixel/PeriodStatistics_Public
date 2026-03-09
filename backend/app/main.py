from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.core.config import get_settings
from app.core.security import get_password_hash
from app.db.base import Base
from app.db.session import engine
from app.models import (
    AnalyticsAssistantMessage,
    BotControlConfig,
    Cycle,
    Daily,
    EquitySeriesPoint,
    ExploreGameSession,
    ExploreMindGuessBet,
    ExploreMindGuessProfile,
    ExploreMindGuessRefundLog,
    ExploreMindGuessRound,
    ExploreTask,
    ExternalApiKey,
    InviteCode,
    MailboxMessage,
    PasswordResetCode,
    PeriodInitLabel,
    TokenBurnRecord,
    TokenLedger,
    TokenPool,
    TokenPoolLedger,
    UserActionEvent,
    User,
    WalletBalance,
)  # noqa: F401
from app.services.finance_series import rebuild_missing_finance_projections

settings = get_settings()

docs_url = f"{settings.app_base_path}/docs" if settings.app_base_path else "/docs"
redoc_url = f"{settings.app_base_path}/redoc" if settings.app_base_path else "/redoc"
openapi_url = f"{settings.app_base_path}/openapi.json" if settings.app_base_path else "/openapi.json"
app = FastAPI(title=settings.PROJECT_NAME, docs_url=docs_url, redoc_url=redoc_url, openapi_url=openapi_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_users_is_admin_column()
    ensure_users_is_finance_only_column()
    ensure_users_tz_iana_column()
    ensure_users_token_balance_column()
    ensure_token_pool_burned_total_column()
    ensure_token_ledger_event_columns()
    ensure_token_pool_seed_row()
    ensure_admin_account()
    ensure_system_bot_accounts()
    ensure_bot_control_game_columns()
    ensure_mind_guess_round_columns()
    repair_mind_guess_round_text_values()
    cleanup_legacy_admin_accounts()
    repair_finance_projections()


health_path = f"{settings.app_base_path}/health" if settings.app_base_path else "/health"


@app.get(health_path)
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(api_router, prefix=settings.api_prefix)


def ensure_users_is_admin_column() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    columns = {col["name"] for col in inspector.get_columns("users")}
    if "is_admin" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT 0"))


def ensure_users_token_balance_column() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    columns = {col["name"] for col in inspector.get_columns("users")}
    if "token_balance" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE users ADD COLUMN token_balance REAL NOT NULL DEFAULT 0"))


def ensure_users_is_finance_only_column() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    columns = {col["name"] for col in inspector.get_columns("users")}
    if "is_finance_only" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE users ADD COLUMN is_finance_only BOOLEAN NOT NULL DEFAULT 0"))


def ensure_users_tz_iana_column() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        return
    columns = {col["name"] for col in inspector.get_columns("users")}
    if "tz_iana" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE users ADD COLUMN tz_iana VARCHAR(64) NOT NULL DEFAULT 'America/Los_Angeles'"))


def ensure_token_ledger_event_columns() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("token_ledger"):
        return
    columns = {col["name"] for col in inspector.get_columns("token_ledger")}
    with engine.begin() as connection:
        if "event_type" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN event_type VARCHAR(64) NOT NULL DEFAULT 'GENERIC'"))
        if "event_id" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN event_id VARCHAR(64) NULL"))
        if "source" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN source VARCHAR(32) NOT NULL DEFAULT 'system'"))
        if "occurred_at_utc" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN occurred_at_utc DATETIME NULL"))
            connection.execute(text("UPDATE token_ledger SET occurred_at_utc = created_at WHERE occurred_at_utc IS NULL"))
        if "recorded_at_utc" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN recorded_at_utc DATETIME NULL"))
            connection.execute(text("UPDATE token_ledger SET recorded_at_utc = created_at WHERE recorded_at_utc IS NULL"))
        if "revision_of" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN revision_of INTEGER NULL"))
        if "idempotency_key" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN idempotency_key VARCHAR(128) NULL"))
        if "metadata" not in columns:
            connection.execute(text("ALTER TABLE token_ledger ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'"))
    with engine.begin() as connection:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_token_ledger_event_type ON token_ledger(event_type)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_token_ledger_event_id ON token_ledger(event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_token_ledger_occurred_at_utc ON token_ledger(occurred_at_utc)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_token_ledger_recorded_at_utc ON token_ledger(recorded_at_utc)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_token_ledger_idempotency_key ON token_ledger(idempotency_key)"))


def ensure_token_pool_seed_row() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("token_pool"):
        return
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO token_pool (id, balance, burned_total, updated_at) "
                "SELECT 1, 0, 0, CURRENT_TIMESTAMP "
                "WHERE NOT EXISTS (SELECT 1 FROM token_pool WHERE id = 1)"
            )
        )


def ensure_token_pool_burned_total_column() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("token_pool"):
        return
    columns = {col["name"] for col in inspector.get_columns("token_pool")}
    if "burned_total" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE token_pool ADD COLUMN burned_total REAL NOT NULL DEFAULT 0"))


def ensure_admin_account() -> None:
    with Session(engine) as db:
        admin = db.scalar(select(User).where(User.email == settings.ADMIN_EMAIL))
        if admin is None:
            admin = User(
                email=settings.ADMIN_EMAIL,
                password_hash=get_password_hash(settings.ADMIN_PASSWORD),
                is_admin=True,
            )
            db.add(admin)
        else:
            admin.is_admin = True
            admin.is_finance_only = False
            if settings.ADMIN_FORCE_PASSWORD_SYNC or not admin.password_hash:
                admin.password_hash = get_password_hash(settings.ADMIN_PASSWORD)
        db.commit()


def ensure_system_bot_accounts() -> None:
    with Session(engine) as db:
        bots = [
            (settings.BUTLER_BOT_USERNAME.lower(), settings.BUTLER_BOT_PASSWORD),
            (settings.TASK_BOT_USERNAME.lower(), settings.TASK_BOT_PASSWORD),
            (settings.GAME_BOT_USERNAME.lower(), settings.GAME_BOT_PASSWORD),
        ]
        changed = False
        for username, password in bots:
            bot = db.scalar(select(User).where(User.email == username))
            if bot is None:
                bot = User(
                    email=username,
                    password_hash=get_password_hash(password),
                    is_admin=False,
                    is_finance_only=True,
                )
                db.add(bot)
                changed = True
                continue
            if bot.is_admin:
                bot.is_admin = False
                changed = True
            if not bot.is_finance_only:
                bot.is_finance_only = True
                changed = True
            if not bot.password_hash:
                bot.password_hash = get_password_hash(password)
                changed = True
        if changed:
            db.commit()


def ensure_bot_control_game_columns() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("bot_control_config"):
        return
    columns = {col["name"] for col in inspector.get_columns("bot_control_config")}
    with engine.begin() as connection:
        if "game_bot_daily_topup" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN game_bot_daily_topup FLOAT NOT NULL DEFAULT 10"))
        if "game_bot_wallet_cap" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN game_bot_wallet_cap FLOAT NOT NULL DEFAULT 200"))
        if "game_bot_low_balance_threshold" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN game_bot_low_balance_threshold FLOAT NOT NULL DEFAULT 50"))
        if "analytics_lucky_prob" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN analytics_lucky_prob FLOAT NOT NULL DEFAULT 0.1"))
        if "analytics_lucky_reward" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN analytics_lucky_reward FLOAT NOT NULL DEFAULT 5"))
        if "analytics_lucky_daily_max" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN analytics_lucky_daily_max INTEGER NOT NULL DEFAULT 1"))
        if "cycle_start_lucky_prob" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_start_lucky_prob FLOAT NOT NULL DEFAULT 0.5"))
        if "cycle_start_lucky_reward" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_start_lucky_reward FLOAT NOT NULL DEFAULT 5"))
        if "cycle_start_lucky_daily_max" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_start_lucky_daily_max INTEGER NOT NULL DEFAULT 1"))
        if "cycle_end_lucky_prob" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_end_lucky_prob FLOAT NOT NULL DEFAULT 0.5"))
        if "cycle_end_lucky_reward" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_end_lucky_reward FLOAT NOT NULL DEFAULT 3"))
        if "cycle_end_lucky_daily_max" not in columns:
            connection.execute(text("ALTER TABLE bot_control_config ADD COLUMN cycle_end_lucky_daily_max INTEGER NOT NULL DEFAULT 1"))


def ensure_mind_guess_round_columns() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("explore_mind_guess_rounds"):
        return
    columns = {col["name"] for col in inspector.get_columns("explore_mind_guess_rounds")}
    with engine.begin() as connection:
        if "question_theme" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE explore_mind_guess_rounds "
                    "ADD COLUMN question_theme VARCHAR(32) NOT NULL DEFAULT '综合'"
                )
            )
        if "depth_level" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE explore_mind_guess_rounds "
                    "ADD COLUMN depth_level VARCHAR(16) NOT NULL DEFAULT '中度'"
                )
            )
        if "tension_type" not in columns:
            connection.execute(
                text(
                    "ALTER TABLE explore_mind_guess_rounds "
                    "ADD COLUMN tension_type VARCHAR(64) NOT NULL DEFAULT '价值冲突'"
                )
            )

def repair_mind_guess_round_text_values() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("explore_mind_guess_rounds"):
        return
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE explore_mind_guess_rounds "
                "SET question_theme = '综合' "
                "WHERE question_theme IN ('ç»¼åˆ', '', 'NULL') OR question_theme IS NULL"
            )
        )
        connection.execute(
            text(
                "UPDATE explore_mind_guess_rounds "
                "SET depth_level = '中度' "
                "WHERE depth_level IN ('ä¸­åº¦', '', 'NULL') OR depth_level IS NULL"
            )
        )
        connection.execute(
            text(
                "UPDATE explore_mind_guess_rounds "
                "SET tension_type = '价值冲突' "
                "WHERE tension_type IN ('ä»·å€¼å†²çª', '', 'NULL') OR tension_type IS NULL"
            )
        )


def cleanup_legacy_admin_accounts() -> None:
    # Keep only configured admin account; remove historical *.local admin duplicates.
    with Session(engine) as db:
        legacy_admins = list(
            db.scalars(
                select(User).where(
                    User.is_admin.is_(True),
                    User.email != settings.ADMIN_EMAIL,
                    User.email.like("%@%.local"),
                )
            ).all()
        )
        if not legacy_admins:
            return
        for user in legacy_admins:
            db.delete(user)
        db.commit()


def repair_finance_projections() -> None:
    with Session(engine) as db:
        rebuilt = rebuild_missing_finance_projections(db)
        if rebuilt > 0:
            db.commit()

