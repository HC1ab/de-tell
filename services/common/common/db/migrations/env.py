from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.dialects import postgresql

from common.db.models import Base
from common.db.session import sqlalchemy_url
from common.db.types import PydanticJSONB
from common.settings import get_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# 테스트는 config.attributes["url"]로 다른 DB를 넘긴다
url = config.attributes.get("url") or sqlalchemy_url(get_settings().database_url)
config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
target_metadata = Base.metadata


def render_item(type_, obj, autogen_context):
    # 마이그레이션 파일에는 앱 코드(pydantic 타입) 대신 일반 JSONB로 적는다
    if type_ == "type" and isinstance(obj, PydanticJSONB):
        autogen_context.imports.add("from sqlalchemy.dialects import postgresql")
        return "postgresql.JSONB(astext_type=sa.Text())"
    return False


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_item=render_item,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


_ = postgresql  # render_item이 쓰는 import를 린터가 지우지 않게

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
