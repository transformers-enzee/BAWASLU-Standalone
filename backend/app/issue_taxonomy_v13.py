"""Human Verification workbook v1.0: monitoring taxonomy, not a legal opinion.
Source: BAWASLU_Smart_Radar_Human_Verification.xlsx, Isu - Issues and Kategori - Legal.
No example records or confidential source material are embedded.
"""
ISSUE_TAXONOMY_VERSION='human-verification-v1.0'
ISSUES={
    'MONEY':('Vote buying','Money, goods, or benefits allegedly offered or promised to influence voter choice.'),
    'NEUTRAL':('Neutrality of civil servants, military, police or village officials','Official allegedly takes sides, campaigns or mobilises support; verify role.'),
    'ORGANISER':('Election organiser neutrality and integrity','Alleged bias, conflict of interest or misconduct by an organiser or supervisor.'),
    'STATE_RES':('Misuse of public office, facilities or programmes','Public authority, staff, vehicles, premises, budgets or programmes allegedly used to benefit a contestant.'),
    'CAMP_RULE':('Campaign schedule, venue or procedure breach','Alleged out-of-schedule, quiet-period, restricted-site or procedurally improper campaigning.'),
    'CAMP_MAT':('Campaign display or material breach','Alleged improper placement of displays or distribution of campaign materials.'),
    'CAMP_FIN':('Campaign finance breach','Alleged reporting failures, prohibited contributions or funding-rule breaches.'),
    'CAMP_ACT':('Involvement of prohibited campaign participants','Alleged involvement despite role or status; verify applicable restriction.'),
    'SARA_HATE':('Politicisation of identity or hate speech','Election content allegedly exploits ethnic, religious, racial or intergroup divisions or targets a group with hate speech.'),
    'COERCION':('Intimidation, threats or violence','Alleged coercion, threats or violence against election participants or officials.'),
    'NOMINATION':('Registration, verification or nomination breach','Alleged procedural irregularity, forged documents or unauthorised use of identity to claim candidate support.'),
    'VOTER_LIST':('Voter roll or voting access issue','Alleged wrongful exclusion, duplicate registration or obstruction of voting rights.'),
    'POLLING':('Polling or election logistics breach','Alleged multiple voting, identity misuse, ballot or polling-station procedure/logistics irregularity.'),
    'COUNTING':('Vote counting or tabulation breach','Alleged improper counting, altered forms, unexplained discrepancies or tabulation irregularities.'),
    'MISLEAD':('Suspected misleading election information','Potentially misleading election claim; compare with official or original record.'),
    'IMPERSON':('Suspected manipulated content or impersonation','Suspected deepfake, fake account or counterfeit document; compare with original.'),
    'COORD':('Suspected coordinated amplification','Timing, wording or account activity suggests possible coordination; reposting alone insufficient.'),
    'DATA_PRIV':('Suspected personal data leak or misuse','Suspected leakage or misuse; do not copy sensitive identifiers.'),
    'DIGITAL':('Suspected disruption of an election IT system','Outage, suspected interference or disputed digital record; identify affected system.')
}
EXTENSIONS={'MISLEAD','IMPERSON','COORD','DATA_PRIV','DIGITAL'}
LEGAL={'ADMINISTRASI':'Administrative breach','KODE_ETIK':"Organisers' code of ethics breach",
       'PIDANA':'Election criminal offence','HUKUM_LAINNYA':'Breach of other laws or regulations'}
LEGAL_GUIDANCE={
    'ADMINISTRASI':'Administrative rules, procedures or mechanisms; TSM is a specific track.',
    'KODE_ETIK':'Suspected organiser ethics breach; confirm the role.',
    'PIDANA':'Check the elements of the offence under the applicable election law.',
    'HUKUM_LAINNYA':'Potential legal basis outside the applicable election law; distinct treatment in Pilkada.'
}
def prompt_reference():
    return '\n'.join(code+': '+label+' — '+guide for code,(label,guide) in ISSUES.items())+'\nLegal categories (separate, provisional): '+ '; '.join(code+': '+LEGAL[code]+' — '+LEGAL_GUIDANCE[code] for code in LEGAL)

def normalize_issue_proposals(raw,text,screening):
    """Accept only allowlisted, source-quoted proposals; no keyword mapping."""
    entries=raw.get('issue_proposals',[])
    rejected=0
    if not isinstance(entries,list):entries=[];rejected+=1
    rejected+=max(0,len(entries)-19)
    out=[];seen=set()
    for item in entries[:19]:
        if not isinstance(item,dict):rejected+=1;continue
        code=item.get('code');quote=item.get('quote');priority=item.get('priority')
        if not isinstance(code,str) or code not in ISSUES or code in seen or priority not in ('PRIMARY','SECONDARY') or not isinstance(quote,str) or len(quote.strip())<8 or quote not in text:
            rejected+=1;continue
        # Negative/non-applicable reports do not become incident issues.
        # Preserve suspicious conflict as a review diagnostic, not a finding.
        if screening not in ('POTENTIAL_VIOLATION','UNDETERMINED'):
            rejected+=1;continue
        # Avoid persisting quoted personal identifiers from privacy-leak reports.
        # Store a reference to the original capture rather than echo its quote.
        out.append({'code':code,'label':ISSUES[code][0],'priority':priority,
                    'quote':None if code=='DATA_PRIV' else quote,
                    'source_quote_validated':True,'source_reference_only':code=='DATA_PRIV'})
        seen.add(code)
    if sum(x['priority']=='PRIMARY' for x in out)>1:
        rejected+=1
        for x in out:x['priority']='SECONDARY'
    legal=raw.get('legal_category_proposal')
    proposal=None
    if legal is not None:
        if not isinstance(legal,dict):rejected+=1
        else:
            code=legal.get('code');regime=legal.get('regime');quote=legal.get('quote')
            # A regime and the reported legal category must be explicit in evidence.
            # Never turn an issue code into a legal category automatically.
            terms={'ADMINISTRASI':('administrasi','administratif'),'KODE_ETIK':('kode etik',),
                   'PIDANA':('pidana',),'HUKUM_LAINNYA':('peraturan perundang-undangan lain',)}
            if (screening=='POTENTIAL_VIOLATION' and out and isinstance(code,str) and code in LEGAL and regime in ('PEMILU','PILKADA')
                and isinstance(quote,str) and len(quote.strip())>=8 and quote in text
                and regime.casefold() in quote.casefold() and any(t in quote.casefold() for t in terms[code])):
                proposal={'code':code,'label':LEGAL[code],'regime':regime,'quote':quote}
            else:rejected+=1
    return {'issues':out,'legal_proposal':proposal,'rejected':rejected}

def resolve_issue_proposals(primary,verifier,screening):
    proposals={}
    for stage,raw in (('PRIMARY',primary),('VERIFIER',verifier)):
        if raw is None:continue
        for item in raw['issues']:
            row=proposals.setdefault(item['code'],{'code':item['code'],'label':item['label'],
                'group':'SMART_RADAR_EXTENSION' if item['code'] in EXTENSIONS else 'BAWASLU_BASED_REFERENCE',
                'evidence':[],'verified':False})
            row['evidence'].append({'assessor':stage,**{k:item[k] for k in ('priority','quote','source_quote_validated','source_reference_only')}})
    issues=list(proposals.values())
    for row in issues:
        row['status']='AI_AGREEMENT_UNVERIFIED' if len(row['evidence'])==2 else 'SINGLE_ASSESSOR_UNVERIFIED'
        row['priority']='PRIMARY' if len(row['evidence'])==2 and all(x['priority']=='PRIMARY' for x in row['evidence']) else 'SECONDARY_OR_UNRESOLVED'
    a=primary['legal_proposal'];b=verifier['legal_proposal'] if verifier is not None else None
    legal=None
    if a and b and (a['code'],a['regime'])==(b['code'],b['regime']):
        legal={**a,'status':'AI_AGREEMENT_UNVERIFIED','verified':False,'verifier_quote':b['quote']}
    mismatch=verifier is not None and ({x['code'] for x in primary['issues']}!={x['code'] for x in verifier['issues']}
                or (a is None)!=(b is None) or bool(a and b and (a['code'],a['regime'])!=(b['code'],b['regime'])))
    rejected=primary['rejected']+(verifier['rejected'] if verifier is not None else 0)
    return {'taxonomy_version':ISSUE_TAXONOMY_VERSION,'issues':issues,'legal_category_proposal':legal,
            'legal_category_status':'PROPOSED_UNVERIFIED' if legal else 'UNRESOLVED' if screening in ('POTENTIAL_VIOLATION','UNDETERMINED') else 'NOT_APPLICABLE',
            'review_required':bool(mismatch or rejected or issues or screening=='POTENTIAL_VIOLATION'),
            'rejected_count':rejected,'disagreement':mismatch,'legal_violation_confirmed':False,'publication_authorized':False}
