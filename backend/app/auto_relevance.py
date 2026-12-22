"""Bounded, post-collection AI contextual screening. No SocialCrawl requests."""
import json
import os
import logging
import threading
from sqlalchemy import update
from datetime import datetime, timedelta
import httpx
from . import ai_provider_config
from .geography import province_code_for, regency_code_for, REGENCY_BY_CODE
from .db import SessionLocal
from .issue_signals import active_issue_taxonomy, validated_issue_signals, validated_actor_issue_signals, validated_reported_incident_signals
from .models import MonitoringCampaign, CampaignEvidence, SocialListeningResult, EvidenceAssessment, IssueCategory, IssueCategoryPhrase, AIAssessmentJob, AIBudgetReservation, RelevanceGateQuestion, RelevanceGateAnswer

log=logging.getLogger(__name__)
# Requests the additive framework screening stage may use on a first analysis
# (the contract answer may be re-asked once). The per-run loop limit counts the
# main assessment, so the stage needs its own allowance; the daily/lifetime
# reservation still bounds every request it sends.
FRAMEWORK_REQUEST_ALLOWANCE=2
_campaign_locks_guard=threading.Lock()
_campaign_locks={}
def _campaign_lock(campaign_id):
    with _campaign_locks_guard:
        return _campaign_locks.setdefault(int(campaign_id),threading.Lock())
def _arr(value):
    try:
        x=json.loads(value or '[]')
        return x if isinstance(x,list) else []
    except (TypeError,ValueError): return []

RELEVANCE_SCREENING_INSTRUCTIONS = """You are a neutral, evidence-grounded Indonesian election monitoring screener.
Return ONLY a JSON object with sentiment (POSITIVE, NEUTRAL, NEGATIVE, UNCLASSIFIED), sentiment_confidence (LOW, MEDIUM, HIGH), sentiment_explanation (one short source-grounded sentence), gate_answers (one item per supplied relevance_gates: id integer, answer YES/NO/UNCERTAIN, explanation), relevance_label (RELEVANT, IRRELEVANT, UNCERTAIN), confidence (LOW, MEDIUM, HIGH), explanation, locations (array of short strings or objects with explicit province and optional regency_city fields; do not infer geography), candidates (array of short strings), issue_category_ids (array of integer IDs), reported_incident_signals (array of objects with category_id integer, evidence_quote copied exactly from supplied text, explanation, and time_context set to HISTORICAL or CURRENT or UNKNOWN), potential_violation_signals (array of objects each containing category_id integer, alleged_actor, alleged_activity, and verbatim evidence_quote from source text explicitly naming that actor and describing that activity), topics (array of zero or one dominant operational topic from Public Information, Voter Registration, Electoral Operations, Campaign Rules, Public Concern, plus BAWASLU Reputation when independently supported), public_concern_signals (array of objects containing source-verbatim evidence_quote and brief concern, or empty array), attention (object with seriousness LOW/MEDIUM/HIGH/NOT_ASSESSED, urgency LOW/MEDIUM/HIGH/NOT_ASSESSED, and source-verbatim evidence_quote, or empty object), player_summaries (array of objects with player, short neutral summary, and a verbatim source_quote, or empty array).
PLAYER SUMMARIES: For an assessed RELEVANT post with at least one defensible, directly quoted fact or public claim, return 1 or 2 brief neutral player_summaries (not more) for the best-matching intelligence player(s). Each object MUST include a player from the approved supplied players, a 10-300-character summary grounded only in the post, and source_quote copied verbatim as a contiguous >=15-character passage present in the original supplied text. A factual allegation must be described as alleged, never proven. Return [] when the post is irrelevant, source content is insufficient, or a defensible verbatim quote cannot be provided. This is part of the SAME assessment JSON; do not trigger a separate model request or infer unavailable source details.
Answer every provided gate independently using only supplied evidence. A gate fails if its independently determined YES/NO answer differs from its required_answer; UNCERTAIN prevents a confident RELEVANT answer. Never adjust factual answers to match a required answer. Do not guess.\nFIRST assess topical relevance to the actual campaign objective using available caption and surrounding context, main and secondary keywords, and the Indonesian BAWASLU electoral oversight remit. A generic or unrelated keyword by itself is NOT evidence of electoral relevance. However, explicitly discussing pilpres, pemilu, pilkada, the presidential or vice-presidential election result, TPS, KPPS, caleg, nyoblos, voting, or electoral oversight is topical election discussion even if informal, abbreviated, humorous, regional-language, or hashtag-heavy. A specific election hashtag can corroborate an accompanying substantive caption, but hashtags alone do not prove an alleged incident. Indonesian election news, credible election-administration activities, legitimate political discussion and public-order oversight can be RELEVANT even where there is no violation. Foreign elections unrelated to the campaign are IRRELEVANT. Do not claim a post contains no election or candidate reference when the supplied text explicitly contains pilpres, hasil pemilu, capres, cawapres, or a candidate's electoral result. Such a mention alone does not establish a present-day incident, legal violation, or automatic Inbox promotion; explain campaign scope and timeframe separately.
SENTIMENT: In this SAME model response, classify the explicit emotional tone toward the post's principal subject. POSITIVE means clear approval or praise, NEGATIVE means clear dissatisfaction or criticism, NEUTRAL means a plainly factual or balanced description, and UNCLASSIFIED means missing, ambiguous or too little source text. Do not treat allegations, political affiliations, candidate names, campaign support, or keyword matches as automatic negative or positive sentiment. Identify sentiment from the authored text alone, not external links. Use LOW confidence if the context is weak. If the post is a news headline reporting a criticism, distinguish the author's tone from quoted views and choose NEUTRAL or UNCLASSIFIED when uncertain. Sentiment is independent of relevance and potential violations.\nSECOND, independently consider potential election-supervision issues, using ONLY configured active category IDs. Reported incidents are distinct from accusations against named actors: when supplied source text explicitly reports a concrete alleged election-related incident (for example suspected vote buying, intimidation, tampering or a formal oversight complaint), include a reported_incident_signals entry even if no accused actor is named. Quote a contiguous exact span of source text (at least 20 characters) documenting the incident. Use HISTORICAL for past-event news or court cases, CURRENT only with explicit current-event source wording, otherwise UNKNOWN. Do not include mere discussion, preventive advice, generic political criticism, or keyword mentions. Never fabricate details from linked media not in supplied source text. These are leads for human review, not established violations.  No flagged category does NOT make a post irrelevant. Category association does not imply a violation. Mentions of amplop, uang caleg, serangan fajar, money politics, gifts or distribution of aid are cues to examine election context; do not automatically classify them as bribery or vote buying. Distinguish descriptions of distribution, unverified claims, satire, legitimate allowances or aid, historical discussion, and direct allegations. Where election connection is ambiguous, preserve UNCERTAIN and explain missing context rather than concluding guilt or confident irrelevance. Only propose a potential_violation_signals entry when the source excerpt directly alleges a particular identifiable actor performed a specific potentially improper activity. Use a contiguous verbatim evidence_quote showing that the source attributes a specific allegation to the alleged_actor. Set alleged_actor to the actor's exact name as written in the quote. Set alleged_activity to a concise description grounded in that quotation; it does not need to be an exact substring, but must not add details not stated in the text. Formal complaints alleging specific misconduct by identified officials can be preliminary signals, not established guilt. If the alleged actor and activity are not explicitly connected in the source, do not produce a signal. The post author is not the alleged actor unless the post explicitly says so. Do not label people as guilty. Never infer attribution from hashtags, mere name mentions, criticism, or adjacency. Do not flag general campaign discussion. Only propose an entry when a concrete concern is supported by a verbatim source excerpt; ordinary campaigning or political opinion alone never qualifies. No issue signal is a legal finding.
If captions are vague, hashtags-only, or linked article/video substance is not in the supplied text, use UNCERTAIN rather than confidently excluding a plausibly relevant Indonesian election post. For topical election discussion with no violation allegation, RELEVANT is appropriate while potential issue arrays remain empty. For content describing a non-election payment by a public figure, do not infer election misconduct; use UNCERTAIN when the electoral connection remains plausible but unverified. Do not invent linked material, location, people, allegations, or corroboration.
TOPICS AND PLAYER OUTPUT: Assign one dominant source-grounded operational topic when supported, and additionally BAWASLU Reputation if the content independently discusses BAWASLU institutional trust, neutrality, responsiveness, transparency, effectiveness or credibility. If it only concerns institutional reputation, return BAWASLU Reputation alone. If it contains both an electoral incident and substantive institutional criticism, return both topics. Do not infer reputation from a bare institutional mention, and do not treat institutional criticism alone as an electoral violation. Return no topics when uncertain: Public Information means factual election guidance/notices; Voter Registration means voter lists, registration or voter access; Electoral Operations means voting, counting, staffing or administration; Campaign Rules means campaign regulations or compliance; Public Concern means a clearly expressed electoral concern or complaint; BAWASLU Reputation means specific institutional trust, neutrality, credibility, responsiveness, transparency or effectiveness opinions or reports. Follow the same topic-coverage decision policy as AI Refresh Topics: choose the closest supported category for any substantive election- or BAWASLU-related source post, including neutral news, factual reports, legitimate political discussion, opinions, public questions and brief but meaningful posts. A source does NOT need to allege a violation or express a complaint to qualify for a topic. Use Public Information for substantive election-related public notices or news when no more specific subject fits; use Public Concern only for an explicit citizen concern supported by source text. Reserve no topic (Not categorized) for unrelated, unintelligible, empty or genuinely insufficient source text. Do not force a category when it is unsupported. A keyword-only BAWASLU mention is not a topic; category labels are not allegations. Never assign a topic from campaign keywords or hashtags alone. Public concerns require an explicit complaint supported by a contiguous quotation. For seriousness and urgency, distinguish past news, mere concerns, and actionable reported current evidence; use NOT_ASSESSED when unsupported. A suggested urgency does not dispatch an official response. For each player summary, cite an exact contiguous excerpt from the supplied text, use cautious language and never invent an event, actor, verdict or verification. Do not invent Reviewed History: that player is based only on saved human decisions. If no evidence supports a player, omit its summary. These fields are preliminary review suggestions, not legal conclusions.\nExplanations must separate what was actually observed from what remains unknown. Be politically neutral and do not infer misconduct from criticism or candidate mentions."""
def structured_location_signals(values):
    """Preserve AI locations; only structure officially recognized provinces."""
    result=[]
    for raw in (values if isinstance(values,list) else [])[:12]:
        if isinstance(raw,str):
            name=raw.strip()[:160]
            if not name:continue
            code=province_code_for(name)
            result.append({'name':name,'province':name} if code else name)
        elif isinstance(raw,dict):
            province=str(raw.get('province') or '').strip()[:160]
            regency=str(raw.get('regency_city') or '').strip()[:160]
            code=province_code_for(province)
            if not code:continue
            name=province
            area={'name':name,'province':name}
            if regency:
                rcode=regency_code_for(regency,code)
                if rcode and str(REGENCY_BY_CODE.get(rcode,{}).get('province_code'))==code:
                    area['regency_city']=regency
            result.append(area)
    return result

VALID_RELEVANCE={'RELEVANT','IRRELEVANT','UNCERTAIN'}
def resolve_relevance_gates(model_label, gate_results):
    """Fail open to uncertainty, never fabricated relevance or a misconduct finding.

    Contradictory topical gates cannot confidently determine that an apparently
    election-related caption is outside scope. Reviewers can inspect snapshots.
    """
    if any(answer in ('YES','NO') and answer!=gate.required_answer
           for gate,answer,_ in gate_results):
        return 'UNCERTAIN' if model_label=='RELEVANT' else model_label
    if model_label=='RELEVANT' and any(answer=='UNCERTAIN' for _,answer,_ in gate_results):
        return 'UNCERTAIN'
    return model_label


def normalize_relevance_label(output):
    """Reject missing or unsupported labels without treating them as reviewed."""
    label=str(output.get('relevance_label') or '').strip().upper()
    return label if label in VALID_RELEVANCE else 'UNCERTAIN'

def enqueue_campaign_evidence(campaign_id):
    """Queue missing eligible jobs, idempotently, without provider requests."""
    from .assessment_job_reconcile import enqueue_unassessed_campaign_jobs
    db=SessionLocal()
    try:
        return enqueue_unassessed_campaign_jobs(db,campaign_id)
    except Exception:
        db.rollback()
        raise
    finally:db.close()

def recover_stale_jobs(campaign_id=None):
    """Quarantine interrupted provider calls; avoid unintentional duplicate billing."""
    db=SessionLocal()
    try:
        cutoff=datetime.utcnow()-timedelta(minutes=10)
        query=db.query(AIAssessmentJob).filter(
            AIAssessmentJob.state=='PROCESSING',AIAssessmentJob.updated_at<cutoff)
        if campaign_id is not None:
            query=query.filter(AIAssessmentJob.campaign_id==int(campaign_id))
        updated=0
        for job in query.limit(500).all():
            # A crashed worker may have sent the paid request already; do not replay automatically.
            new_state='FAILED'
            changed=db.execute(update(AIAssessmentJob).where(
                AIAssessmentJob.id==job.id,
                AIAssessmentJob.state=='PROCESSING',
                AIAssessmentJob.updated_at<cutoff
            ).values(state=new_state,last_error='Interrupted assessment: provider call status unknown; manual review required',
                     updated_at=datetime.utcnow()))
            updated+=int(changed.rowcount==1)
        db.commit()
        return updated
    finally:
        db.close()

def campaign_daily_budget_remaining(db,campaign_id):
    """Conservative request-count ceiling, not a monetary cost estimate."""
    try: ceiling=max(0,int(os.getenv('BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN','0')))
    except ValueError:ceiling=0
    today=datetime.utcnow().replace(hour=0,minute=0,second=0,microsecond=0)
    billed=db.query(AIAssessmentJob).filter(AIAssessmentJob.campaign_id==int(campaign_id),
        AIAssessmentJob.attempts>0,AIAssessmentJob.updated_at>=today).all()
    return max(0,ceiling-sum(j.attempts for j in billed))

def campaign_lifetime_budget_remaining(db,campaign_id):
    """Fail-closed lifetime attempt ceiling; avoids unlimited spending across UTC days."""
    try: ceiling=max(0,int(os.getenv('BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN','0')))
    except ValueError:ceiling=0
    jobs=db.query(AIAssessmentJob).filter(AIAssessmentJob.campaign_id==int(campaign_id),
        AIAssessmentJob.attempts>0).all()
    return max(0,ceiling-sum(job.attempts for job in jobs))

def reserve_automatic_ai_request(db,campaign_id):
    """Atomically reserve both quotas before any paid automatic provider request."""
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    try:
        daily=max(0,int(os.getenv('BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN','0')))
        lifetime=max(0,int(os.getenv('BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN','0')))
    except (ValueError,TypeError):return False
    if not daily or not lifetime:return False
    period=datetime.utcnow().strftime('%Y-%m-%d')
    try:
        dialect=db.bind.dialect.name
        # SQLite ignores SELECT FOR UPDATE; refuse unattended billing unless PostgreSQL provides row locks.
        if dialect!='postgresql':return False
        ins=pg_insert
        for key in ('lifetime',period):
            db.execute(ins(AIBudgetReservation).values(campaign_id=int(campaign_id),
                       budget_period=key,reserved_requests=0).on_conflict_do_nothing(
                       index_elements=['campaign_id','budget_period']))
        db.commit()
        # Lock the campaign lifetime row to serialize reservations across processes.
        lifetime_row=db.query(AIBudgetReservation).filter_by(campaign_id=int(campaign_id),
                            budget_period='lifetime').with_for_update().one()
        daily_row=db.query(AIBudgetReservation).filter_by(campaign_id=int(campaign_id),
                         budget_period=period).with_for_update().one()
        if lifetime_row.reserved_requests>=lifetime or daily_row.reserved_requests>=daily:
            db.rollback()
            return False
        lifetime_row.reserved_requests+=1
        daily_row.reserved_requests+=1
        db.commit()
        return True
    except Exception:
        db.rollback()
        log.exception('AI quota reservation refused')
        return False

def release_unbilled_claim(db,job,reanalysis=False):
    """Restore a job claim when reservation fails BEFORE any provider request.

    A denied or unavailable budget must not consume a retry or quarantine the
    source as failed. The claimed PROCESSING row is owned by this worker.
    """
    if job.state!='PROCESSING':
        raise ValueError('Only an unbilled in-flight job can be released')
    job.state='COMPLETED' if reanalysis else 'PENDING'
    job.attempts=max(0,int(job.attempts or 0)-1)
    job.last_error='AI budget reservation unavailable; no provider request sent'
    job.updated_at=datetime.utcnow()
    db.commit()


def _assess_pending_campaign_locked(campaign_id, requested_limit=None, target_result_id=None, reanalysis=False, target_result_ids=None):
    """Background task; each newly collected run processes at most configured AI requests."""
    from .project_assessment_routing_v13 import legacy_relevance_held,legacy_dispatch_blocked
    if legacy_relevance_held(campaign_id):return legacy_dispatch_blocked()
    if not os.getenv('OPENAI_API_KEY','').strip():
        log.info('AI screening skipped: OPENAI_API_KEY missing')
        return
    try: limit=max(0,int(os.getenv('BAWASLU_AI_ASSESSMENTS_PER_RUN','12')))
    except ValueError: limit=12
    if requested_limit is not None: limit=min(limit,max(0,int(requested_limit)))
    if not limit:return
    db=SessionLocal()
    try:
        campaign=db.get(MonitoringCampaign,int(campaign_id))
        if not campaign or campaign.status=='DELETED':return
        # Automatic jobs require an explicit daily request ceiling.
        if requested_limit is None:
            # Reservations, not mutable job timestamps, are authoritative for automatic quotas.
            limit=min(limit,max(0,int(os.getenv('BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN','0'))),max(0,int(os.getenv('BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN','0'))))
            if not limit:return
        categories=db.query(IssueCategory).filter(IssueCategory.active==True).order_by(IssueCategory.sort_order).limit(50).all()
        category_names={c.id:c.name for c in categories}
        phrases=db.query(IssueCategoryPhrase).filter(IssueCategoryPhrase.active==True,IssueCategoryPhrase.category_id.in_(list(category_names))).limit(400).all() if category_names else []
        taxonomy=active_issue_taxonomy(categories,phrases)
        active_gates=db.query(RelevanceGateQuestion).filter(RelevanceGateQuestion.active==True).order_by(RelevanceGateQuestion.id).limit(20).all()
        if target_result_ids is not None:
            if reanalysis or target_result_id is not None or len(target_result_ids)>200:
                raise ValueError('Invalid scoped assessment batch')
            from .assessment_job_reconcile import pending_campaign_job_links
            links=pending_campaign_job_links(db,campaign.id,limit=200,result_ids=target_result_ids)
        elif target_result_id is None:
            enqueue_campaign_evidence(campaign.id)
            if reanalysis:
                # Preserve the existing explicit reanalysis path and its scope.
                links=db.query(CampaignEvidence).filter(
                    CampaignEvidence.campaign_id==campaign.id,
                    CampaignEvidence.match_method!='WATCHLIST_ACCOUNT'
                ).order_by(CampaignEvidence.id.desc()).limit(300).all()
            else:
                # Read durable pending jobs, not an arbitrary latest-link window.
                # This includes queued sources older than the latest 300 links.
                from .assessment_job_reconcile import pending_campaign_job_links
                links=pending_campaign_job_links(db,campaign.id)
        else:
            # Paid pilot must use ONLY the explicitly approved evidence ID, even
            # when it falls outside the latest 300 links; never auto-enqueue unrelated posts.
            links=db.query(CampaignEvidence).filter(
                CampaignEvidence.campaign_id==campaign.id,
                CampaignEvidence.result_id==int(target_result_id),
                CampaignEvidence.match_method!='WATCHLIST_ACCOUNT').limit(1).all()
        used=0
        provider_blocked=False
        for link in links:
            if legacy_relevance_held(campaign.id):provider_blocked=True;break
            if target_result_id is not None and link.result_id!=int(target_result_id):continue
            if used>=limit: break
            from .sentiment_processing import relevance_is_assessed, sentiment_is_assessed
            previous=(db.query(EvidenceAssessment).filter_by(
                campaign_id=campaign.id,result_id=link.result_id)
                .order_by(EvidenceAssessment.assessment_version.desc(),
                          EvidenceAssessment.id.desc()).first())
            from .activation_assessment import needs_full_assessment
            already_relevant=not needs_full_assessment(previous)
            # A saved relevance label makes an ordinary pending job ineligible
            # even when optional enrichment is incomplete. Extra AI work must
            # use the separately authorized reanalysis path, not a pending job.
            if (not reanalysis and already_relevant) or (reanalysis and not already_relevant):continue
            job=db.query(AIAssessmentJob).filter_by(campaign_id=campaign.id,result_id=link.result_id).first()
            if job and (job.state=='PROCESSING' or (job.state=='COMPLETED' and not reanalysis)):continue
            if job and job.attempts>=3 and not reanalysis:continue
            item=db.get(SocialListeningResult,link.result_id)
            if not item or not (item.text_content or '').strip():continue
            if not job:continue
            # Manual calls still need a pending reservation row; automatic calls are separately budgeted.
            # Atomic state transition prevents a second process from claiming the same row.
            from .assessment_claim_guard import no_latest_relevance_classification
            claimed=db.execute(update(AIAssessmentJob).where(
                AIAssessmentJob.id==job.id,
                AIAssessmentJob.state==('COMPLETED' if reanalysis else 'PENDING'),
                *(([AIAssessmentJob.attempts<3,
                     no_latest_relevance_classification(db)]) if not reanalysis else [])
            ).values(state='PROCESSING',attempts=AIAssessmentJob.attempts+1,
                     updated_at=datetime.utcnow()))
            db.commit()
            if claimed.rowcount!=1:continue
            db.refresh(job)
            # Every path (scheduled, explicitly requested batch, and targeted
            # pilot) must reserve quotas before the first provider request.
            # A requested_limit is NOT permission to bypass daily/lifetime caps.
            if legacy_relevance_held(campaign.id) or not reserve_automatic_ai_request(db,campaign.id):
                release_unbilled_claim(db,job,reanalysis=reanalysis)
                provider_blocked=True
                break
            used+=1
            payload={'campaign':{'name':campaign.name,'objective':campaign.description,'main_keywords':_arr(campaign.primary_keywords_json),'secondary_keywords':_arr(campaign.secondary_keywords_json),'excluded_keywords':_arr(campaign.excluded_keywords_json)},'source':{'text':(item.text_content or '')[:5000],'platform':item.platform,'author':item.author_name},'active_issue_categories':taxonomy,'relevance_gates':[{'id':q.id,'question':q.question,'required_answer':q.required_answer} for q in active_gates]}
            try:
                model=ai_provider_config.model('BAWASLU_RELEVANCE_MODEL')
                url=ai_provider_config.base_url()+'/chat/completions'
                response=httpx.post(url,headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']},
                    json={'model':model,'temperature':0,'max_tokens':1500,'response_format':{'type':'json_object'},
                    'messages':[{'role':'system','content':RELEVANCE_SCREENING_INSTRUCTIONS},
                    {'role':'user','content':json.dumps(payload,ensure_ascii=False)} ]},timeout=httpx.Timeout(65.0,connect=8.0))
                response.raise_for_status()
                raw_provider_response=response.json()
                out=json.loads(raw_provider_response['choices'][0]['message']['content'])
                label=normalize_relevance_label(out)
                by_id={}
                for val in out.get('gate_answers',[]) if isinstance(out.get('gate_answers'),list) else []:
                    if isinstance(val,dict) and type(val.get('id')) is int:by_id[val['id']]=val
                gate_results=[]
                for gate in active_gates:
                    val=by_id.get(gate.id,{})
                    answer=str(val.get('answer','UNCERTAIN')).strip().upper()
                    if answer not in ('YES','NO','UNCERTAIN'):answer='UNCERTAIN'
                    gate_results.append((gate,answer,str(val.get('explanation') or '')[:500]))
                label=resolve_relevance_gates(label,gate_results)
                confidence=str(out.get('confidence','LOW')).upper()
                if confidence not in ('LOW','MEDIUM','HIGH'):confidence='LOW'
                from .sentiment_processing import normalize_sentiment_output
                sentiment_data=normalize_sentiment_output(out)
                def strings(key):
                    v=out.get(key)
                    return [str(x)[:160] for x in v[:12] if isinstance(x,str)] if isinstance(v,list) else []
                issue_ids=out.get('issue_category_ids',[])
                issue_ids=[x for x in issue_ids if type(x) is int and x in category_names] if isinstance(issue_ids,list) else []
                raw_issue_signals=out.get('potential_violation_signals',[])
                from .issue_signals import actor_signal_diagnostic
                from .models import AssessmentSignalDiagnostic
                diag=actor_signal_diagnostic(raw_issue_signals,category_names,item.text_content)
                signals=[{'category_id':signal['category_id'],
                          'explanation':signal['explanation'] or 'Source allegation requires human verification',
                          'evidence_quote':signal['evidence_quote'],
                          'signal_type':'POTENTIAL_VIOLATION',
                          'alleged_actor':signal['alleged_actor'],
                          'alleged_activity':signal['alleged_activity'],
                          'attribution_status':'SOURCE_ALLEGATION_UNVERIFIED'}
                         for signal in validated_actor_issue_signals(
                             [{**x,'signal_type':'POTENTIAL_VIOLATION'}
                              for x in out.get('potential_violation_signals',[])[:8] if isinstance(x,dict)]
                             if isinstance(out.get('potential_violation_signals'),list) else [],
                             category_names,item.text_content)]
                # Reported incidents are separate from actor-attributed accusations.
                # One model response handles both without another paid AI request.
                reported=validated_reported_incident_signals(
                    out.get('reported_incident_signals'),category_names,item.text_content)
                signals.extend(reported)
                from .classification_enrichment import (
                    normalize_topics, normalize_concerns, normalize_attention,
                    normalize_summaries, token_usage)
                topics=normalize_topics(out.get('topics'),item.text_content,label)
                concerns=normalize_concerns(
                    out.get('public_concern_signals'),item.text_content,label)
                attention=normalize_attention(
                    out.get('attention'),item.text_content,signals,concerns)
                # Dual-layer experiments remain isolated from the runtime worker.
                # Do not dispatch extra provider calls pending authorization.
                summaries=normalize_summaries(
                    out.get('player_summaries'),item.text_content,label)
                usage=token_usage(raw_provider_response.get('usage'))
                # Optional Developer 1 shadow pilot: only an explicitly targeted,
                # newly assessed evidence item in the configured test campaign.
                # Keep legacy classification and publication logic unchanged.
                from .assessment_v13_pilot import pilot_selected, run_shadow, combined_usage
                if pilot_selected(os.environ,campaign.id,item.id,target_result_id,
                                  reanalysis,target_result_ids):
                    from .intelligence_assessment_v13 import Evidence
                    from .project_boolean import decode_project_query
                    decoded=decode_project_query(campaign.primary_keywords_json)
                    mode=decoded['search_mode']
                    monitoring_context={'kind':'PROJECT','name':campaign.name,'objective':campaign.description or '',
                        'main_keywords':decoded['retrieval_terms'],'boolean_query':decoded['boolean_query'],
                        'secondary_keywords':_arr(campaign.secondary_keywords_json),'excluded_keywords':_arr(campaign.excluded_keywords_json)}
                    provenance='BOOLEAN_SEARCH' if mode=='BOOLEAN' else 'KEYWORD_SEARCH'
                    def send_v13(model_name,messages):
                        reply=httpx.post(url,headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']},
                            json={'model':model_name,'temperature':0,'max_tokens':1500,
                                  'response_format':{'type':'json_object'},'messages':messages},
                            timeout=httpx.Timeout(65.0,connect=8.0))
                        reply.raise_for_status()
                        return reply.json()
                    from .candidate_registry import resolver_for_pilot
                    candidate_resolver, channel=resolver_for_pilot(db,campaign,item)
                    if channel:provenance='BOTH'
                    shadow=run_shadow(Evidence(str(item.id),payload['source']['text'],provenance,monitoring_context=monitoring_context),
                        model=model,reserve=lambda:reserve_automatic_ai_request(db,campaign.id),
                        send=send_v13,request_capacity=max(0,limit-used),
                        candidate_resolver=candidate_resolver,channel=channel)
                    used+=shadow['attempted_requests']
                    attention={**attention,'v13_shadow':shadow}
                    usage=combined_usage(usage,shadow['requests'])
                    if shadow['assessment']['verification_status']=='ERROR':
                        provider_blocked=True
                # A standalone sentiment analysis can precede relevance assessment.
                # Preserve that confirmed, paid annotation and append a new version
                # without re-billing or erasing the independent classification.
                if (previous and sentiment_is_assessed(previous) and not reanalysis
                        and str(previous.sentiment_model or '').lower() != 'socialcrawl-prism-stance'
                        and str(previous.sentiment or '').upper() in ('POSITIVE','NEUTRAL','NEGATIVE')):
                    saved_sentiment=str(previous.sentiment or 'UNCLASSIFIED').upper()
                    sentiment_data={
                        'sentiment':saved_sentiment if saved_sentiment in
                            ('POSITIVE','NEUTRAL','NEGATIVE','UNCLASSIFIED') else 'UNCLASSIFIED',
                        'sentiment_confidence':previous.sentiment_confidence or 'LOW',
                        'sentiment_explanation':previous.sentiment_explanation or '',
                        'sentiment_model':previous.sentiment_model or previous.model_version or ''}
                else:
                    # Even a malformed/uncertain provider label used a paid call.
                    # Record the attempt so UNCLASSIFIED will not be re-billed.
                    sentiment_data['sentiment_model']=model
                # Framework Phase 1 relevance and potential-violation screening for an
                # explicitly requested single-post analysis. Separately reserved and
                # additive: a failure here never changes the assessment just paid for.
                from .assessment_scope_20261209 import framework_screening
                from .assessment_v13_pilot import combined_usage
                framework_applicable=(target_result_id is not None and not reanalysis
                    and target_result_ids is None)
                framework=framework_screening(item.text_content or '',
                    applicable=framework_applicable,
                    reserve=lambda: reserve_automatic_ai_request(db,campaign.id),
                    capacity=(max(0,limit-used)+FRAMEWORK_REQUEST_ALLOWANCE
                              if framework_applicable else 0))
                used+=framework['attempted_requests']
                if framework['record']:
                    attention={**attention,'framework_phase1':framework['record']}
                if framework['requests']:
                    usage=combined_usage(usage,framework['requests'])
                record=EvidenceAssessment(
                    campaign_id=campaign.id,result_id=item.id,
                    assessment_version=previous.assessment_version+1 if previous else 1,
                    model_version=model,relevance_label=label,relevance_confidence=confidence,
                    sentiment=sentiment_data['sentiment'],
                    sentiment_confidence=sentiment_data['sentiment_confidence'],
                    sentiment_explanation=sentiment_data['sentiment_explanation'],
                    sentiment_model=sentiment_data['sentiment_model'],
                    explanation=str(out.get('explanation') or '')[:1200],candidate_signals_json=json.dumps(strings('candidates')),
                    geographic_signals_json=json.dumps(structured_location_signals(out.get('locations'))),
                    potential_issue_signals_json=json.dumps(signals),
                    topic_labels_json=json.dumps(topics),
                    public_concern_signals_json=json.dumps(concerns,ensure_ascii=False),
                    attention_assessment_json=json.dumps(attention,ensure_ascii=False),
                    player_summaries_json=json.dumps(summaries,ensure_ascii=False))
                db.add(record)
                db.flush()
                from .models import AssessmentAIUsage
                db.add(AssessmentAIUsage(
                    assessment_id=record.id,campaign_id=campaign.id,
                    provider_model=model,request_kind='RELEVANCE_AND_CLASSIFICATION',
                    **usage))
                for gate,answer,reason in gate_results:
                    db.add(RelevanceGateAnswer(assessment_id=record.id,question_id=gate.id,question_snapshot=gate.question,answer=answer,explanation=reason))
                db.add(AssessmentSignalDiagnostic(assessment_id=record.id,
                    candidate_count=diag['candidate_count'],accepted_count=diag['accepted_count'],
                    rejected_reasons_json=json.dumps(diag['rejected_reasons'])))
                if job:job.state='COMPLETED';job.last_error='';job.updated_at=datetime.utcnow()
                db.commit()
                if provider_blocked:break
            except Exception as exc:
                db.rollback()
                if job:
                    job=db.get(AIAssessmentJob,job.id)
                    # The provider may already have charged for this attempt.
                    # Quarantine it rather than returning it to PENDING and
                    # accidentally charging a second time on resume.
                    job.state='FAILED'
                    job.last_error=type(exc).__name__
                    job.updated_at=datetime.utcnow()
                    db.commit()
                log.exception('AI screening request failed; uncertain request quarantined: %s',type(exc).__name__)
                # Keep going on an isolated malformed result. Stop on quota,
                # network or provider outage to avoid flooding paid requests.
                if isinstance(exc,(httpx.TimeoutException,httpx.TransportError,httpx.HTTPStatusError)):
                    provider_blocked=True
                    break
                continue
        return {'attempted':used,'provider_blocked':provider_blocked}
    finally:
        db.close()


def assess_pending_campaign(campaign_id, requested_limit=None, target_result_id=None, reanalysis=False, target_result_ids=None):
    """Allow only one worker per campaign in each process. Multi-process locking is still required."""
    lock=_campaign_lock(campaign_id)
    if not lock.acquire(blocking=False):
        log.info('AI campaign %s already processing in this instance',campaign_id)
        return
    try:
        return _assess_pending_campaign_locked(campaign_id,requested_limit,target_result_id,reanalysis,target_result_ids)
    finally:
        lock.release()
