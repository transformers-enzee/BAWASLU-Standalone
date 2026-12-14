"""Explicit, bounded Developer 1 shadow assessment; no publication authority.

Uses the caller's existing reservation system before EVERY extra request.
Does not expose provider errors or credentials, schedule work or write records.
"""
import json
from .intelligence_assessment_v13 import assess, PROMPT_A, PROMPT_B


def pilot_selected(env, campaign_id, result_id, target_result_id, reanalysis, target_result_ids):
    return (
        env.get('BAWASLU_DEV1_V13_SHADOW') == 'true'
        and env.get('BAWASLU_DEV1_ISOLATED_TEST_ENV') == 'true'
        and not reanalysis and target_result_ids is None
        and target_result_id is not None
        and str(campaign_id) == env.get('BAWASLU_DEV1_TEST_CAMPAIGN_ID')
        and str(result_id) == str(target_result_id) == env.get('BAWASLU_DEV1_TEST_RESULT_ID')
    )


def run_shadow(evidence, *, model, reserve, send, request_capacity,
               candidate_resolver=None, channel=None, election_context=None, sample_percent=4, force_verification=False):
    requests = []
    attempted = 0

    def provider(model_name, messages):
        nonlocal attempted
        stage = 'PRIMARY' if messages[0]['content'] == PROMPT_A else 'VERIFIER'
        entry = {'stage':stage,'status':'NOT_SENT','usage':None}
        requests.append(entry)
        if attempted >= request_capacity:
            entry['status'] = 'RUN_LIMIT_BLOCKED'
            raise RuntimeError('No request capacity')
        try:
            allowed = reserve()
        except Exception:
            allowed = False
        if not allowed:
            entry['status'] = 'RESERVATION_BLOCKED'
            raise RuntimeError('Reservation unavailable')
        attempted += 1
        entry['status'] = 'ATTEMPTED'
        try:
            raw = send(model_name, messages)
            entry['usage'] = raw.get('usage')
            output = json.loads(raw['choices'][0]['message']['content'])
            entry['status'] = 'RESPONSE_RECEIVED'
            return output
        except Exception:
            entry['status'] = 'RESPONSE_ERROR'
            raise
    assessment = assess(evidence, model=model, provider=provider,
                        candidate_resolver=candidate_resolver, channel=channel,
                        election_context=election_context, sample_percent=sample_percent,force_verification=force_verification)
    return {'mode':'SHADOW_ONLY','assessment':assessment,'requests':requests,
            'attempted_requests':attempted,'publication_authorized':False,
            'source_text_scope':'LEGACY_SCREENING_EXCERPT'}


def combined_usage(legacy, requests):
    """One existing usage row; retain per-call provider usage in shadow payload.

    Totals include only known token counts. Mark partial reporting explicitly
    rather than claiming the sum is the complete token count.
    """
    from .classification_enrichment import token_usage
    total = dict(legacy)
    complete = bool(total.get('usage_reported'))
    for request in requests:
        if request['status'] in ('NOT_SENT','RUN_LIMIT_BLOCKED','RESERVATION_BLOCKED'):
            continue
        usage = token_usage(request['usage'])
        for key in ('input_tokens','output_tokens'):
            total[key] += usage[key]
        complete = complete and usage['usage_reported']
    total['usage_reported'] = complete
    if not complete:
        total['cost_status'] = 'PARTIAL_OR_UNREPORTED_USAGE'
    return total
