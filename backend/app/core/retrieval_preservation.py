"""Development-only, additive migration. Never called by application startup."""
from sqlalchemy import Connection

from app.core.config import Settings
from app.core.history_preservation import Evidence, Recovery, _protected_upgrade, evidence
from app.core.migration_review import HISTORY_TABLES
from app.core.migration_target import HISTORY, SEARCH, TargetError


def verify_index_schema(db: Connection):
    if not db.exec_driver_sql("""
        SELECT (SELECT format_type(atttypid, atttypmod) FROM pg_attribute
                WHERE attrelid='public.policy_chunks'::regclass AND attname='embedding')='vector(384)'
        AND EXISTS (SELECT FROM pg_indexes WHERE schemaname='public'
                    AND tablename='policy_chunks' AND indexname='ix_policy_chunks_search_vector'
                    AND strpos(indexdef, 'USING gin (search_vector)') > 0)
        AND EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                    AND table_name='policy_chunks' AND column_name='search_vector'
                    AND is_generated='ALWAYS' AND strpos(generation_expression, 'english') > 0
                    AND strpos(generation_expression, 'retrieval') > 0)
        AND (SELECT count(*) FROM pg_constraint WHERE conrelid='public.policy_chunks'::regclass
             AND contype='c' AND convalidated)=5
        AND EXISTS (SELECT FROM pg_constraint WHERE conrelid='public.policy_chunks'::regclass
                    AND confrelid='public.policies'::regclass AND contype='f' AND confdeltype='r')
    """).scalar_one():
        raise TargetError("Unexpected search schema.")


def search_evidence(db: Connection, recovery: Recovery, revision: str, lock=False) -> Evidence:
    if revision not in (HISTORY, SEARCH):
        raise TargetError("Incorrect development revision.")
    before = evidence(db, recovery, revision, lock)
    if not db.exec_driver_sql("""
        SELECT (SELECT index_status='pending' AND dimension IS NULL AND embedding_model IS NULL
                FROM public.policies)
        AND NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname=current_database()
                        AND pid<>pg_backend_pid() AND xact_start IS NOT NULL)
        AND current_setting('transaction_isolation')='read committed'
    """).scalar_one():
        raise TargetError("Check policy state, isolation and concurrent writers.")
    history = tuple(tuple(db.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text, 'UTF8')) FROM public.{name} r ORDER BY id"
    ).scalars()) for name in HISTORY_TABLES)
    if tuple(map(len, history)) != (3, 0):
        raise TargetError("Historical inventory differs from verified baseline.")
    if revision == SEARCH:
        verify_index_schema(db)
        if db.exec_driver_sql("SELECT EXISTS(SELECT FROM public.policy_chunks)").scalar_one():
            raise TargetError("Unexpected rows before indexing.")
    return Evidence(before.accounts, before.business + history)


def upgrade_retrieval(settings: Settings, recovery: Recovery, *, authorization: str, encrypted: bool):
    return _protected_upgrade(settings, recovery, authorization, encrypted, retrieval=True)
