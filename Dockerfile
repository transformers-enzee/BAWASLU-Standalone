FROM node:22-slim AS frontend-build
WORKDIR /src/frontend
COPY frontend/package*.json ./
# Install dependencies before build metadata, so a new git SHA does not
# invalidate the much slower npm dependency layer.
RUN npm ci --no-audit --no-fund
# Embed the exact build version in the browser bundle, keeping frontend
# and backend badges traceable to the published image.
ARG BAWASLU_BUILD_VERSION=189.2
ARG BAWASLU_BUILD_COMMIT=unknown
ENV VITE_BUILD_VERSION=${BAWASLU_BUILD_VERSION} VITE_BUILD_COMMIT=${BAWASLU_BUILD_COMMIT}
COPY frontend ./
# Frontend contract checks verify backend API/source semantics at build time.
# These sources are present only in the temporary build stage, not browser assets.
COPY backend /src/backend
# v175.84 build gate: review-aware population scope, sentiment and officer decisions.
# Release-contract QA reads the exact Dockerfile within this temporary build stage.
# The file is not included in browser assets or the final runtime image.
COPY Dockerfile /src/Dockerfile
COPY database/migrations/20261124090000_ai5_saved_shares_v1808.sql /src/database/migrations/20261124090000_ai5_saved_shares_v1808.sql
RUN node scripts/test-ai5-auto-history-v1834.mjs && node scripts/test-ai5-saved-chat-toggle-v1812.mjs && node scripts/test-ai5-saved-chats-ux-v1810.mjs && node scripts/test-ai5-saved-shares-v1808.mjs && npm run build

FROM python:3.12-slim AS backend-base
WORKDIR /app
# Independent assistant PDF text-extraction fallback; no document OCR or external service.
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
# Version metadata must not invalidate system or Python dependencies.
ARG BAWASLU_BUILD_VERSION=189.2
ARG BAWASLU_BUILD_COMMIT=unknown
ENV BAWASLU_BUILD_VERSION=${BAWASLU_BUILD_VERSION} BAWASLU_BUILD_COMMIT=${BAWASLU_BUILD_COMMIT}
COPY backend ./backend

# Keep the full legacy Docker QA gate for standalone/manual builds.
FROM backend-base AS backend-qa
# Include the Inbox source for zero-credit cross-layer regression assertions.
COPY frontend/src/pages/Inbox.jsx ./frontend/src/pages/Inbox.jsx
# Assistant lifecycle QA reads the actual frontend composer and conversation source.
COPY frontend/src/pages/IntelligenceAssistant.jsx ./frontend/src/pages/IntelligenceAssistant.jsx
COPY frontend/src/components/intel/AssistantComposerAttachments.jsx ./frontend/src/components/intel/AssistantComposerAttachments.jsx
COPY frontend/src/api/base44Client.js ./frontend/src/api/base44Client.js
COPY frontend/public/ui-freeze/watchlist-live.js ./frontend/public/ui-freeze/watchlist-live.js
COPY frontend/public/ui-freeze/watchlist-v2_2.html ./frontend/public/ui-freeze/watchlist-v2_2.html
COPY frontend/src/components/intel/CampaignPanel.jsx ./frontend/src/components/intel/CampaignPanel.jsx
COPY frontend/src/components/intel/AssessmentOperationsPanel.jsx ./frontend/src/components/intel/AssessmentOperationsPanel.jsx
COPY frontend/src/components/QAPromptWorkbench.jsx ./frontend/src/components/QAPromptWorkbench.jsx
COPY frontend/src/pages/WatchlistPosts.jsx ./frontend/src/pages/WatchlistPosts.jsx
COPY frontend/public/ui-freeze/bawaslu-interface-locale.js ./frontend/public/ui-freeze/bawaslu-interface-locale.js
COPY frontend/public/ui-freeze/smart-radar-v6_2.html ./frontend/public/ui-freeze/smart-radar-v6_2.html
COPY frontend/public/ui-freeze/smart-radar-live.js ./frontend/public/ui-freeze/smart-radar-live.js
COPY frontend/public/ui-freeze/bawaslu-ui-translation-fallback.js ./frontend/public/ui-freeze/bawaslu-ui-translation-fallback.js
# Verify backend syntax and Stage 1 QA validators before the live deployment.
RUN python -m compileall -q ./backend && cd backend && python -m pytest -q tests/test_assistant_web_diagnostics_v1787.py tests/test_unified_ai_v1791.py tests/test_ai4_v1792.py tests/test_ai5_v1794.py tests/test_ai5_saved_shares_v1808.py tests/test_ai5_auto_history_v1834.py tests/test_ai5_research_scope_v1795.py tests/test_ai5_research_document_v1797.py tests/test_ai5_evidence_flow_v1800.py tests/test_ai5_qualitative_regression_v1803.py tests/test_officer_intelligence_v1790.py tests/test_officer_evidence_v1789.py tests/test_officer_deep_research_v1788.py tests/test_officer_decision_v1785.py tests/test_ai_assistant_v2_v1780.py tests/test_assistant_live_web_v1781.py tests/test_assistant_web_first_v1765.py tests/test_assistant_adaptive_v1779.py tests/test_assistant_answer_first_v1775.py tests/test_assistant_decision_intelligence_v1777.py tests/test_assistant_lifecycle_v17589.py tests/test_demo_feedback.py tests/test_prism_discover_idempotency.py tests/test_prism_boolean_cost_guard_v17582.py tests/test_boolean_monitoring_project_v17581.py tests/test_topic_themes_v1069.py tests/test_campaign_captured_posts_full.py tests/test_smart_radar_qa_validation.py tests/test_smart_radar_qa_v2.py tests/test_smart_radar_qa_tuning.py tests/test_smart_radar_qa_alignment.py tests/test_smart_radar_qa_limits.py tests/test_casework_workflow.py tests/test_assistant_multilingual_tags.py tests/test_assistant_grounding_v1483.py tests/test_assistant_source_guards_v1489.py tests/test_exact_pdf_page_grounding_v1500.py tests/test_assistant_answer_quality_v1484.py tests/test_assistant_eval_sampling_v1488.py tests/test_oversight_knowledge_sentiment.py tests/test_management_briefings_v1468.py tests/test_interim_management_report_v1471.py tests/test_management_consistency_v1473.py tests/test_reporting_monitoring_v1482.py tests/test_finding_assessments_v1470.py tests/test_phase2_intelligence_quality_v1474.py tests/test_officer_followup_v1477.py tests/test_officer_acceptance_v1480.py tests/test_role_matrix.py tests/test_processing_hints.py tests/test_saved_assessment_views.py tests/test_sentiment_backfill_v1093.py tests/test_command_center.py tests/test_command_centre_v1090.py tests/test_command_centre_sections_v1089.py tests/test_inbox_read_cache_v1081.py tests/test_candidate_mentions_dedupe_v1088.py tests/test_candidate_alias_radar_v1076.py tests/test_narrative_patterns_v1085.py tests/test_live_inbox_radar_v1075.py tests/test_shared_violation_hard_cases_v107.py tests/test_watchlist_feed_scope.py tests/test_watchlist_authorship_v1145.py tests/test_watchlist_manual_fetch_v1147.py tests/test_role_actions_v2.py tests/test_classification_accuracy.py tests/test_campaign_sentiment_pipeline.py tests/test_bulk_integration_v956.py tests/test_captured_sentiment_filters.py tests/test_candidate_incident_bulk.py tests/test_processing_acceptance_snapshot.py tests/test_incident_temporal_qa.py tests/test_candidate_registry_groups.py tests/test_classification_enrichment.py tests/test_jurisdiction_cross_module.py tests/test_inbox_job_counts_regression.py tests/test_finding_group_freshness.py tests/test_valid_absence_contract.py tests/test_grouping_readiness.py tests/test_classification_contract_provenance.py tests/test_cross_module_player_contract.py tests/test_grouping_candidate_counts.py tests/test_group_review_source_navigation.py tests/test_grouping_determinism.py tests/test_candidate_explicit_mentions.py tests/test_e2e_baw_980.py tests/test_intelligence_bulk_v981.py tests/test_issue_review_e2e_v983.py tests/test_issue_phrase_seed_v984.py tests/test_qa_confusion_v986.py tests/test_production_acceptance_v986.py tests/test_exemplar_coverage_v987.py tests/test_acceptance_evidence_v988.py tests/test_calibration_briefs_v989.py tests/test_acceptance_next_actions_v991.py tests/test_summary_readiness_v992.py tests/test_real_group_summary_v993.py tests/test_legal_reference_type_v1514.py tests/test_legal_article_source_v1515.py tests/test_legal_review_state_v1516.py tests/test_legal_election_scope_v1517.py tests/test_legal_election_patterns_v1518.py tests/test_legal_metadata_v1519.py tests/test_legal_scope_precedence_v1521.py tests/test_legal_source_relevance_v1523.py tests/test_legal_claim_attribution_v1525.py tests/test_legal_claim_consistency_v1527.py tests/test_legal_numeric_claims_v1528.py tests/test_legal_review_summary_v1529.py tests/test_legal_benchmark_v1530.py tests/test_command_centre_readiness_v1531.py tests/test_finding_source_review_v1533.py tests/test_finding_casework_progress_v1534.py tests/test_management_followup_v1536.py tests/test_investigation_readiness_v1537.py tests/test_management_reconciliation_v1539.py tests/test_officer_pilot_readiness_v1540.py tests/test_officer_pilot_packet_v1542.py tests/test_officer_pilot_intake_v1544.py tests/test_officer_pilot_end_to_end_v1545.py tests/test_casework_source_lock_v1546.py tests/test_officer_pilot_active_case_lookup_v1547.py tests/test_officer_pilot_create_case_lookup_v1550.py tests/test_officer_pilot_fresh_eligibility_v1554.py tests/test_officer_pilot_source_snapshot_v1556.py tests/test_officer_pilot_jurisdiction_v1557.py tests/test_officer_pilot_next_actions_v1558.py tests/test_officer_pilot_acceptance_worksheet_v1559.py tests/test_officer_pilot_observed_audit_v1560.py tests/test_officer_pilot_next_audit_v1562.py tests/test_officer_pilot_packet_actions_v1563.py tests/test_casework_returned_revision_v1566.py tests/test_casework_exception_guards_v1568.py tests/test_management_revision_integrity_v1571.py tests/test_management_export_versions_v1572.py tests/test_management_period_activity_v1574.py tests/test_management_distinct_activity_v1575.py tests/test_management_approval_reconciliation_v1576.py tests/test_management_approval_export_v1577.py tests/test_management_activity_window_v1578.py tests/test_management_lightweight_reads_v1579.py tests/test_management_case_projection_v1581.py tests/test_management_scaling_v1582.py tests/test_management_performance_probe_v1583.py tests/test_assistant_human_review_v1586.py tests/test_assistant_acceptance_readiness_v1587.py tests/test_assistant_acceptance_evidence_v1588.py tests/test_assistant_acceptance_submissions_v1592.py tests/test_assistant_acceptance_http_v1595.py tests/test_assistant_acceptance_overview_v1596.py tests/test_assistant_acceptance_pagination_v1597.py tests/test_assistant_acceptance_detail_v1599.py tests/test_legal_indonesian_modalities_v1600.py tests/test_mixed_legal_policy_boundary_v1601.py tests/test_platform_policy_local_citation_v1603.py tests/test_claim_provenance_v1604.py tests/test_claim_provenance_boundary_v1605.py tests/test_assistant_full_answer_replay_v1607.py tests/test_saved_answer_audit_v1608.py tests/test_mixed_answer_audit_v1609.py tests/test_assistant_audit_issue_register_v1611.py tests/test_saved_reply_eval_v1616.py tests/test_saved_reply_batch_v1618.py tests/test_saved_reply_selection_v1620.py tests/test_saved_reply_union_v1622.py tests/test_historical_citation_budget_v1625.py tests/test_saved_reply_cache_v1626.py tests/test_saved_reply_coverage_v1627.py tests/test_saved_reply_review_routes_v1628.py tests/test_saved_reply_persistent_v1630.py tests/test_saved_reply_monitor_v1631.py tests/test_saved_reply_operational_v1632.py tests/test_saved_reply_pilot_queue_v1633.py tests/test_saved_reply_handoff_v1634.py tests/test_assistant_assessment_focus_v1638.py tests/test_assistant_cross_module_inventory_v1639.py tests/test_assistant_evidence_relevance_v1640.py tests/test_assistant_explicit_formal_v1641.py tests/test_assistant_social_relevance_v1642.py tests/test_monitoring_count_integrity_v1643.py tests/test_monitoring_metric_reconciliation_v1644.py tests/test_radar_source_rollup_v1645.py tests/test_radar_conflicts_v1646.py tests/test_reconciliation_triage_v1647.py tests/test_inbox_saved_link_consistency_v1648.py tests/test_campaign_assessment_coverage_v1649.py tests/test_assessment_job_enqueue_v1650.py tests/test_assessment_job_queue_v1651.py tests/test_assessment_queue_triage_v1703.py tests/test_completion_highly_relevant_v1710.py tests/test_assessment_integrity_bulk_v1713.py tests/test_campaign_ai_readiness_v1657.py tests/test_assessment_budget_guard_v1658.py tests/test_manual_assessment_preview_v1659.py tests/test_assessment_completion_audit_v1661.py tests/test_assessment_history_triage_v1662.py tests/test_assessment_integrity_audit_v1663.py tests/test_interrupted_recovery_v1664.py tests/test_interrupted_lifecycle_v1665.py tests/test_assessment_operations_overview_v1666.py tests/test_assessment_operations_v1667.py tests/test_assessment_queue_consistency_v1669.py tests/test_assessment_superseded_v1670.py tests/test_superseded_lifecycle_v1672.py tests/test_assessment_claim_guard_v1673.py tests/test_completion_latest_consistency_v1674.py tests/test_completion_usage_kind_v1675.py tests/test_classification_usage_lifecycle_v1677.py tests/test_operational_acceptance_v1680.py tests/test_acceptance_resolution_v1681.py tests/test_acceptance_parity_v1683.py tests/test_assessment_lifecycle_parity_v1684.py tests/test_cross_module_acceptance_v1685.py tests/test_handoff_integrity_v1687.py tests/test_e2e_handoff_acceptance_v1689.py tests/test_inbox_command_counts_v1691.py tests/test_assistant_population_actions.py tests/test_assistant_legal_response_polish_v17578.py tests/test_assistant_management_workflows_v17583.py tests/test_smartradar_chat_attachments_v17584.py tests/test_intelligence_assistant.py && python -m pytest -q -s tests/test_management_scaling_v1582.py
RUN touch /tmp/bawaslu-backend-qa-passed

# The automatic publisher uses this target only after the same-commit full backend QA job.
FROM backend-base AS runtime
RUN python -m compileall -q ./backend
COPY --from=frontend-build /src/frontend/dist ./frontend_dist
ENV FRONTEND_DIST=/app/frontend_dist
WORKDIR /app/backend
EXPOSE 8000
# Shared Supabase protection: no automatic schema or record mutations on image startup.
ENV BAWASLU_STARTUP_READ_ONLY=1
CMD ["sh","-c","if [ \"${BAWASLU_GATE1_QA_BOOTSTRAP:-}\" = \"YES\" ]; then python -m scripts.seed_gate1_render_qa_v1866 || exit 1; elif [ \"${BAWASLU_STARTUP_READ_ONLY:-1}\" != \"1\" ]; then alembic upgrade head || exit 1; fi; exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

# Developer-only startup instrumentation. Shared runtime and default target are unchanged.
FROM runtime AS dev1-runtime
ENV PYTHONUNBUFFERED=1 PORT=10000 PGCONNECT_TIMEOUT=10
EXPOSE 10000
# Disable import profiling before Python starts, including a stale Render env override.
CMD ["env","-u","PYTHONPROFILEIMPORTTIME","python","-u","-m","app.dev1_startup"]

# DANIA-only recovery tools; default and shared runtime targets stay unchanged.
FROM runtime AS dania-runtime
# Dev3-only defaults for the Knowledge Depository workflow.
# Cost containment: prevent autonomous OpenAI document screening by default.
# Existing Render environment overrides take precedence; deployment is required.
# This test policy identifier is not an approved production policy.
ENV BAWASLU_DANIA_ENABLED=true \
    BAWASLU_DANIA_UNIFIED_ENABLED=true \
    BAWASLU_DANIA_KNOWLEDGE_ENABLED=true \
    DANIA_KNOWLEDGE_MODEL_PROCESSING_ALLOWED=false \
    DANIA_SCREENING_RECOVERY_ENABLED=false \
    DANIA_PRIVATE_AUTO_APPROVAL_POLICY=DEV3-DANIA-AI-FIRST-V1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-ind && rm -rf /var/lib/apt/lists/*

# AI-7 has its own release target and private schema. Never migrate at boot.
FROM runtime AS ai7-runtime
ENV BAWASLU_AI7_ENABLED=true
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core tesseract-ocr tesseract-ocr-eng tesseract-ocr-ind && rm -rf /var/lib/apt/lists/*

# Default target remains verified for manual/fallback Docker builds.
FROM runtime AS verified
COPY --from=backend-qa /tmp/bawaslu-backend-qa-passed /tmp/bawaslu-backend-qa-passed
