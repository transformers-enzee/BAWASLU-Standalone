from datetime import date, datetime
from sqlalchemy import String, Text, Integer, Boolean, Date, DateTime, ForeignKey, UniqueConstraint, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base

class User(Base):
    __tablename__='users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), default='')
    password_hash: Mapped[str] = mapped_column(Text)
    platform_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SessionToken(Base):
    __tablename__='session_tokens'
    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class AccessGrant(Base):
    __tablename__='access_grants'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True, index=True)
    access_role: Mapped[str] = mapped_column(String(100), default='Viewer')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')
    geographic_scope: Mapped[str] = mapped_column(String(32), default='Province')
    permissions_json: Mapped[str] = mapped_column(Text, default='{}')
    status: Mapped[str] = mapped_column(String(20), default='Active')
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class IntelligenceItem(Base):
    __tablename__='intelligence_items'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    intelligence_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(Text, default='')
    original_content: Mapped[str] = mapped_column(Text, default='')
    original_language: Mapped[str] = mapped_column(String(100), default='')
    original_language_code: Mapped[str] = mapped_column(String(20), default='')
    english_translation: Mapped[str] = mapped_column(Text, default='')
    future_indonesian_translation: Mapped[str] = mapped_column(Text, default='')
    ai_summary: Mapped[str] = mapped_column(Text, default='')
    ai_analysis: Mapped[str] = mapped_column(Text, default='')
    ai_suggestions_json: Mapped[str] = mapped_column(Text, default='{}')
    ai_geography_json: Mapped[str] = mapped_column(Text, default='{}')
    proposed_geography_json: Mapped[str] = mapped_column(Text, default='{}')
    geographic_mismatch_review_json: Mapped[str] = mapped_column(Text, default='{}')
    source_type: Mapped[str] = mapped_column(String(64), default='')
    ingestion_method: Mapped[str] = mapped_column(String(64), default='MANUAL_ENTRY')
    observed_publisher_handle: Mapped[str] = mapped_column(String(255), default='')
    provider_source_metadata_json: Mapped[str] = mapped_column(Text, default='{}')
    source_identity_json: Mapped[str] = mapped_column(Text, default='{}')
    entity_relationships_json: Mapped[str] = mapped_column(Text, default='[]')
    source_id: Mapped[str] = mapped_column(String(255), default='')
    source_url: Mapped[str] = mapped_column(Text, default='')
    source_name: Mapped[str] = mapped_column(String(255), default='')
    platform: Mapped[str] = mapped_column(String(100), default='')
    author: Mapped[str] = mapped_column(String(255), default='')
    publication_datetime: Mapped[str] = mapped_column(String(64), default='')
    publication_date: Mapped[str] = mapped_column(String(32), default='')
    publication_time_precision: Mapped[str] = mapped_column(String(32), default='UNKNOWN')
    collection_datetime: Mapped[str] = mapped_column(String(64), default='')
    owned_channel_json: Mapped[str] = mapped_column(Text, default='{}')
    related_entities_json: Mapped[str] = mapped_column(Text, default='[]')
    related_topics_json: Mapped[str] = mapped_column(Text, default='[]')
    jurisdiction_type: Mapped[str] = mapped_column(String(32), default='Unresolved')
    jurisdiction_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    jurisdiction_confirmed_by: Mapped[str] = mapped_column(String(255), default='')
    jurisdiction_confirmed_at: Mapped[str] = mapped_column(String(64), default='')
    jurisdiction_source: Mapped[str] = mapped_column(String(128), default='')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')
    province_code: Mapped[str] = mapped_column(String(32), default='')
    regency_city_code: Mapped[str] = mapped_column(String(32), default='')
    geographic_assignments_json: Mapped[str] = mapped_column(Text, default='[]')
    location_text: Mapped[str] = mapped_column(Text, default='')
    potential_issue_category: Mapped[str] = mapped_column(String(255), default='')
    analyst_notes: Mapped[str] = mapped_column(Text, default='')
    reason: Mapped[str] = mapped_column(Text, default='')
    evidence_state: Mapped[str] = mapped_column(String(32), default='UNVERIFIED')
    evidence_type: Mapped[str] = mapped_column(String(32), default='OBSERVED')
    verification_status: Mapped[str] = mapped_column(String(32), default='UNVERIFIED')
    intelligence_extraction_json: Mapped[str] = mapped_column(Text, default='{}')
    supervision_screening_json: Mapped[str] = mapped_column(Text, default='{}')
    review_status: Mapped[str] = mapped_column(String(128), default='Pending Review')
    confidence: Mapped[str] = mapped_column(String(64), default='')
    priority: Mapped[str] = mapped_column(String(64), default='Medium')
    assigned_reviewer: Mapped[str] = mapped_column(String(255), default='')
    review_notes: Mapped[str] = mapped_column(Text, default='')
    validated_at: Mapped[str] = mapped_column(String(64), default='')
    duplicate_of: Mapped[str] = mapped_column(String(255), default='')
    duplicate_resolution: Mapped[str] = mapped_column(String(64), default='')
    merged_into: Mapped[str] = mapped_column(String(255), default='')
    watchlist_id: Mapped[str] = mapped_column(String(255), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class IntelligenceSequence(Base):
    __tablename__='intelligence_sequences'
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, default=0)

class WatchlistItem(Base):
    __tablename__='watchlist_items'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    type: Mapped[str] = mapped_column(String(100), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')
    related_election: Mapped[str] = mapped_column(String(255), default='')
    related_entity: Mapped[str] = mapped_column(String(255), default='')
    related_topics_json: Mapped[str] = mapped_column(Text, default='[]')
    candidate_aliases_json: Mapped[str] = mapped_column(Text, default='[]')
    priority: Mapped[str] = mapped_column(String(64), default='Medium')
    status: Mapped[str] = mapped_column(String(64), default='Active')
    notes: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CandidatePublicAppearance(Base):
    """Coarse, historical, officer-verified public event. Never a live location."""
    __tablename__ = 'candidate_public_appearances'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey('watchlist_items.id', ondelete='CASCADE'), index=True, nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    province: Mapped[str] = mapped_column(String(100), default='', nullable=False)
    city: Mapped[str] = mapped_column(String(100), default='', nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_title: Mapped[str] = mapped_column(String(240), nullable=False)
    evidence_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default='VERIFIED', index=True, nullable=False)
    verified_by: Mapped[str] = mapped_column(String(128), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    retracted_by: Mapped[str] = mapped_column(String(128), default='', nullable=False)
    retracted_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)


class SourceAccount(Base):
    __tablename__='source_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey('watchlist_items.id'), index=True)
    platform: Mapped[str] = mapped_column(String(100), default='')
    url: Mapped[str] = mapped_column(Text)
    handle: Mapped[str] = mapped_column(String(255), default='')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')

class WatchlistAccountSync(Base):
    __tablename__ = 'watchlist_account_sync'
    account_id: Mapped[int] = mapped_column(ForeignKey('source_accounts.id'), primary_key=True)
    state: Mapped[str] = mapped_column(String(32), default='PENDING', index=True)
    last_checked_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    next_check_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True, index=True)
    started_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default='')
    last_credits: Mapped[int] = mapped_column(Integer, default=0)
    last_new_posts: Mapped[int] = mapped_column(Integer, default=0)
    total_posts: Mapped[int] = mapped_column(Integer, default=0)
    last_post_id: Mapped[str] = mapped_column(String(255), default='')

class WatchlistAccountEvidence(Base):
    __tablename__ = 'watchlist_account_evidence'
    account_id: Mapped[int] = mapped_column(ForeignKey('source_accounts.id'), primary_key=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'), primary_key=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class EntityRelationship(Base):
    __tablename__='entity_relationships'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    from_id: Mapped[int] = mapped_column(ForeignKey('watchlist_items.id'), index=True)
    to_id: Mapped[int] = mapped_column(ForeignKey('watchlist_items.id'), index=True)
    relationship_type: Mapped[str] = mapped_column(String(128))
    province: Mapped[str] = mapped_column(String(128), default='')

class TriageGeneration(Base):
    __tablename__='triage_generations'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    triage_run_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    intelligence_item_id: Mapped[int|None] = mapped_column(ForeignKey('intelligence_items.id'), nullable=True, index=True)
    initiated_by_id: Mapped[str] = mapped_column(String(128), default='')
    source_fingerprint: Mapped[str] = mapped_column(String(128), default='')
    proposal_fingerprint: Mapped[str] = mapped_column(String(128), default='')
    triage_schema_version: Mapped[int] = mapped_column(Integer, default=3)
    generator: Mapped[str] = mapped_column(String(128), default='')
    generator_version: Mapped[str] = mapped_column(String(128), default='')
    service_action: Mapped[str] = mapped_column(String(128), default='')
    attempt_started_at: Mapped[str] = mapped_column(String(64), default='')
    attempt_ended_at: Mapped[str] = mapped_column(String(64), default='')
    generated_at: Mapped[str] = mapped_column(String(64), default='')
    validation_outcome: Mapped[str] = mapped_column(String(32), default='PENDING')
    rejected_fields_json: Mapped[str] = mapped_column(Text, default='[]')
    proposal_field_names_json: Mapped[str] = mapped_column(Text, default='[]')

class EvidenceFile(Base):
    __tablename__='evidence_files'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    intelligence_item_id: Mapped[int] = mapped_column(ForeignKey('intelligence_items.id'), index=True)
    file_uri: Mapped[str] = mapped_column(Text)
    original_filename: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(32), default='')
    uploaded_by: Mapped[str] = mapped_column(String(255), default='')
    uploaded_at: Mapped[str] = mapped_column(String(64), default='')
    related_entity: Mapped[str] = mapped_column(String(255), default='')
    related_location: Mapped[str] = mapped_column(String(255), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    evidence_state: Mapped[str] = mapped_column(String(32), default='UNVERIFIED')

class IssueCategory(Base):
    __tablename__='issue_categories'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

class IssueCategoryPhrase(Base):
    """Version-preserving matching vocabulary managed by national administrators."""
    __tablename__='issue_category_phrases'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(ForeignKey('issue_categories.id'), index=True)
    phrase: Mapped[str] = mapped_column(String(160))
    normalized_phrase: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('category_id','normalized_phrase',name='uq_issue_category_phrase'),)

class DataSource(Base):
    __tablename__='data_sources'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), default='')
    source_type: Mapped[str] = mapped_column(String(100), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    status: Mapped[str] = mapped_column(String(64), default='Active')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')

class ExternalDataConnector(Base):
    __tablename__='external_data_connectors'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    connector_id: Mapped[str] = mapped_column(String(255), unique=True)
    provider_name: Mapped[str] = mapped_column(String(255), default='')
    connector_type: Mapped[str] = mapped_column(String(128), default='')
    status: Mapped[str] = mapped_column(String(64), default='DISABLED')
    supported_sources_json: Mapped[str] = mapped_column(Text, default='[]')
    configuration_json: Mapped[str] = mapped_column(Text, default='{}')
    last_sync: Mapped[str] = mapped_column(String(64), default='')
    health_status: Mapped[str] = mapped_column(String(64), default='')

class AuditEvent(Base):
    __tablename__='audit_events'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    external_id: Mapped[str|None] = mapped_column(String(255), unique=True, nullable=True)
    subject_type: Mapped[str] = mapped_column(String(128), index=True)
    subject_id: Mapped[str] = mapped_column(String(255), index=True)
    action: Mapped[str] = mapped_column(String(128), index=True)
    actor_id: Mapped[str] = mapped_column(String(128), default='system')
    actor_name: Mapped[str] = mapped_column(String(255), default='system')
    changes_json: Mapped[str] = mapped_column(Text, default='{}')
    occurred_at: Mapped[str] = mapped_column(String(64), default='')

class MigrationBatch(Base):
    __tablename__='migration_batches'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_label: Mapped[str] = mapped_column(String(255), default='base44')
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(32), default='staged')
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    summary_json: Mapped[str] = mapped_column(Text, default='{}')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class MigrationStagingRecord(Base):
    __tablename__='migration_staging_records'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey('migration_batches.id'), index=True)
    source_entity: Mapped[str] = mapped_column(String(128))
    source_record_id: Mapped[str] = mapped_column(String(255), default='')
    target_kind: Mapped[str] = mapped_column(String(128))
    payload_json: Mapped[str] = mapped_column(Text)
    validation_status: Mapped[str] = mapped_column(String(32), default='pending')
    validation_errors_json: Mapped[str] = mapped_column(Text, default='[]')
    committed_entity_id: Mapped[str] = mapped_column(String(128), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('batch_id','source_entity','source_record_id',name='uq_migration_record'),)

class SocialListeningRule(Base):
    __tablename__='social_listening_rules'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default='')
    provider: Mapped[str] = mapped_column(String(64), default='SOCIALCRAWL')
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    filters_json: Mapped[str] = mapped_column(Text, default='{}')
    created_by: Mapped[str] = mapped_column(String(128), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SocialListeningRun(Base):
    __tablename__='social_listening_runs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int|None] = mapped_column(ForeignKey('social_listening_rules.id'), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(64), default='SOCIALCRAWL')
    query_json: Mapped[str] = mapped_column(Text, default='{}')
    provider_request_id: Mapped[str] = mapped_column(String(255), default='')
    credits_used: Mapped[int] = mapped_column(Integer, default=0)
    credits_remaining: Mapped[int] = mapped_column(Integer, default=0)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default='COMPLETED')
    error_text: Mapped[str] = mapped_column(Text, default='')
    executed_by: Mapped[str] = mapped_column(String(128), default='')
    executed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SocialListeningResult(Base):
    __tablename__='social_listening_results'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey('social_listening_runs.id'), index=True)
    provider: Mapped[str] = mapped_column(String(64), default='SOCIALCRAWL')
    provider_result_id: Mapped[str] = mapped_column(String(255), default='', index=True)
    platform: Mapped[str] = mapped_column(String(100), default='')
    content_type: Mapped[str] = mapped_column(String(100), default='')
    canonical_url: Mapped[str] = mapped_column(Text, default='')
    author_name: Mapped[str] = mapped_column(String(255), default='')
    observed_handle: Mapped[str] = mapped_column(String(255), default='')
    published_at: Mapped[str] = mapped_column(String(64), default='')
    text_content: Mapped[str] = mapped_column(Text, default='')
    language: Mapped[str] = mapped_column(String(32), default='')
    relevance_score: Mapped[str] = mapped_column(String(32), default='')
    engagement_json: Mapped[str] = mapped_column(Text, default='{}')
    geography_json: Mapped[str] = mapped_column(Text, default='{}')
    source_identity_json: Mapped[str] = mapped_column(Text, default='{}')
    watchlist_matches_json: Mapped[str] = mapped_column(Text, default='[]')
    review_state: Mapped[str] = mapped_column(String(32), default='DISCOVERED')
    review_notes: Mapped[str] = mapped_column(Text, default='')
    promoted_intelligence_id: Mapped[int|None] = mapped_column(ForeignKey('intelligence_items.id'), nullable=True, index=True)
    raw_payload_json: Mapped[str] = mapped_column(Text, default='{}')
    content_fingerprint: Mapped[str] = mapped_column(String(128), default='', index=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

# Architecture v2: preserve collected source evidence independently from campaigns.
# Tables are additive. No existing SocialListeningResult or Rule row is rewritten.
class SocialMediaThumbnail(Base):
    __tablename__='social_media_thumbnails'
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'),primary_key=True)
    media_type: Mapped[str] = mapped_column(String(40),default='image/jpeg')
    image_data: Mapped[bytes] = mapped_column(LargeBinary,nullable=False)
    stored_at: Mapped[datetime] = mapped_column(DateTime,default=datetime.utcnow)

class WorkspaceBannerAsset(Base):
    """Only metadata is persisted in PostgreSQL; image bytes live in Storage."""
    __tablename__ = 'workspace_banner_assets'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    object_key: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(128), default='')
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint('kind', 'entity_id', name='uq_workspace_banner_entity'),)


class MonitoringCampaign(Base):
    __tablename__='monitoring_campaigns'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default='')
    primary_keywords_json: Mapped[str] = mapped_column(Text, default='[]')
    secondary_keywords_json: Mapped[str] = mapped_column(Text, default='[]')
    excluded_keywords_json: Mapped[str] = mapped_column(Text, default='[]')
    platforms_json: Mapped[str] = mapped_column(Text, default='[]')
    language: Mapped[str] = mapped_column(String(32), default='')
    date_from: Mapped[str] = mapped_column(String(32), default='')
    date_to: Mapped[str] = mapped_column(String(32), default='')
    province: Mapped[str] = mapped_column(String(128), default='')
    regency_city: Mapped[str] = mapped_column(String(128), default='')
    status: Mapped[str] = mapped_column(String(24), default='DRAFT')
    interval_minutes: Mapped[int] = mapped_column(Integer, default=180)
    next_run_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True, index=True)
    last_success_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[str] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CandidateIntelligenceAutoSettings(Base):
    """Administrator-maintained paid AI settings; never includes API secrets."""
    __tablename__='candidate_intelligence_auto_settings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_calls_24h: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    period_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    min_refresh_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    candidate_ids_json: Mapped[str] = mapped_column(Text, default='[]', nullable=False)
    updated_by: Mapped[str] = mapped_column(String(128), default='', nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CandidateIntelligenceLandscapeBrief(Base):
    """Cross-candidate, scoped and evidence-grounded Candidate Intelligence snapshot."""
    __tablename__ = 'candidate_intelligence_landscape_briefs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_json: Mapped[str] = mapped_column(Text, default='{}', nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), default='', nullable=False)
    result_json: Mapped[str] = mapped_column(Text, default='{}', nullable=False)
    model: Mapped[str] = mapped_column(String(100), default='', nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint('actor_id', 'scope_key',
                                       name='uq_candidate_landscape_actor_scope'),)


class CandidateIntelligenceBrief(Base):
    """Manual, source-grounded candidate conversation summary (not a violation assessment)."""
    __tablename__='candidate_intelligence_briefs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey('watchlist_items.id'), index=True)
    actor_id: Mapped[str] = mapped_column(String(128))
    period_days: Mapped[int] = mapped_column(Integer)
    source_fingerprint: Mapped[str] = mapped_column(String(64), default='')
    result_json: Mapped[str] = mapped_column(Text, default='{}')
    model: Mapped[str] = mapped_column(String(100), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('candidate_id','actor_id','period_days',
                                     name='uq_candidate_intel_scope_actor'),)


class MonitoringInsightBrief(Base):
    """Manual, scope-bound AI briefing. No source assessments or routing."""
    __tablename__='monitoring_insight_briefs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    actor_id: Mapped[str] = mapped_column(String(128))
    scope_key: Mapped[str] = mapped_column(String(64))
    scope_json: Mapped[str] = mapped_column(Text, default='{}')
    evidence_fingerprint: Mapped[str] = mapped_column(String(64), default='')
    result_json: Mapped[str] = mapped_column(Text, default='{}')
    model: Mapped[str] = mapped_column(String(100), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('campaign_id','actor_id','scope_key',name='uq_monitoring_insight_scope_actor'),)


class CampaignRun(Base):
    __tablename__='campaign_runs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    social_listening_run_id: Mapped[int] = mapped_column(ForeignKey('social_listening_runs.id'), unique=True)
    triggered_by: Mapped[str] = mapped_column(String(32), default='MANUAL')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CampaignEvidence(Base):
    __tablename__='campaign_evidence'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'), index=True)
    match_method: Mapped[str] = mapped_column(String(48), default='KEYWORD')
    matched_fields_json: Mapped[str] = mapped_column(Text, default='[]')
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('campaign_id','result_id',name='uq_campaign_evidence'),)

class EvidenceAssessment(Base):
    __tablename__='evidence_assessments'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'), index=True)
    assessment_version: Mapped[int] = mapped_column(Integer, default=1)
    model_version: Mapped[str] = mapped_column(String(100), default='')
    relevance_label: Mapped[str] = mapped_column(String(32), default='UNASSESSED')
    relevance_confidence: Mapped[str] = mapped_column(String(32), default='')
    sentiment: Mapped[str] = mapped_column(String(32), default='UNKNOWN')
    sentiment_confidence: Mapped[str] = mapped_column(String(32), default='')
    sentiment_explanation: Mapped[str] = mapped_column(Text, default='')
    sentiment_model: Mapped[str] = mapped_column(String(100), default='')
    candidate_signals_json: Mapped[str] = mapped_column(Text, default='[]')
    geographic_signals_json: Mapped[str] = mapped_column(Text, default='[]')
    potential_issue_signals_json: Mapped[str] = mapped_column(Text, default='[]')
    topic_labels_json: Mapped[str] = mapped_column(Text, default='[]')
    public_concern_signals_json: Mapped[str] = mapped_column(Text, default='[]')
    attention_assessment_json: Mapped[str] = mapped_column(Text, default='{}')
    player_summaries_json: Mapped[str] = mapped_column(Text, default='[]')
    explanation: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('campaign_id','result_id','assessment_version',name='uq_evidence_assessment_version'),)

class CampaignFindingGroup(Base):
    """Persisted source-linked review candidate; status is never a legal finding."""
    __tablename__='campaign_finding_groups'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    group_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    group_type: Mapped[str] = mapped_column(String(40), index=True)
    label: Mapped[str] = mapped_column(String(255), default='')
    source_ids_json: Mapped[str] = mapped_column(Text, default='[]')
    review_status: Mapped[str] = mapped_column(String(32), default='PROPOSED', index=True)
    review_rationale: Mapped[str] = mapped_column(Text, default='')
    created_by: Mapped[str] = mapped_column(String(128), default='')
    reviewed_by: Mapped[str] = mapped_column(String(128), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reviewed_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)

class CampaignJurisdictionReview(Base):
    """Officer-sourced incident location, never an account-profile location."""
    __tablename__='campaign_jurisdiction_reviews'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'), index=True)
    province: Mapped[str] = mapped_column(String(128), default='')
    evidence_fingerprint: Mapped[str] = mapped_column(String(64), default='')
    decision: Mapped[str] = mapped_column(String(24), default='UNVERIFIED')
    rationale: Mapped[str] = mapped_column(Text, default='')
    reviewer_id: Mapped[str] = mapped_column(String(128), default='')
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('campaign_id','result_id',name='uq_campaign_incident_location'),)

class AssessmentAIUsage(Base):
    """Provider-reported token usage only; cost is unknown unless reported."""
    __tablename__='assessment_ai_usage'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey('evidence_assessments.id'),unique=True,index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'),index=True)
    provider_model: Mapped[str] = mapped_column(String(100),default='')
    request_kind: Mapped[str] = mapped_column(String(40),default='')
    input_tokens: Mapped[int] = mapped_column(Integer,default=0)
    output_tokens: Mapped[int] = mapped_column(Integer,default=0)
    usage_reported: Mapped[bool] = mapped_column(Boolean,default=False)
    cost_usd: Mapped[str] = mapped_column(String(64),default='')
    cost_status: Mapped[str] = mapped_column(String(64),default='NOT_REPORTED')
    created_at: Mapped[datetime] = mapped_column(DateTime,default=datetime.utcnow)

class AssessmentSignalDiagnostic(Base):
    """Non-sensitive AI candidate and validation counts, never raw model output."""
    __tablename__='assessment_signal_diagnostics'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey('evidence_assessments.id'), unique=True, index=True)
    candidate_count: Mapped[int] = mapped_column(Integer, default=0)
    accepted_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_reasons_json: Mapped[str] = mapped_column(Text, default='{}')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class EvidenceReview(Base):
    __tablename__='evidence_reviews'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey('evidence_assessments.id'), index=True)
    reviewer_id: Mapped[str] = mapped_column(String(128), index=True)
    decision: Mapped[str] = mapped_column(String(40))
    rationale: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SocialListeningProviderUsage(Base):
    __tablename__='social_listening_provider_usage'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64), default='SOCIALCRAWL')
    endpoint: Mapped[str] = mapped_column(String(255), default='')
    provider_request_id: Mapped[str] = mapped_column(String(255), default='')
    credits_used: Mapped[int] = mapped_column(Integer, default=0)
    credits_remaining: Mapped[int] = mapped_column(Integer, default=0)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    user_id: Mapped[str] = mapped_column(String(128), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class AIAssessmentJob(Base):
    __tablename__='ai_assessment_jobs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'), index=True)
    state: Mapped[str] = mapped_column(String(24), default='PENDING', index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(String(160), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__=(UniqueConstraint('campaign_id','result_id',name='uq_ai_assessment_job_campaign_result'),)

class AIBudgetReservation(Base):
    __tablename__='ai_budget_reservations'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'), index=True)
    budget_period: Mapped[str] = mapped_column(String(24))
    reserved_requests: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__=(UniqueConstraint('campaign_id','budget_period',name='uq_ai_budget_campaign_period'),)

class RelevanceGateQuestion(Base):
    __tablename__='relevance_gate_questions'
    required_answer: Mapped[str] = mapped_column(String(3), default='YES', nullable=False)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class RelevanceGateAnswer(Base):
    __tablename__='relevance_gate_answers'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey('evidence_assessments.id'), index=True, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class DemoFeedback(Base):
    """Anonymous demo visitor feedback, isolated from intelligence evidence."""
    __tablename__='demo_feedback'
    id: Mapped[int] = mapped_column(Integer,primary_key=True,autoincrement=True)
    category: Mapped[str] = mapped_column(String(32),nullable=False,index=True)
    rating: Mapped[int|None] = mapped_column(Integer,nullable=True)
    message: Mapped[str] = mapped_column(Text,nullable=False)
    page_path: Mapped[str] = mapped_column(String(255),nullable=False,default='/demo')
    language: Mapped[str] = mapped_column(String(5),nullable=False,default='id')
    department: Mapped[str] = mapped_column(String(100),nullable=False,default='')
    visitor_hash: Mapped[str] = mapped_column(String(64),nullable=False,index=True)
    network_hash: Mapped[str] = mapped_column(String(64),nullable=False,default='',index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime,default=datetime.utcnow,index=True)


class StagingDemoFeedback(Base):
    """Open-ended showcase feedback, separate from training and operational data."""
    __tablename__ = "staging_demo_feedback"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    page_path: Mapped[str] = mapped_column(String(255), nullable=False)
    session_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AssistantAcceptanceEvidence(Base):
    """Metadata-only acceptance evidence; never legal or client approval."""
    __tablename__="assistant_acceptance_evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reference: Mapped[str] = mapped_column(String(160), nullable=False)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

class AssistantAcceptanceEvidenceEvent(Base):
    """Append-only submission and independent review history."""
    __tablename__="assistant_acceptance_evidence_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_acceptance_evidence.id"), nullable=False, index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class GovernanceFieldCorrection(Base):
    """Append-only field correction: original provider and AI rows are untouched."""
    __tablename__='governance_field_corrections'
    id: Mapped[int] = mapped_column(Integer,primary_key=True,autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'),nullable=False,index=True)
    result_id: Mapped[int] = mapped_column(ForeignKey('social_listening_results.id'),nullable=False,index=True)
    field: Mapped[str] = mapped_column(String(80),nullable=False)
    human_value: Mapped[str] = mapped_column(String(300),nullable=False)
    reason: Mapped[str] = mapped_column(Text,nullable=False)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey('users.id'),nullable=False)
    revision: Mapped[int] = mapped_column(Integer,nullable=False)
    status: Mapped[str] = mapped_column(String(24),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime,default=datetime.utcnow,nullable=False)
    __table_args__=(UniqueConstraint('campaign_id','result_id','field','revision',name='uq_governance_field_revision'),)

class GovernanceInsight(Base):
    """Officer-submitted proposed insight; separate from existing Command Centre calculations."""
    __tablename__='governance_insights'
    id: Mapped[int] = mapped_column(Integer,primary_key=True,autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey('monitoring_campaigns.id'),nullable=False,index=True)
    title: Mapped[str] = mapped_column(String(255),nullable=False)
    evidence_ids_json: Mapped[str] = mapped_column(Text,nullable=False)
    analysis_scope: Mapped[str] = mapped_column(String(180),nullable=False)
    source_digest: Mapped[str] = mapped_column(String(64),nullable=False)
    claim_status: Mapped[str] = mapped_column(String(24),nullable=False)
    evidence_verified: Mapped[bool] = mapped_column(Boolean,default=False,nullable=False)
    contains_high_impact_claims: Mapped[bool] = mapped_column(Boolean,default=False,nullable=False)
    high_impact_reviewed: Mapped[bool] = mapped_column(Boolean,default=False,nullable=False)
    state: Mapped[str] = mapped_column(String(32),nullable=False,index=True)
    revision: Mapped[int] = mapped_column(Integer,default=1,nullable=False)
    proposer_id: Mapped[int] = mapped_column(ForeignKey('users.id'),nullable=False)
    approver_id: Mapped[int|None] = mapped_column(ForeignKey('users.id'),nullable=True)
    review_rationale: Mapped[str] = mapped_column(Text,default='')
    created_at: Mapped[datetime] = mapped_column(DateTime,default=datetime.utcnow,nullable=False)
    reviewed_at: Mapped[datetime|None] = mapped_column(DateTime,nullable=True)


class AITestSetExpectation(Base):
    """Developer-confirmed expected answer for one BAWASLU_AI_TEST_SET_V1 post.

    The frozen post snapshot lives in the bundled dataset file; only the human
    expectation is editable here, so a test run never depends on a mutable row.
    """
    __tablename__ = 'ai_test_set_expectations'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(String(64), default='BAWASLU_AI_TEST_SET_V1', index=True)
    test_key: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_json: Mapped[str] = mapped_column(Text, default='{}', nullable=False)
    status: Mapped[str] = mapped_column(String(24), default='CONFIRMED', nullable=False)
    note: Mapped[str] = mapped_column(Text, default='')
    confirmed_by: Mapped[str] = mapped_column(String(128), default='')
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__=(UniqueConstraint('dataset_id','test_key',name='uq_ai_test_set_expectation'),)


class AITestSetRun(Base):
    """One developer-triggered Phase 1 test run over the BAWASLU_AI_TEST_SET_V1 posts."""
    __tablename__ = 'ai_test_set_runs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(String(64), default='BAWASLU_AI_TEST_SET_V1', index=True)
    run_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    contract: Mapped[str] = mapped_column(String(64), default='')
    prompt_version: Mapped[str] = mapped_column(String(64), default='')
    model: Mapped[str] = mapped_column(String(100), default='')
    status: Mapped[str] = mapped_column(String(32), default='COMPLETED', nullable=False)
    requests_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    usage_json: Mapped[str] = mapped_column(Text, default='{}')
    results_json: Mapped[str] = mapped_column(Text, default='[]')
    comparison_json: Mapped[str] = mapped_column(Text, default='[]')
    report_json: Mapped[str] = mapped_column(Text, default='{}')
    actor_id: Mapped[str] = mapped_column(String(128), default='')
    actor_name: Mapped[str] = mapped_column(String(255), default='')
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    __table_args__=(UniqueConstraint('dataset_id','run_version',name='uq_ai_test_set_run_version'),)


class ElectoralBriefingCache(Base):
    """One durable result per authorized geographic selection plus a global lease/budget."""
    __tablename__ = "electoral_briefing_cache"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    signature: Mapped[str] = mapped_column(String(64), default="")
    payload_json: Mapped[str] = mapped_column(Text, default="")
    lease: Mapped[str] = mapped_column(String(64), default="")
    lease_until: Mapped[int] = mapped_column(Integer, default=0)
    budget_day: Mapped[str] = mapped_column(String(10), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    retry_after: Mapped[int] = mapped_column(Integer, default=0)
